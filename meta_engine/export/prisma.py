"""PRISMA 2020 event-based accounting engine, reconciliation, JSON & dynamic SVG export.

Distinguishes Records, Reports, and Studies strictly:
- Uses actual deduplication events (never invents duplicate counts).
- Never counts PENDING_SCREEN or AI-only proposals as completed abstract screening.
- Never infers retrieval success from pdf_path; uses reports.retrieval_status.
- Never counts unretrieved reports as assessed for eligibility.
- Counts unique included studies separately from reports of included studies.
- Renders dynamic SVG without hardcoded truncation limits and writes files atomically.
"""

from __future__ import annotations

import html
import os
import tempfile
import textwrap
from collections import Counter
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from meta_engine.core.db import Database
from meta_engine.core.models import (
    REGISTERS,
    RawRecord,
    RetrievalStatus,
    ScreeningEvent,
    ScreeningStage,
    ScreeningVerdict,
    SearchMethod,
    SearchRunStatus,
    SOURCE_NAMES,
)
from meta_engine.pipeline import trials
from meta_engine.pipeline.screener import ScreeningState, derive_screening_state

CITED = "citation_searching"
_COMPLETED_INCLUDE_STATES = {ScreeningState.HUMAN_INCLUDE, ScreeningState.ADJUDICATED_INCLUDE}
_COMPLETED_EXCLUDE_STATES = {ScreeningState.HUMAN_EXCLUDE, ScreeningState.ADJUDICATED_EXCLUDE}
_COMPLETED_STATES = _COMPLETED_INCLUDE_STATES | _COMPLETED_EXCLUDE_STATES


