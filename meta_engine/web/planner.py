"""Planning a review as a conversation: the person writes, the AI asks, then both work on the plan.

A project exists from the first message. The conversation and every version of the plan are kept
in the audit log, so the app can be closed at any time. The plan becomes the protocol when the
person confirms it, and nothing is searched before that. Without an AI, plain rules ask the
same questions and fill the same plan.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, create_model
from rapidfuzz import fuzz
from starlette.requests import Request

from meta_engine.ai import completeness, statements
from meta_engine.ai import loader as prompts
from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.frameworks import FIELDS, FRAMEWORKS, PLAIN, convert
from meta_engine.core.models import PICO, Reviewer, ReviewerRole
from meta_engine.core.services import create_project_with_protocol, update_project_protocol
from meta_engine.web import assistant, autopilot, setup
from meta_engine.web.common import require_project
from meta_engine.web.intent import (
    content_words, find_design, find_diagnosis, find_framework, find_time, find_wanted, find_years, is_open, plain_terms, quick_name, read_test, suggest_setup, wants_plan,
)
from meta_engine.web.variables import clean, told, understand

LOG = "plan_chat"
GOALS = ("review", "extraction", "analysis")
RESULTS = ("proportion", "single_mean", "binary", "continuous", "time_to_event")
MAX_TEXT = 6000


# --- What is saved -------------------------------------------------------------------------------


def _log(db: Database, pid: str, action: str, payload: dict[str, Any]) -> None:
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=pid, action=action, payload=payload)


def _is_choice(about: str) -> bool:
    """An answer that settles how to go on, and says nothing about the topic."""
    return about.startswith("conflict") or about in ("design", "measure")


class _Chat:
    """The conversation so far, worked out from the audit log."""

    def __init__(self, db: Database, pid: str) -> None:
        self.messages: list[dict[str, Any]] = []
        self.info: dict[str, Any] = {}
        self.plan: dict[str, Any] | None = None
        self.answers: dict[str, str] = {}
        self.words = ""  # everything the person said, without what they gave up to settle a contradiction
        self.edits: list[list[str]] = []
        self.exists = self.confirmed = self.waiting = False
        for e in db.list_audit_events(pid, entity_type=LOG):
            p, self.exists = e.payload, True
            if e.action == "said":
                self.messages.append({"role": "user", "text": p["text"]})
                given = p.get("answers") or {}
                self.answers |= given
                self.edits += p.get("edits") or []
                self.words = statements.settle(self.words, p.get("edits") or [])
                more = p["text"] if p["text"] != ". ".join(given.values()) else ". ".join(v for k, v in given.items() if not _is_choice(k))
                self.words = "\n".join(w for w in (self.words, more) if w)
                self.waiting = True
            elif e.action == "replied":
                self.messages.append({"role": "assistant", "text": p["text"], "questions": p.get("questions") or [], "changes": p.get("changes") or []})
                self.info, self.plan, self.waiting = p.get("info") or self.info, p.get("plan") or self.plan, False
            elif e.action == "plan":
                self.plan = p["plan"]
            elif e.action == "confirmed":
                self.confirmed = True

    @property
    def draft(self) -> bool:
        return self.exists and not self.confirmed


def is_draft(db: Database, pid: str) -> bool:
    return _Chat(db, pid).draft


def goal(db: Database, pid: str) -> str:
    """What the confirmed plan is for: review, extraction or analysis. Empty for a project without one."""
    chat = _Chat(db, pid)
    return str((chat.plan or {}).get("goal") or "") if chat.confirmed else ""


def named_by_person(db: Database, pid: str) -> bool:
    return any(e.action == "renamed" for e in db.list_audit_events(pid, entity_type="project_name"))


# --- The first answer ----------------------------------------------------------------------------


class _Question(BaseModel):
    about: Literal["population", "comparison", "outcome", "context", "time", "study_design"]
    ask: str
    options: list[str] = Field(description="2 or 3 short answers that fit this topic, 1 to 6 words each")


class _Talk(BaseModel):
    has_topic: bool = Field(description="True when the message names any medical or scientific topic")
    already_has: Literal["nothing", "papers", "numbers"] = Field(description="What the person says is already in their hands")
    already_has_words: str = Field(description="The words of the message that say so, copied. Empty for nothing.")
    name: str = Field(description="A name for the project, 3 to 6 words, for example: Metformin for fertility in PCOS")
    kind: Literal["treatment", "exposure or risk factor", "how common", "test accuracy", "prediction", "experiences", "scoping"]
    who: str = Field(description="The people it is about, copied. Empty if not said.")
    what: str = Field(description="The treatment, exposure, test, factor or experience, copied. Empty if there is none.")
    compared_with: str = Field(description="Copied. Empty if not said.")
    result: str = Field(description="The disease, outcome or diagnosis that is counted or measured, copied. Empty if not said.")
    place: str = Field(description="Country or setting, copied. Empty if not said.")
    wanted: list[str] = Field(description="Each thing to collect from every paper, copied from the message, one item each. Empty when none is named.")
    questions: list[_Question] = Field(description="Up to 3 questions about what the message leaves open and what changes which studies are found")
    reply: str = Field(description="One or two friendly sentences to the person: what you understood. Without a topic: ask for what is missing.")


_KINDS = {
    "treatment": "pico", "exposure or risk factor": "peco", "how common": "cocopop", "test accuracy": "pird", "prediction": "pfo",
    "experiences": "pico_qual", "scoping": "pcc",
}



def _is_written(words: str, text: str) -> bool:
    """Whether the person said this, also in another form: "pregnancy" for "get pregnant"."""
    words, text = " ".join(words.lower().split()), " ".join(text.lower().split())
    if not words:
        return False
    if fuzz.partial_ratio(words, text) >= 80:
        return True
    long, said = [w for w in re.findall(r"\w+", words) if len(w) >= 6], re.findall(r"\w+", text)
    return bool(long) and all(any(t.startswith(w[:6]) for t in said) for w in long)


_LITTLE = {"and", "of", "the", "in", "with", "for", "or", "a", "an", "to", "on", "disease", "disorder", "syndrome"}


def _short_for(words: str, text: str) -> str:
    """The abbreviation in the message that these words spell out: CAA for "patients with cerebral amyloid angiopathy"."""
    said = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9]{1,6}", text) if w.lower() not in _LITTLE]
    names = re.findall(r"[A-Za-z][\w]*", re.sub(r"['’]s\b", "", words))
    for start in range(len(names)):
        for end in range(len(names), start, -1):
            some = names[start:end]
            letters = {"".join(w[0] for w in some).lower(), "".join(w[0] for w in some if w.lower() not in _LITTLE - {"disease", "disorder", "syndrome"}).lower()}
            if found := next((w for w in said if w.lower() in letters), None):
                return found
    return ""


def _questions(framework: str, parts: dict[str, str], own: list[_Question] | None = None) -> list[dict[str, Any]]:
    """Up to three questions about what is still open. The AI's options fit the topic better, the list makes sure that something is asked."""
    asked = []
    for q in FRAMEWORKS[framework]["questions"]:
        if parts.get(q["about"]):
            continue
        better = next((o for o in own or [] if o.about == q["about"] and o.ask.strip() and len([x for x in o.options if x.strip()]) >= 2), None)
        if better:
            options = list(dict.fromkeys(" ".join(x.split())[:80] for x in better.options if x.strip()))[:3]
            if not any(is_open(o) for o in options) and (open_ := next((o for o in q["options"] if is_open(o)), None)):
                options.append(open_)
            asked.append({"about": q["about"], "ask": ask if (ask := " ".join(better.ask.split())[:200]).endswith("?") and len(ask.split()) >= 3 else q["ask"], "options": options})
        else:
            asked.append(q)
    return asked[:3]


