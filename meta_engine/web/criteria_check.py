"""At the full text: what the paper says about each criterion of the protocol, with the sentence and its page.

It is kept beside the project and decides nothing. An answer without a sentence that really stands in the paper counts as open, and
what the answers add up to follows from fixed rules, not from the AI.
"""

from __future__ import annotations

from typing import Any

from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.core.db import Database
from meta_engine.core.models import Project
from meta_engine.pipeline.extractor import _without_references
from meta_engine.pipeline.fulltext import list_fulltext_items, resolve_pdf_path
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.pipeline.planted import planted_orders
from meta_engine.pipeline.screener import PAPER_ENDS
from meta_engine.web.common import NotFound, require_project
from meta_engine.web.dependencies import _Protocol
from meta_engine.web.drafts import _Answers, _find

LOG = "criteria_check"
FITS, NOT, APPLIES, OPEN = "fits", "does not fit", "applies", "not reported"
CLEAR = "does not apply"


def _points(project: Project) -> list[dict[str, str]]:
    parts = [{"kind": "part", "name": name, "text": value, "code": ""} for name, value in project.pico.elements() if value]
    return [
        *parts,
        *({"kind": "include", "name": "Include", "text": c.description, "code": c.code} for c in project.criteria.inclusion),
        *({"kind": "exclude", "name": "Exclude", "text": c.description, "code": c.code} for c in project.criteria.exclusion),
    ]


def look(doc: ParsedDocument, project: Project, ask: Any) -> dict[str, Any]:
    points = _points(project)
    if not points:
        raise ValueError("Write down in the protocol what you include and exclude first.")
    lines = []
    for n, p in enumerate(points, 1):
        what = {"part": f"The review is about this {p['name'].lower()}: {p['text']}", "include": f"Needed for inclusion: {p['text']}", "exclude": f"Reason to exclude: {p['text']}"}[p["kind"]]
        lines.append(f"{n}. {what} [{' / '.join((APPLIES, CLEAR, OPEN) if p['kind'] == 'exclude' else (FITS, NOT, OPEN))}]")
    paper = _without_references(doc)
    answers = ask(prompts.text("criteria_check", title=project.title, paper=paper.full_markdown(), paper_ends=PAPER_ENDS, points="\n".join(lines)), _Answers).answers
    by_number: dict[str, Any] = {}
    for a in answers:
        by_number.setdefault(a.question.strip().rstrip("."), a)
    found = []
    for n, p in enumerate(points, 1):
        a = by_number.get(str(n))
        said = a.answer.strip().lower() if a else OPEN
        proof = _find(doc, a) if a else None
        if said not in ((APPLIES, CLEAR) if p["kind"] == "exclude" else (FITS, NOT)) or not proof:
            said = OPEN  # also for a reason that is said not to apply: without a sentence nobody can check it
        found.append({**p, "answer": said, **(proof if proof and said != OPEN else {"quote": None, "page": None})})
    return {"points": found, "orders": bool(planted_orders(doc.full_markdown()))}


def suggestion(found: dict[str, Any]) -> tuple[str, str | None]:
    """What the answers add up to, and the reason to exclude."""
    points = found["points"]
    reason = next((p["code"] for p in points if p["answer"] == APPLIES), None)
    needed = [p for p in points if p["kind"] != "exclude"]
    outcome = [p for p in needed if p["kind"] == "part" and p["name"].lower().startswith("outcome")]
    if found["orders"]:
        return "uncertain", None
    # A missing outcome alone is no reason to exclude a paper: it may have been measured and not reported
    if reason or any(p["answer"] == NOT for p in needed if p not in outcome):
        return "exclude", reason
    return ("include", None) if needed and all(p["answer"] == FITS for p in needed) else ("uncertain", None)


def saved(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """By study. Two reviewers decide without a suggestion in sight."""
    if db.double_screening(pid):
        return {}
    protocol, out = _Protocol(db, pid), {}
    for e in db.list_audit_events(pid, entity_type=LOG):
        decision, reason = suggestion(e.payload)
        out[e.entity_id] = {
            "points": e.payload["points"], "orders": e.payload["orders"], "decision": decision, "reason": reason, "file": e.payload["file"],
            "old": bool(protocol.since(e.created_at)),
        }
    return out


def _waiting(db: Database, pid: str) -> list[Any]:
    """Papers with a PDF and no decision, which were not looked at with the rules and the PDF of today."""
    done = saved(db, pid)
    return [
        i for i in list_fulltext_items(db, pid)
        if i.report and resolve_pdf_path(db, i.report) and i.state.effective_decision is None and not i.state.has_disagreement
        and (not (d := done.get(i.study.study_id)) or d["old"] or d["file"] != i.report.pdf_path)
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
                job.show("Checking your criteria in the full text", n, len(papers))
                found = look(doc, require_project(own, pid), lambda prompt, schema: autopilot._ai_call(settings, consent, prompt, schema, job))
                own.append_audit_event(
                    project_id=pid, entity_type=LOG, entity_id=study_id, action="checked", payload={**found, "file": report.pdf_path, "made_by": prompts.made_by(settings, "criteria_check")},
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