class PRISMAFlowCounts(BaseModel):
    """Mathematically and scientifically reconciled PRISMA 2020 flow counts."""

    project_id: str
    entity_mode: Literal["separated", "legacy_canonical"] = "separated"
    flow_status: Literal["complete_reconciled", "incomplete_consistent", "contradictory"] = "complete_reconciled"

    # Identification
    identified_total: int = 0
    identified_per_db: dict[str, int] = Field(default_factory=dict)
    records_imported: int = 0
    duplicates_removed: int = 0
    removed_before_screening_other: int = 0
    records_remaining_for_screening: int = 0
    incomplete_search_runs: int = 0

    # Screening (Title & Abstract)
    screened: int = 0
    pending_abstract: int = 0
    ai_only_abstract: int = 0
    excluded_abstract: int = 0
    selected_for_retrieval: int = 0

    # Retrieval (Report level)
    reports_sought: int = 0
    reports_retrieved: int = 0
    reports_not_retrieved: int = 0
    reports_pending_retrieval: int = 0
    not_retrieved_by_reason: dict[str, int] = Field(default_factory=dict)

    # Eligibility (Full-Text Assessment)
    fulltext_assessed: int = 0
    pending_fulltext: int = 0
    excluded_fulltext: int = 0
    excluded_fulltext_by_reason: dict[str, int] = Field(default_factory=dict)
    reason_names: dict[str, str] = Field(default_factory=dict)  # what each code in the protocol stands for

    # Inclusion (Unique Studies vs. Reports)
    included_final: int = 0  # Unique studies included in the review
    reports_of_included_studies: int = 0  # Associated included reports

    # Reconciliation & Diagnostics
    reconciles: bool = True
    is_complete: bool = True
    reconciliation_errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _atomic_write_text(path: str | Path, content: str, *, encoding: str = "utf-8") -> Path:
    """Atomically write text via temp file + fsync + os.replace."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            dir=out.parent,
            prefix=f".{out.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, out)
        return out
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise


def _check_search_completeness(db: Database, project_id: str) -> tuple[int, list[str]]:
    runs = db.list_search_runs(project_id)
    if not runs:
        return 0, ["No search runs recorded yet."]
    incomplete = 0
    warnings: list[str] = []
    for run in runs:
        if run.status in (SearchRunStatus.PARTIAL, SearchRunStatus.FAILED, SearchRunStatus.RUNNING) or run.is_partial is True:
            incomplete += 1
            warnings.append(
                f"Search run '{run.run_id}' ({run.source_db.value}) is incomplete (status={run.status.value})."
            )
    return incomplete, warnings


def _sources(db: Database, project_id: str, records: list[RawRecord]) -> dict[str, int]:
    """Records by where they were found. What came through citations is no result of a database, even though OpenAlex told about it."""
    cited = {r.run_id for r in db.list_search_runs(project_id) if r.method == SearchMethod.CITATIONS}
    return dict(sorted(Counter(CITED if r.run_id in cited else r.source_db.value for r in records).items()))


def _source_lines(found: dict[str, int]) -> list[str]:
    """In the groups of PRISMA 2020. The total of a group is given only where there is more than one group."""
    groups = [("Databases and files", [k for k in found if k not in REGISTERS and k != CITED]), ("Registers", [k for k in found if k in REGISTERS]), ("Citation searching", [CITED] if CITED in found else [])]
    groups = [(name, keys) for name, keys in groups if keys]
    lines: list[str] = []
    for name, keys in groups:
        if len(groups) > 1 or name != "Databases and files":
            lines.append(f"{name}: n = {sum(found[k] for k in keys)}")
        if keys != [CITED]:
            lines += [f"{'· ' if len(groups) > 1 else ''}{SOURCE_NAMES.get(k, k)}: n = {found[k]}" for k in keys]
    return lines


def _compute_separated_counts(db: Database, project_id: str) -> PRISMAFlowCounts:
    """Event-based PRISMA 2020 accounting over raw_records -> reports -> studies."""
    raw_records = db.list_raw_records(project_id)
    reports = db.list_reports(project_id)
    errors: list[str] = []
    warnings: list[str] = []

    incomplete_runs, run_warnings = _check_search_completeness(db, project_id)
    warnings.extend(run_warnings)

    identified_per_db = _sources(db, project_id, raw_records)
    identified_total = len(raw_records)
    records_imported = len(raw_records)

    # Actual deduplication links only (never infer duplicates from missing history)
    link_rows = db.conn.execute(
        "SELECT raw_id, report_id, match_method FROM record_report_links WHERE project_id = ? AND is_active = 1",
        (project_id,),
    ).fetchall()
    if link_rows:
        duplicates_removed = sum(1 for row in link_rows if row["match_method"] != "primary")
    else:
        dedup_log = db.list_dedup_log(project_id)
        if dedup_log:
            duplicates_removed = sum(1 for e in dedup_log if e.match_method != "primary")
        else:
            duplicates_removed = 0
            if identified_total > 0 and len(reports) < identified_total:
                warnings.append(
                    "Missing deduplication history: raw_records exceed reports with no record_report_links or dedup_log."
                )

    removed_other = 0
    records_remaining = len(reports)

    # Screening events grouped by (report_id, stage)
    abs_events_by_rep: dict[str, list[ScreeningEvent]] = {}
    ft_events_by_rep: dict[str, list[ScreeningEvent]] = {}
    for ev in db.list_screening_events(project_id):
        if not ev.report_id:
            continue
        if ev.stage == ScreeningStage.ABSTRACT:
            abs_events_by_rep.setdefault(ev.report_id, []).append(ev)
        else:
            ft_events_by_rep.setdefault(ev.report_id, []).append(ev)

    screened = 0
    pending_abstract = 0
    ai_only_abstract = 0
    excluded_abstract = 0
    selected_report_ids: list[str] = []

    for rep in reports:
        derived = derive_screening_state(abs_events_by_rep.get(rep.report_id, []))
        if derived.state in _COMPLETED_EXCLUDE_STATES:
            screened += 1
            excluded_abstract += 1
        elif derived.state in _COMPLETED_INCLUDE_STATES:
            screened += 1
            selected_report_ids.append(rep.report_id)
        elif (
            derived.state == ScreeningState.UNCERTAIN
            and derived.human_events_by_reviewer
            and not derived.has_disagreement
        ):
            # High-recall PRISMA 2020: explicit human 'uncertain' advances to full-text retrieval
            screened += 1
            selected_report_ids.append(rep.report_id)
        else:
            # Pending, AI-only, disagreement, or adjudication_pending
            pending_abstract += 1
            if derived.ai_event is not None and not derived.human_events_by_reviewer and derived.adjudication_event is None:
                ai_only_abstract += 1

    selected_for_retrieval = len(selected_report_ids)
    reports_sought = selected_for_retrieval

    # Retrieval stage: strictly from reports.retrieval_status (NEVER infer from pdf_path)
    report_map = {r.report_id: r for r in reports}
    reports_retrieved = 0
    reports_not_retrieved = 0
    reports_pending_retrieval = 0
    not_retrieved_reasons: Counter[str] = Counter()
    retrieved_ids: list[str] = []

    for rid in selected_report_ids:
        rep = report_map[rid]
        if rep.retrieval_status == RetrievalStatus.RETRIEVED:
            reports_retrieved += 1
            retrieved_ids.append(rid)
        elif rep.retrieval_status == RetrievalStatus.NOT_RETRIEVED:
            reports_not_retrieved += 1
            reason = (rep.retrieval_reason or "").strip() or "UNSPECIFIED"
            if reason == "UNSPECIFIED":
                warnings.append(f"Report '{rid}' marked not_retrieved without retrieval_reason.")
            not_retrieved_reasons[reason] += 1
            if ft_events_by_rep.get(rid):
                ft_state = derive_screening_state(ft_events_by_rep[rid])
                if ft_state.state in _COMPLETED_STATES:
                    errors.append(
                        f"Contradictory data: unretrieved report '{rid}' has a completed full-text decision."
                    )
        else:
            reports_pending_retrieval += 1
            if rep.pdf_path:
                warnings.append(
                    f"Report '{rid}' has pdf_path set without retrieval_status='retrieved'."
                )
            if ft_events_by_rep.get(rid):
                ft_state = derive_screening_state(ft_events_by_rep[rid])
                if ft_state.state in _COMPLETED_STATES:
                    errors.append(
                        f"Contradictory data: unretrieved report '{rid}' has a completed full-text decision."
                    )

    # Contradiction check: any report NOT in retrieved_ids having a completed full-text decision
    retrieved_set = set(retrieved_ids)
    for rid, ft_evs in ft_events_by_rep.items():
        if rid in retrieved_set or rid in selected_report_ids:
            continue
        if derive_screening_state(ft_evs).state in _COMPLETED_STATES:
            errors.append(
                f"Contradictory data: report '{rid}' has a completed full-text decision without passing abstract screening."
            )

    # Eligibility (Full-Text Assessment): ONLY retrieved reports
    excluded_reasons: Counter[str] = Counter()
    excluded_fulltext = 0
    pending_fulltext = 0
    included_report_ids: list[str] = []

    for rid in retrieved_ids:
        derived_ft = derive_screening_state(ft_events_by_rep.get(rid, []))
        if derived_ft.state in _COMPLETED_EXCLUDE_STATES:
            excluded_fulltext += 1
            reason = (derived_ft.effective_rule_code or "").strip() or "UNSPECIFIED"
            if reason == "UNSPECIFIED":
                warnings.append(f"Full-text excluded report '{rid}' is missing an exclusion rule_code.")
            excluded_reasons[reason] += 1
        elif derived_ft.state in _COMPLETED_INCLUDE_STATES:
            included_report_ids.append(rid)
        else:
            pending_fulltext += 1

    reports_of_included_studies = len(included_report_ids)
    fulltext_assessed = excluded_fulltext + reports_of_included_studies

    # Inclusion: unique studies linked to included reports
    included_study_ids: set[str] = set()
    for rid in included_report_ids:
        studies_for_rep = db.get_studies_for_report(rid, active_only=True)
        if not studies_for_rep:
            warnings.append(f"Included report '{rid}' has no active report_study_links entry.")
        for st in studies_for_rep:
            included_study_ids.add(st.study_id)
    included_final = len(included_study_ids)

    # Reconciliation checks (explicit scientific identities)
    if identified_total != sum(identified_per_db.values()):
        errors.append("identified_total != sum(identified_per_db)")
    if identified_total - duplicates_removed - removed_other != records_remaining:
        errors.append(
            f"identified_total ({identified_total}) - duplicates_removed ({duplicates_removed}) "
            f"- removed_other ({removed_other}) != records_remaining_for_screening ({records_remaining})"
        )
    if screened + pending_abstract != records_remaining:
        errors.append(
            f"screened ({screened}) + pending_abstract ({pending_abstract}) "
            f"!= records_remaining_for_screening ({records_remaining})"
        )
    if excluded_abstract + selected_for_retrieval != screened:
        errors.append(
            f"excluded_abstract ({excluded_abstract}) + selected_for_retrieval ({selected_for_retrieval}) "
            f"!= screened ({screened})"
        )
    if reports_retrieved + reports_not_retrieved + reports_pending_retrieval != reports_sought:
        errors.append(
            f"reports_retrieved ({reports_retrieved}) + reports_not_retrieved ({reports_not_retrieved}) "
            f"+ reports_pending_retrieval ({reports_pending_retrieval}) != reports_sought ({reports_sought})"
        )
    if fulltext_assessed + pending_fulltext != reports_retrieved:
        errors.append(
            f"fulltext_assessed ({fulltext_assessed}) + pending_fulltext ({pending_fulltext}) "
            f"!= reports_retrieved ({reports_retrieved})"
        )
    if excluded_fulltext + reports_of_included_studies != fulltext_assessed:
        errors.append(
            f"excluded_fulltext ({excluded_fulltext}) + reports_of_included_studies ({reports_of_included_studies}) "
            f"!= fulltext_assessed ({fulltext_assessed})"
        )
    if sum(excluded_reasons.values()) != excluded_fulltext:
        errors.append("sum(excluded_fulltext_by_reason) != excluded_fulltext")
    if sum(not_retrieved_reasons.values()) != reports_not_retrieved:
        errors.append("sum(not_retrieved_by_reason) != reports_not_retrieved")
    if reports_of_included_studies > 0 and included_final == 0:
        errors.append(
            f"reports_of_included_studies ({reports_of_included_studies}) > 0 but included_final (studies) == 0."
        )

    reconciles = len(errors) == 0
    is_complete = (
        reconciles
        and pending_abstract == 0
        and ai_only_abstract == 0
        and reports_pending_retrieval == 0
        and pending_fulltext == 0
        and incomplete_runs == 0
        and not warnings
    )
    if not reconciles:
        flow_status: Literal["complete_reconciled", "incomplete_consistent", "contradictory"] = "contradictory"
    elif is_complete:
        flow_status = "complete_reconciled"
    else:
        flow_status = "incomplete_consistent"

    return PRISMAFlowCounts(
        project_id=project_id,
        entity_mode="separated",
        flow_status=flow_status,
        identified_total=identified_total,
        identified_per_db=identified_per_db,
        records_imported=records_imported,
        duplicates_removed=duplicates_removed,
        removed_before_screening_other=removed_other,
        records_remaining_for_screening=records_remaining,
        incomplete_search_runs=incomplete_runs,
        screened=screened,
        pending_abstract=pending_abstract,
        ai_only_abstract=ai_only_abstract,
        excluded_abstract=excluded_abstract,
        selected_for_retrieval=selected_for_retrieval,
        reports_sought=reports_sought,
        reports_retrieved=reports_retrieved,
        reports_not_retrieved=reports_not_retrieved,
        reports_pending_retrieval=reports_pending_retrieval,
        not_retrieved_by_reason=dict(sorted(not_retrieved_reasons.items())),
        fulltext_assessed=fulltext_assessed,
        pending_fulltext=pending_fulltext,
        excluded_fulltext=excluded_fulltext,
        excluded_fulltext_by_reason=dict(sorted(excluded_reasons.items())),
        included_final=included_final,
        reports_of_included_studies=reports_of_included_studies,
        reconciles=reconciles,
        is_complete=is_complete,
        reconciliation_errors=errors,
        warnings=warnings,
    )


def _compute_legacy_canonical_counts(db: Database, project_id: str) -> PRISMAFlowCounts:
    """Legacy-compatible PRISMA accounting over canonical_studies (fixes D-01 strictly)."""
    raw_records = db.list_raw_records(project_id)
    canonicals = db.list_canonical_studies(project_id)
    dedup_entries = db.list_dedup_log(project_id)
    errors: list[str] = []
    warnings: list[str] = []

    incomplete_runs, run_warnings = _check_search_completeness(db, project_id)
    warnings.extend(run_warnings)

    identified_per_db = _sources(db, project_id, raw_records)
    identified_total = len(raw_records)
    records_imported = len(raw_records)

    if dedup_entries:
        duplicates_removed = sum(1 for e in dedup_entries if e.match_method != "primary")
    else:
        duplicates_removed = 0
        if identified_total > 0 and len(canonicals) < identified_total:
            warnings.append("Missing dedup_log: cannot infer duplicate count from missing processing history.")

    records_remaining = len(canonicals)

    abs_events: dict[str, list[ScreeningEvent]] = {}
    ft_events: dict[str, list[ScreeningEvent]] = {}
    for ev in db.list_screening_events(project_id):
        if not ev.study_id:
            continue
        if ev.stage == ScreeningStage.ABSTRACT:
            abs_events.setdefault(ev.study_id, []).append(ev)
        else:
            ft_events.setdefault(ev.study_id, []).append(ev)

    abs_legacy = {
        d.study_id: d for d in db.list_screening_decisions(project_id, stage=ScreeningStage.ABSTRACT)
    }
    ft_legacy = {
        d.study_id: d for d in db.list_screening_decisions(project_id, stage=ScreeningStage.FULLTEXT)
    }

    screened = 0
    pending_abstract = 0
    ai_only_abstract = 0
    excluded_abstract = 0
    selected_ids: list[str] = []

    for study in canonicals:
        ev_list = abs_events.get(study.study_id, [])
        dec = abs_legacy.get(study.study_id)
        if ev_list:
            derived = derive_screening_state(ev_list)
            if derived.state in _COMPLETED_EXCLUDE_STATES:
                screened += 1
                excluded_abstract += 1
            elif derived.state in _COMPLETED_INCLUDE_STATES:
                screened += 1
                selected_ids.append(study.study_id)
            elif (
                derived.state == ScreeningState.UNCERTAIN
                and derived.human_events_by_reviewer
                and not derived.has_disagreement
            ):
                screened += 1
                selected_ids.append(study.study_id)
            else:
                pending_abstract += 1
                if derived.ai_event is not None and not derived.human_events_by_reviewer and derived.adjudication_event is None:
                    ai_only_abstract += 1
        elif dec is not None and dec.human_decision is not None:
            screened += 1
            if dec.human_decision == ScreeningVerdict.EXCLUDE:
                excluded_abstract += 1
            else:
                # INCLUDE or UNCERTAIN human decision advances to full-text retrieval
                selected_ids.append(study.study_id)
        else:
            # PENDING_SCREEN or AI-only proposal: NEVER count as completed screening!
            pending_abstract += 1
            if dec is not None and dec.ai_decision is not None:
                ai_only_abstract += 1

    selected_for_retrieval = len(selected_ids)
    excluded_reasons: Counter[str] = Counter()
    not_retrieved_reasons: Counter[str] = Counter()
    excluded_fulltext = 0
    included_final = 0
    included_ids: list[str] = []
    pending_fulltext = 0
    reports_not_retrieved = 0
    reports_pending_retrieval = 0
    study_reports = db.map_study_reports(project_id)

    for sid in selected_ids:
        ft_dec = ft_legacy.get(sid)
        derived_ft = derive_screening_state(ft_events.get(sid, []))
        verdict: ScreeningVerdict | None = None
        rule_code: str | None = None
        human_reviewed = bool(derived_ft.human_events_by_reviewer or derived_ft.adjudication_event)
        if ft_events.get(sid):
            if derived_ft.state in _COMPLETED_EXCLUDE_STATES:
                verdict, rule_code = ScreeningVerdict.EXCLUDE, derived_ft.effective_rule_code
            elif derived_ft.state in _COMPLETED_INCLUDE_STATES:
                verdict = ScreeningVerdict.INCLUDE
        elif ft_dec is not None and ft_dec.human_decision is not None:
            human_reviewed = True
            verdict, rule_code = ft_dec.human_decision, ft_dec.human_rule_code

        rep = study_reports.get(sid)
        retrieval = rep.retrieval_status if rep else RetrievalStatus.NOT_SOUGHT
        if retrieval == RetrievalStatus.NOT_RETRIEVED:
            if human_reviewed:
                errors.append(f"Contradictory data: study '{sid}' is marked not retrieved but has a full-text decision.")
            reports_not_retrieved += 1
            not_retrieved_reasons[(rep.retrieval_reason or "").strip() or "UNSPECIFIED"] += 1  # type: ignore[union-attr]
        elif verdict == ScreeningVerdict.EXCLUDE:
            excluded_fulltext += 1
            reason = (rule_code or "").strip() or "UNSPECIFIED"
            if reason == "UNSPECIFIED":
                warnings.append(f"Full-text excluded study '{sid}' is missing exclusion rule_code.")
            excluded_reasons[reason] += 1
        elif verdict == ScreeningVerdict.INCLUDE:
            included_final += 1
            included_ids.append(sid)
        elif human_reviewed or retrieval == RetrievalStatus.RETRIEVED:
            pending_fulltext += 1
        else:
            reports_pending_retrieval += 1

    fulltext_assessed = excluded_fulltext + included_final
    # A full-text decision implies the paper was read, even in projects that predate retrieval tracking
    reports_retrieved = fulltext_assessed + pending_fulltext
    if identified_total != sum(identified_per_db.values()):
        errors.append("identified_total != sum(identified_per_db)")
    if identified_total - duplicates_removed != records_remaining:
        errors.append(
            f"identified_total ({identified_total}) - duplicates_removed ({duplicates_removed}) "
            f"!= records_remaining_for_screening ({records_remaining})"
        )
    if screened + pending_abstract != records_remaining:
        errors.append(
            f"screened ({screened}) + pending_abstract ({pending_abstract}) "
            f"!= records_remaining_for_screening ({records_remaining})"
        )
    if excluded_abstract + selected_for_retrieval != screened:
        errors.append(
            f"excluded_abstract ({excluded_abstract}) + selected_for_retrieval ({selected_for_retrieval}) "
            f"!= screened ({screened})"
        )
    if reports_retrieved + reports_not_retrieved + reports_pending_retrieval != selected_for_retrieval:
        errors.append(
            f"reports_retrieved ({reports_retrieved}) + reports_not_retrieved ({reports_not_retrieved}) "
            f"+ reports_pending_retrieval ({reports_pending_retrieval}) != reports_sought ({selected_for_retrieval})"
        )
    if sum(excluded_reasons.values()) != excluded_fulltext:
        errors.append("sum(excluded_fulltext_by_reason) != excluded_fulltext")

    reconciles = len(errors) == 0
    is_complete = (
        reconciles
        and pending_abstract == 0
        and ai_only_abstract == 0
        and reports_pending_retrieval == 0
        and pending_fulltext == 0
        and incomplete_runs == 0
        and not warnings
    )
    if not reconciles:
        flow_status: Literal["complete_reconciled", "incomplete_consistent", "contradictory"] = "contradictory"
    elif is_complete:
        flow_status = "complete_reconciled"
    else:
        flow_status = "incomplete_consistent"

    return PRISMAFlowCounts(
        project_id=project_id,
        entity_mode="legacy_canonical",
        flow_status=flow_status,
        identified_total=identified_total,
        identified_per_db=identified_per_db,
        records_imported=records_imported,
        duplicates_removed=duplicates_removed,
        removed_before_screening_other=0,
        records_remaining_for_screening=records_remaining,
        incomplete_search_runs=incomplete_runs,
        screened=screened,
        pending_abstract=pending_abstract,
        ai_only_abstract=ai_only_abstract,
        excluded_abstract=excluded_abstract,
        selected_for_retrieval=selected_for_retrieval,
        reports_sought=selected_for_retrieval,
        reports_retrieved=reports_retrieved,
        reports_not_retrieved=reports_not_retrieved,
        reports_pending_retrieval=reports_pending_retrieval,
        not_retrieved_by_reason=dict(sorted(not_retrieved_reasons.items())),
        fulltext_assessed=fulltext_assessed,
        pending_fulltext=pending_fulltext,
        excluded_fulltext=excluded_fulltext,
        excluded_fulltext_by_reason=dict(sorted(excluded_reasons.items())),
        included_final=trials.count_studies(db, project_id, included_ids),  # papers of one trial are one study
        reports_of_included_studies=included_final,
        reconciles=reconciles,
        is_complete=is_complete,
        reconciliation_errors=errors,
        warnings=warnings,
    )


def _reason_names(db: Database, project_id: str) -> dict[str, str]:
    """Also for reasons that a later version of the protocol dropped, because earlier decisions still use them."""
    names = {c.code: " ".join(c.description.split()) for v in db.list_protocol_versions(project_id) for c in v.criteria.exclusion}
    project = db.get_project(project_id)
    return names | {c.code: " ".join(c.description.split()) for c in (project.criteria.exclusion if project else [])}


def compute_prisma_counts(db: Database, project_id: str) -> PRISMAFlowCounts:
    """The counts of the flow diagram, with the words for its reasons."""
    return _with_outside(db, project_id, _count(db, project_id)).model_copy(update={"reason_names": _reason_names(db, project_id)})


def outside_numbers(db: Database, project_id: str) -> dict[str, Any] | None:
    """What a person wrote about the part of the review that was done before it came to Murph."""
    return next((e.payload for e in reversed(db.list_audit_events(project_id, entity_type="brought")) if e.action == "numbers"), None)


def _with_outside(db: Database, project_id: str, c: PRISMAFlowCounts) -> PRISMAFlowCounts:
    """Adds the papers that were left behind when a review was brought in. Their numbers are typed, never guessed."""
    done = [e.payload for e in db.list_audit_events(project_id, entity_type="brought") if e.action == "brought"]
    if not done:
        return c
    given = outside_numbers(db, project_id) or {"searches": [], "counts": {}}
    counts, new = given["counts"], c.model_copy(deep=True)
    here = {k: sum(b["decided"][k] for b in done) for k in ("excluded_abstract", "not_retrieved", "excluded_fulltext")} | {"duplicates": sum(b["duplicates"] for b in done)}
    more = {k: counts[k] - here[k] if k in counts else 0 for k in here}
    errors = [f"You wrote {counts[k]} for {k.replace('_', ' ')}, but {here[k]} came in with the files." for k in here if more[k] < 0]
    more = {k: max(0, n) for k, n in more.items()}
    searches = [s for s in given["searches"] if s["found"] is not None]
    runs = {k: v for b in done for k, v in b["runs"].items()}
    if searches:
        named = {s["source"].lower() for s in searches}
        records = Counter(r.run_id for r in db.list_raw_records(project_id))
        for r in db.list_search_runs(project_id):  # these papers are among the results that were typed
            name = str(SOURCE_NAMES.get(r.source_db, r.source_db.value)).lower()
            if r.run_id in runs and (runs[r.run_id] == "data" or name in named):
                new.identified_per_db[r.source_db.value] = new.identified_per_db.get(r.source_db.value, 0) - records[r.run_id]
        known = {str(v).lower(): str(getattr(k, "value", k)) for k, v in SOURCE_NAMES.items()}
        for s in searches:
            key = known.get(s["source"].lower(), s["source"])
            new.identified_per_db[key] = new.identified_per_db.get(key, 0) + s["found"]
        new.identified_per_db = {k: n for k, n in new.identified_per_db.items() if n > 0}
        new.identified_total = sum(new.identified_per_db.values())
    new.duplicates_removed += more["duplicates"]
    if more["excluded_fulltext"]:
        new.excluded_fulltext_by_reason["Reason not written down"] = more["excluded_fulltext"]
    if more["not_retrieved"]:
        new.not_retrieved_by_reason["Before the review came to Murph"] = more["not_retrieved"]
    new.excluded_abstract += more["excluded_abstract"]
    new.reports_not_retrieved += more["not_retrieved"]
    new.excluded_fulltext += more["excluded_fulltext"]
    new.fulltext_assessed += more["excluded_fulltext"]
    new.reports_retrieved += more["excluded_fulltext"]
    chosen = more["excluded_fulltext"] + more["not_retrieved"]
    new.selected_for_retrieval += chosen
    new.reports_sought += chosen
    new.screened += chosen + more["excluded_abstract"]
    new.records_remaining_for_screening += chosen + more["excluded_abstract"]
    warnings = []
    if not searches and "search" not in runs.values():
        warnings.append("The review began outside Murph. The databases that were searched, and how many papers they gave, are not written down yet.")
    elif new.identified_total - new.duplicates_removed != new.records_remaining_for_screening:
        errors.append(
            f"{new.identified_total} papers found minus {new.duplicates_removed} duplicates should be {new.records_remaining_for_screening}, the number screened. "
            "Check the numbers from before the review came to Murph."
        )
    new.reconciliation_errors = [*new.reconciliation_errors, *errors]
    new.warnings = [*new.warnings, *warnings]
    if errors:
        new.reconciles, new.is_complete, new.flow_status = False, False, "contradictory"
    elif warnings:
        new.is_complete = False
        new.flow_status = "incomplete_consistent" if new.flow_status == "complete_reconciled" else new.flow_status
    return new


def _count(db: Database, project_id: str) -> PRISMAFlowCounts:
    """Compute exact PRISMA 2020 flow counts directly from SQLite.

    `canonical_studies` is what reviewers screen, so it is the counting unit whenever
    it exists. Projects tracked only through `reports`/`studies` use separated accounting.
    """
    if db.get_project(project_id) is None:
        raise ValueError(f"Project '{project_id}' not found.")
    if db.list_canonical_studies(project_id):
        return _compute_legacy_canonical_counts(db, project_id)
    has_reports = db.conn.execute(
        "SELECT 1 FROM reports WHERE project_id = ? LIMIT 1", (project_id,)
    ).fetchone()
    if has_reports is not None:
        return _compute_separated_counts(db, project_id)
    return _compute_legacy_canonical_counts(db, project_id)


def export_prisma_json(counts: PRISMAFlowCounts, path: str | Path) -> Path:
    """Atomically write PRISMAFlowCounts as formatted JSON."""
    return _atomic_write_text(path, counts.model_dump_json(indent=2), encoding="utf-8")


def _wrap_lines(lines: list[str], width: int = 44) -> list[str]:
    wrapped: list[str] = []
    for line in lines:
        parts = textwrap.wrap(line, width=width, break_long_words=True) or [line]
        wrapped.extend(parts)
    return wrapped


def render_prisma_svg(
    counts: PRISMAFlowCounts,
    *,
    title: str = "PRISMA 2020 Flow Diagram",
    theme: Literal["light", "dark"] = "light",
) -> str:
    """Render a dynamically sized, non-truncating SVG PRISMA 2020 flow diagram."""
    if theme == "dark":
        pal = {
            "bg": "#0f172a",
            "box": "#1e293b",
            "stroke": "#64748b",
            "text": "#f1f5f9",
            "muted": "#cbd5e1",
            "warn_bg": "#451a03",
            "warn_stroke": "#f59e0b",
            "err_bg": "#450a0a",
            "err_stroke": "#f87171",
            "ok_bg": "#052e16",
            "ok_stroke": "#4ade80",
            "stage_id": "#1e3a8a",
            "stage_sc": "#0c4a6e",
            "stage_in": "#14532d",
        }
    else:
        pal = {
            "bg": "#ffffff",
            "box": "#f8fafc",
            "stroke": "#334155",
            "text": "#0f172a",
            "muted": "#334155",
            "warn_bg": "#fff7ed",
            "warn_stroke": "#c2410c",
            "err_bg": "#fef2f2",
            "err_stroke": "#b91c1c",
            "ok_bg": "#f0fdf4",
            "ok_stroke": "#15803d",
            "stage_id": "#dbeafe",
            "stage_sc": "#e0f2fe",
            "stage_in": "#dcfce7",
        }

    line_h = 16
    box_pad = 16
    left_x, left_w = 90, 360
    right_x, right_w = 500, 380
    gap_y = 28

    # Dynamic wrapped text lines — ZERO truncation limits!
    db_lines = _wrap_lines(
        _source_lines(counts.identified_per_db) or ["No records yet"],
        width=46,
    )
    if counts.incomplete_search_runs > 0:
        db_lines.append(f"Incomplete search runs: {counts.incomplete_search_runs}")

    dup_lines = _wrap_lines(
        [
            f"Duplicate records removed (n = {counts.duplicates_removed})",
            f"Removed for other reasons (n = {counts.removed_before_screening_other})",
        ],
        width=48,
    )
    screen_lines = _wrap_lines(
        [
            f"Records screened (completed): n = {counts.screened}",
            f"Pending abstract screening: n = {counts.pending_abstract}",
            f"AI-only (awaiting human): n = {counts.ai_only_abstract}",
        ],
        width=46,
    )
    exc_abs_lines = _wrap_lines([f"Records excluded (title/abstract): n = {counts.excluded_abstract}"], width=48)

    sought_lines = _wrap_lines(
        [
            f"Reports sought for retrieval: n = {counts.reports_sought}",
            f"Reports retrieved: n = {counts.reports_retrieved}",
            f"Pending retrieval: n = {counts.reports_pending_retrieval}",
        ],
        width=46,
    )
    not_ret_lines = _wrap_lines(
        [f"Reports not retrieved (n = {counts.reports_not_retrieved})"]
        + [f"{k}: n = {v}" for k, v in counts.not_retrieved_by_reason.items()],
        width=48,
    )

    assessed_lines = _wrap_lines(
        [
            f"Reports assessed for eligibility: n = {counts.fulltext_assessed}",
            f"Pending full-text review: n = {counts.pending_fulltext}",
        ],
        width=46,
    )
    exc_ft_lines = _wrap_lines(
        [f"Reports excluded (n = {counts.excluded_fulltext})"]
        + ([f"{counts.reason_names.get(k) or k}: n = {v}" for k, v in counts.excluded_fulltext_by_reason.items()] or ["None excluded"]),
        width=48,
    )

    included_lines = _wrap_lines(
        [
            f"Studies included in review: n = {counts.included_final}",
            f"Reports of included studies: n = {counts.reports_of_included_studies}",
        ],
        width=46,
    )

    def _box_h(lines: list[str], extra: int = 24) -> int:
        return max(68, box_pad * 2 + extra + len(lines) * line_h)

    def _tspans(lines: list[str], x: int, start_y: int) -> str:
        return "".join(
            f'<tspan x="{x}" y="{start_y + i * line_h}">{html.escape(line)}</tspan>'
            for i, line in enumerate(lines)
        )

    # Row Y positions computed dynamically
    y = 68
    h_id = max(_box_h(db_lines), _box_h(dup_lines))
    y_id = y
    y += h_id + gap_y

    h_sc = max(_box_h(screen_lines), _box_h(exc_abs_lines))
    y_sc = y
    y += h_sc + gap_y

    h_ret = max(_box_h(sought_lines), _box_h(not_ret_lines))
    y_ret = y
    y += h_ret + gap_y

    h_ft = max(_box_h(assessed_lines), _box_h(exc_ft_lines))
    y_ft = y
    y += h_ft + gap_y

    h_inc = _box_h(included_lines, extra=20)
    y_inc = y
    total_h = y_inc + h_inc + 36

    stage_sc_h = (y_ft + h_ft) - y_sc
    status_label = {
        "complete_reconciled": "",  # nothing to warn about, so the figure can go straight into a paper
        "incomplete_consistent": "Review in progress",
        "contradictory": "The numbers do not add up. Check the review before using this diagram.",
    }[counts.flow_status]

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {total_h}" width="900" height="{total_h}" font-family="Arial, sans-serif">
  <rect x="0" y="0" width="900" height="{total_h}" fill="{pal['bg']}"/>
  <text x="450" y="32" text-anchor="middle" font-size="19" font-weight="bold" fill="{pal['text']}">{html.escape(title)}</text>
  <text x="450" y="52" text-anchor="middle" font-size="12" fill="{pal['muted']}">{html.escape(status_label)}</text>

  <!-- Stage Labels -->
  <rect x="20" y="{y_id}" width="46" height="{h_id}" rx="6" fill="{pal['stage_id']}" stroke="{pal['stroke']}" stroke-width="1.2"/>
  <text x="43" y="{y_id + h_id // 2}" text-anchor="middle" font-size="12" font-weight="bold" fill="{pal['text']}" transform="rotate(-90 43 {y_id + h_id // 2})">Identification</text>

  <rect x="20" y="{y_sc}" width="46" height="{stage_sc_h}" rx="6" fill="{pal['stage_sc']}" stroke="{pal['stroke']}" stroke-width="1.2"/>
  <text x="43" y="{y_sc + stage_sc_h // 2}" text-anchor="middle" font-size="12" font-weight="bold" fill="{pal['text']}" transform="rotate(-90 43 {y_sc + stage_sc_h // 2})">Screening</text>

  <rect x="20" y="{y_inc}" width="46" height="{h_inc}" rx="6" fill="{pal['stage_in']}" stroke="{pal['ok_stroke']}" stroke-width="1.2"/>
  <text x="43" y="{y_inc + h_inc // 2}" text-anchor="middle" font-size="12" font-weight="bold" fill="{pal['text']}" transform="rotate(-90 43 {y_inc + h_inc // 2})">Included</text>

  <!-- Row 1: Identification -->
  <rect x="{left_x}" y="{y_id}" width="{left_w}" height="{h_id}" rx="8" fill="{pal['box']}" stroke="{pal['stroke']}" stroke-width="1.5"/>
  <text x="{left_x + 14}" y="{y_id + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Records identified (n = {counts.identified_total})</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(db_lines, left_x + 14, y_id + 44)}</text>

  <rect x="{right_x}" y="{y_id}" width="{right_w}" height="{h_id}" rx="8" fill="{pal['warn_bg']}" stroke="{pal['warn_stroke']}" stroke-width="1.5"/>
  <text x="{right_x + 14}" y="{y_id + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Records removed before screening</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(dup_lines, right_x + 14, y_id + 44)}</text>

  <!-- Row 2: Abstract Screening -->
  <rect x="{left_x}" y="{y_sc}" width="{left_w}" height="{h_sc}" rx="8" fill="{pal['box']}" stroke="{pal['stroke']}" stroke-width="1.5"/>
  <text x="{left_x + 14}" y="{y_sc + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Title / Abstract Screening</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(screen_lines, left_x + 14, y_sc + 44)}</text>

  <rect x="{right_x}" y="{y_sc}" width="{right_w}" height="{h_sc}" rx="8" fill="{pal['err_bg']}" stroke="{pal['err_stroke']}" stroke-width="1.5"/>
  <text x="{right_x + 14}" y="{y_sc + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Records excluded</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(exc_abs_lines, right_x + 14, y_sc + 44)}</text>

  <!-- Row 3: Retrieval -->
  <rect x="{left_x}" y="{y_ret}" width="{left_w}" height="{h_ret}" rx="8" fill="{pal['box']}" stroke="{pal['stroke']}" stroke-width="1.5"/>
  <text x="{left_x + 14}" y="{y_ret + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Full-Text Retrieval</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(sought_lines, left_x + 14, y_ret + 44)}</text>

  <rect x="{right_x}" y="{y_ret}" width="{right_w}" height="{h_ret}" rx="8" fill="{pal['err_bg']}" stroke="{pal['err_stroke']}" stroke-width="1.5"/>
  <text x="{right_x + 14}" y="{y_ret + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Reports not retrieved</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(not_ret_lines, right_x + 14, y_ret + 44)}</text>

  <!-- Row 4: Eligibility -->
  <rect x="{left_x}" y="{y_ft}" width="{left_w}" height="{h_ft}" rx="8" fill="{pal['box']}" stroke="{pal['stroke']}" stroke-width="1.5"/>
  <text x="{left_x + 14}" y="{y_ft + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Eligibility Assessment</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(assessed_lines, left_x + 14, y_ft + 44)}</text>

  <rect x="{right_x}" y="{y_ft}" width="{right_w}" height="{h_ft}" rx="8" fill="{pal['err_bg']}" stroke="{pal['err_stroke']}" stroke-width="1.5"/>
  <text x="{right_x + 14}" y="{y_ft + 24}" font-size="13" font-weight="bold" fill="{pal['text']}">Reports excluded after full-text</text>
  <text font-size="11.5" fill="{pal['muted']}">{_tspans(exc_ft_lines, right_x + 14, y_ft + 44)}</text>

  <!-- Row 5: Included -->
  <rect x="{left_x}" y="{y_inc}" width="{left_w}" height="{h_inc}" rx="8" fill="{pal['ok_bg']}" stroke="{pal['ok_stroke']}" stroke-width="2"/>
  <text x="{left_x + 14}" y="{y_inc + 24}" font-size="14" font-weight="bold" fill="{pal['text']}">Included</text>
  <text font-size="12" font-weight="bold" fill="{pal['text']}">{_tspans(included_lines, left_x + 14, y_inc + 46)}</text>

  <!-- Connectors -->
  <defs>
    <marker id="arrow" markerWidth="9" markerHeight="9" refX="8" refY="3" orient="auto">
      <path d="M0,0 L0,6 L9,3 z" fill="{pal['stroke']}"/>
    </marker>
  </defs>
  <line x1="{left_x + left_w}" y1="{y_id + h_id // 2}" x2="{right_x - 3}" y2="{y_id + h_id // 2}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="{left_x + left_w // 2}" y1="{y_id + h_id}" x2="{left_x + left_w // 2}" y2="{y_sc - 3}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="{left_x + left_w}" y1="{y_sc + h_sc // 2}" x2="{right_x - 3}" y2="{y_sc + h_sc // 2}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="{left_x + left_w // 2}" y1="{y_sc + h_sc}" x2="{left_x + left_w // 2}" y2="{y_ret - 3}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="{left_x + left_w}" y1="{y_ret + h_ret // 2}" x2="{right_x - 3}" y2="{y_ret + h_ret // 2}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="{left_x + left_w // 2}" y1="{y_ret + h_ret}" x2="{left_x + left_w // 2}" y2="{y_ft - 3}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="{left_x + left_w}" y1="{y_ft + h_ft // 2}" x2="{right_x - 3}" y2="{y_ft + h_ft // 2}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="{left_x + left_w // 2}" y1="{y_ft + h_ft}" x2="{left_x + left_w // 2}" y2="{y_inc - 3}" stroke="{pal['stroke']}" stroke-width="1.5" marker-end="url(#arrow)"/>
</svg>
'''


def export_prisma_svg(
    counts: PRISMAFlowCounts,
    path: str | Path,
    *,
    title: str = "PRISMA 2020 Flow Diagram",
    theme: Literal["light", "dark"] = "light",
) -> Path:
    """Atomically write the dynamically sized PRISMA 2020 flow diagram SVG file."""
    return _atomic_write_text(path, render_prisma_svg(counts, title=title, theme=theme), encoding="utf-8")