def talk_prompt(message: str) -> str:
    return f"{prompts.text('plan_talk')}\nMESSAGE\n{message}\nEND OF MESSAGE"


def _talk(chat: _Chat, settings: Any, consent: bool) -> dict[str, Any]:
    text = chat.words[-MAX_TEXT:]
    listed = statements.take_apart(text)
    said_in = "\n".join(p.text for p in listed if p.kind not in ("exclude", "other"))  # what is left out is not the topic
    headings = statements.heading_values(listed)
    found: _Talk | None = None
    if settings:
        try:
            found = autopilot._ai_call(settings, consent, talk_prompt(text), _Talk)
        except ValueError as exc:
            if "could not be read" not in str(exc) or not wants_plan(text):
                raise
            # A small model that answers badly must not stand between the person and the protocol. The plain rules read the message
    start = suggest_setup(text)
    parts = dict.fromkeys(FIELDS, "")
    said_in_full = ""
    if found:
        # Their own words must say that they have it, or a wish to "collect" data would skip the whole search
        said = " ".join(found.already_has_words.split())
        has = found.already_has if len(said.split()) >= 2 and _is_written(said, text) else "nothing"
        goal = {"nothing": "review", "papers": "extraction", "numbers": "analysis"}[has]
        framework = find_framework(said_in, _KINDS[found.kind])
        single = framework == "cocopop"
        spelled: dict[str, str] = {}
        for field, value in (
            ("population", found.who), ("condition" if single else "intervention", (found.result or found.what) if single else found.what),
            ("comparison", found.compared_with), ("outcome", "" if single else found.result), ("context", found.place),
        ):
            value = " ".join(value.split()).strip(" .?")
            if _is_written(value, text):  # small models invent what was not said
                parts[field] = value[:200]
            elif short := _short_for(value, text):  # their abbreviation, written in full by the AI
                parts[field] = value[:200]
                spelled[short] = value
        if parts["population"].lower() in (parts["context"].lower(), parts["condition"].lower()):
            parts["population"] = ""  # "Egypt" is a place and "hypertension" a disease, not the people
        wanted = [w for w in (" ".join(w.split()) for w in found.wanted) if _is_written(w, text)]
        for field in ("condition", "intervention", "outcome"):  # what to collect is not the topic
            if any(len(w) > 2 and w.lower() in parts[field].lower() for w in wanted):
                parts[field] = ""
        if framework == "pird":
            parts["intervention"] = _test_name(parts["intervention"])
            parts["outcome"] = parts["outcome"] or find_diagnosis(text)
        topic = found.has_topic and any(parts.values())
        if not topic and goal == "review":
            # The AI found nothing, but the person may have said it: a small model must not end the conversation with a polite sentence
            by_rules = convert(start["elements"], str(start["framework"]), framework)  # type: ignore[arg-type]
            own = {f: v for f, v in by_rules.items() if v and content_words(v)}
            if not own and found.has_topic and (left := content_words(str(start["title"]))):
                own = {"condition" if single else "intervention" if framework != "pird" else "outcome": " ".join(left)}
            if own:
                parts |= own
                topic = True
        said_in_full = "; ".join(f"**{k}** as {v}" for k, v in spelled.items())
    else:
        goal, framework, wanted = str(start["kind"]), find_framework(said_in, str(start["framework"])), find_wanted(text)
        parts |= read_test(text) if framework == "pird" else convert(start["elements"], str(start["framework"]), framework)  # type: ignore[arg-type]
        topic = any(parts.values()) or (goal == "review" and len(text.split()) > 1)
    design = completeness.find_design(text, framework)
    if design == "dose_response" and framework == "pico":
        framework = "peco"
    fields = [e["field"] for e in FRAMEWORKS[framework]["elements"]]
    parts |= {f: v for f, v in headings.items() if f in fields}  # "Population: adults" leaves nothing to guess
    if "condition" in fields and not headings.get("condition") and headings.get("outcome"):
        parts["condition"] = headings["outcome"]
    topic = topic or any(parts.values())
    parts["time"], parts["study_design"] = find_time(said_in), headings.get("study_design") or find_design(said_in)
    framework = _refine(framework, parts)
    info = {"topic": topic, "framework": framework, "design": design, "parts": parts, "wanted": list(dict.fromkeys(wanted))[:60], "goal": goal}
    name = " ".join(found.name.split()).strip(" .\"'") if found else ""
    if not topic and goal == "review":
        return {"text": (found.reply.strip()[:600] if found else "") or "What would you like to review? Name the condition or treatment, and the people it is about.", "info": info}
    if goal == "analysis" or not topic:
        words = {"analysis": "You already have the numbers, so there is nothing to search.", "extraction": "You already have the papers, so there is nothing to search."}[goal]
        return {"text": f"{words} Look at the plan, then go on.", "info": info, "plan": _by_rules(info, text), "name": name}
    about = FRAMEWORKS[framework]
    stop = completeness.stop_text(design)
    use = f"I use **{about['name']}** for this: {about['about'][:1].lower()}{about['about'][1:]}."
    use = f"This is a **{completeness.DESIGNS[design]['name'].lower()}**. {stop}" if stop else use
    first = completeness.first_questions(text, design, parts["population"])
    clash = any(q["about"] == "conflict" for q in first)
    if goal == "review" and wants_plan(text) and not clash:  # asked for, so it is not put behind questions
        opening = f"I read {said_in_full}. " if said_in_full else ""
        return {"text": f"{opening}{use} Here is the protocol.", "info": info, "name": name, "write": True}
    # The questions follow as buttons, so the reply asks nothing by itself
    said = " ".join(p for p in re.split(r"(?<=[.!?])\s+", found.reply.strip()[:600]) if not p.endswith("?") and not re.match(r"please\b|let me know|tell me", p, re.I)) if found and not stop and not clash else ""
    skip = " You already have the papers, so there is nothing to search." if goal == "extraction" else ""
    said = f"{said or 'Got it.'} I read {said_in_full}." if said_in_full else said
    asked = _questions(framework, parts | {"start_year": any(find_years(chat.words))}, found.questions if found else None)  # type: ignore[dict-item]
    if goal == "extraction":
        asked = [q for q in asked if q["about"] not in ("start_year", "study_design")]
    asked = [*first, *asked][:3]
    start_ = f"{said or 'Got it.'}{skip} {use}"
    if not asked:
        return {"text": f"{start_} You said everything I need. Here is the plan.", "info": info, "name": name, "write": True}
    lead = "Two of your statements contradict each other, so that comes first:" if clash else "A quick question first:" if len(asked) == 1 else "A few quick questions first:"
    return {"text": f"{start_} {lead}", "info": info, "questions": asked, "name": name}


