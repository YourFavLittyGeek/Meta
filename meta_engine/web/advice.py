"""Advice on every page: what is worth doing next, and why. Fixed rules find it, so it works without an AI and never invents.

The person decides. Nothing here changes the review; `do` only says which button can do the work. No rule looks at whether a
result is significant to recommend another method, because choosing a method by its result would bias the review.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Any

from starlette.requests import Request

from meta_engine.analysis import sense
from meta_engine.analysis.appraisal import TOOLS, list_risk_of_bias
from meta_engine.analysis.engine import is_high_risk, list_analysis_history
from meta_engine.analysis.models import CIMethod, Estimator, OutcomeType
from meta_engine.connectors.search_builder import terms_of
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import REGISTERS, Project, SearchMethod, SourceDB
from meta_engine.web import accuracy, analysis, autopilot, checklists, design, final_check, known, models, planner, practice, search_words, sentences
from meta_engine.web.common import require_project

MODE, SAID = "ai_mode", "advice"
MODES = ("quiet", "advice", "work")
_DESIGN = re.compile(r"\b(?:trials?|randomi[sz]ed|RCTs?|cohorts?|case[- ]control|cross[- ]sectional|observational|quasi|before[- ]and[- ]after|case series|stud(?:y|ies) design|qualitative|reviews?)\b", re.I)
_PEOPLE_PAY = ("fund", "sponsor", "paid")
_IN_CHECK = {"Search and screening": "search", "Protocol": "protocol", "Papers": "fulltext", "Extracted values": "extract", "Risk of bias": "rob", "Results": "analysis"}


# --- How much the AI may do ----------------------------------------------------------------------


def _here(db: Database) -> str:
    """Agreeing to send papers to a service counts for this computer only, also when the project file is given to others."""
    return f"{get_settings().llm_provider}|{hashlib.sha256(str(db.db_path.resolve()).encode()).hexdigest()[:16]}"


def mode(db: Database, pid: str) -> str:
    events = db.list_audit_events(pid, entity_type=MODE)
    if not events:
        return "advice"
    chosen = str(events[-1].payload.get("mode"))
    return "advice" if chosen not in MODES or (chosen == "work" and not may_send(db, pid)) else chosen


def may_send(db: Database, pid: str) -> bool:
    """Whether the AI may read the papers of this project without asking again."""
    if get_settings().llm_stays_local:
        return True
    return any(e.payload.get("agreed") == _here(db) for e in db.list_audit_events(pid, entity_type=MODE)[-1:])


def change_mode(db: Database, request: Request, body: Any) -> Any:
    pid, chosen = request.path_params["pid"], body.get("mode")
    require_project(db, pid)
    if chosen not in MODES:
        raise ValueError("Request refused.")
    payload = {"mode": chosen}
    if body.get("consent") is False:
        payload["mode"] = "advice" if chosen == "work" and not get_settings().llm_stays_local else chosen  # taken back
    elif body.get("consent") is True or (not get_settings().llm_stays_local and may_send(db, pid)):
        payload["agreed"] = _here(db)
    if payload["mode"] == "work":
        autopilot._require_ai("agreed" in payload)
        from meta_engine.web import assistant  # it imports this module

        if said := assistant.problem():
            raise ValueError(said)
    db.append_audit_event(project_id=pid, entity_type=MODE, entity_id=pid, action="chosen", payload=payload)
    return get(db, request, None)


# --- The rules -----------------------------------------------------------------------------------


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count:,} {one if count == 1 else many or one + 's'}"


def _open(view: str, label: str = "Open") -> dict[str, Any]:
    return {"kind": "open", "view": view, "label": label}


def _job(what: str, label: str, sends: bool = True) -> dict[str, Any]:
    """`sends`: the AI reads papers for it, so an online service has to be agreed to first."""
    return {"kind": "job", "what": what, "label": label, "sends": sends}


def _item(key: str, view: str, text: str, why: str, do: dict[str, Any] | None = None, must: bool = False) -> dict[str, Any]:
    return {"id": key, "view": view, "text": text, "why": why, "do": do, "must": must}


def _plan(db: Database, project: Project, started: bool) -> list[dict[str, Any]]:
    pid, pico, out = project.project_id, project.pico, []
    rules = [c.description for c in (*project.criteria.inclusion, *project.criteria.exclusion)]
    if not project.criteria.exclusion:
        out.append(_item("no-exclusion", "protocol", "Write down what keeps a study out", "Every excluded full text needs a reason from this list, and the PRISMA diagram counts them.", _open("protocol")))
    if rules and not any(_DESIGN.search(r) for r in rules):
        out.append(_item("no-design", "protocol", "Say which kinds of studies you include", "For example only randomised trials, or also cohorts. Without it, two people would choose different papers.", _open("protocol")))
    if not pico.outcome.strip() and pico.framework not in ("pcc", "spider"):
        out.append(_item("no-outcome", "protocol", "Name the main outcome", "Choosing it after you saw the results would bias the review.", _open("protocol")))
    if not db.list_extraction_fields(pid) and not design.cannot(db, project):
        out.append(_item("no-variables", "extract", "Choose what to collect before you read the papers", "It keeps you from picking the numbers that look best later.", _open("extract")))
    if not started:
        out.append(_item("register", "protocol", "Register the protocol before you start screening", "For example in PROSPERO. Readers look for it, and some registers refuse reviews that have already begun.", None))
    return out


def _search(db: Database, project: Project, screened: int, records: int) -> list[dict[str, Any]]:
    pid, out = project.project_id, []
    runs = db.list_search_runs(pid)
    if not runs:
        return out
    used = {r.source_db for r in runs if r.method not in (SearchMethod.CITATIONS, SearchMethod.COPY)} - set(REGISTERS) - {SourceDB.LIBRARY}
    files = [r for r in runs if r.method not in (SearchMethod.API, SearchMethod.CITATIONS, SearchMethod.COPY)]
    if len(used) == 1 and not any(r.source_db == SourceDB.LIBRARY for r in files):
        for source in (SourceDB.EUROPEPMC, SourceDB.OPENALEX, SourceDB.PUBMED):
            if source not in used and get_settings().is_connector_active(source.value):
                query = search_words.suggested(db, project, source)
                from meta_engine.web.assistant import SOURCES
                do = {"kind": "search", "source": source.value, "query": query, "label": f"Search {SOURCES[source.value]}"} if query else _open("search")
                out.append(_item("one-database", "search", "Search a second database", f"You searched only one. Each database misses studies that others have, and guidelines ask for at least two.{' DALIL uses the search from your protocol, and duplicates are joined.' if query else ''}", do))
                break
    known_words = search_words.view(db, project)
    one_word = [t for t in (e.strip() for e in (project.pico.population, project.pico.intervention, project.pico.condition)) if t and "," not in t]
    if one_word and known_words["looked_up"] == "" and terms_of(project.pico):
        out.append(_item("one-name", "search", "Look for other names of your search words", f"The search knows only one name for “{one_word[0][:60]}”. Papers that use another word are missed.", _open("search")))
    if not known.saved(db, pid)["missing"] and not db.list_audit_events(pid, entity_type="known_papers"):
        out.append(_item("known-papers", "search", "Test the search with papers you know", "Name two or three that must be in the review. If the search misses one, it is too narrow.", _open("search")))
    if design.of_project(db, project) in ("intervention", "network") and not any(r.source_db in REGISTERS for r in runs):
        out.append(_item("no-register", "search", "Search a trial register", "Trials without a clear result are often never published. A register shows them.", _open("search", "Open Search")))
    if records and records < 20:
        out.append(_item("few-records", "search", f"The search found only {_n(records, 'record')}", "That is few for a review. Other names for your words, or fewer parts in the search, would find more.", _open("search")))
    if screened and screened == records and not any(r.method == SearchMethod.CITATIONS for r in runs):
        out.append(_item("no-citations", "fulltext", "Follow the citations of your included papers", "The papers they cite, and those that cite them, often hold studies that no search word finds.", _open("search", "Open Search")))
    return out


def _by_ai(db: Database, pid: str, state: dict[str, Any], auto: bool, judging: bool) -> list[dict[str, Any]]:
    """Work that the AI can prepare now. In automatic mode, the page of each step offers it already."""
    out: list[dict[str, Any]] = []
    if not get_settings().llm_ready or db.double_screening(pid):  # two people judge without a suggestion in sight
        return out
    if not auto and state["waiting"] >= 10:
        out.append(_item("ai-screen", "screen", f"DALIL can suggest a decision for {_n(state['waiting'], 'abstract')}", "You still decide on each one. A suggestion only shows after you ask for it, so that it does not sway you.", _job("screen", "Suggest")))
    papers = [p for p in state["papers"] if p["has_pdf"] and p["decision"] != "exclude" and p["retrieval"] != "not_retrieved"]
    unread = [p for p in papers if not p["read"] and not p["failed"] and p["verified"] < state["field_count"]]
    if not auto and unread:
        out.append(_item("ai-read", "extract", f"DALIL can fill in the values of {_n(len(unread), 'paper')}", "Each value comes with its sentence and page. None counts before you confirm it.", _job("fill", "Fill them in")))
    from meta_engine.web import drafts

    if not judging:  # that stage is still closed. In the mode “Work with me”, the drafts are made ahead all the same
        return out
    if there := drafts.waiting(db, pid):
        out.append(_item("bias-ready", "rob", f"{_n(there, 'draft')} of the risk of bias {'waits' if there == 1 else 'wait'} for you", "Read the sentences, change what you see differently, and save your judgement.", _open("rob", "Judge it" if there == 1 else "Judge them")))
    if waiting := drafts.undrafted(db, pid):
        out.append(_item("ai-bias", "rob", f"DALIL can look for the risk of bias in {_n(len(waiting), 'paper')}", "It finds the sentences that help you judge, each with its page. You judge.", _job("bias", "Look now")))
    return out


def _bias(db: Database, project: Project) -> list[dict[str, Any]]:
    pid, out = project.project_id, []
    judged = list_risk_of_bias(db, pid)
    tools = {v.tool for v in judged.values()}
    kind = design.of_project(db, project)
    if "rob2" in tools and any(re.search(r"\b(?:cohort|case[- ]control|observational|non-?randomi[sz]ed)\b", c.description, re.I) for c in project.criteria.inclusion) and not tools & {"robins_i", "robins_e", "nos_cohort", "nos_case-control"}:
        out.append(_item("tool-mix", "rob", "Use another tool for studies that were not randomised", "Your rules let them in, but RoB 2 is made for randomised trials. ROBINS-I or the Newcastle-Ottawa scale fit them.", _open("rob")))
    if kind == "diagnostic" and tools and "quadas2" not in tools:
        out.append(_item("tool-test", "rob", "Judge these studies with QUADAS-2", f"{TOOLS[next(iter(tools))].name} was not made for studies of a test.", _open("rob")))
    return out


def _numbers(raw: dict[str, Any]) -> list[tuple[int, int]]:
    return [(int(raw[a]), int(raw[b])) for a, b in (("events_treat", "total_treat"), ("events_ctrl", "total_ctrl")) if raw.get(a) is not None and raw.get(b)]


def _analysis(db: Database, pid: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    results = list_analysis_history(db, pid)
    latest: dict[str, Any] = {r.config.outcome_name: r for r in results}
    for name, r in latest.items():
        c, view = r.config, f"analysis/{r.analysis_id}"
        fixed = c.estimator == Estimator.FE
        het = (r.pooled_fixed if fixed else r.pooled_random).heterogeneity
        groups = [_numbers(s.raw_inputs) for s in r.included_studies]
        rare = [g for g in groups if len(g) == 2]
        events, people = sum(e for g in rare for e, _ in g), sum(n for g in rare for _, n in g)
        if fixed and r.k_included > 1 and het.i2 >= 50:
            out.append(_item(f"random:{name}", "analysis", f"{name}: use the random-effects model", f"The fixed-effect model says that all studies share one true effect. Here I² is {het.i2:.0f}%, so that is hard to defend.", _open("analysis/new", "New analysis")))
        if not fixed and c.estimator != Estimator.GLMM and c.ci_method == CIMethod.NORMAL and 2 < r.k_included < 20:
            out.append(_item(f"hksj:{name}", "analysis", f"{name}: use the Hartung-Knapp interval", f"With {r.k_included} studies, the usual interval is often too narrow. Say in your methods which one you planned.", _open("analysis/new", "New analysis")))
        if c.outcome_type == OutcomeType.BINARY and people and events / people < 0.01 and c.fixed_method == Estimator.FE:
            out.append(_item(f"rare:{name}", "analysis", f"{name}: choose a method for rare events", f"Only {events:,} of {people:,} people had the outcome. The Peto or Mantel-Haenszel method is steadier here than the usual one.", _open("analysis/new", "New analysis")))
        if any(is_high_risk(s.risk_of_bias) for s in r.included_studies) and not r.sensitivity_rob and r.k_included > 2:
            out.append(_item(f"sensitivity:{name}", "analysis", f"{name}: repeat it without the studies at high risk of bias", "Readers want to know if the answer rests on the weaker studies.", _open("analysis/new", "New analysis")))
        if het.i2 >= 50 and r.k_included >= 10 and not r.subgroups:
            out.append(_item(f"explain:{name}", "analysis", f"{name}: look for what explains the differences", f"I² is {het.i2:.0f}%. With {r.k_included} studies, a subgroup that you planned or a meta-regression can help.", _open(view)))
    done = {*latest, *(r["outcome"] for r in accuracy.latest(db, pid)), *(r["outcome"] for r in models.latest(db, pid))}
    if done:
        left = [o["name"] for o in analysis.extracted_outcomes(db, pid) if o["name"] not in done]
        if left:
            out.append(_item("outcomes-left", "analysis", f"No analysis yet for {', '.join(left[:3])}{' and others' if len(left) > 3 else ''}", "You planned to collect it. Report every outcome, also one that shows nothing.", _open("analysis/new", "New analysis")))
    return out


def _values(db: Database, pid: str) -> list[dict[str, Any]]:
    fields = db.list_extraction_fields(pid)
    if not fields or any(w in f.name.lower() for f in fields for w in _PEOPLE_PAY):
        return []
    return [_item("funding", "extract", "Collect who paid for each study", "AMSTAR 2 asks for it, and it is quicker now than after you read every paper.", _open("extract"))]


def _brought(db: Database, pid: str) -> list[dict[str, Any]]:
    """A review that began outside DALIL: what PRISMA still needs to know about that part."""
    from meta_engine.export.prisma import outside_numbers
    from meta_engine.web import bring

    done = bring.brought(db, pid)
    if not done or "search" in {k for b in done for k in b["runs"].values()} or (outside_numbers(db, pid) or {}).get("searches"):
        return []
    return [_item("outside", "prisma", "Write down what you searched before the review came to DALIL", "The PRISMA diagram needs the databases, the dates and the numbers. Without them it shows only the papers you brought in.", _open("brought", "Fill in"))]


def _odd(db: Database, pid: str) -> list[dict[str, Any]]:
    """Extracted numbers that look like a mistake when the studies stand beside each other. Said before anybody runs an analysis."""
    out = []
    for o in analysis.extracted_outcomes(db, pid):
        kind = OutcomeType(o["type"])
        studies = analysis._build(db, pid, o["name"], kind, True).studies
        effects = {} if kind == OutcomeType.ACCURACY else analysis.effects_of(studies, analysis.MEASURES[kind][0])
        for f in sense.check(studies, effects):
            if f.sure:
                out.append(_item(_key(f"{o['name']}|{f.line}"), "extract", f"{o['name']}: {f.study} may have a wrong number", f"{f.text[0].upper()}{f.text[1:]}", _open("extract"), must=True))
    return out


def _key(text: str) -> str:
    """The same finding keeps its name while its numbers change."""
    return "check:" + re.sub(r"[\d.,%]+", "#", text)[:160]


_STAGE = {"Search": "search", "Screening": "screen", "Full text": "fulltext", "Extraction": "extract", "Risk of bias": "rob", "Analysis": "analysis", "PRISMA": "prisma"}


def _next(stages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A stage is finished, and the one after it is open and waits."""
    used = [s for s in stages if not s["unused"] and s["name"] in _STAGE]
    for before, now in zip(used, used[1:]):
        if before["done"] and not now["done"] and not now["locked"]:
            return [_item(f"next:{now['name']}", _STAGE[before["name"]], f"{before['name']} is done. Next: {now['name']}", f"{now['name']} is at: {now['info'].lower()}.", _open(_STAGE[now["name"]], f"Go to {now['name']}"))]
    return []


