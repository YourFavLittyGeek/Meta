"""Deterministic, reviewable, and reversible multi-pass bibliographic deduplicator.

Exact deterministic identifier passes (run before fuzzy matching):
  1. Normalized DOI
  2. Normalized PMID
  3. Normalized Scopus EID
  4. Normalized Web of Science UT

Fuzzy pass (documented 0.0–100.0 RapidFuzz `fuzz.ratio` similarity scale):
  5. Normalized Title (>= title_threshold) + Year (+/- 1) + First Author Surname

Reuses `meta_engine.core.normalize` and Phase 1's `record_report_links`,
`reports`, and append-only `audit_events` tables so merges are auditable and
reversible without deleting any source `raw_records`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field
from rapidfuzz import fuzz, process

from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    DedupLogEntry,
    RawRecord,
    RecordReportLink,
    Report,
    SourceDB,
    StudyStatus,
)
from meta_engine.core.normalize import (
    extract_first_author_surname,
    normalize_doi,
    normalize_openalex_id,
    normalize_title,
    normalize_pmid,
)

__all__ = [
    "DedupCandidate",
    "DedupSummary",
    "confirm_duplicate_pair",
    "deduplicate_project",
    "extract_first_author_surname",
    "find_duplicate_candidates",
    "normalize_doi",
    "normalize_pmid",
    "normalize_scopus_eid",
    "normalize_title",
    "normalize_wos_ut",
    "reject_duplicate_pair",
    "reverse_dedup_merge",
    "split_record_from_report",
]

_SCOPUS_EID_RE = re.compile(r"^2-s2\.0-\d+$", flags=re.IGNORECASE)
_WOS_UT_TOKEN_RE = re.compile(r"^\d{10,20}$")


def normalize_scopus_eid(raw: str | None) -> str | None:
    """Normalize a Scopus EID (e.g. `2-s2.0-85012345678`) to lowercase."""
    if not raw:
        return None
    cleaned = str(raw).strip().lower()
    if _SCOPUS_EID_RE.fullmatch(cleaned):
        return cleaned
    return None


def normalize_wos_ut(raw: str | None) -> str | None:
    """Normalize a Web of Science UT/UID to canonical `WOS:...` uppercase form."""
    if not raw:
        return None
    cleaned = str(raw).strip().upper()
    if cleaned.startswith("WOS:"):
        token = cleaned[4:].strip()
        if _WOS_UT_TOKEN_RE.fullmatch(token):
            return f"WOS:{token}"
        return None
    if _WOS_UT_TOKEN_RE.fullmatch(cleaned):
        return f"WOS:{cleaned}"
    return None


def _extract_scopus_eid(record: RawRecord) -> str | None:
    if record.source_db == SourceDB.SCOPUS:
        eid = normalize_scopus_eid(record.external_id)
        if eid:
            return eid
    payload = record.raw_payload or {}
    return normalize_scopus_eid(payload.get("eid") or payload.get("scopus_eid"))


def _extract_wos_ut(record: RawRecord) -> str | None:
    if record.source_db == SourceDB.WOS:
        ut = normalize_wos_ut(record.external_id)
        if ut:
            return ut
        payload = record.raw_payload or {}
        return normalize_wos_ut(payload.get("uid") or payload.get("ut"))
    payload = record.raw_payload or {}
    return normalize_wos_ut(payload.get("ut") or payload.get("wos_ut"))


def _trial_number(record: RawRecord) -> str | None:
    """The number of a registration itself, not of a paper that names one."""
    if (record.raw_payload or {}).get("type") != "trial registration":
        return None
    return re.sub(r"\s", "", record.external_id or "").upper() or None


def _extract_openalex_id(record: RawRecord) -> str | None:
    if record.source_db == SourceDB.OPENALEX and record.external_id:
        return normalize_openalex_id(record.external_id)
    return None


def _canonical_pair_key(raw_id_a: str, raw_id_b: str) -> str:
    a, b = sorted((raw_id_a, raw_id_b))
    return f"{a}::{b}"


def _deterministic_record_sort_key(rec: RawRecord) -> tuple[str, str, str, str, int, str]:
    return (
        rec.source_db.value,
        normalize_doi(rec.doi) or "",
        normalize_pmid(rec.pmid) or "",
        normalize_title(rec.title),
        rec.year if rec.year is not None else 9999,
        rec.raw_id,
    )


def _merge_into_canonical(canonical: CanonicalStudy, record: RawRecord) -> CanonicalStudy:
    """Merge metadata and source attribution from a duplicate raw record."""
    sources = sorted(set(canonical.sources) | {record.source_db.value})
    doi = canonical.doi or normalize_doi(record.doi)
    pmid = canonical.pmid or normalize_pmid(record.pmid)
    openalex_id = canonical.openalex_id or _extract_openalex_id(record)

    abstract = canonical.abstract
    if record.abstract and (not abstract or len(record.abstract.strip()) > len(abstract.strip())):
        abstract = record.abstract

    title = canonical.title or record.title
    authors = canonical.authors or list(record.authors)
    year = canonical.year if canonical.year is not None else record.year
    journal = canonical.journal or record.journal

    return canonical.model_copy(
        update={
            "doi": doi,
            "pmid": pmid,
            "openalex_id": openalex_id,
            "title": title,
            "abstract": abstract,
            "authors": authors,
            "year": year,
            "journal": journal,
            "sources": sources,
        }
    )


class DedupCandidate(BaseModel):
    """Reviewable candidate duplicate pair with explicit evidence and similarity score."""

    pair_key: str
    project_id: str
    record_a_id: str
    record_b_id: str
    match_method: str
    is_deterministic: bool
    similarity_score: float = Field(..., ge=0.0, le=100.0)
    evidence: dict[str, Any] = Field(default_factory=dict)
    status: str = "pending"  # pending | confirmed | rejected


@dataclass
class DedupSummary:
    """PRISMA-reconciled summary returned by deduplicate_project()."""

    project_id: str
    raw_processed: int = 0
    canonical_count: int = 0
    duplicates_removed: int = 0
    ambiguous_candidates: int = 0
    by_method: dict[str, int] = field(default_factory=dict)


def _load_pair_decisions(db: Database, project_id: str) -> dict[str, str]:
    """Derive latest human confirmation/rejection per pair_key from append-only audit_events."""
    decisions: dict[str, str] = {}
    pair_records: dict[str, set[str]] = {}
    for ev in db.list_audit_events(project_id):
        if ev.entity_type == "dedup_candidate":
            pair_key = ev.entity_id
            if ev.action == "confirmed":
                decisions[pair_key] = "confirmed"
                pair_records[pair_key] = {ev.payload.get("record_a_id"), ev.payload.get("record_b_id")}
            elif ev.action == "rejected":
                decisions[pair_key] = "rejected"
        elif ev.entity_type == "dedup_split":
            # Splitting a record out withdraws every earlier confirmation that involved it
            for pair_key, raw_ids in pair_records.items():
                if ev.entity_id in raw_ids and decisions[pair_key] == "confirmed":
                    decisions[pair_key] = "rejected"
    return decisions


# When two screened studies turn out to be duplicates, keep the furthest-advancing decision
# (high recall): an exclusion must never silently override an inclusion.
_MERGE_PRIORITY = {
    StudyStatus.INCLUDED: 5,
    StudyStatus.NEEDS_FULLTEXT: 4,
    StudyStatus.UNCERTAIN: 3,
    StudyStatus.EXCLUDED_FULLTEXT: 2,
    StudyStatus.EXCLUDED_ABSTRACT: 1,
}


def _canonical_id_for_record(db: Database, project_id: str, raw_id: str) -> str | None:
    for entry in db.list_dedup_log(project_id):
        if entry.raw_id == raw_id:
            return entry.canonical_study_id
    return None


def _assign_record(db: Database, project_id: str, raw_id: str, study_id: str, match_method: str) -> None:
    db.conn.execute(
        "UPDATE dedup_log SET canonical_study_id = ?, match_method = ? WHERE project_id = ? AND raw_id = ?",
        (study_id, match_method, project_id, raw_id),
    )


def _merge_canonical_studies(
    db: Database, project_id: str, raw_id_a: str, raw_id_b: str, *, reviewer_id: str | None = None
) -> None:
    """Merge the screened studies behind two records. No-op before dedup or if already merged."""
    study_ids = [_canonical_id_for_record(db, project_id, r) for r in (raw_id_a, raw_id_b)]
    if None in study_ids or study_ids[0] == study_ids[1]:
        return
    first, second = (db.get_canonical_study(sid) for sid in study_ids)  # type: ignore[arg-type]
    assert first is not None and second is not None
    keep, drop = first, second
    if _MERGE_PRIORITY.get(second.status, 0) > _MERGE_PRIORITY.get(first.status, 0):
        keep, drop = second, first

    moved = [e.raw_id for e in db.list_dedup_log(project_id) if e.canonical_study_id == drop.study_id]
    records = {r.raw_id: r for r in db.list_raw_records(project_id)}
    merged = keep
    for raw_id in moved:
        merged = _merge_into_canonical(merged, records[raw_id])
        _assign_record(db, project_id, raw_id, keep.study_id, "human_confirmed_merge")
    db.upsert_canonical_study(merged)
    db.update_study_status(drop.study_id, StudyStatus.MERGED_DUPLICATE)
    db.append_audit_event(
        project_id=project_id,
        entity_type="canonical_merge",
        entity_id=drop.study_id,
        action="merged",
        actor_reviewer_id=reviewer_id,
        payload={
            "kept_study_id": keep.study_id,
            "kept_status": keep.status.value,
            "merged_status": drop.status.value,
            "moved_raw_ids": moved,
        },
        _commit=False,
    )


def _split_canonical_study(db: Database, project_id: str, rec: RawRecord) -> None:
    """Give a merged record its own screened study again, restoring its earlier decision if it had one."""
    current_id = _canonical_id_for_record(db, project_id, rec.raw_id)
    if current_id is None:
        return
    remaining = [
        e for e in db.list_dedup_log(project_id)
        if e.canonical_study_id == current_id and e.raw_id != rec.raw_id
    ]
    if not remaining:
        return

    restored: CanonicalStudy | None = None
    for ev in reversed(db.list_audit_events(project_id)):
        if ev.entity_type == "canonical_merge" and rec.raw_id in ev.payload.get("moved_raw_ids", []):
            study = db.get_canonical_study(ev.entity_id)
            if study is not None and study.status == StudyStatus.MERGED_DUPLICATE:
                restored = study.model_copy(update={"status": StudyStatus(ev.payload["merged_status"])})
                break
    if restored is None:
        restored = _canonical_from_record(project_id, rec)
    db.upsert_canonical_study(restored)
    _assign_record(db, project_id, rec.raw_id, restored.study_id, "primary")
    # Each study needs exactly one primary record for the PRISMA duplicate count to reconcile
    if all(e.match_method != "primary" for e in remaining):
        _assign_record(db, project_id, remaining[0].raw_id, current_id, "primary")


def _canonical_from_record(project_id: str, rec: RawRecord) -> CanonicalStudy:
    return CanonicalStudy(
        project_id=project_id,
        doi=normalize_doi(rec.doi),
        pmid=normalize_pmid(rec.pmid),
        openalex_id=_extract_openalex_id(rec),
        title=rec.title,
        abstract=rec.abstract,
        authors=list(rec.authors),
        year=rec.year,
        journal=rec.journal,
        sources=[rec.source_db.value],
        status=StudyStatus.PENDING_SCREEN,
    )


def _validate_reviewer(db: Database, project_id: str, reviewer_id: str | None) -> None:
    if reviewer_id is None:
        return
    rev = db.get_reviewer(reviewer_id)
    if rev is None or rev.project_id != project_id:
        raise ValueError(f"Cross-project violation: reviewer '{reviewer_id}' does not belong to project '{project_id}'.")


def _get_project_raw_record(db: Database, project_id: str, raw_id: str) -> RawRecord:
    for rec in db.list_raw_records(project_id):
        if rec.raw_id == raw_id:
            return rec
    raise ValueError(f"Cross-project violation: raw record '{raw_id}' does not belong to project '{project_id}'.")


def find_duplicate_candidates(
    db: Database,
    project_id: str,
    *,
    auto_threshold: float = 92.0,
    review_threshold: float = 80.0,
) -> list[DedupCandidate]:
    """Deterministically enumerate exact and fuzzy duplicate candidate pairs with evidence."""
    records = sorted(db.list_raw_records(project_id), key=_deterministic_record_sort_key)
    decisions = _load_pair_decisions(db, project_id)
    candidates: list[DedupCandidate] = []

    meta = [
        {
            "rec": r,
            "doi": normalize_doi(r.doi),
            "pmid": normalize_pmid(r.pmid),
            "eid": _extract_scopus_eid(r),
            "ut": _extract_wos_ut(r),
            "title": normalize_title(r.title),
            "surname": extract_first_author_surname(r.authors),
            "journal": normalize_title(r.journal),
        }
        for r in records
    ]

    for i in range(len(meta)):
        a = meta[i]
        for j in range(i + 1, len(meta)):
            b = meta[j]
            ra, rb = a["rec"], b["rec"]
            pair_key = _canonical_pair_key(ra.raw_id, rb.raw_id)
            status = decisions.get(pair_key, "pending")

            match_method: str | None = None
            is_det = False
            score = 0.0
            evidence: dict[str, Any] = {
                "title_a": ra.title,
                "title_b": rb.title,
                "year_a": ra.year,
                "year_b": rb.year,
                "source_a": ra.source_db.value,
                "source_b": rb.source_db.value,
            }

            if a["doi"] and a["doi"] == b["doi"]:
                match_method, is_det, score = "doi", True, 100.0
                evidence["matched_identifier"] = a["doi"]
            elif a["pmid"] and a["pmid"] == b["pmid"]:
                match_method, is_det, score = "pmid", True, 100.0
                evidence["matched_identifier"] = a["pmid"]
            elif a["eid"] and a["eid"] == b["eid"]:
                match_method, is_det, score = "scopus_eid", True, 100.0
                evidence["matched_identifier"] = a["eid"]
            elif a["ut"] and a["ut"] == b["ut"]:
                match_method, is_det, score = "wos_ut", True, 100.0
                evidence["matched_identifier"] = a["ut"]
            elif a["title"] and b["title"]:
                title_sim = round(float(fuzz.ratio(a["title"], b["title"])), 2)
                if title_sim >= review_threshold:
                    year_close = (
                        a["rec"].year is not None
                        and b["rec"].year is not None
                        and abs(a["rec"].year - b["rec"].year) <= 1
                    )
                    surname_match = bool(a["surname"] and b["surname"] and a["surname"] == b["surname"])
                    journal_match = bool(a["journal"] and b["journal"] and a["journal"] == b["journal"])
                    evidence.update(
                        {
                            "title_similarity": title_sim,
                            "year_within_1": year_close,
                            "first_author_match": surname_match,
                            "journal_match": journal_match,
                            "auto_threshold": auto_threshold,
                        }
                    )
                    if title_sim >= auto_threshold and year_close and surname_match:
                        match_method = "fuzzy_title_year_author"
                    else:
                        match_method = "ambiguous_fuzzy_candidate"
                    is_det = False
                    score = title_sim

            if match_method is not None:
                candidates.append(
                    DedupCandidate(
                        pair_key=pair_key,
                        project_id=project_id,
                        record_a_id=ra.raw_id,
                        record_b_id=rb.raw_id,
                        match_method=match_method,
                        is_deterministic=is_det,
                        similarity_score=score,
                        evidence=evidence,
                        status=status,
                    )
                )

    return candidates


def find_open_duplicate_studies(
    db: Database, project_id: str, *, limit: int = 50
) -> tuple[list[tuple[float, RawRecord, RawRecord]], int]:
    """Likely duplicates that nobody has judged yet, best match first, and how many there are.

    Compares studies rather than every pair of records, and compares titles in bulk, so it
    stays fast for thousands of studies. A pair is likely when it shares an identifier, or
    has a similar title and either the same first author within a year or a title match of 95%.
    """
    studies = {s.study_id for s in db.list_canonical_studies(project_id)}
    records: dict[str, list[RawRecord]] = {}
    by_raw = {r.raw_id: r for r in db.list_raw_records(project_id)}
    for entry in db.list_dedup_log(project_id):
        if entry.canonical_study_id in studies and entry.raw_id in by_raw:
            records.setdefault(entry.canonical_study_id, []).append(by_raw[entry.raw_id])
    order = sorted(records)
    first = [min(records[s], key=_deterministic_record_sort_key) for s in order]
    titles = [normalize_title(r.title) or "" for r in first]
    surnames = [extract_first_author_surname(r.authors) for r in first]
    judged = _load_pair_decisions(db, project_id)

    position = {r.raw_id: n for n, s in enumerate(order) for r in records[s]}
    settled = {
        tuple(sorted((position[a], position[b])))
        for key in judged
        for a, b in [key.split("::")]
        if a in position and b in position
    }
    scores: dict[tuple[int, int], float] = {}
    known: dict[tuple[str, str], int] = {}
    for n, study_id in enumerate(order):
        for r in records[study_id]:
            for kind, value in (
                ("doi", normalize_doi(r.doi)), ("pmid", normalize_pmid(r.pmid)),
                ("eid", _extract_scopus_eid(r)), ("ut", _extract_wos_ut(r)), ("trial", _trial_number(r)),
            ):
                other = known.setdefault((kind, value), n) if value else n
                if other != n:
                    scores[(other, n)] = 100.0
    step = 500
    for start in range(0, len(titles), step):
        block = process.cdist(titles[start : start + step], titles[start:], scorer=fuzz.ratio, score_cutoff=80, workers=-1)
        for row, col in zip(*block.nonzero()):
            a, b = start + int(row), start + int(col)
            if a >= b or not titles[a] or (_trial_number(first[a]) and _trial_number(first[b])):
                continue
            score = float(block[row, col])
            year_a, year_b = first[a].year, first[b].year
            close = year_a is not None and year_b is not None and abs(year_a - year_b) <= 1
            if score >= 95 or (close and surnames[a] and surnames[a] == surnames[b]):
                scores.setdefault((a, b), score)
    found = sorted(((score, pair) for pair, score in scores.items() if pair not in settled), key=lambda x: (-x[0], x[1]))
    return [(score, first[a], first[b]) for score, (a, b) in found[:limit]], len(found)


def _ensure_report_for_record(db: Database, project_id: str, rec: RawRecord) -> Report:
    """Find the active linked Report for a RawRecord, or create one preserving metadata."""
    row = db.conn.execute(
        """
        SELECT r.* FROM reports r
        JOIN record_report_links l ON l.report_id = r.report_id
        WHERE l.project_id = ? AND l.raw_id = ? AND l.is_active = 1
        ORDER BY l.created_at DESC LIMIT 1
        """,
        (project_id, rec.raw_id),
    ).fetchone()
    if row is not None:
        return db._row_to_report(row)
    report = db.create_report(
        Report(
            project_id=project_id,
            doi=normalize_doi(rec.doi),
            pmid=normalize_pmid(rec.pmid),
            openalex_id=_extract_openalex_id(rec),
            title=rec.title,
            abstract=rec.abstract,
            authors=list(rec.authors),
            year=rec.year,
            journal=rec.journal,
        )
    )
    db.link_record_to_report(
        RecordReportLink(
            project_id=project_id,
            raw_id=rec.raw_id,
            report_id=report.report_id,
            match_method="primary",
            similarity_score=100.0,
            is_active=True,
        )
    )
    return report


def ensure_report_for_study(db: Database, project_id: str, study_id: str) -> Report:
    """The report that holds a screened study's PDF and extracted values, created on first use."""
    existing = db.map_study_reports(project_id).get(study_id)
    if existing is not None:
        return existing
    entries = [e for e in db.list_dedup_log(project_id) if e.canonical_study_id == study_id]
    if not entries:
        raise ValueError(f"Study '{study_id}' has no source record in project '{project_id}'.")
    entries.sort(key=lambda e: e.match_method != "primary")
    return _ensure_report_for_record(db, project_id, _get_project_raw_record(db, project_id, entries[0].raw_id))