def _refine(framework: str, parts: dict[str, str]) -> str:
    """A time limit makes PICO a PICOT question, and one type of study makes it PICOS."""
    if framework == "pico" and parts.get("time"):
        return "picot"
    if framework == "pico" and re.search(r"randomi|\bonly\b|\brct", parts.get("study_design") or "", re.I):
        return "picos"
    return framework


# --- Writing the plan ----------------------------------------------------------------------------


class PlanVariable(BaseModel):
    asked: str = Field(description="The item of the list this covers, copied exactly. Empty if you added it.")
    name: str = Field(description="Short, as a person would write it, for example: Mean age")
    type: Literal["text", "number", "whole number", "yes or no", "choice"]
    description: str = Field(description="One sentence on what to look for, so that two people would extract the same value.")
    unit: str | None = None
    options: list[str] | None = None
    who: str | None = Field(default=None, description="each group, treatment group or control group, if the item says so. Otherwise empty")
    when: str | None = Field(default=None, description="The time point, if the item names one, for example: 12 months")


class PlanOutcome(BaseModel):
    asked: list[str] = Field(description="Every item of the list this covers, copied exactly, for example both the number of cases and the total.")
    name: str = Field(description="Short, as a person would write it, for example: Hypertension")
    type: Literal["proportion", "single_mean", "binary", "continuous", "time_to_event"]


class _Rest(BaseModel):
    include_if: list[str] = Field(min_length=1)
    exclude_if: list[str] = Field(min_length=1)
    outcomes: list[PlanOutcome] = Field(min_length=1)
    variables: list[PlanVariable]


class _RestWithoutPooling(BaseModel):
    include_if: list[str] = Field(min_length=1)
    exclude_if: list[str] = Field(min_length=1)
    variables: list[PlanVariable]


_TERMS = "The term first, then its synonyms, other spellings and abbreviations as they appear in abstracts."


def plan_schema(framework: str, pools: bool = True) -> type[BaseModel]:
    """The form the AI fills in has the parts of this framework and no others."""
    about = FRAMEWORKS[framework]
    parts: dict[str, Any] = {
        e["field"]: (list[str], Field(description="Country or setting." if e["field"] == "context" else f"{e['label']}. {_TERMS}"))
        for e in about["elements"] if e["field"] not in PLAIN
    }
    return create_model("PlanAnswer", **parts, rest=(_Rest if about["pools"] and pools and framework != "pird" else _RestWithoutPooling, ...))


_ONE = "proportion (events and total in one group), single_mean (mean, SD and N in one group)"
_TWO = "binary (events and total in two groups), continuous (mean, SD and N in two groups), time_to_event (hazard ratio with its interval)"


_ACCURACY = r"(?:diagnostic |test )?(?:sensitivity|specificity|accuracy|performance)"


def _test_name(text: str) -> str:
    """ "Sensitivity of ultrasound" names a measure. The test is ultrasound."""
    text = re.sub(rf"^(?:the )?{_ACCURACY}(?: and {_ACCURACY})* of (?:the )?", "", text, flags=re.I)
    return re.sub(rf"\s+{_ACCURACY}(?: and {_ACCURACY})*$", "", text, flags=re.I).strip()


_GENERIC = {
    "women", "woman", "men", "man", "female", "females", "male", "males", "adult", "adults", "patient", "patients", "people", "person", "persons",
    "human", "humans", "participants", "subjects", "individuals", "population", "treatment", "therapy", "intervention", "drug", "medication", "disease", "disorder",
    "condition", "syndrome", "outcome", "study", "studies", "test", "exposure", "risk factor",
}


def _specific(terms: list[str]) -> list[str]:
    """Terms are joined with OR, so "women" beside "PCOS" would find every paper about women."""
    kept = [t for t in terms if t.strip().lower() not in _GENERIC]
    return kept or terms


def _terms(found: list[str], said: str, framework: str) -> str:
    """The AI's search words. When none of them has anything to do with what the person said, their own words go first."""
    if framework == "pird":  # "sensitivity" is what is measured, never what is searched for
        found = [t for t in found if not re.search(rf"^{_ACCURACY}$|true positive|false positive|predictive value", t.strip(), re.I)] if not re.search(_ACCURACY, said, re.I) else found
    found = [t for t in found if len(t.strip()) > 2 or re.search(rf"\b{re.escape(t.strip())}\b", said)]  # "AD" means many things
    terms = _specific(found[:10])
    words = {w for w in re.findall(r"\w+", said.lower()) if len(w) > 2 and w not in _GENERIC | {"with", "and", "the", "for", "from"}}
    if not any(w in t.lower() for w in words for t in terms) and len(said.split()) <= 4:
        terms = [said, *terms]
    return assistant._join(terms) or said


def _phrase(text: str, field: str) -> str:
    """An answer from a button, as it reads inside a sentence."""
    text = " ".join(text.split()).strip(" .")
    if field == "time":
        text = re.sub(r"^(?:within|after|at|in|for)\s+", "", text, flags=re.I)
    if field == "study_design":
        text = re.sub(r"\s+only$", "", text, flags=re.I)
    return text[:1].lower() + text[1:] if field != "context" and text[1:2].islower() else text


def _with_answers(chat: _Chat) -> dict[str, Any]:
    info = dict(chat.info)
    parts = dict(info["parts"])
    for old, new in chat.edits:  # a contradiction that was settled in the question itself
        if (who := parts["population"]) and who in old and old != new:
            before, _, after = old.partition(who)
            parts["population"] = new[len(before) : len(new) - len(after)].strip() if new.startswith(before) and new.endswith(after) else ""
    design = completeness.answered(info.get("design") or completeness.find_design(chat.words, info["framework"]), chat.answers)
    if design != completeness.fits(design, info["framework"]):
        info["framework"] = {"intervention": "pico", "association": "peco"}.get(design, info["framework"])
    for about, answer in chat.answers.items():
        if about in FIELDS:
            parts[about] = "" if is_open(answer) else _phrase(answer, about)[:200]
    words = chat.words
    if "time" not in chat.answers:
        parts["time"] = parts["time"] or find_time(words)
    if "study_design" not in chat.answers:
        listed = statements.take_apart(words)
        parts["study_design"] = statements.heading_values(listed).get("study_design") or find_design("\n".join(p.text for p in listed if p.kind not in ("exclude", "other")))
    open_ = [about for about, answer in chat.answers.items() if about in FIELDS and is_open(answer)]
    return info | {"parts": parts, "framework": _refine(info["framework"], parts), "wanted": info["wanted"], "design": design, "open": open_}


