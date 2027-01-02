"""At the full text: what the paper says about each criterion of the protocol, with the sentence and its page.

It is kept beside the project and decides nothing. An answer without a sentence that really stands in the paper counts as open, and
the AI gives its own opinion of the whole paper before it looks at single points. A suggestion needs both: the opinion, and the points with
the level that the reviewer gave them (see `pipeline/judge.py`). Where they disagree the reviewer is asked to look.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Literal

from pydantic import BaseModel
from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.core.db import Database
from meta_engine.core.models import Project, ScreeningEventSource, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline import judge, ocr
from meta_engine.pipeline.extractor import _table_row, _without_references, find_exact_quote
from meta_engine.pipeline.fulltext import list_fulltext_items, resolve_pdf_path
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.pipeline.planted import planted_orders
from meta_engine.pipeline.screener import PAPER_ENDS, _no_headings, derive_screening_state
from meta_engine.web.common import NotFound, require_project
from meta_engine.web.dependencies import _Protocol
from meta_engine.web.drafts import _Answers, _find

LOG = "criteria_check"
FITS, NOT, APPLIES, OPEN = "fits", "does not fit", "applies", "not reported"
CLEAR = "does not apply"
_MOST_SHOWN = 24_000  # letters of tables and figures in one question
SHOWN, WORTH = 3, 3  # examples of each kind, and how many new corrections make another look worth it


class _Second(BaseModel):
    reason: str = ""  # before the verdict, so that it follows from it
    verdict: Literal["keep", "unsure", "exclude"]


class _Opinion(BaseModel):
    study: str = ""
    speaks_for: list[str] = []
    speaks_against: list[str] = []
    reason: str = ""
    verdict: Literal["include", "unsure", "exclude"]


class _Proof(BaseModel):
    number: int
    shows: str = ""
    holds: Literal["clear", "hint", "wrong"]


class _Proofs(BaseModel):
    proofs: list[_Proof]


def _points(project: Project) -> list[dict[str, str]]:
    parts = [{"kind": "part", "name": name, "text": value, "code": ""} for name, value in project.pico.elements() if value]
    return [
        *parts,
        *({"kind": "include", "name": "Include", "text": c.description, "code": c.code} for c in project.criteria.inclusion),
        *({"kind": "exclude", "name": "Exclude", "text": c.description, "code": c.code} for c in project.criteria.exclusion),
    ]


def look(doc: ParsedDocument, project: Project, ask: Any, *, twice: bool = False, examples: str = "", levels: dict[str, str] | None = None) -> dict[str, Any]:
    """Short questions about one paper: the opinion, the points, what stayed open once more in its tables and figures, whether each sentence proves its point, and a second reading of an exclusion."""
    levels = levels or judge.usual_levels(project)
    points = _points(project)
    if not points:
        raise ValueError("Write down in the protocol what you include and exclude first.")
    lines = []
    for n, p in enumerate(points, 1):
        asked = {"part": f"The review is about this {p['name'].lower()}: {p['text']}", "include": f"Needed for inclusion: {p['text']}", "exclude": f"Reason to exclude: {p['text']}"}[p["kind"]]
        lines.append(f"{n}. {asked} [{' / '.join((APPLIES, CLEAR, OPEN) if p['kind'] == 'exclude' else (FITS, NOT, OPEN))}]")
    own = _without_references(doc)
    text = own.full_markdown()

    def extra(name: str, schema: Any, **parts: Any) -> Any:
        """An answer that could not be read is no answer. A broken connection still stops the work."""
        try:
            return ask(prompts.text(name, title=project.title, paper=text, paper_ends=PAPER_ENDS, **parts), schema)
        except ValueError as exc:
            if not isinstance(exc.__cause__, ValueError):
                raise
            return None

    what = {"part": "The review is about this", "include": "Needed", "exclude": "Left out"}
    marked = "\n".join(f"- {what[p['kind']]}{' ' + p['name'].lower() if p['kind'] == 'part' else ''}: {p['text']} [{'nice to have' if levels.get(_key(p)) == judge.NICE else levels.get(_key(p), judge.MUST)}]" for p in points)
    opinion = extra("criteria_opinion", _Opinion, question=project.research_question or project.title, criteria=marked, examples=examples)
    answers = ask(prompts.text("criteria_check", title=project.title, paper=text, paper_ends=PAPER_ENDS, examples=examples, points="\n".join(lines)), _Answers).answers
    by_number: dict[str, Any] = {}
    for a in answers:
        by_number.setdefault(a.question.strip().rstrip("."), a)

    def settled(p: dict[str, str], a: Any) -> dict[str, Any]:
        said = a.answer.strip().lower() if a else OPEN
        proof = _proof(doc, a) if a else None
        if said not in ((APPLIES, CLEAR) if p["kind"] == "exclude" else (FITS, NOT)) or not proof:
            return {**p, "answer": OPEN, "quote": None, "page": None}  # also for a reason that is said not to apply: without a sentence nobody can check it
        return {**p, "answer": said, **proof}

    found = [settled(p, by_number.get(str(n))) for n, p in enumerate(points, 1)]
    # An AI passes over tables and figures in a long paper, so what stayed open is asked again with nothing but those
    open_ = [n for n, p in enumerate(found, 1) if p["answer"] == OPEN]
    if open_ and (shown := tables_and_figures(own)):
        told = extra("criteria_tables", _Answers, tables=shown, points="\n".join(lines[n - 1] for n in open_))
        for a in told.answers if told else []:
            n = int(x) if (x := a.question.strip().rstrip(".")).isdigit() else 0
            if n in open_ and found[n - 1]["answer"] == OPEN:
                found[n - 1] = settled(points[n - 1], a)
    if quoted := [(n, p) for n, p in enumerate(found, 1) if p["quote"]]:
        told = extra("criteria_proof", _Proofs, answers="\n".join(f"{n}. {p['name']}: {p['text']} -> {p['answer']}. Proof on page {p['page']}{_where(p)}: “{p['quote']}”" for n, p in quoted))
        held = {x.number: x for x in told.proofs} if told else {}
        for n, p in quoted:
            x = held.get(n)
            p["holds"] = x.holds if x else "hint"  # nobody confirmed it
            if p.get("place") == "picture" and p["holds"] == "clear":
                p["holds"] = "hint"  # a letter or number can be misread, so a person has to look
            if x and x.holds == "wrong":  # a sentence that proves something else is no proof
                p |= {"answer": OPEN, "quote": None, "page": None, "place": None, "doubt": " ".join(x.shows.split())[:300] or "It does not show this."}
    result: dict[str, Any] = {
        "points": found, "tables": True, "orders": bool(planted_orders(doc.full_markdown())), "weights": levels,
        "opinion": None if opinion is None else {
            "verdict": opinion.verdict, "study": " ".join(opinion.study.split())[:500], "reason": " ".join(opinion.reason.split())[:500],
            "for": [" ".join(x.split())[:300] for x in opinion.speaks_for if x.strip()][:5], "against": [" ".join(x.split())[:300] for x in opinion.speaks_against if x.strip()][:5],
        },
    }
    if twice and suggestion(result)[0] == "exclude":
        against = "\n".join(f"- {p['name']}: {p['text']} [{p['answer']}] “{p['quote']}” (page {p['page']}{_where(p)})" for p in found if _against(p) and levels.get(_key(p), judge.MUST) == judge.MUST)
        second = extra("criteria_second", _Second, against=against)
        if second:
            result["second"] = {"agrees": second.verdict == "exclude", "reason": " ".join(second.reason.split())[:400]}
        else:
            result["second"] = {"agrees": False, "reason": ""}
    return result


def _key(point: dict[str, Any]) -> str:
    return str(point["code"] or point["name"])


def _against(point: dict[str, Any]) -> bool:
    return point["answer"] in (APPLIES, NOT)


def _proof(doc: ParsedDocument, a: Any) -> dict[str, Any] | None:
    """The passage in the paper, its page, and whether it stands in a table or a picture."""
    page = next((p for p in doc.pages if p.page_number == a.page), None)
    row = _table_row(a.quote, page.tables) if page else None
    found = _find(doc, a) or ({"quote": " ".join(row.split()), "page": a.page} if row else None) or _near(doc, a)
    if not found:
        return None
    page = next(p for p in doc.pages if p.page_number == found["page"])
    if "|" not in found["quote"] and find_exact_quote(page.markdown, found["quote"]):
        return found
    for table in page.tables:
        if find_exact_quote(table, found["quote"]):
            return {**found, "place": "table", "table": _head(table)}
    return {**found, "place": "picture"} if any(find_exact_quote(f, found["quote"]) for f in page.figures) else found


def _head(table: str) -> str:
    """Its title and the names of its columns, without which a row says little."""
    lines = [" ".join(x.split()) for x in table.strip().split("\n") if x.strip()]
    return ": ".join(x.strip("| ") for x in lines[: 2 if "|" not in lines[0] else 1])[:300] if lines else ""


def _where(p: dict[str, Any]) -> str:
    return f", a row of the table “{p['table']}”" if p.get("place") == "table" else ", words in a picture" if p.get("place") == "picture" else ""


_LEGEND = re.compile(r"^[ \t]*(?:fig(?:ure|\.)?|table)\s*\d+", re.I | re.M)


def tables_and_figures(doc: ParsedDocument) -> str:
    """Only the tables, the words in pictures, and what is written under a figure."""
    blocks = []
    for p in doc.pages:
        legends = [" ".join(p.markdown[m.start() : m.start() + 700].split()) for m in _LEGEND.finditer(p.markdown) if p.markdown[m.start() : m.end()].strip()[0] in "Ff"]
        parts = [*(t.strip() for t in p.tables), *(f"Words in a picture:\n{f.strip()}" for f in p.figures), *(f"Under a figure: {x}" for x in legends)]
        if parts:
            blocks.append(f"[[PAGE {p.page_number}]]\n" + "\n\n".join(parts))
    return "\n\n".join(blocks)[:_MOST_SHOWN]


def with_pictures(doc: ParsedDocument, path: str, job: Any = None) -> ParsedDocument:
    """The paper with the words of its pictures, such as a flow diagram. They are read on this computer, once for each PDF."""
    if not ocr.installed():
        return doc
    try:
        if ocr.saved_figures(path) is None:
            def read() -> None:
                ocr.read_figures(path, doc.ocr_needed_pages)

            job.during(read) if job else read()
    except Exception as exc:  # the text of the paper still counts
        from meta_engine.web.autopilot import Stopped

        if isinstance(exc, Stopped):
            raise
        logging.getLogger(__name__).warning("The pictures of a paper could not be read: %s", exc)
    words = ocr.saved_figures(path) or {}
    return doc.model_copy(update={"pages": [p.model_copy(update={"figures": words[p.page_number]}) if p.page_number in words else p for p in doc.pages]})


def _near(doc: ParsedDocument, a: Any) -> dict[str, Any] | None:
    """The paper's own sentence for a quote with a small mistake, on the page that was named."""
    page = next((p for p in doc.pages if p.page_number == a.page), None)
    if page is None:
        return None
    rows = [line for block in [*page.tables, *page.figures] for line in block.split("\n")]
    found = judge.near_quote("\n\n".join([page.markdown, *rows]), a.quote)
    return {"quote": " ".join(found.split()), "page": a.page} if found else None


