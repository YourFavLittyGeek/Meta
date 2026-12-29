"""Full-text retrieval, PDF storage, and decisions that can be corrected later."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    Report,
    RetrievalStatus,
    ScreeningEventSource,
    ScreeningStage,
    ScreeningVerdict,
    StudyStatus,
)
from meta_engine.pipeline.deduplicator import ensure_report_for_study
from meta_engine.pipeline.pdf_parser import inspect_pdf
from meta_engine.pipeline.screener import (
    _status_for_verdict,
    DerivedScreeningState,
    ScreeningState,
    derive_screening_state,
    submit_adjudication,
    submit_human_screening_decision,
)
from meta_engine.pipeline.trials import note_paper

_SELECTED_STATUSES = {StudyStatus.NEEDS_FULLTEXT, StudyStatus.INCLUDED, StudyStatus.EXCLUDED_FULLTEXT}
_UNREADABLE_KINDS = {"corrupt", "encrypted", "failed"}


@dataclass
class FullTextItem:
    study: CanonicalStudy
    report: Report | None
    state: DerivedScreeningState

    @property
    def retrieval(self) -> RetrievalStatus:
        return self.report.retrieval_status if self.report else RetrievalStatus.NOT_SOUGHT


def list_fulltext_items(db: Database, project_id: str) -> list[FullTextItem]:
    """Studies that passed abstract screening, with their retrieval and full-text state."""
    reports = db.map_study_reports(project_id)
    events: dict[tuple[str, ScreeningStage], list] = {}
    for ev in db.list_screening_events(project_id):
        if ev.study_id:
            events.setdefault((ev.study_id, ev.stage), []).append(ev)
    items: list[FullTextItem] = []
    for study in db.list_canonical_studies(project_id):
        abstract = derive_screening_state(events.get((study.study_id, ScreeningStage.ABSTRACT), []))
        human_uncertain = (
            abstract.state == ScreeningState.UNCERTAIN
            and bool(abstract.human_events_by_reviewer)
            and not abstract.has_disagreement
        )
        fulltext_events = events.get((study.study_id, ScreeningStage.FULLTEXT), [])
        # An AI proposal also sets the study's status, but only a person can select a study
        only_ai = abstract.ai_event is not None and not (
            abstract.human_events_by_reviewer or abstract.adjudication_event or fulltext_events
        )
        fulltext = derive_screening_state(fulltext_events)
        # Older versions marked a full-text disagreement as unsure, which took the paper off this list
        split = fulltext.has_disagreement and study.status == StudyStatus.UNCERTAIN and not abstract.has_disagreement
        if (study.status in _SELECTED_STATUSES and not only_ai) or human_uncertain or split:
            items.append(FullTextItem(study, reports.get(study.study_id), fulltext))
    return items


def _require_item(db: Database, project_id: str, study_id: str) -> FullTextItem:
    for item in list_fulltext_items(db, project_id):
        if item.study.study_id == study_id:
            return item
    raise ValueError("This study has not passed abstract screening, so it has no full-text stage yet.")


def resolve_pdf_path(db: Database, report: Report) -> Path | None:
    """Absolute path of a stored PDF. Paths are saved relative to the database folder so it can be moved."""
    if not report.pdf_path:
        return None
    path = Path(report.pdf_path)
    full = path if path.is_absolute() else db.db_path.resolve().parent / path
    return full if full.is_file() else None


def store_report_pdf(db: Database, report_id: str, content: bytes, *, reviewer_id: str | None = None) -> Report:
    """Save a readable PDF next to the database and mark the report as retrieved."""
    report = db.get_report(report_id)
    if report is None:
        raise ValueError(f"Report '{report_id}' not found.")
    if db.is_memory:
        raise ValueError("PDFs cannot be stored with an in-memory database.")
    # The content hash in the name means a replacement never overwrites the earlier file
    relative = Path("pdfs") / report.project_id / f"{report_id[:12]}-{hashlib.sha256(content).hexdigest()[:12]}.pdf"
    target = db.db_path.resolve().parent / relative
    existed = target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not existed:
        target.write_bytes(content)
    info = inspect_pdf(target)
    if info["kind"] in _UNREADABLE_KINDS:
        if not existed:
            target.unlink()
        raise ValueError(f"This PDF could not be read ({info['kind']}): {'; '.join(info.get('errors', []))}")
    report = db.update_report_retrieval_status(
        report_id, RetrievalStatus.RETRIEVED, reason="", pdf_path=relative.as_posix(), actor_reviewer_id=reviewer_id
    )
    note_paper(db, report, target)
    return report


def add_study_pdf(db: Database, project_id: str, study_id: str, content: bytes, *, reviewer_id: str | None = None) -> Report:
    _require_item(db, project_id, study_id)
    return store_report_pdf(db, ensure_report_for_study(db, project_id, study_id).report_id, content, reviewer_id=reviewer_id)


def keep_pdf(db: Database, project_id: str, study_id: str, content: bytes) -> Report:
    """Store the PDF of any paper of a project, also before it is screened. It decides nothing about the paper."""
    study = db.get_canonical_study(study_id)
    if study is None or study.project_id != project_id:
        raise ValueError("This paper is not in the project.")
    with db.transaction():  # an unreadable PDF must not leave a report behind
        return store_report_pdf(db, ensure_report_for_study(db, project_id, study_id).report_id, content)


def add_standalone_pdf(db: Database, project_id: str, title: str, content: bytes) -> Report:
    """Add a paper for extraction-only work, outside the search and PRISMA flow."""
    with db.transaction():  # an unreadable PDF must not leave an empty paper behind
        report = db.create_report(Report(project_id=project_id, title=title.strip() or "Untitled"))
        return store_report_pdf(db, report.report_id, content)


def record_retrieval(
    db: Database,
    project_id: str,
    study_id: str,
    status: RetrievalStatus,
    *,
    reason: str = "",
    reviewer_id: str | None = None,
) -> Report:
    """Record whether a full text was obtained. Not obtaining it needs a reason (PRISMA 2020)."""
    item = _require_item(db, project_id, study_id)
    if status == RetrievalStatus.NOT_RETRIEVED:
        if not reason.strip():
            raise ValueError("Give a reason why the full text could not be retrieved.")
        if item.state.human_events_by_reviewer or item.state.adjudication_event:
            raise ValueError("This study already has a full-text decision, so it cannot be marked as not retrieved.")
    report = ensure_report_for_study(db, project_id, study_id)
    return db.update_report_retrieval_status(report.report_id, status, reason=reason.strip(), actor_reviewer_id=reviewer_id)


def decide(
    db: Database,
    project_id: str,
    reviewer_id: str,
    stage: ScreeningStage,
    decision: ScreeningVerdict,
    study_id: str,
    *,
    rule_code: str | None = None,
    rationale: str | None = None,
) -> DerivedScreeningState:
    """Record a decision, or correct the reviewer's own earlier one (both stay in the history)."""
    if stage == ScreeningStage.FULLTEXT:
        item = _require_item(db, project_id, study_id)
        if item.retrieval != RetrievalStatus.RETRIEVED:
            raise ValueError("Add the PDF, or mark the full text as retrieved, before deciding.")
    mine = [
        ev
        for ev in db.list_screening_events(project_id, stage=stage, study_id=study_id, include_waiting=True)
        if ev.source_type == ScreeningEventSource.HUMAN_DECISION and ev.reviewer_id == reviewer_id
    ]
    _, state = submit_human_screening_decision(
        db, project_id, reviewer_id, stage, decision,
        study_id=study_id, rule_code=rule_code, rationale=rationale,
        supersedes_event_id=mine[-1].event_id if mine else None,
    )
    _keep_fulltext(db, project_id, study_id, stage, state)
    return state