def _rules_for(framework: str) -> tuple[list[str], list[str]]:
    about = FRAMEWORKS[framework]
    names = {e["field"]: e["label"].lower() for e in about["elements"]}
    exclude = [f"Wrong {names['population']}"] if "population" in names else []
    if framework == "cocopop":
        return ["Reports the number with the condition and the number assessed"], [*exclude, "Number with the condition not reported", "Review, editorial or case report"]
    if not about["pools"]:
        return [f"Is about the {names['intervention']}"], [*exclude, "Editorial, letter or protocol"]
    return [f"Studies the {names['intervention']}"], [*exclude, f"Wrong {names['intervention']}", f"{e['label'] if (e := about['elements'][-1])['field'] == 'outcome' else 'Outcome'} not reported", "Review, editorial or case report"]


def _own_rules(words: str, kind: str, have: list[str]) -> list[str]:
    """The person's own reasons, kept even when the AI forgot them. Years and study designs have their own place."""
    own = statements.rules_of(statements.take_apart(words), kind)
    if kind == "include":
        own = [r for r in own if not statements.designs(r)[0]]
    own = [r for r in own if not re.fullmatch(r"(?:\w+\s+){0,3}(?:since|from|after|before|until|between)?\s*(?:19|20)\d\d\b.*", r)]
    return [r for r in own if not any(fuzz.token_set_ratio(r.lower(), h.lower()) >= 85 for h in have)]


def _keep_apart(design: str, words: str, include: list[str], exclude: list[str], outcomes: list[dict[str, str]]) -> tuple[list[str], list[str], list[dict[str, str]]]:
    """Prevalence and incidence never land in one pool, unless the person wrote about both."""
    other = {"prevalence": "incidence", "incidence": "prevalence", "incidence_rate": "prevalence"}.get(design)
    if other is None or re.search(rf"\b{other}\b", words, re.I):
        return include, exclude, outcomes
    mixed = re.compile(rf"\s*(?:,|\bor\b|\band\b|/)\s*(?:the\s+)?{other}(?:\s+rates?)?|\b{other}(?:\s+rates?)?\s*(?:,|\bor\b|\band\b|/)\s*(?:the\s+)?", re.I)
    include = [r for r in (mixed.sub("", r).strip() for r in include) if r and not re.search(rf"\b{other}\b", r, re.I)]
    reason = "Gives only new cases (incidence), not how many people have it" if other == "incidence" else "Gives only how many people have it (prevalence), not new cases"
    return include, [*(r for r in exclude if not re.search(rf"\b{other}\b", r, re.I)), reason], [o for o in outcomes if not re.search(rf"\b{other}\b", o["name"], re.I)]


def _finish(info: dict[str, Any], words: str, elements: dict[str, str], include: list[str], exclude: list[str], outcomes: list[dict[str, str]], variables: list[dict[str, str]]) -> dict[str, Any]:
    """What must be true of every plan, whoever wrote it."""
    framework, parts = info["framework"], info["parts"]
    design = info.get("design") or completeness.find_design(words, framework)
    about = completeness.DESIGNS[design]
    include, exclude, outcomes = _keep_apart(design, words, include, exclude, outcomes)
    include, exclude = [*_own_rules(words, "include", include), *include], [*_own_rules(words, "exclude", exclude), *exclude]
    if about.get("include"):  # the papers wanted here are what other reviews leave out
        include, exclude = [about["include"], *include], [*(r for r in exclude if not re.search(r"\breviews?\b", r, re.I)), about["exclude"]]
    if named_design := parts.get("study_design"):
        # Said once, in the person's words, instead of as a list of synonyms
        named = re.compile(r"randomi|\bRCTs?\b|\btrials?\b|\bcohort|\bobservational|stud(?:y|ies) design", re.I)
        include = [*(r for r in include if not (named.search(r) and len(r.split()) <= 5)), f"Study design: {named_design}"]
    if (time := parts.get("time")) and not any(time.lower() in r.lower() for r in include):
        include = [*include, f"Reports the outcome within {time}"]
    if not completeness.pools(design, framework):
        outcomes = []
    taken = {v["name"].lower() for v in variables}
    if info["goal"] != "analysis":
        variables = [*variables, *({"name": n, "type": t, "description": d, "unit": "", "options": o} for n, t, d, o in about.get("collect", []) if n.lower() not in taken)]
    start, end = find_years(_dates(words))
    own = " ".join(p.body for p in statements.take_apart(words) if p.kind in ("include", "exclude"))

    def rows(rules: list[str]) -> list[dict[str, Any]]:
        return [{"text": r} if r.startswith("Study design: ") or _is_written(r, own) else {"text": r, "added": True} for r in dict.fromkeys(rules)]

    plan = {
        "goal": info["goal"], "framework": framework, "design": design, "open": info.get("open") or [], "elements": {f: elements.get(f) or "" for f in FIELDS},
        "said": {f: {"text": parts[f], "terms": elements.get(f) or ""} for f in FIELDS if parts.get(f)},
        "start_year": start, "end_year": end,
        "inclusion": rows(include), "exclusion": rows(exclude), "outcomes": outcomes, "variables": variables,
    }
    return _clean(plan)


def _dates(words: str) -> str:
    """ "Exclude papers before 2010" asks for papers since 2010."""
    turned = {"before": "since", "until": "after", "since": "before", "from": "before", "after": "until"}
    return "\n".join(
        re.sub(r"\b(before|until|since|from|after)(?=\s+(?:19|20)\d\d\b)", lambda m: turned[m[1].lower()], p.text, flags=re.I) if p.kind == "exclude" else p.text
        for p in statements.take_apart(words) if p.kind != "other"
    )


def _by_rules(info: dict[str, Any], words: str) -> dict[str, Any]:
    framework, parts = info["framework"], info["parts"]
    include, exclude = _rules_for(framework)
    elements = {f: assistant._join(plain_terms(v)) if f not in PLAIN else v for f, v in parts.items()}
    about = FRAMEWORKS[framework]
    main = parts.get("condition") or parts.get("outcome") or ""
    measured = plain_terms(main)
    outcomes = [{"name": autopilot._name(measured[0]), "type": "proportion" if about["single"] else "binary"}] if measured and about["pools"] else []
    variables = understand(", ".join(info["wanted"] or [*measured[1:6], "Country", "Study design"]))
    return _finish(info, words, elements, include, exclude, outcomes, [] if info["goal"] == "analysis" else variables)