def against_must(found: dict[str, Any], levels: dict[str, str]) -> list[dict[str, Any]]:
    """Points that are a must and that a sentence of the paper clearly speaks against."""
    return [p for p in found["points"] if _against(p) and p.get("holds") == "clear" and levels.get(_key(p), judge.MUST) == judge.MUST]


def weigh(found: dict[str, Any], levels: dict[str, str]) -> tuple[str, str | None, str]:
    """The suggestion, the reason to exclude, and in words why the reviewer has to look."""
    def name(p: dict[str, Any]) -> str:
        return str(p["text"] if p["kind"] != "part" else p["name"]).rstrip(".")

    def level(p: dict[str, Any]) -> str:
        return levels.get(_key(p), judge.MUST)

    points, opinion = found["points"], (found.get("opinion") or {}).get("verdict")
    if found["orders"]:
        return "uncertain", None, ""
    if not opinion:
        return "uncertain", None, "Murph gave no usable opinion about the whole paper."
    knock = against_must(found, levels)
    if opinion == "exclude":
        if not knock:
            seen = [p for p in points if _against(p) and p.get("place") == "picture" and level(p) == judge.MUST]
            if seen:
                return "uncertain", None, f"Murph's opinion is to exclude it, but what speaks against a must was read from a picture on page {seen[0]['page']}: {name(seen[0])}."
            return "uncertain", None, "Murph's opinion is to exclude it, but no clear sentence speaks against one of your musts."
        # Leaving out a paper by mistake cannot be seen later, so a second reading has to agree as well
        if not found.get("second", {}).get("agrees", True):
            return "uncertain", None, ""
        return "exclude", next((p["code"] for p in knock if p["kind"] == "exclude"), None), ""
    if knock:
        return "uncertain", None, f"Murph's opinion is {'to include it' if opinion == 'include' else 'unsure'}, but a sentence speaks against a must: {name(knock[0])}."
    if opinion == "unsure":
        return "uncertain", None, "Murph read the whole paper and is not sure."
    doubts = [p for p in points if _against(p) and (level(p) == judge.MUST or (level(p) == judge.IMPORTANT and p.get("holds") == "clear"))]
    if doubts:
        return "uncertain", None, f"Murph's opinion is to include it, but something speaks against this: {name(doubts[0])}."
    missing = [p for p in points if p["kind"] != "exclude" and p["answer"] == OPEN and level(p) == judge.MUST]
    if missing or not any(p["answer"] == FITS for p in points):
        return "uncertain", None, f"Murph's opinion is to include it, but it found no sentence for a must: {', '.join(name(p) for p in missing)}." if missing else "Murph found no sentence for any of your points."
    return "include", None, ""