def _keep_fulltext(db: Database, project_id: str, study_id: str, stage: ScreeningStage, state: DerivedScreeningState) -> None:
    if stage == ScreeningStage.ABSTRACT and state.effective_decision == ScreeningVerdict.INCLUDE:
        # Re-confirming the abstract must not undo a finished full-text decision
        fulltext = derive_screening_state(
            db.list_screening_events(project_id, stage=ScreeningStage.FULLTEXT, study_id=study_id)
        )
        if fulltext.effective_decision == ScreeningVerdict.INCLUDE:
            db.update_study_status(study_id, StudyStatus.INCLUDED)
        elif fulltext.effective_decision == ScreeningVerdict.EXCLUDE:
            db.update_study_status(study_id, StudyStatus.EXCLUDED_FULLTEXT)


def bring_up_to_date(db: Database, project_id: str, study_ids: list[str]) -> int:
    """Set the place of these papers in the review from their decisions, after decisions came in from another computer. Returns the open disagreements."""
    open_ones = 0
    for study_id in study_ids:
        study = db.get_canonical_study(study_id)
        if study is None or study.project_id != project_id or study.status == StudyStatus.MERGED_DUPLICATE:
            continue
        for stage in (ScreeningStage.ABSTRACT, ScreeningStage.FULLTEXT):
            state = derive_screening_state(db.list_screening_events(project_id, stage=stage, study_id=study_id))
            if state.has_disagreement:
                open_ones += 1
                db.update_study_status(study_id, StudyStatus.UNCERTAIN if stage == ScreeningStage.ABSTRACT else StudyStatus.NEEDS_FULLTEXT)
                break
            last = state.adjudication_event or next(reversed(list(state.human_events_by_reviewer.values())), None)
            if last is not None and state.effective_decision is not None:
                db.set_human_decision(study_id=study_id, project_id=project_id, stage=stage, human_decision=state.effective_decision, human_rule_code=state.effective_rule_code, human_notes=last.rationale)
                db.update_study_status(study_id, _status_for_verdict(state.effective_decision, stage))
            if stage == ScreeningStage.ABSTRACT and state.effective_decision not in (None, ScreeningVerdict.INCLUDE):
                break
    return open_ones


def settle(
    db: Database,
    project_id: str,
    reviewer_id: str,
    stage: ScreeningStage,
    decision: ScreeningVerdict,
    study_id: str,
    *,
    rule_code: str | None = None,
    rationale: str | None = None,
) -> DerivedScreeningState:
    """End a disagreement. The decisions of both reviewers stay in the history."""
    if decision == ScreeningVerdict.UNCERTAIN:
        raise ValueError("Choose include or exclude, so that the disagreement ends.")
    if stage == ScreeningStage.FULLTEXT:
        _require_item(db, project_id, study_id)
    now = derive_screening_state(db.list_screening_events(project_id, stage=stage, study_id=study_id))
    if not now.has_disagreement and now.adjudication_event is None:
        raise ValueError("The reviewers agree on this paper now. Reload the page.")
    _, state = submit_adjudication(
        db, project_id, reviewer_id, stage, decision, study_id=study_id, rule_code=rule_code, rationale=rationale, any_reviewer=True,
    )
    _keep_fulltext(db, project_id, study_id, stage, state)
    return state