def _where(v: PlanVariable) -> dict[str, str]:
    """The group and the time point. What the person wrote counts when the AI left it out."""
    own = (understand(v.asked) or [{}])[0]
    given = clean([{"name": v.name, "type": v.type, "options": "a, b", "who": v.who, "when": v.when}])
    return {k: (given[0][k] if given else "") or own.get(k, "") for k in ("who", "when")}


def _by_ai(info: dict[str, Any], words: str, settings: Any, consent: bool) -> dict[str, Any]:
    framework, parts, wanted = info["framework"], info["parts"], info["wanted"]
    about = FRAMEWORKS[framework]
    listed = "\n".join(f"- {w}" for w in wanted) or "- (nothing listed: choose what this question needs)"
    split = "; ".join(f"{e['label']} = {parts.get(e['field']) or 'not given'}" for e in about["elements"])
    extra = "".join(f"\n- {label}: {parts[f]}" for f, label in (("time", "Measured within"), ("study_design", "Study design")) if parts.get(f))
    design = info.get("design") or completeness.find_design(words, framework)
    extra += f"\n- Kind of review: {completeness.DESIGNS[design]['name']}"
    schema = plan_schema(framework, completeness.pools(design, framework))
    prompt = prompts.text("plan_write", elements=split, outcomes=prompts.text("plan_results", types=_ONE if about["single"] else _TWO) if schema.model_fields["rest"].annotation is _Rest else "")
    draft: Any = autopilot._ai_call(settings, consent, f"{prompt}\nREQUEST\n{words[-MAX_TEXT:]}{extra}\n\nWANTED FROM EACH PAPER\n{listed}", schema)
    rest = draft.rest
    allowed = ("proportion", "single_mean") if about["single"] else ("binary", "continuous", "time_to_event")
    outcomes = [
        {"name": autopilot._name(o.name), "type": o.type if o.type in allowed else allowed[1] if o.type in ("single_mean", "continuous") else allowed[0]}
        for o in getattr(rest, "outcomes", []) if o.name.strip()
    ]
    variables = [
        {"name": autopilot._name(v.name), "type": "number" if v.unit == "%" else v.type, "description": v.description.strip(), "unit": v.unit or "", "options": ", ".join(v.options or []), **_where(v)}
        for v in rest.variables if v.name.strip()
    ]
    # Nothing the person asked for may get lost, whatever the AI did with it
    covered = " | ".join([*(f"{' | '.join(o.asked)} | {o.name}" for o in getattr(rest, "outcomes", [])), *(f"{v.asked} | {v.name}" for v in rest.variables)]).lower()
    for item in wanted:
        if item.lower() not in covered:
            variables += understand(item) or [{"name": item, "type": "text", "description": "", "unit": "", "options": ""}]
    # A part the person left open stays open: the AI may not narrow the question by itself
    elements = {
        e["field"]: parts.get(e["field"], "") if e["field"] in PLAIN else _terms(getattr(draft, e["field"]), parts[e["field"]], framework) if parts.get(e["field"]) else ""
        for e in about["elements"]
    }
    if framework == "pird":
        elements["intervention"] = assistant._join([_test_name(t) for t in elements["intervention"].split(",")])
        variables = [v for v in variables if v["name"].lower() not in ("sensitivity", "specificity")]  # these are the results
    counts = [o for o in outcomes if re.fullmatch(r"(?:total )?(?:sample size|number of (?:patients|participants)|n)", o["name"], re.I)]
    if counts:  # a sample size describes a paper and is not pooled
        outcomes = [o for o in outcomes if o not in counts]
        variables = [*({"name": o["name"], "type": "whole number", "description": "Number of people in the study.", "unit": "", "options": ""} for o in counts if o["name"].lower() not in {v["name"].lower() for v in variables}), *variables]
    return _finish(info, words, elements, [r.strip() for r in rest.include_if if r.strip()], [r.strip() for r in rest.exclude_if if r.strip()], outcomes, variables)


def _clean(plan: Any) -> dict[str, Any]:
    """A plan in the one shape that is stored, also when it comes from the page."""
    if not isinstance(plan, dict) or plan.get("framework") not in FRAMEWORKS or plan.get("goal") not in GOALS:
        raise ValueError("Request refused.")

    def text(value: Any, most: int = 300) -> str:
        return " ".join(str(value or "").split())[:most]

    def rows(name: str) -> list[Any]:
        found = plan.get(name)
        return [r for r in found if isinstance(r, dict)][:100] if isinstance(found, list) else []

    def rules(name: str) -> list[dict[str, Any]]:
        return [{"text": t} | ({"added": True} if r.get("added") is True else {}) for r in rows(name) if (t := text(r.get("text")))]

    elements, said = plan.get("elements") or {}, plan.get("said") or {}
    known = plan.get("design") in completeness.DESIGNS
    design = completeness.fits(plan["design"], plan["framework"]) if known else completeness._USUAL[plan["framework"]]
    years = [int(y) if str(y or "").isdigit() else None for y in (plan.get("start_year"), plan.get("end_year"))]
    return {
        "goal": plan["goal"], "framework": plan["framework"], "design": design, "open": [f for f in FIELDS if f in (plan.get("open") or [])], "elements": {f: text(elements.get(f), 2000) for f in FIELDS},
        "said": {f: {"text": text(v.get("text")), "terms": text(v.get("terms"), 2000)} for f, v in said.items() if f in FIELDS and isinstance(v, dict)},
        "start_year": years[0], "end_year": years[1],
        "inclusion": rules("inclusion"), "exclusion": rules("exclusion"),
        "outcomes": [{"name": t, "type": r["type"]} for r in rows("outcomes") if completeness.pools(design, plan["framework"]) and (t := text(r.get("name"), 200)) and r.get("type") in RESULTS],
        "variables": [
            {"name": t, "type": r["type"], "description": text(r.get("description"), 500), "unit": text(r.get("unit"), 40), "options": text(r.get("options"), 1000),
             "when": text(r.get("when"), 100), "who": text(r.get("who"), 100)}
            for r in rows("variables") if (t := text(r.get("name"), 200)) and r.get("type") in autopilot.TYPES
        ],
    }