def suggestion(found: dict[str, Any], levels: dict[str, str] | None = None) -> tuple[str, str | None]:
    return weigh(found, found.get("weights") or {} if levels is None else levels)[:2]


def get_weights(db: Database, request: Request, body: Any) -> Any:
    project = require_project(db, request.path_params["pid"])
    now = judge.levels(db, project)
    return [{k: c[k] for k in ("kind", "key", "name", "text")} | {"level": now[c["key"]], "usual": judge.usual(c)} for c in judge.criteria(project)]


def set_weight(db: Database, request: Request, body: Any) -> Any:
    """The AI need not read a full text again for this: the suggestion follows from the level at once."""
    pid = request.path_params["pid"]
    project, key, level = require_project(db, pid), body.get("key"), body.get("level")
    there = judge.criteria(project)
    if level not in judge.LEVELS or key not in {c["key"] for c in there}:
        raise ValueError("This criterion is not in the protocol any more. Reload the page.")
    now = judge.levels(db, project)
    if now[key] != level:
        now[key] = level
        db.append_audit_event(project_id=pid, entity_type=judge.LOG, entity_id=pid, action="changed", payload={"levels": {c["mark"]: now[c["key"]] for c in there}})
    return get_weights(db, request, None)


def saved(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """By study. Two reviewers decide without a suggestion in sight."""
    if db.double_screening(pid):
        return {}
    protocol, out = _Protocol(db, pid), {}
    levels = judge.levels(db, require_project(db, pid))
    newest = _corrections(db, pid, protocol)
    for e in db.list_audit_events(pid, entity_type=LOG):
        decision, reason, why = weigh(e.payload, levels)
        out[e.entity_id] = {
            "points": [{**p, "level": levels.get(_key(p), judge.MUST)} for p in e.payload["points"]], "opinion": e.payload.get("opinion"), "why": why, "orders": e.payload["orders"], "decision": decision, "reason": reason, "file": e.payload["file"],
            "old": bool(protocol.since(e.created_at)) or "opinion" not in e.payload, "second": e.payload.get("second"),
            "more": "tables" not in e.payload and decision == "uncertain",  # from before the tables and pictures were read on their own
            "again": len([c for c in newest if c["when"] > e.created_at]) >= WORTH,
        }
    return out


def _corrections(db: Database, pid: str, protocol: _Protocol) -> list[dict[str, Any]]:
    """Full texts that a person decided in another way than Murph suggested before, the newest first. Old rules teach nothing."""
    if db.double_screening(pid):
        return []
    histories: dict[str, list[Any]] = {}
    for e in db.list_screening_events(pid, stage=ScreeningStage.FULLTEXT):
        if e.study_id and e.source_type != ScreeningEventSource.AI_PROPOSAL:
            histories.setdefault(e.study_id, []).append(e)
    checks: dict[str, list[Any]] = {}
    for c in db.list_audit_events(pid, entity_type=LOG):
        checks.setdefault(c.entity_id, []).append(c)
    found = []
    for study_id, history in histories.items():
        state = derive_screening_state(history)
        human = state.adjudication_event or (list(state.human_events_by_reviewer.values()) or [None])[-1]
        if not human or state.has_disagreement or human.decision == ScreeningVerdict.UNCERTAIN or protocol.since_version(human.protocol_version_id, human.created_at):
            continue
        before = [c for c in checks.get(study_id, []) if c.created_at <= human.created_at]
        if before and suggestion(before[-1].payload, judge.levels(db, require_project(db, pid), human.created_at))[0] != human.decision.value:
            found.append({"study": study_id, "human": human, "points": before[-1].payload["points"], "when": human.created_at})
    return sorted(found, key=lambda f: f["when"], reverse=True)


def examples(db: Database, pid: str) -> str:
    """Those corrections for the AI: the sentences it had found, and what the reviewer decided."""
    titles = {s.study_id: s.title or "" for s in db.list_canonical_studies(pid)}
    rules = {c.code: c.description for c in require_project(db, pid).criteria.exclusion}
    taken: dict[str, list[str]] = {"include": [], "exclude": []}
    for c in _corrections(db, pid, _Protocol(db, pid)):
        human, lines = c["human"], taken[c["human"].decision.value]
        seen = [f"{p['name']} ({p['text']}): {p['answer']}, “{p['quote']}”" for p in c["points"] if p["quote"]]
        if len(lines) == SHOWN or planted_orders(f"{titles.get(c['study'], '')}\n" + "\n".join(seen)):
            continue
        why = ". ".join(x.rstrip(".") for x in (rules.get(human.rule_code or "", ""), "" if human.rationale == "Second look" else " ".join((human.rationale or "").split())[:200]) if x)
        lines.append(_no_headings(f"- {titles.get(c['study'], '')}\n  The AI had found: {'; '.join(seen)[:600] or 'no sentence'}\n  The reviewer's decision: {human.decision.value}{f'. {why}' if why else ''}"))
    both = [*taken["include"], *taken["exclude"]]
    if not both:
        return ""
    return "\n".join(["", "EARLIER DECISIONS of the reviewer on other papers, where an AI had judged differently. They show how the reviewer understands the points. Never quote from them.", *both, ""])


def _waiting(db: Database, pid: str) -> list[Any]:
    """Papers with a PDF and no decision, which were not looked at with the rules and the PDF of today."""
    done = saved(db, pid)
    return [
        i for i in list_fulltext_items(db, pid)
        if i.report and resolve_pdf_path(db, i.report) and i.state.effective_decision is None and not i.state.has_disagreement
        and (not (d := done.get(i.study.study_id)) or d["old"] or d["again"] or d["more"] or d["file"] != i.report.pdf_path)
    ]


def start(db: Database, request: Request, body: Any) -> Any:
    """One paper, or without `id` all that wait."""
    from meta_engine.web import autopilot

    pid, consent, wanted = request.path_params["pid"], body.get("consent") is True, body.get("id")
    project = require_project(db, pid)
    if db.double_screening(pid):
        raise ValueError("Two people judge independently in this project, so there is no suggestion that could sway them.")
    if wanted:
        items = [i for i in list_fulltext_items(db, pid) if i.study.study_id == wanted and i.report and resolve_pdf_path(db, i.report)]
        if not items:
            raise NotFound("Add the PDF of this paper first.")
    else:
        items = _waiting(db, pid)
        if not items:
            raise ValueError("There is no paper left to check.")
    if not _points(project):
        raise ValueError("Write down in the protocol what you include and exclude first.")
    settings = autopilot._require_ai(consent)
    papers = [(i.study.study_id, i.report.report_id) for i in items]  # type: ignore[union-attr]

    def work(own: Database, job: Any) -> None:
        wrong = 0
        for n, (study_id, report_id) in enumerate(papers):
            job.show("Checking your criteria in the full text", n, len(papers))
            report = own.get_report(report_id)
            path = resolve_pdf_path(own, report) if report else None
            if not report or not path:
                continue
            job.open_paper(study_id, 1)
            try:
                doc = autopilot.read_with_scans(str(path), job)
                if not any(p.markdown.strip() for p in doc.pages):
                    raise ValueError("This PDF is a scan and no text could be read from it.")
                job.show("Reading the pictures of the paper", n, len(papers))
                doc = with_pictures(doc, str(path), job)
                job.show("Checking your criteria in the full text", n, len(papers))
                found = look(doc, require_project(own, pid), lambda prompt, schema: autopilot._ai_call(settings, consent, prompt, schema, job), twice=settings.screen_twice, examples=examples(own, pid), levels=judge.levels(own, require_project(own, pid)))
                own.append_audit_event(
                    project_id=pid, entity_type=LOG, entity_id=study_id, action="checked", payload={**found, "file": report.pdf_path, "made_by": prompts.made_by(settings, "criteria_opinion", "criteria_check", "criteria_tables", "criteria_proof", *(["criteria_second"] if "second" in found else []))},
                )
                wrong = 0
            except ValueError as exc:  # one odd paper must not stop the others, but a broken connection does
                wrong += 1
                job.failed[report_id] = str(exc)[:300]
                if wrong == 2 or len(papers) == 1:
                    raise
        job.show("Checking your criteria in the full text", len(papers), len(papers))

    autopilot._start(db, pid, "criteria", work)
    return {"started": True}
