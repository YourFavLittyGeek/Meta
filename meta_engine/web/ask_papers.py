"""Ask all papers of a project one question. Each point comes with a sentence that really stands in the paper, and its page.

The AI reads paper by paper. What it says counts only with a quote that is found in the PDF, and its own words are left out when they have a
number that the quote does not have. Questions and answers are kept in the log of the project and change nothing else.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel
from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField, FieldDataType
from meta_engine.pipeline.extractor import _best_parts, _without_references, numbers_in
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.pipeline.planted import planted_orders
from meta_engine.pipeline.screener import PAPER_ENDS
from meta_engine.web.common import NotFound, require_project
from meta_engine.web.drafts import _Answer, _find

LOG = "paper_question"
_PER_PAPER, _SENTENCES, _KEPT, _LONGEST = 4, 6, 50, 600
_CLOUD_CHARS = 240_000  # about 60,000 tokens: a long paper with its tables
_TOGETHER_CHARS = 14_000


class _Words(BaseModel):
    words: list[str] = []


class _Passage(BaseModel):  # the quote first, because what it says has to follow from it
    quote: str
    page: int | None = None
    says: str = ""


class _Passages(BaseModel):
    found: list[_Passage] = []


class _Sentence(BaseModel):
    text: str
    points: list[int] = []


class _Together(BaseModel):
    answer: list[_Sentence] = []


def _line(text: str, most: int = 400) -> str:
    return " ".join(str(text).split())[:most]


def blocked(db: Database, pid: str) -> str:
    """Two people who work independently must not both read the same view of the AI before they are done."""
    if db.double_screening(pid) and not list_analysis_history(db, pid):
        return "Two people judge independently in this project. An answer from Murph could make them agree, so this opens once an analysis is saved."
    return ""


def _all(db: Database, pid: str) -> list[dict[str, Any]]:
    from meta_engine.web.server import _papers  # the server imports this module

    return [p for p in _papers(db, pid) if p["retrieval"] != "not_retrieved"]


def _part(doc: ParsedDocument, question: str, words: list[str], local: bool) -> tuple[str, bool]:
    """The text to send, and whether it is the whole paper. A small AI on this computer gets the parts that fit the question best."""
    doc = _without_references(doc)
    text = doc.full_markdown()
    if not local and len(text) <= _CLOUD_CHARS:
        return text, True
    best = _best_parts(doc, [ExtractionField(project_id="", name=question, description=" ".join(words), data_type=FieldDataType.STRING)])
    short = best.full_markdown()
    return (short, False) if len(short) < len(text) else (text, True)


def _numbers_fit(text: str, quotes: str) -> bool:
    return numbers_in(text) <= numbers_in(quotes)


def read_one(doc: ParsedDocument, title: str, question: str, words: list[str], local: bool, ask: Any) -> dict[str, Any]:
    text, whole = _part(doc, question, words, local)
    told = ask(prompts.text("ask_paper", title=title, paper=text, paper_ends=PAPER_ENDS, question=question, most=str(_PER_PAPER)), _Passages).found
    points: list[dict[str, Any]] = []
    left_out = 0
    for p in told[:_PER_PAPER]:
        found = _find(doc, _Answer(question="1", quote=p.quote, page=p.page, answer=""))
        if not found or any(found["quote"] == x["quote"] for x in points):
            left_out += not found
            continue
        says = _line(p.says)
        points.append({**found, "says": says if says and _numbers_fit(says, found["quote"]) else ""})
    return {"points": points, "whole": whole, "left_out": left_out, "orders": bool(planted_orders(doc.full_markdown()))}


def together(question: str, points: list[dict[str, Any]], ask: Any) -> list[dict[str, Any]]:
    """Some sentences over all papers. Each names the points it rests on, or it is left out."""
    lines: list[str] = []
    for n, p in enumerate(points, 1):
        line = f"{n}. {_line(p['title'], 120)}{' (' + str(p['year']) + ')' if p['year'] else ''}, page {p['page']}: \u201c{_line(p['quote'], 500)}\u201d"
        if sum(map(len, lines)) + len(line) > _TOGETHER_CHARS:
            break
        lines.append(line)
    out = []
    for s in ask(prompts.text("ask_together", question=question, passages="\n".join(lines), most=str(_SENTENCES)), _Together).answer[:_SENTENCES]:
        rests = list(dict.fromkeys(n for n in s.points if 1 <= n <= len(lines)))
        # "Sentence [2]" and the year of a study are no results, so they need no quote
        plain = re.sub(r"\[[\d, ]+\]", "", s.text)
        sources = " ".join(f"{points[n - 1]['quote']} {points[n - 1]['title']} {points[n - 1]['year'] or ''}" for n in rests)
        if rests and _line(plain) and _numbers_fit(plain, sources):
            out.append({"text": _line(plain), "points": rests})
    return out


def _events(db: Database, pid: str) -> list[Any]:
    return db.list_audit_events(pid, entity_type=LOG)


def get_questions(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    events = _events(db, pid)
    gone = {e.entity_id for e in events if e.action == "removed"}
    papers = _all(db, pid)
    return {
        "blocked": blocked(db, pid),
        "papers": [{"key": p["key"], "title": p["title"] or "Untitled", "year": p["year"]} for p in papers if p["has_pdf"]],
        "without_pdf": sum(1 for p in papers if not p["has_pdf"]),
        "questions": [] if blocked(db, pid) else [
            {"id": e.entity_id, "date": str(e.created_at), **{k: v for k, v in e.payload.items() if k != "made_by"}, "model": e.payload["made_by"]["model"]}
            for e in reversed(events) if e.action == "asked" and e.entity_id not in gone
        ][:_KEPT],
    }


def remove(db: Database, request: Request, body: Any) -> Any:
    pid, qid = request.path_params["pid"], request.path_params["qid"]
    if not any(e.entity_id == qid and e.action == "asked" for e in _events(db, pid)):
        raise NotFound("This question is not in the project.")
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=qid, action="removed", payload={})
    return get_questions(db, request, None)


def start(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.core.models import new_id
    from meta_engine.pipeline.fulltext import resolve_pdf_path
    from meta_engine.web import autopilot

    pid, consent = request.path_params["pid"], body.get("consent") is True
    require_project(db, pid)
    question = _line(body.get("question") or "", 2000)
    if len(question) < 5:
        raise ValueError("Type a question first.")
    if len(question) > _LONGEST:
        raise ValueError(f"Ask it in fewer than {_LONGEST} letters.")
    if why := blocked(db, pid):
        raise ValueError(why)
    settings = autopilot._require_ai(consent)
    only = body.get("papers")
    chosen = [p for p in _all(db, pid) if p["has_pdf"] and (not isinstance(only, list) or p["key"] in only)]
    if not chosen:
        raise ValueError("Choose at least one paper." if isinstance(only, list) else "Add the PDFs of your papers first.")
    local, qid = bool(settings.llm_stays_local), new_id()

    def work(own: Database, job: Any) -> None:
        def ask(prompt: str, schema: Any) -> Any:
            return autopilot._ai_call(settings, consent, prompt, schema, job)

        words: list[str] = []
        points: list[dict[str, Any]] = []
        silent, failed, parts, orders, left_out, answer, ended = [], [], [], [], 0, [], False

        def keep() -> None:
            own.append_audit_event(project_id=pid, entity_type=LOG, entity_id=qid, action="asked", payload={
                "question": question, "answer": answer, "points": points, "silent": silent, "failed": failed, "parts": parts, "orders": orders, "left_out": left_out,
                "asked": len(chosen), "read": read, "stopped": not ended, "made_by": prompts.made_by(settings, "ask_words", "ask_paper", "ask_together"),
            })

        read = 0
        try:
            if local:  # it reads only a part of each paper, so the part has to be found under other names too
                job.show("Thinking of other words for your question")
                words = [_line(w, 60) for w in ask(prompts.text("ask_words", question=question), _Words).words[:12]]
            for n, p in enumerate(chosen):
                job.show("Reading your papers", n, len(chosen))
                job.open_paper(p["study_id"] or "", 1)
                name = {"key": p["key"], "title": p["title"] or "Untitled", "year": p["year"]}
                try:
                    report = own.get_report(p["key"])
                    path = resolve_pdf_path(own, report) if report else None
                    if path is None:
                        raise ValueError("Its PDF is gone.")
                    said = read_one(autopilot.read_with_scans(str(path), job), name["title"], question, words, local, ask)
                except autopilot.PDFProcessingError as exc:
                    failed.append({**name, "why": _line(str(exc), 200)})
                    continue
                except ValueError as exc:
                    failed.append({**name, "why": _line(str(exc), 200)})
                    if len(failed) >= 2 and not read:  # the AI itself does not work
                        raise
                    continue
                read += 1
                points += [{**name, **x} for x in said["points"]]
                left_out += said["left_out"]
                if not said["points"]:
                    silent.append(name)
                if not said["whole"]:
                    parts.append(p["key"])
                if said["orders"]:
                    orders.append(name)
            if not read:
                raise ValueError(failed[0]["why"])
            if len({p["key"] for p in points}) > 1:
                job.show("Putting it together")
                try:
                    answer = together(question, points, ask)
                except ValueError:
                    pass  # the quotes are worth more than the summary
            ended = True
            keep()
        except BaseException:
            if read and not ended:
                keep()  # what was read before Stop is not lost
            raise

    autopilot._start(db, pid, "ask", work)
    return get_questions(db, request, None)


_ABOUT = re.compile(r"\b(?:trials?|studies|study|papers?|articles?|pdfs?)\b", re.IGNORECASE)
_ASKS = re.compile(r"^\W*(?:which|what|why|how|did|do|does|in which|compare)\b", re.IGNORECASE)
_SAID = re.compile(
    r"\b(?:report(?:ed|s)?|say|says|said|mention\w*|found|find|measure[ds]?|disagree\w*|differ(?:s|ed|ent|ence|ences)?|conflict\w*|contradict\w*|side effects?|adverse|harms?|dropouts?|dropped out|funded|funding|dos(?:e|es|age)|blind(?:ed|ing)|limitations?|used|gave|showed|had)\b",
    re.IGNORECASE,
)
# Questions about the project, which the facts of the project answer
_PROJECT = re.compile(r"\b(?:includ\w*|exclud\w*|screen\w*|left|missing|should|risk of bias|judged?|weights?|heterogeneity|forest|funnel|duplicates?|need|next|murph|you|upload|add|i|my review|search\w*|databases?|extract\w*|values?)\b", re.IGNORECASE)


def meant(db: Database, pid: str, question: str) -> tuple[str, list[dict[str, Any]]] | None:
    """A question in the chat that only the papers can answer. The chat does not see them, so it points to the page that reads them."""
    asks = len(question.split()) <= 40 and _ASKS.search(question) and _ABOUT.search(question) and _SAID.search(question) and not _PROJECT.search(question)
    if not asks or blocked(db, pid) or not (n := sum(p["has_pdf"] for p in _all(db, pid))):
        return None
    card = {"type": "open", "view": "ask", "title": "Ask all your papers", "detail": question, "button": "Open", "question": question}
    return f"Only the papers can answer that. I can read {'your paper' if n == 1 else f'all {n} papers that have a PDF'} for it, and show the sentence and page behind every point.", [card]