def sentence(plan: dict[str, Any]) -> list[dict[str, str]]:
    """The question as one readable sentence, in pieces: plain text, and parts with their letter."""
    about = FRAMEWORKS[plan["framework"]]
    letters = {e["field"]: (e["letter"], e["label"]) for e in about["elements"]}

    def value(field: str) -> str:
        now, said = plan["elements"].get(field) or "", plan["said"].get(field)
        terms = {t.strip().lower() for t in now.split(",") if t.strip()}
        if said and terms & {t.strip().lower() for t in said["terms"].split(",")}:
            return str(said["text"])
        return now.split(",")[0].strip()

    main = "condition" if plan["framework"] == "cocopop" else "intervention"
    if plan.get("goal") == "extraction" and not value(main) and value("population"):
        return [{"text": "What do my papers report about "}, {"text": value("population"), "field": "population", "letter": letters["population"][0], "missing": ""}, {"text": "?"}]
    template = re.sub(r"\[([^\]]*)\]", lambda m: m[1] if all(value(f) for f in re.findall(r"\{(\w+)\}", m[1])) else "", about["sentence"])
    pieces = []
    for part in re.split(r"(\{\w+\})", template):
        if part.startswith("{"):
            field = part[1:-1]
            letter, label = letters[field]
            pieces.append({"text": value(field) or f"any {label.lower()}", "field": field, "letter": letter, "missing": "" if value(field) else "yes"})
        elif part:
            pieces.append({"text": part})
    return pieces


# --- Changing the plan by talking ----------------------------------------------------------------


class _Edit(BaseModel):
    """Flat on purpose: small local models and the Gemini schema format handle it best."""

    action: Literal["add_terms", "remove_terms", "set_terms", "set_framework", "set_years", "add_rule", "remove_rule", "add_result", "remove_result", "add_variable", "remove_variable"]
    part: str | None = None
    terms: list[str] | None = None
    framework: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    rule: Literal["include", "exclude"] | None = None
    text: str | None = None
    type: str | None = None


class _Change(BaseModel):
    edits: list[_Edit] = Field(description="Only what the last message asks for. Empty for a question or a remark.")
    reply: str = Field(description="One to three sentences that answer the last message")


_ASKS = re.compile(r"^(?:why|what|how|who|when|which|is|are|does|do|did|should|explain)\b", re.I)


def _facts(plan: dict[str, Any]) -> str:
    about = FRAMEWORKS[plan["framework"]]
    return "\n".join([
        f"Framework: {about['name']}, {about['about']}", *(f"{e['label']}: {plan['elements'][e['field']] or 'not set'}" for e in about["elements"]),
        f"Years: {plan['start_year'] or 'any'} to {plan['end_year'] or 'any'}", *(f"Include if: {r['text']}" for r in plan["inclusion"]), *(f"Exclude if: {r['text']}" for r in plan["exclusion"]),
        *(f"Result to pool: {o['name']} ({o['type']})" for o in plan["outcomes"]), "Collected from each paper: " + ", ".join(v["name"] for v in plan["variables"]),
    ])


def _near(rows: list[dict[str, str]], key: str, text: str) -> dict[str, str] | None:
    best = max(rows, key=lambda r: fuzz.token_set_ratio(r[key].lower(), text.lower()), default=None)
    return best if best and fuzz.token_set_ratio(best[key].lower(), text.lower()) >= 75 else None


def apply_edit(plan: dict[str, Any], e: _Edit) -> str:
    """Make one change and say what it was. Empty when it changes nothing or does not fit."""
    about = FRAMEWORKS[plan["framework"]]
    text = " ".join((e.text or "").split())[:300]
    if e.action.endswith("_terms"):
        wanted = (e.part or "").lower()
        part = next((p for p in about["elements"] if wanted in (p["field"], p["label"].lower(), p["letter"].lower())), None)
        new = [t for t in assistant._join(_specific(e.terms or [])).split(", ") if t]
        if not part or not new:
            return ""
        old = [t.strip() for t in plan["elements"][part["field"]].split(",") if t.strip()]
        lower = {t.lower() for t in new}
        if e.action == "add_terms":
            after = old + [t for t in new if t.lower() not in {o.lower() for o in old}]
        else:
            after = [t for t in old if t.lower() not in lower] if e.action == "remove_terms" else new
        if after == old:
            return ""
        plan["elements"][part["field"]] = ", ".join(after)
        added, gone = [t for t in after if t not in old], [t for t in old if t not in after]
        return f"{part['label']}: " + "; ".join([*([f"added {', '.join(added)}"] if added else []), *([f"removed {', '.join(gone)}"] if gone else [])])
    if e.action == "set_framework":
        wanted = (e.framework or "").strip()
        new_id = next((i for i, f in FRAMEWORKS.items() if wanted in (i, f["name"])), None) or next((i for i, f in FRAMEWORKS.items() if wanted.lower() == f["name"].lower()), None)
        if not new_id or new_id == plan["framework"]:
            return ""
        switch(plan, new_id)
        return f"Framework: {FRAMEWORKS[new_id]['name']}"
    if e.action == "set_years":
        if (e.start_year, e.end_year) == (plan["start_year"], plan["end_year"]) or any(y is not None and not 1800 <= y <= 2200 for y in (e.start_year, e.end_year)):
            return ""
        plan["start_year"], plan["end_year"] = e.start_year, e.end_year
        return f"Published: {e.start_year or 'any year'} to {e.end_year or 'now'}" if e.start_year or e.end_year else "Published: any year"
    side = "inclusion" if e.rule == "include" else "exclusion"
    name = {"rule": side, "result": "outcomes", "variable": "variables"}[e.action.split("_")[1]]
    key, label = ("text", "Include if" if side == "inclusion" else "Exclude if") if name == side else ("name", "Results to pool" if name == "outcomes" else "Collected from each paper")
    if not text or (name == side and not e.rule):
        return ""
    if e.action.startswith("remove"):
        row = _near(plan[name], key, text)
        if not row:
            return ""
        plan[name].remove(row)
        return f"{label}: removed {row[key]}"
    if any(r[key].lower() == text.lower() for r in plan[name]):
        return ""
    if name == "outcomes":
        if not completeness.pools(plan["design"], plan["framework"]):
            return ""
        plan[name].append({"name": autopilot._name(text), "type": e.type if e.type in RESULTS else "proportion" if about["single"] else "binary"})
    elif name == "variables":
        rows = [r for r in understand(text) if r["name"].lower() not in {v["name"].lower() for v in plan[name]}]
        if not rows:
            return ""
        if len(rows) == 1 and e.type in autopilot.TYPES and e.type not in ("choice", "text"):
            rows[0]["type"] = e.type
        plan[name] += rows
        text = ", ".join(told(r) for r in rows)
    else:
        plan[name].append({"text": text})
    return f"{label}: added {text}"