def _remarks(db: Database, request: Request) -> list[dict[str, Any]]:
    """What the AI said when it read through the review. A remark goes once the facts it rests on have changed."""
    from meta_engine.web import drafts

    last = drafts._latest(db, request.path_params["pid"], drafts.REVIEW)
    if not last or not last["remarks"]:
        return []
    now = set(drafts.facts(db, request))
    return [
        _item("ai:" + hashlib.sha256(r["text"].encode()).hexdigest()[:16], "check", r["text"], f"{r['advice']} This is an idea of the AI, and it can be wrong.", _open("check", "See what it rests on")) | {"ai": True}
        for r in last["remarks"] if set(r["facts"]) <= now
    ]


def collect(db: Database, request: Request, everything: bool = False) -> list[dict[str, Any]]:
    """Everything worth saying now, the most important first. `everything`: for the AI, also while work is running."""
    pid = request.path_params["pid"]
    project = require_project(db, pid)
    if planner.is_draft(db, pid):
        return []
    state, auto = autopilot.get_state(db, request, None), autopilot.is_automatic(db, pid)
    # What is missing changes until the work is done, but what is wrong stays wrong
    busy = state["job"]["running"] and not everything
    items: list[dict[str, Any]] = []
    # Early on, an open stage is no mistake: it is simply the next step
    late = bool(list_analysis_history(db, pid) or accuracy.runs(db, pid) or models.runs(db, pid))
    unfinished = re.compile(r"no decision yet|not judged|not confirmed|certainty was not rated|Only one database")
    for group in final_check.get(db, request, None)["groups"]:
        for i in group["items"]:
            if "Only one database" in i["text"] or (not late and unfinished.search(i["text"])):
                continue
            items.append(_item(_key(i["text"]), (i["view"] or _IN_CHECK[group["name"]]).split("/")[0], i["text"], i["why"], _open(i["view"]) if i["view"] else _open("check"), i["must"]))
    if busy:
        items = [i for i in (*items, *_odd(db, pid)) if i["must"]]
        return list({i["id"]: i for i in items}.values())
    records = state["records"]
    screened = sum(1 for r in records if r["decision"])
    from meta_engine.web.assistant import _project_info

    stages = _project_info(db, request)["stages"]
    if practice.abstracts(db, pid, autopilot._events(db, pid), False)["status"] not in ("decide", "waiting", "compare"):  # a hint would spoil the exercise
        items += _by_ai(db, pid, state, auto, any(s["name"] == "Risk of bias" and not s["locked"] for s in stages))
    items += _plan(db, project, bool(screened)) + _search(db, project, screened, len(records)) + _values(db, pid) + _bias(db, project) + _analysis(db, pid) + _brought(db, pid) + _odd(db, pid)
    if not everything:
        items += _remarks(db, request) + ([] if auto else _next(stages))
    if late:
        left = checklists.amstar(db, pid)["open"]
        if left:
            items.append(_item("amstar", "files", f"AMSTAR 2: {_n(left, 'question')} still open", "Strict readers judge a review with it. Answer them while you remember.", _open("check/amstar")))
        ready = len(sentences.offers(db, pid).keys() - sentences.kept(db, pid).keys())
        if ready:
            items.append(_item("prisma", "files", f"PRISMA checklist: {_n(ready, 'sentence')} ready to look at", "DALIL wrote them from your project. Keep the ones that fit, and they go into the Word file.", _open("check/prisma")))
    seen: set[str] = set()
    return sorted((i for i in items if not (i["id"] in seen or seen.add(i["id"]))), key=lambda i: not i["must"])  # type: ignore[func-returns-value]