def _report_progress(db: Database, project_id: str, raw_id: str) -> tuple[bool, int, bool]:
    """How much work a record's report already holds, so a merge keeps the richer one."""
    row = db.conn.execute(
        """
        SELECT r.retrieval_status,
               (SELECT COUNT(*) FROM extraction_value_versions v
                WHERE v.report_id = r.report_id AND v.is_human_verified = 1) AS verified
        FROM record_report_links l JOIN reports r ON r.report_id = l.report_id
        WHERE l.project_id = ? AND l.raw_id = ? AND l.is_active = 1
        """,
        (project_id, raw_id),
    ).fetchone()
    if row is None:
        return (False, 0, False)
    return (row["retrieval_status"] == "retrieved", row["verified"], row["retrieval_status"] == "not_retrieved")


def confirm_duplicate_pair(
    db: Database,
    project_id: str,
    raw_id_a: str,
    raw_id_b: str,
    *,
    reviewer_id: str | None = None,
    reason: str = "",
) -> Report:
    """Human-confirm a duplicate pair, linking both records to one Report with audit history."""
    _validate_reviewer(db, project_id, reviewer_id)
    rec_a = _get_project_raw_record(db, project_id, raw_id_a)
    rec_b = _get_project_raw_record(db, project_id, raw_id_b)
    if rec_a.raw_id == rec_b.raw_id:
        raise ValueError("Cannot merge a record with itself.")

    pair_key = _canonical_pair_key(raw_id_a, raw_id_b)
    primary, secondary = (rec_a, rec_b) if _deterministic_record_sort_key(rec_a) <= _deterministic_record_sort_key(rec_b) else (rec_b, rec_a)
    if _report_progress(db, project_id, secondary.raw_id) > _report_progress(db, project_id, primary.raw_id):
        primary, secondary = secondary, primary
    target_report = _ensure_report_for_record(db, project_id, primary)

    with db.transaction():
        db.conn.execute(
            "UPDATE record_report_links SET is_active = 0 WHERE project_id = ? AND raw_id = ? AND is_active = 1",
            (project_id, secondary.raw_id),
        )
        db.conn.execute(
            """
            INSERT INTO record_report_links (
                link_id, project_id, raw_id, report_id, match_method, similarity_score, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(raw_id, report_id) DO UPDATE SET
                is_active = 1, match_method = excluded.match_method
            """,
            (
                __import__("meta_engine.core.models", fromlist=["new_id"]).new_id(),
                project_id,
                secondary.raw_id,
                target_report.report_id,
                "human_confirmed_merge",
                100.0,
                1,
            ),
        )
        _merge_canonical_studies(db, project_id, primary.raw_id, secondary.raw_id, reviewer_id=reviewer_id)
        db.append_audit_event(
            project_id=project_id,
            entity_type="dedup_candidate",
            entity_id=pair_key,
            action="confirmed",
            actor_reviewer_id=reviewer_id,
            payload={
                "record_a_id": primary.raw_id,
                "record_b_id": secondary.raw_id,
                "target_report_id": target_report.report_id,
                "reason": reason,
            },
            _commit=False,
        )
    return target_report