def switch(plan: dict[str, Any], framework: str) -> None:
    old = plan["framework"]
    before = dict(plan["elements"])
    plan["elements"] = convert(plan["elements"], old, framework)
    for field, value in plan["elements"].items():  # the wording moves along with its terms
        if value and not before[field] and (source := next((f for f, v in before.items() if v == value and f in plan["said"]), None)):
            plan["said"][field] = plan["said"][source]
    about = FRAMEWORKS[framework]
    plan["framework"], plan["design"] = framework, completeness.fits(plan["design"], framework)
    if not completeness.pools(plan["design"], framework):
        plan["outcomes"] = []
    elif about["single"] != FRAMEWORKS[old]["single"]:
        swap = {"proportion": "binary", "single_mean": "continuous"} if not about["single"] else {"binary": "proportion", "continuous": "single_mean", "time_to_event": "proportion"}
        plan["outcomes"] = [o | {"type": swap.get(o["type"], o["type"])} for o in plan["outcomes"]]
    if not plan["outcomes"] and completeness.pools(plan["design"], framework) and (main := plan["elements"]["condition" if framework == "cocopop" else "outcome"]):
        plan["outcomes"] = [{"name": autopilot._name(main.split(",")[0]), "type": "proportion" if about["single"] else "binary"}]
    taken = {v["name"].lower() for v in plan["variables"]}
    plan["variables"] += [{"name": n, "type": t, "description": d, "unit": "", "options": o} for n, t, d, o in completeness.DESIGNS[plan["design"]].get("collect", []) if n.lower() not in taken]


def _change(db: Database, pid: str, chat: _Chat, settings: Any, consent: bool) -> dict[str, Any]:
    last = chat.messages[-1]["text"]
    years = find_years(last)
    asks = bool(_ASKS.match(last.strip())) and last.strip().endswith("?")
    edits: list[_Edit] = []
    reply = ""
    if settings:
        talk = "\n".join(f"{'PERSON' if m['role'] == 'user' else 'YOU'}: {m['text']}" for m in chat.messages[-8:])
        prompt = prompts.text(
            "plan_change",
            parts=", ".join(e["label"] for e in FRAMEWORKS[chat.plan["framework"]]["elements"]), frameworks=", ".join(f["name"] for f in FRAMEWORKS.values()), results=", ".join(RESULTS),  # type: ignore[index]
        )
        answer: _Change = autopilot._ai_call(settings, consent, f"{prompt}\nPLAN\n{_facts(chat.plan)}\n\nCONVERSATION\n{talk}\nEND", _Change)  # type: ignore[arg-type]
        edits, reply = ([] if asks else answer.edits[:20]), answer.reply.strip()[:1500]
    if any(years) and not asks:  # rules read years more reliably than small models
        edits = [e for e in edits if e.action != "set_years"] + [_Edit(action="set_years", start_year=years[0], end_year=years[1])]
    if not re.search(r"\b(?:search|synonyms?|terms?|words?|spellings?)\b", last, re.I):
        # "Add side effects" means one more result. As search words it would only lose papers.
        edits = [
            _Edit(action="add_result", text=t) if e.action == "add_terms" and (e.part or "").lower() in ("outcome", "o") else e
            for e in edits for t in (e.terms or [""] if e.action == "add_terms" and (e.part or "").lower() in ("outcome", "o") else [""])
        ]
    plan = _clean(_Chat(db, pid).plan)  # as it is now: it may have been changed by hand meanwhile
    changes = [c for e in edits if (c := apply_edit(plan, e))]
    if changes:
        reply = "Done. This changed in the plan:"  # the list is what happened, which a small model does not always describe rightly
    elif not settings:
        reply = "Without an AI I only understand years here, such as “the last 10 years”. Click anything in the plan to change it."
    elif not asks:
        reply = f"{reply} Nothing in the plan changed." if reply else "Nothing in the plan changed."
    return {"text": reply or "Done.", "changes": changes, "plan": plan if changes else None}


# --- The conversation ----------------------------------------------------------------------------


def _write_now(info: dict[str, Any], chat: _Chat, settings: Any, consent: bool, text: str) -> dict[str, Any]:
    """The protocol from the first message, with what it leaves open named under it."""
    if settings:
        try:
            plan = _by_ai(info, chat.words, settings, consent)
        except ValueError as exc:
            if "could not be read" not in str(exc):
                raise
            plan = _by_rules(info, chat.words)
            text += " The AI's version could not be read, so this one is written with plain rules. Look at the search words."
    else:
        plan = _by_rules(info, chat.words)
    open_ = [e["label"].lower() for e in FRAMEWORKS[plan["framework"]]["elements"] if not plan["elements"].get(e["field"])]
    if not plan["start_year"] and not plan["end_year"]:
        open_.append("years")
    if open_:
        text += f" You did not limit the {', '.join(open_[:-1])}{' and ' if len(open_) > 1 else ''}{open_[-1]}, so {'they stay' if len(open_) > 1 else 'it stays'} open."
    return {"text": f"{text} Click anything to change it, or just tell me.", "plan": plan}


def _advance(db: Database, pid: str, settings: Any, consent: bool) -> None:
    """Answer the last message."""
    chat = _Chat(db, pid)
    if chat.plan:
        answer, used = _change(db, pid, chat, settings, consent), ["plan_change"]
    elif chat.info.get("topic") and (clash := [q for q in completeness.first_questions(chat.words, "intervention", _with_answers(chat)["parts"]["population"]) if q["about"] == "conflict"]):
        answer, used = {"text": "Two of your statements still contradict each other. I can only write the plan when this is settled:", "questions": clash}, []
    elif chat.info.get("topic"):
        before, info = chat.info["framework"], _with_answers(chat)
        plan, used = _by_ai(info, chat.words, settings, consent) if settings else _by_rules(info, chat.words), ["plan_write", "plan_results"]
        now, was = FRAMEWORKS[plan["framework"]]["name"], FRAMEWORKS[before]["name"]
        why = {"PICOT": "You gave a time limit", "PICOS": "You want one type of study"}.get(now, "")
        moved = f"{why}, so I moved from {was} to **{now}**. " if now != was else ""
        stop = completeness.stop_text(plan["design"])
        answer = {"text": f"{moved}{stop + ' ' if stop else ''}Here is the plan. Click anything to change it, or just tell me.", "info": info, "plan": plan}
    else:
        answer, used = _talk(chat, settings, consent), ["plan_talk"]
        if answer.pop("write", False):
            answer |= _write_now(answer["info"], chat, settings, consent, answer["text"])
            used += ["plan_write", "plan_results"]
    if settings and used:
        answer["made_by"] = prompts.made_by(settings, *used)
    with db.transaction():
        name = answer.pop("name", "")
        if 3 <= len(name) <= 90 and not named_by_person(db, pid):
            db.rename_project(pid, name)
        _log(db, pid, "replied", {k: v for k, v in answer.items() if v})


def _answer(db: Database, pid: str, consent: bool, by_hand: bool = False) -> None:
    settings = get_settings()
    if by_hand or not settings.llm_ready:
        _advance(db, pid, None, False)
        return

    def work(own: Database, job: Any) -> None:
        job.show("Thinking")
        _advance(own, pid, settings, consent)

    autopilot._start(db, pid, "chat", work)


def _allowed(consent: bool) -> None:
    if get_settings().llm_ready:
        autopilot._require_ai(consent)


