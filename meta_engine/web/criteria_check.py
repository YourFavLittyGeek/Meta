"""At the full text: what the paper says about each criterion of the protocol, with the sentence and its page.

It is kept beside the project and decides nothing. An answer without a sentence that really stands in the paper counts as open, and
what the answers add up to follows from fixed rules, not from the AI.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel
from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.core.db import Database
from meta_engine.core.models import Project, ScreeningEventSource, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline.extractor import _without_references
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
SHOWN, WORTH = 3, 3  # examples of each kind, and how many new corrections make another look worth it


class _Second(BaseModel):
    reason: str = ""  # before the verdict, so that it follows from it
    verdict: Literal["keep", "unsure", "exclude"]


def _points(project: Project) -> list[dict[str, str]]:
    parts = [{"kind": "part", "name": name, "text": value, "code": ""} for name, value in project.pico.elements() if value]
    return [
        *parts,
        *({"kind": "include", "name": "Include", "text": c.description, "code": c.code} for c in project.criteria.inclusion),
        *({"kind": "exclude", "name": "Exclude", "text": c.description, "code": c.code} for c in project.criteria.exclusion),
    ]


def look(doc: ParsedDocument, project: Project, ask: Any, *, twice: bool = False, examples: str = "") -> dict[str, Any]:
    points = _points(project)
    if not points:
        raise ValueError("Write down in the protocol what you include and exclude first.")
    lines = []
    for n, p in enumerate(points, 1):
        what = {"part": f"The review is about this {p['name'].lower()}: {p['text']}", "include": f"Needed for inclusion: {p['text']}", "exclude": f"Reason to exclude: {p['text']}"}[p["kind"]]
        lines.append(f"{n}. {what} [{' / '.join((APPLIES, CLEAR, OPEN) if p['kind'] == 'exclude' else (FITS, NOT, OPEN))}]")
    paper = _without_references(doc)
    answers = ask(prompts.text("criteria_check", title=project.title, paper=paper.full_markdown(), paper_ends=PAPER_ENDS, examples=examples, points="\n".join(lines)), _Answers).answers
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
    result: dict[str, Any] = {"points": found, "orders": bool(planted_orders(doc.full_markdown()))}
    if twice and suggestion(result)[0] == "exclude":
        against = "\n".join(f"- {p['name']}: {p['text']} [{p['answer']}] “{p['quote']}” (page {p['page']})" for p in found if p["answer"] in (APPLIES, NOT))
        try:
            second = ask(prompts.text("criteria_second", title=project.title, paper=paper.full_markdown(), paper_ends=PAPER_ENDS, against=against), _Second)
            result["second"] = {"agrees": second.verdict == "exclude", "reason": " ".join(second.reason.split())[:400]}
        except ValueError as exc:
            if not isinstance(exc.__cause__, ValueError):  # the connection, not the answer
                raise
            result["second"] = {"agrees": False, "reason": ""}
    return result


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
        # Leaving out a paper by mistake cannot be seen later, so both readings have to agree
        return ("exclude", reason) if found.get("second", {}).get("agrees", True) else ("uncertain", None)
    return ("include", None) if needed and all(p["answer"] == FITS for p in needed) else ("uncertain", None)


def saved(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """By study. Two reviewers decide without a suggestion in sight."""
    if db.double_screening(pid):
        return {}
    protocol, out = _Protocol(db, pid), {}
    newest = _corrections(db, pid, protocol)
    for e in db.list_audit_events(pid, entity_type=LOG):
        decision, reason = suggestion(e.payload)
        out[e.entity_id] = {
            "points": e.payload["points"], "orders": e.payload["orders"], "decision": decision, "reason": reason, "file": e.payload["file"],
            "old": bool(protocol.since(e.created_at)), "second": e.payload.get("second"),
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
        if before and suggestion(before[-1].payload)[0] != human.decision.value:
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
        and (not (d := done.get(i.study.study_id)) or d["old"] or d["again"] or d["file"] != i.report.pdf_path)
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
                found = look(doc, require_project(own, pid), lambda prompt, schema: autopilot._ai_call(settings, consent, prompt, schema, job), twice=settings.screen_twice, examples=examples(own, pid))
                own.append_audit_event(
                    project_id=pid, entity_type=LOG, entity_id=study_id, action="checked", payload={**found, "file": report.pdf_path, "made_by": prompts.made_by(settings, "criteria_check", *(["criteria_second"] if "second" in found else []))},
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
