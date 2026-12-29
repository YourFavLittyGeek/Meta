"""What the AI prepares for the reviewer: risk of bias, sentences for the checklists, and a look at the whole review.

A draft is never a judgement. It is kept beside the project and counts nowhere until a person has looked at it and saved their own.
Every answer about a paper needs a sentence that really is on that page, and every sentence about the project needs facts that hold its numbers.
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

ROB, CHECKLIST, REVIEW = "rob_draft", "checklist_draft", "ai_review"
_UNKNOWN = ("no information", "unclear")  # the word of a tool for what a paper does not say
_BY_EYE = ("inspect_sr",)  # asks about registers, other papers and figures, which one paper does not show


# --- Risk of bias --------------------------------------------------------------------------------


class _Answer(BaseModel):
    question: str = Field(description="The number of the question, for example 1.2")
    answer: str = Field(description="One of the answers offered for this question, word for word")
    quote: str = Field(default="", description="One unbroken passage of the paper, copied exactly. Empty when the paper does not say it")
    page: int | None = Field(default=None, description="The page of the quote")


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
        return {q: (text, [rob2.ANSWERS[a] for a in rob2.options(q)]) for q, (_, text) in rob2.QUESTIONS.items() if not q.endswith("a")}
    return {str(i + 1): (text, list(tool.options(i))) for i, text in enumerate(tool.items)}


def draft_one(doc: ParsedDocument, tool: Tool, title: str, ask: Any) -> dict[str, Any]:
    """Ask about one paper and keep only what stands in it."""
    questions = _questions(tool)
    rob = tool.id == "rob2"
    unknown = rob2.ANSWERS["NI"] if rob else next((a for a in _UNKNOWN if any(a in options for _, options in questions.values())), "")
    # It begins like the prompt for the values, so that an AI on this computer reads the paper only once for both
    prompt = prompts.text(
        "risk_of_bias", title=title, tool=tool.name, paper=_without_references(doc).full_markdown(), paper_ends=PAPER_ENDS, unknown=unknown or "not reported",
        more="- “Probably” is for what the text makes likely without saying it.\n" if rob else "",
        questions="\n".join(f"{q}. {text} [{' / '.join(options)}]" for q, (text, options) in questions.items()),
    )
    given: dict[str, str] = {}
    evidence: dict[str, dict[str, Any]] = {}
    for a in ask(prompt, _Answers).answers:
        number = a.question.strip().rstrip(".")
        if number not in questions or number in given:
            continue
        answer = next((o for o in questions[number][1] if o.lower() == a.answer.strip().lower()), None)
        if answer is None:
            continue
        if answer == unknown:
            given[number] = answer
            continue
        quote = find_exact_quote(doc.page_text(a.page) or "", a.quote) if a.page and len(a.quote.strip()) > 12 else None
        if quote is None:  # the right words on another page are still in the paper
            found = [(p.page_number, q) for p in doc.pages if len(a.quote.strip()) > 12 and (q := find_exact_quote(doc.page_text(p.page_number) or "", a.quote))]
            page, quote = found[0] if len(found) == 1 else (None, None)
        else:
            page = a.page
        if quote:
            given[number], evidence[number] = answer, {"quote": " ".join(quote.split()), "page": page}
    if not rob:
        return {"signals": {}, "answers": [given.get(str(i + 1)) for i in range(len(tool.items))], "evidence": evidence}
    short = {v: k for k, v in rob2.ANSWERS.items()}
    signals = rob2.clean({q: short[a] for q, a in given.items()}, "assignment")
    return {
        "signals": signals, "answers": [rob2.judge(d, "assignment", signals) for d in range(len(tool.items))],
        "evidence": {q: e for q, e in evidence.items() if q in signals},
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
    found = draft_one(doc, TOOLS[tool_id], require_project(db, pid).title, lambda prompt, schema: autopilot._ai_call(settings, consent, prompt, schema, job))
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


def write_review(db: Database, request: Request, consent: bool, ask: Any, settings: Any) -> None:
    pid, lines = request.path_params["pid"], facts(db, request)
    kept = []
    for r in ask(prompts.text("review", facts=_numbered(lines)), _Remarks).remarks[:5]:
        rests = _grounded(f"{r.text} {r.advice}", r.facts, lines)
        if rests and r.text.strip() and r.advice.strip():
            kept.append({"text": r.text.strip()[:300], "advice": r.advice.strip()[:600], "facts": [lines[n - 1] for n in rests]})
    db.append_audit_event(project_id=pid, entity_type=REVIEW, entity_id=pid, action="read", payload={"date": utc_now_iso(), "remarks": kept, "facts": lines, "made_by": prompts.made_by(settings, "review")})


# --- Sentences for the PRISMA checklist ----------------------------------------------------------

# Items that the project itself can answer. The rest is about the paper, the authors or the meaning of the results
FROM_FACTS = ("5", "10a", "10b", "13a", "13c", "13e", "13f", "14", "20a", "20c", "20d", "21", "23b", "23c", "24c")

ASKED = ("8", "11", "14")  # questions of AMSTAR 2 about the studies and results. An A stands before their numbers


class _Sentence(BaseModel):
    item: str
    text: str
    facts: list[int]


class _Sentences(BaseModel):
    sentences: list[_Sentence]


def sentences(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """By item: what the AI drafted, and what a person kept, which is the only text that goes into the file."""
    out: dict[str, dict[str, Any]] = {}
    for e in db.list_audit_events(pid, entity_type=CHECKLIST):
        if e.action == "drafted":
            for s in e.payload["sentences"]:
                out[s["item"]] = {"draft": s["text"], "facts": s["facts"], "own": out.get(s["item"], {}).get("own", "")}
        elif e.action == "kept":
            out.setdefault(e.entity_id, {"draft": "", "facts": []})["own"] = e.payload["text"]
    return out


def write_sentences(db: Database, request: Request, consent: bool, ask: Any, settings: Any) -> None:
    from meta_engine.web.checklists import PRISMA, QUESTIONS

    allowed = (*FROM_FACTS, *(f"A{q}" for q in ASKED))
    pid, lines = request.path_params["pid"], facts(db, request)
    items = "\n".join(f"{number}: {text}" for _, _, number, text, _, _ in PRISMA if number in FROM_FACTS)
    items += "".join(f"\nA{q.id}: {q.text}" for q in QUESTIONS if q.id in ASKED)
    kept, seen = [], set()
    for s in ask(prompts.text("checklist", facts=_numbered(lines), items=items), _Sentences).sentences:
        rests = _grounded(s.text, s.facts, lines)
        if s.item in allowed and s.item not in seen and rests and s.text.strip():
            seen.add(s.item)
            kept.append({"item": s.item, "text": " ".join(s.text.split())[:600], "facts": [lines[n - 1] for n in rests]})
    db.append_audit_event(project_id=pid, entity_type=CHECKLIST, entity_id=pid, action="drafted", payload={"sentences": kept, "made_by": prompts.made_by(settings, "checklist")})


def keep_sentence(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.checklists import PRISMA, get_prisma

    pid, item = request.path_params["pid"], str(body.get("item"))
    require_project(db, pid)
    if item not in {number for _, _, number, *_ in PRISMA}:
        raise ValueError("Request refused.")
    db.append_audit_event(project_id=pid, entity_type=CHECKLIST, entity_id=item, action="kept", payload={"text": " ".join(str(body.get("text") or "").split())[:2000]})
    return get_prisma(db, request, None)
