"""What the AI prepares for the reviewer: risk of bias, and a look at the whole review.

A draft is never a judgement. It is kept beside the project and counts nowhere until a person has looked at it and saved their own.
Every answer about a paper needs a sentence that really is on that page, and every remark about the project needs facts that hold its numbers.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field
from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.analysis import rob2
from meta_engine.analysis.appraisal import BIAS, TOOLS, Tool, bias_states
from meta_engine.core.db import Database
from meta_engine.core.models import utc_now_iso
from meta_engine.pipeline.extractor import _without_references, find_exact_quote, numbers_in
from meta_engine.pipeline.fulltext import resolve_pdf_path
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.pipeline.screener import PAPER_ENDS
from meta_engine.web import appraisal
from meta_engine.web.common import NotFound, require_project

ROB, REVIEW = "rob_draft", "ai_review"
_UNKNOWN = ("no information", "unclear")  # the word of a tool for what a paper does not say
_BY_EYE = ("inspect_sr",)  # asks about registers, other papers and figures, which one paper does not show


# --- Risk of bias --------------------------------------------------------------------------------


# The questions of RoB 2 that a sentence of the paper can answer, what to look for, and the words that such a sentence has. A small AI
# often proves an answer with a true sentence about something else, such as the software used. The other questions are for the reviewer.
_LOOK = {
    "1.1": ("how the random sequence was made", r"random|computer[- ]generated|sequence|permut|minimi[sz]ation|drawing lots|coin"),
    "1.2": ("how the next assignment was hidden from those who enrolled people", r"conceal|envelope|sealed|central(?:ly|i[sz]ed)?\b|allocat|assignment|password|pharmacy|web[- ]based|telephone"),
    "1.3": ("whether the groups differed at the start", r"baseline|balanced|comparable|well matched|differ"),
    "2.1": ("whether participants were blinded", r"blind|mask|open[- ]label|placebo|identical|indistinguish|aware|sham"),
    "2.2": ("whether staff and carers were blinded", r"blind|mask|open[- ]label|placebo|identical|indistinguish|aware|sham"),
    "2.6": ("who was counted in the analysis, for example by intention to treat", r"intention|intent[- ]to|\bITT\b|per[- ]protocol|as[- ]treated|full analysis|all randomi|analy[sz]ed"),
    "3.1": ("how many randomised people have a result, and how many were lost", r"lost|loss|drop|withdr|missing|complet|attrition|discontinu|follow[- ]?up"),
    "4.1": ("how the outcome was measured", r"measur|instrument|questionnaire|scale|device|monitor|diagnos|defin|criteria"),
    "4.2": ("whether both groups were measured in the same way and at the same time", r"measur|assess|visit|follow[- ]?up|same"),
    "4.3": ("whether those who assessed the outcome were blinded", r"blind|mask|aware|assessor|adjudicat|automat"),
    "5.1": ("a registration, a protocol or an analysis plan, and its date", r"regist|protocol|analysis plan|pre-?specif|pre-?plan|NCT\d|ISRCTN"),
}


class _Answer(BaseModel):  # the quote stands first, because an AI answers better once it has written down what the paper says
    question: str = Field(description="The number of the question, for example 1.2")
    quote: str = Field(default="", description="One unbroken passage of the paper, copied exactly. Empty when the paper does not say it")
    page: int | None = Field(default=None, description="The page of the quote")
    answer: str = Field(description="One of the answers offered for this question, word for word")


class _Answers(BaseModel):
    answers: list[_Answer]


def _hidden(db: Database, pid: str) -> bool:
    """With two assessors nobody sees a draft, so that it cannot make them agree."""
    double = db.double_screening(pid)
    return bool(double and double["bias"])


def saved(db: Database, pid: str) -> dict[tuple[str, str], dict[str, Any]]:
    """The latest draft for each study and tool."""
    return {} if _hidden(db, pid) else {(e.entity_id, str(e.payload["tool"])): e.payload for e in db.list_audit_events(pid, entity_type=ROB)}


def undrafted(db: Database, pid: str) -> list[dict[str, Any]]:
    """Papers with a PDF that nobody has judged, and that have no draft yet."""
    tool = appraisal.default_tool(db, require_project(db, pid))
    if tool in _BY_EYE or _hidden(db, pid):
        return []
    judged, there = {s for s, _ in bias_states(db, pid, BIAS)}, saved(db, pid)
    return [p for p in appraisal.to_judge(db, pid) if p["has_pdf"] and appraisal._subject(p) not in judged and (appraisal._subject(p), tool) not in there]


def waiting(db: Database, pid: str) -> int:
    """Drafts that nobody has judged yet."""
    judged, there = {s for s, _ in bias_states(db, pid, BIAS)}, {s for s, _ in saved(db, pid)}
    return sum(appraisal._subject(p) in there - judged for p in appraisal.to_judge(db, pid))


def _questions(tool: Tool) -> dict[str, tuple[str, list[str]]]:
    """By number: the question, and the answers it allows."""
    if tool.id == "rob2":  # its questions for the effect of being assigned to the treatment, which most reviews ask for
        return {q: (f"{rob2.QUESTIONS[q][1]}. Look for: {look}.", [rob2.ANSWERS[a] for a in rob2.options(q)]) for q, (look, _) in _LOOK.items()}
    return {str(i + 1): (text, list(tool.options(i))) for i, text in enumerate(tool.items)}


def _excerpt(doc: ParsedDocument) -> str:
    """Only the sentences with the words above. An AI on this computer can need ten minutes to read a whole paper."""
    wanted = re.compile("|".join(words for _, words in _LOOK.values()), re.I)
    pages = []
    for p in doc.pages:
        kept = [t for t in re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", (doc.page_text(p.page_number) or "").replace("\n", " ")) if wanted.search(t)]
        if kept:
            pages.append(f"[[PAGE {p.page_number}]]\n" + "\n".join(kept))
    return "\n".join(pages)


def _find(doc: ParsedDocument, answer: _Answer) -> dict[str, Any] | None:
    """The quote as it stands in the paper, and its page."""
    said = answer.quote.strip()
    if len(said) <= 12:
        return None
    if answer.page and (quote := find_exact_quote(doc.page_text(answer.page) or "", said)):
        return {"quote": " ".join(quote.split()), "page": answer.page}
    # The right words with the wrong page are still in the paper
    found = [(p.page_number, quote) for p in doc.pages if (quote := find_exact_quote(doc.page_text(p.page_number) or "", said))]
    return {"quote": " ".join(found[0][1].split()), "page": found[0][0]} if len(found) == 1 else None


def draft_one(doc: ParsedDocument, tool: Tool, title: str, ask: Any, short: bool = False) -> dict[str, Any]:
    """Ask about one paper and keep only answers with a sentence that stands in it. `short`: a small AI on this computer.

    It reads only the sentences that matter, and its answers are not shown. In a test on a real trial it chose true sentences and then
    turned the answer round: it said that participants knew their group and quoted the sentence that says they did not.
    """
    questions, rob = _questions(tool), tool.id == "rob2"
    unknown = rob2.ANSWERS["NI"] if rob else next((a for a in _UNKNOWN if any(a in options for _, options in questions.values())), "")
    paper = _without_references(doc)
    # It begins like the prompt for the values, so that an AI on this computer reads the paper only once for both
    prompt = prompts.text(
        "risk_of_bias", title=title, tool=tool.name, paper=_excerpt(paper) if short and rob else paper.full_markdown(), paper_ends=PAPER_ENDS,
        unknown=unknown or "not reported", more="- “Probably” is for what the text makes likely without saying it.\n" if rob else "",
        questions="\n".join(f"{q}. {text} [{' / '.join(options)}]" for q, (text, options) in questions.items()),
    )
    given: dict[str, str] = {}
    evidence: dict[str, dict[str, Any]] = {}
    for a in ask(prompt, _Answers).answers:
        number = a.question.strip().rstrip(".")
        if number not in questions or number in given:
            continue
        answer = next((o for o in questions[number][1] if o.lower() == a.answer.strip().lower()), None)
        proof = _find(doc, a) if answer and answer != unknown else None
        if proof and answer and (not rob or re.search(_LOOK[number][1], proof["quote"], re.I)):
            given[number], evidence[number] = answer, proof
    codes = {v: k for k, v in rob2.ANSWERS.items()}
    return {
        "signals": {q: codes[a] for q, a in given.items()} if rob and not short else {},
        "answers": [None if rob or short else given.get(str(i + 1)) for i in range(len(tool.items))],  # RoB 2 judges a part by its questions
        "evidence": evidence, "asked": list(questions),
    }


def draft_papers(db: Database, job: Any, pid: str, consent: bool, papers: list[dict[str, Any]], tool_id: str) -> None:
    from meta_engine.web import autopilot

    wrong = 0
    for n, paper in enumerate(papers):
        job.show("Drafting the risk of bias", n, len(papers))
        report = db.get_report(paper["key"])
        path = resolve_pdf_path(db, report) if report else None
        if path is None:
            continue
        job.open_paper(paper["study_id"] or "", 1)
        try:
            doc = autopilot.read_with_scans(str(path), job)
            job.show("Drafting the risk of bias", n, len(papers))
            draft_paper(db, job, pid, consent, paper, tool_id, doc)
            wrong = 0
        except ValueError as exc:  # one odd paper must not stop the others, but a broken connection does
            wrong += 1
            job.failed[paper["key"]] = str(exc)[:300]
            if wrong == 2 or len(papers) == 1:
                raise
    job.show("Drafting the risk of bias", len(papers), len(papers))


def draft_paper(db: Database, job: Any, pid: str, consent: bool, paper: dict[str, Any], tool_id: str, doc: ParsedDocument) -> None:
    from meta_engine.web import autopilot

    settings = autopilot._require_ai(consent)
    if not any(p.markdown.strip() for p in doc.pages):
        raise ValueError("This PDF is a scan and no text could be read from it.")
    found = draft_one(doc, TOOLS[tool_id], require_project(db, pid).title, lambda prompt, schema: autopilot._ai_call(settings, consent, prompt, schema, job), short=settings.llm_stays_local)
    db.append_audit_event(
        project_id=pid, entity_type=ROB, entity_id=appraisal._subject(paper), action="drafted",
        payload={"tool": tool_id, **found, "made_by": prompts.made_by(settings, "risk_of_bias")},
    )


def start_bias(db: Database, request: Request, body: Any) -> Any:
    """Draft one paper with the tool that is chosen on the page."""
    from meta_engine.web import autopilot

    pid, consent, tool = request.path_params["pid"], body.get("consent") is True, str(body.get("tool"))
    require_project(db, pid)
    if tool not in TOOLS or tool in _BY_EYE:
        raise ValueError("DALIL cannot draft this tool. It asks for more than the paper.")
    if _hidden(db, pid):
        raise ValueError("Two people judge independently in this project, so there is no draft that could sway them.")
    papers = [p for p in appraisal.to_judge(db, pid) if appraisal._subject(p) == str(body.get("id")) and p["has_pdf"]]
    if not papers:
        raise NotFound("Add the PDF of this paper first.")
    autopilot._require_ai(consent)
    autopilot._start(db, pid, "bias", lambda own, job: draft_papers(own, job, pid, consent, papers, tool))
    return {"started": True}


# --- Facts about the project ---------------------------------------------------------------------


def facts(db: Database, request: Request) -> list[str]:
    """What the AI is told about the project, one fact for each line, so that it can point at them."""
    from meta_engine.web import assistant

    project = require_project(db, request.path_params["pid"])
    return assistant._facts(db, request, project, assistant._project_info(db, request), {}).split("\n")


def _numbered(lines: list[str]) -> str:
    return "\n".join(f"{n}. {line}" for n, line in enumerate(lines, 1))


def _denies(text: str, chosen: list[str]) -> bool:
    """The remark says that something is missing which stands in the very facts it names. Small models do that."""
    if not re.search(r"\b(?:not|no|missing|lacks?|without|absent)\b", text, re.I):
        return False
    return any(q.lower() in fact.lower() for q in re.findall(r"[“\"'‘]([^“”\"'‘’]{4,80})[”\"'’]", text) for fact in chosen)


def _grounded(text: str, chosen: list[int], lines: list[str]) -> list[int] | None:
    """The facts that exist, or None when a number in the text is in none of them."""
    real = [n for n in dict.fromkeys(chosen) if 1 <= n <= len(lines)]
    known = numbers_in(" ".join(lines[n - 1] for n in real))
    said = numbers_in(re.sub(r"\b(?:RoB|AMSTAR|QUADAS|PRISMA|PubMed)[ -]?\d+\b|I²", "", text))
    return real if real and said <= known else None


class _Remark(BaseModel):
    text: str
    advice: str
    facts: list[int]


class _Remarks(BaseModel):
    remarks: list[_Remark]


def _latest(db: Database, pid: str, kind: str) -> dict[str, Any] | None:
    events = db.list_audit_events(pid, entity_type=kind)
    return events[-1].payload if events else None


def get_review(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    last = _latest(db, pid, REVIEW)
    return {"date": last["date"], "remarks": last["remarks"], "changed": last["facts"] != facts(db, request)} if last else None


def finished(db: Database, request: Request) -> list[str]:
    """The stages that are done, from Screening on. Before that there is little to read through."""
    from meta_engine.web import assistant

    return [s["name"] for s in assistant._project_info(db, request)["stages"][2:7] if s["done"] and not s["unused"]]


def review_due(db: Database, request: Request) -> list[str]:
    """The finished stages, if one of them is new since the AI last read through the review."""
    now, last = finished(db, request), _latest(db, request.path_params["pid"], REVIEW) or {}
    return now if set(now) - set(last.get("stages") or []) else []


def write_review(db: Database, request: Request, consent: bool, ask: Any, settings: Any) -> None:
    pid, lines = request.path_params["pid"], facts(db, request)
    kept = []
    for r in ask(prompts.text("review", facts=_numbered(lines)), _Remarks).remarks[:5]:
        rests = _grounded(f"{r.text} {r.advice}", r.facts, lines)
        if rests and r.text.strip() and r.advice.strip() and not _denies(r.text, [lines[n - 1] for n in rests]):
            kept.append({"text": r.text.strip()[:300], "advice": r.advice.strip()[:600], "facts": [lines[n - 1] for n in rests]})
    db.append_audit_event(project_id=pid, entity_type=REVIEW, entity_id=pid, action="read", payload={"date": utc_now_iso(), "remarks": kept, "facts": lines, "stages": finished(db, request), "made_by": prompts.made_by(settings, "review")})