def reject_duplicate_pair(
    db: Database,
    project_id: str,
    raw_id_a: str,
    raw_id_b: str,
    *,
    reviewer_id: str | None = None,
    reason: str = "",
) -> str:
    """Human-reject a duplicate candidate pair without deleting either source record."""
    _validate_reviewer(db, project_id, reviewer_id)
    _get_project_raw_record(db, project_id, raw_id_a)
    _get_project_raw_record(db, project_id, raw_id_b)
    pair_key = _canonical_pair_key(raw_id_a, raw_id_b)
    db.append_audit_event(
        project_id=project_id,
        entity_type="dedup_candidate",
        entity_id=pair_key,
        action="rejected",
        actor_reviewer_id=reviewer_id,
        payload={
            "record_a_id": raw_id_a,
            "record_b_id": raw_id_b,
            "reason": reason,
        },
    )
    return pair_key


def split_record_from_report(
    db: Database,
    project_id: str,
    raw_id: str,
    *,
    reviewer_id: str | None = None,
    reason: str = "",
) -> Report:
    """Reversibly split a merged raw record out into its own independent Report.

    Preserves the original `raw_records` row, deactivates the old link (`is_active=0`),
    creates a new Report from the original record metadata, and records a `dedup_split`
    audit event.
    """
    _validate_reviewer(db, project_id, reviewer_id)
    rec = _get_project_raw_record(db, project_id, raw_id)

    old_link = db.conn.execute(
        """
        SELECT report_id FROM record_report_links
        WHERE project_id = ? AND raw_id = ? AND is_active = 1
        ORDER BY created_at DESC LIMIT 1
        """,
        (project_id, raw_id),
    ).fetchone()
    old_report_id = old_link["report_id"] if old_link else None

    new_report = Report(
        project_id=project_id,
        doi=normalize_doi(rec.doi),
        pmid=normalize_pmid(rec.pmid),
        openalex_id=_extract_openalex_id(rec),
        title=rec.title,
        abstract=rec.abstract,
        authors=list(rec.authors),
        year=rec.year,
        journal=rec.journal,
    )
    with db.transaction():
        db.conn.execute(
            "UPDATE record_report_links SET is_active = 0 WHERE project_id = ? AND raw_id = ? AND is_active = 1",
            (project_id, raw_id),
        )
        db.conn.execute(
            """
            INSERT INTO reports (
                report_id, project_id, doi, pmid, openalex_id, title, abstract,
                authors_json, year, journal, report_type, pdf_path,
                retrieval_status, retrieval_reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_report.report_id,
                new_report.project_id,
                new_report.doi,
                new_report.pmid,
                new_report.openalex_id,
                new_report.title,
                new_report.abstract,
                __import__("json").dumps(new_report.authors),
                new_report.year,
                new_report.journal,
                new_report.report_type,
                new_report.pdf_path,
                new_report.retrieval_status.value,
                new_report.retrieval_reason,
                new_report.created_at,
            ),
        )
        db.conn.execute(
            """
            INSERT INTO record_report_links (
                link_id, project_id, raw_id, report_id, match_method, similarity_score, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """,
            (
                __import__("meta_engine.core.models", fromlist=["new_id"]).new_id(),
                project_id,
                raw_id,
                new_report.report_id,
                "human_split",
                100.0,
                1,
            ),
        )
        _split_canonical_study(db, project_id, rec)
        db.append_audit_event(
            project_id=project_id,
            entity_type="dedup_split",
            entity_id=raw_id,
            action="reversed_merge",
            actor_reviewer_id=reviewer_id,
            payload={
                "raw_id": raw_id,
                "previous_report_id": old_report_id,
                "new_report_id": new_report.report_id,
                "reason": reason,
            },
            _commit=False,
        )
    return new_report


def reverse_dedup_merge(
    db: Database,
    project_id: str,
    raw_id: str,
    *,
    reviewer_id: str | None = None,
    reason: str = "Reversed incorrect duplicate merge",
) -> Report:
    """Alias for `split_record_from_report` to reverse an incorrect merge without data loss."""
    return split_record_from_report(db, project_id, raw_id, reviewer_id=reviewer_id, reason=reason)


def deduplicate_project(
    db: Database,
    project_id: str,
    *,
    title_threshold: float = 92.0,
    auto_merge_fuzzy: bool = True,
) -> DedupSummary:
    """Run deterministic, incremental multi-pass deduplication over raw_records for a project.

    - Processes records in deterministic canonical order so repeated runs yield identical groupings.
    - Runs exact identifier passes (`doi` -> `pmid` -> `scopus_eid` -> `wos_ut`) before fuzzy matching.
    - Set `auto_merge_fuzzy=False` to leave fuzzy matches unresolved for human review via
      `find_duplicate_candidates()` / `confirm_duplicate_pair()` / `reject_duplicate_pair()`.
    - Records already present in `dedup_log` are skipped so re-running after a new search preserves
      existing canonical study IDs and screening decisions.
    """
    raw_records = sorted(db.list_raw_records(project_id), key=_deterministic_record_sort_key)
    existing_canonicals = db.list_canonical_studies(project_id)
    existing_log = db.list_dedup_log(project_id)
    logged_raw_ids = {entry.raw_id for entry in existing_log}
    pair_decisions = _load_pair_decisions(db, project_id)
    canonical_raw_ids: dict[str, set[str]] = {}
    for entry in existing_log:
        canonical_raw_ids.setdefault(entry.canonical_study_id, set()).add(entry.raw_id)

    by_id: dict[str, CanonicalStudy] = {}
    doi_index: dict[str, str] = {}
    pmid_index: dict[str, str] = {}
    eid_index: dict[str, str] = {}
    ut_index: dict[str, str] = {}
    trial_index: dict[str, str] = {}
    fuzzy_index: list[tuple[str, str, int | None, str | None]] = []

    def _index_study(study: CanonicalStudy) -> None:
        by_id[study.study_id] = study
        norm_d = normalize_doi(study.doi)
        if norm_d:
            doi_index[norm_d] = study.study_id
        norm_p = normalize_pmid(study.pmid)
        if norm_p:
            pmid_index[norm_p] = study.study_id
        fuzzy_index.append(
            (
                study.study_id,
                normalize_title(study.title),
                study.year,
                extract_first_author_surname(study.authors),
            )
        )

    for study in existing_canonicals:
        _index_study(study)

    # Backfill EID/UT indexes from already-logged raw records
    raw_by_id = {r.raw_id: r for r in raw_records}
    for entry in existing_log:
        rec_prev = raw_by_id.get(entry.raw_id)
        if rec_prev is None:
            continue
        eid = _extract_scopus_eid(rec_prev)
        if eid:
            eid_index.setdefault(eid, entry.canonical_study_id)
        ut = _extract_wos_ut(rec_prev)
        if ut:
            ut_index.setdefault(ut, entry.canonical_study_id)
        if trial := _trial_number(rec_prev):
            trial_index.setdefault(trial, entry.canonical_study_id)

    summary = DedupSummary(project_id=project_id)
    for rec in raw_records:
        if rec.raw_id in logged_raw_ids:
            continue

        norm_d = normalize_doi(rec.doi)
        norm_p = normalize_pmid(rec.pmid)
        norm_eid = _extract_scopus_eid(rec)
        norm_ut = _extract_wos_ut(rec)
        trial = _trial_number(rec)
        norm_t = normalize_title(rec.title)
        first_surname = extract_first_author_surname(rec.authors)

        matched_study_id: str | None = None
        match_method = "primary"
        similarity_score = 100.0

        # Pass 1: exact normalized DOI
        if norm_d and norm_d in doi_index:
            matched_study_id = doi_index[norm_d]
            match_method = "doi"
            similarity_score = 100.0
        # Pass 2: exact normalized PMID
        elif norm_p and norm_p in pmid_index:
            matched_study_id = pmid_index[norm_p]
            match_method = "pmid"
            similarity_score = 100.0
        # Pass 3: exact normalized Scopus EID
        elif norm_eid and norm_eid in eid_index:
            matched_study_id = eid_index[norm_eid]
            match_method = "scopus_eid"
            similarity_score = 100.0
        # Pass 4: exact normalized Web of Science UT
        elif norm_ut and norm_ut in ut_index:
            matched_study_id = ut_index[norm_ut]
            match_method = "wos_ut"
            similarity_score = 100.0
        # The same registration, found in two registers
        elif trial and trial in trial_index:
            matched_study_id = trial_index[trial]
            match_method = "registry_number"
            similarity_score = 100.0
        # Two registrations with different numbers are two trials, however alike their titles are
        elif trial:
            pass
        # Pass 5: fuzzy title (>= threshold) + year (+/- 1) + first author surname
        elif norm_t and rec.year is not None and first_surname:
            best_score = 0.0
            best_id: str | None = None
            for cand_id, cand_title, cand_year, cand_surname in fuzzy_index:
                if not cand_title or cand_year is None or not cand_surname:
                    continue
                if abs(rec.year - cand_year) > 1:
                    continue
                if first_surname != cand_surname:
                    continue
                # Never auto-merge records with conflicting valid DOIs or PMIDs
                cand_study = by_id[cand_id]
                cand_doi = normalize_doi(cand_study.doi)
                cand_pmid = normalize_pmid(cand_study.pmid)
                if norm_d and cand_doi and norm_d != cand_doi:
                    continue
                if norm_p and cand_pmid and norm_p != cand_pmid:
                    continue
                # Never auto-merge a pair explicitly rejected by a human reviewer
                if any(
                    pair_decisions.get(_canonical_pair_key(rec.raw_id, other_id)) == "rejected"
                    for other_id in canonical_raw_ids.get(cand_id, set())
                ):
                    continue
                score = float(fuzz.ratio(norm_t, cand_title))
                if score >= title_threshold and score > best_score:
                    best_score = score
                    best_id = cand_id
            if best_id is not None:
                if auto_merge_fuzzy:
                    matched_study_id = best_id
                    match_method = "fuzzy_title_year_author"
                    similarity_score = round(best_score, 2)
                else:
                    summary.ambiguous_candidates += 1

        if matched_study_id is not None:
            updated = _merge_into_canonical(by_id[matched_study_id], rec)
            db.upsert_canonical_study(updated)
            by_id[matched_study_id] = updated
            if updated.doi:
                doi_index.setdefault(normalize_doi(updated.doi), matched_study_id)  # type: ignore[arg-type]
            if updated.pmid:
                pmid_index.setdefault(normalize_pmid(updated.pmid), matched_study_id)  # type: ignore[arg-type]
            if norm_eid:
                eid_index.setdefault(norm_eid, matched_study_id)
            if norm_ut:
                ut_index.setdefault(norm_ut, matched_study_id)
            if trial:
                trial_index.setdefault(trial, matched_study_id)
            canonical_raw_ids.setdefault(matched_study_id, set()).add(rec.raw_id)
            summary.duplicates_removed += 1
        else:
            canonical = _canonical_from_record(project_id, rec)
            db.upsert_canonical_study(canonical)
            _index_study(canonical)
            if norm_eid:
                eid_index.setdefault(norm_eid, canonical.study_id)
            if norm_ut:
                ut_index.setdefault(norm_ut, canonical.study_id)
            if trial:
                trial_index.setdefault(trial, canonical.study_id)
            canonical_raw_ids.setdefault(canonical.study_id, set()).add(rec.raw_id)
            matched_study_id = canonical.study_id

        db.log_dedup(
            DedupLogEntry(
                project_id=project_id,
                raw_id=rec.raw_id,
                canonical_study_id=matched_study_id,
                match_method=match_method,
                similarity_score=similarity_score,
            )
        )
        logged_raw_ids.add(rec.raw_id)
        summary.raw_processed += 1
        summary.by_method[match_method] = summary.by_method.get(match_method, 0) + 1

    # Apply human confirmations made before dedup ran, or before confirmations reached screening
    for pair_key, decision in pair_decisions.items():
        if decision == "confirmed":
            with db.transaction():
                _merge_canonical_studies(db, project_id, *pair_key.split("::"))

    summary.canonical_count = len(db.list_canonical_studies(project_id))
    return summary