def _hidden(db: Database, pid: str) -> set[str]:
    today, out = date.today().isoformat(), set()
    for e in db.list_audit_events(pid, entity_type=SAID):
        if e.action == "restore":
            out.clear()
        elif e.action == "never" or (e.action == "later" and e.payload.get("day") == today):
            out.add(str(e.payload["id"]))
    return out


def get(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    now, settings = mode(db, pid), get_settings()
    job = autopilot._jobs.get(autopilot._key(db, pid))
    items = [] if now == "quiet" else collect(db, request)
    hidden = _hidden(db, pid)
    return {
        "mode": now, "agreed": may_send(db, pid) and settings.llm_ready, "items": [i for i in items if i["id"] not in hidden], "hidden": sum(i["id"] in hidden for i in items),
        "job": (job or autopilot.Job("")).view(),
    }


def say(db: Database, request: Request, body: Any) -> Any:
    """Not now, never again, or show everything again. It is kept, so that the log tells what was put aside."""
    pid, how, key = request.path_params["pid"], body.get("how"), str(body.get("id") or "")
    require_project(db, pid)
    if how not in ("later", "never", "restore") or (how != "restore" and not key) or len(key) > 400:
        raise ValueError("Request refused.")
    db.append_audit_event(project_id=pid, entity_type=SAID, entity_id=pid, action=how, payload={"id": key, "text": str(body.get("text") or "")[:300], "day": date.today().isoformat()})
    return get(db, request, None)