def start(db: Database, request: Request, body: Any) -> Any:
    """The first message makes the project. The answer comes in the background."""
    text = str(body.get("text") or "").strip()[:MAX_TEXT]
    if not text:
        raise ValueError("Type your question first.")
    from meta_engine.web import bring  # it imports this

    if bring.wants(text):  # nothing is sent to an AI, and no new plan is made
        return {"import": bring.start(db, request, {"text": text})["id"]}
    consent = body.get("consent") is True
    _allowed(consent)
    project, _ = create_project_with_protocol(db, title=quick_name(text), research_question="", pico=PICO(), criteria=setup._criteria({}, set()))
    _log(db, project.project_id, "said", {"text": text})
    _answer(db, project.project_id, consent)
    return {"id": project.project_id}


def thinking(db: Database, pid: str) -> bool:
    """The AI is working on the answer right now."""
    job = autopilot._jobs.get(autopilot._key(db, pid))
    return bool(job and job.running and job.kind == "chat")


def read_plainly(chat: _Chat) -> dict[str, Any]:
    """What plain rules read in the words of the person, when no AI has answered."""
    return dict(_talk(chat, None, False)["info"])


def get(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    project = require_project(db, pid)
    job = autopilot._jobs.get(autopilot._key(db, pid))
    running = thinking(db, pid)  # before the data, or an answer that comes in between is missed
    chat = _Chat(db, pid)
    questions = chat.messages[-1].get("questions") if chat.messages and not chat.plan else None
    return {
        "title": project.title, "draft": chat.draft, "messages": chat.messages, "questions": [{k: v for k, v in q.items() if k != "edits"} for q in questions or []], "plan": chat.plan,
        "sentence": sentence(chat.plan) if chat.plan else [], "framework": chat.info.get("framework"), "check": completeness.check(_clean(chat.plan)) if chat.plan else {"design": chat.info.get("design") if chat.info.get("topic") else None, "points": []},
        "parts": chat.info.get("parts") if chat.info.get("topic") else None,
        "working": running, "stuck": chat.waiting and not running, "error": job.error if job and job.kind == "chat" and chat.waiting and not running else "",
    }


def send(db: Database, request: Request, body: Any) -> Any:
    """A message, answers to the questions, a change made by hand, or the end of the planning."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    chat = _Chat(db, pid)
    consent = body.get("consent") is True
    if isinstance(body.get("title"), str):
        name = " ".join(body["title"].split())[:200]
        if not name:
            raise ValueError("Give the project a name.")
        db.rename_project(pid, name)
        db.append_audit_event(project_id=pid, entity_type="project_name", entity_id=pid, action="renamed", payload={"title": name})
        return get(db, request, None)
    if not chat.draft:
        raise ValueError("This plan is confirmed. Change it on the Protocol page, which keeps every version.")
    job = autopilot._jobs.get(autopilot._key(db, pid))
    if body.get("remove") is True:
        _log(db, pid, "removed", {})
        if job:
            job.stop.set()
        return {}
    if "plan" in body and chat.plan:
        plan = _clean(body["plan"])
        if plan != chat.plan:
            _log(db, pid, "plan", {"plan": plan})
    elif isinstance(body.get("framework"), str) and chat.plan:
        if body["framework"] not in FRAMEWORKS:
            raise ValueError("Choose the type of question.")
        plan = _clean(chat.plan)
        switch(plan, body["framework"])
        _log(db, pid, "plan", {"plan": plan})
    elif body.get("retry") is True:
        if chat.waiting:
            by_hand = body.get("by_hand") is True
            if not by_hand:
                _allowed(consent)
            _answer(db, pid, consent, by_hand)
    else:
        if job and job.running:
            raise ValueError("Wait for the answer first.")
        _allowed(consent)
        given = body.get("answers")
        answers = {str(k): " ".join(str(v).split())[:300] for k, v in given.items() if str(v).strip()} if isinstance(given, dict) else {}
        text = str(body.get("text") or "").strip()[:MAX_TEXT] or ". ".join(answers.values())
        if body.get("skip") is True:
            text = text or "Show me the plan"
        if not text:
            raise ValueError("Type a message first.")
        asked = {q["about"]: q for q in (chat.messages[-1].get("questions") if chat.messages else None) or []}
        edits: list[list[str]] = []
        for about in [a for a in answers if a.startswith("conflict") and a in asked]:
            q = asked[about]
            if answers[about] in q["edits"]:
                edits += q["edits"][answers[about]]
            else:  # in their own words: the limits go, and what they say now is the limit
                edits += [[p.text, ""] for w in q["words"] for p in statements.take_apart(w) if p.kind in ("include", "exclude")]
                answers[f"{about}-said"] = answers.pop(about)
        if "conflict-said" in answers:
            text = f"{text}\nInclude: {answers['conflict-said']}"
        _log(db, pid, "said", {"text": text, "answers": answers} | ({"edits": edits} if edits else {}))
        _answer(db, pid, consent)
    return get(db, request, None)


def confirm(db: Database, request: Request, body: Any) -> Any:
    """Make the plan the protocol, all or nothing."""
    pid = request.path_params["pid"]
    project = require_project(db, pid)
    chat = _Chat(db, pid)
    if not chat.draft or not chat.plan:
        raise ValueError("There is no plan to confirm.")
    plan = _clean(body.get("plan") or chat.plan)
    completeness.refuse(plan)
    name = " ".join(str(body.get("name") or "").split())[:200]
    if not name and not db.list_reviewers(pid):
        raise ValueError("Enter your name. It is recorded with every decision you make.")
    searching = plan["goal"] == "review"
    if searching and not any(plan["elements"][f] for f in FRAMEWORKS[plan["framework"]]["searched"]):
        raise ValueError("The plan has nothing to search for yet. Fill in the question first.")
    if plan["goal"] != "analysis" and not plan["outcomes"] and not plan["variables"]:
        raise ValueError("Add at least one thing to collect from each paper.")
    pico = setup._question({"framework": plan["framework"], "elements": plan["elements"], "start_year": plan["start_year"], "end_year": plan["end_year"]}, project.pico)
    ai = get_settings().llm_ready
    with db.transaction():
        update_project_protocol(
            db, pid, research_question="".join(p["text"] for p in sentence(plan)), pico=pico, criteria=setup._criteria(plan, set()), amendment_note="Plan confirmed",
        )
        for o in plan["outcomes"]:
            create_outcome_fields(db, pid, o["name"], OutcomeType(o["type"]))
        autopilot.add_variables(db, pid, plan["variables"])
        if name:
            db.create_reviewer(Reviewer(project_id=pid, display_name=name, role=ReviewerRole.REVIEWER_A))
        _log(db, pid, "plan", {"plan": plan})
        _log(db, pid, "confirmed", {})
        if searching and ai:
            db.append_audit_event(project_id=pid, entity_type="autopilot", entity_id=pid, action="plan_confirmed")
    return {"view": {"review": "auto" if ai else "search", "extraction": "extract", "analysis": "analysis"}[plan["goal"]]}
