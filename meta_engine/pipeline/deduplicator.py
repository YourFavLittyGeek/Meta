"""Multi-pass bibliographic deduplicator with full SQLite audit logging.

Passes:
  1. Normalized DOI (exact match)
  2. Normalized PMID (exact match)
  3. Fuzzy Title (rapidfuzz ratio >= 92%) + Year (+/- 1) + First Author Surname
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    DedupLogEntry,
    RawRecord,
    SourceDB,
    StudyStatus,
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", flags=re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]")
_WHITESPACE_RE = re.compile(r"\s+")
_ALPHA_TOKEN_RE = re.compile(r"[a-z]+(?:-[a-z]+)?")


def normalize_doi(raw: str | None) -> str | None:
    """Normalize a DOI string for exact matching."""
    if not raw:
        return None
    cleaned = raw.strip()
    cleaned = _DOI_PREFIX_RE.sub("", cleaned)
    cleaned = cleaned.strip().rstrip(".").lower()
    return cleaned or None


def normalize_pmid(raw: str | None) -> str | None:
    """Normalize a PMID string to digits only."""
    if not raw:
        return None
    digits = re.sub(r"\D+", "", str(raw).strip())
    return digits or None


def normalize_title(raw: str | None) -> str:
    """Lowercase, strip HTML/accents/punctuation, and collapse whitespace."""
    if not raw:
        return ""
    text = _HTML_TAG_RE.sub(" ", raw)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = _NON_ALNUM_RE.sub(" ", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def extract_first_author_surname(authors: list[str]) -> str | None:
    """Extract normalized surname from the first author entry.

    Handles common bibliographic formats:
    - "Smith, John A." -> "smith"
    - "Smith JA"       -> "smith"
    - "John A. Smith"  -> "smith"
    """
    if not authors:
        return None
    first = authors[0].strip()
    if not first:
        return None
    ascii_name = unicodedata.normalize("NFKD", first).encode("ascii", "ignore").decode("ascii").lower()
    if "," in ascii_name:
        surname_part = ascii_name.split(",", 1)[0].strip()
        tokens = _ALPHA_TOKEN_RE.findall(surname_part)
        return tokens[-1] if tokens else None

    tokens = _ALPHA_TOKEN_RE.findall(ascii_name)
    if not tokens:
        return None
    # Format "Smith JJV" or "Smith J" (initials at the end)
    if len(tokens) >= 2 and len(tokens[-1]) <= 3 and len(tokens[0]) > 2:
        if len(tokens) == 2 or all(len(t) <= 2 for t in tokens[1:]):
            return tokens[0]
    # Format "John Smith" or "John A Smith"
    return tokens[-1]


def _extract_openalex_id(record: RawRecord) -> str | None:
    if record.source_db == SourceDB.OPENALEX and record.external_id:
        ext = record.external_id.rstrip("/").split("/")[-1]
        if ext.upper().startswith("W"):
            return ext
    return None


@dataclass
class DedupSummary:
    """PRISMA-reconciled summary returned by deduplicate_project()."""

    project_id: str
    raw_processed: int = 0
    canonical_count: int = 0
    duplicates_removed: int = 0
    by_method: dict[str, int] = field(default_factory=dict)


def _merge_into_canonical(canonical: CanonicalStudy, record: RawRecord) -> CanonicalStudy:
    """Merge metadata and source attribution from a duplicate raw record."""
    source_val = record.source_db.value
    sources = sorted(set(canonical.sources) | {source_val})

    doi = canonical.doi or normalize_doi(record.doi)
    pmid = canonical.pmid or normalize_pmid(record.pmid)
    openalex_id = canonical.openalex_id or _extract_openalex_id(record)

    # Prefer the richer/longer abstract if available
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


def deduplicate_project(
    db: Database,
    project_id: str,
    *,
    title_threshold: float = 92.0,
) -> DedupSummary:
    """Run incremental multi-pass deduplication over raw_records for a project.

    Records already present in `dedup_log` are skipped so re-running after a
    new search run preserves existing canonical study IDs and screening decisions.
    """
    raw_records = db.list_raw_records(project_id)
    existing_canonicals = db.list_canonical_studies(project_id)
    existing_log = db.list_dedup_log(project_id)
    logged_raw_ids = {entry.raw_id for entry in existing_log}

    # Build lookup indexes from existing canonical studies
    by_id: dict[str, CanonicalStudy] = {}
    doi_index: dict[str, str] = {}
    pmid_index: dict[str, str] = {}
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

    summary = DedupSummary(project_id=project_id)
    for rec in raw_records:
        if rec.raw_id in logged_raw_ids:
            continue

        norm_d = normalize_doi(rec.doi)
        norm_p = normalize_pmid(rec.pmid)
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
        # Pass 3: fuzzy title (>= 92%) + year (+/- 1) + first author surname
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
                score = float(fuzz.ratio(norm_t, cand_title))
                if score >= title_threshold and score > best_score:
                    best_score = score
                    best_id = cand_id
            if best_id is not None:
                matched_study_id = best_id
                match_method = "fuzzy_title_year_author"
                similarity_score = round(best_score, 2)

        if matched_study_id is not None:
            updated = _merge_into_canonical(by_id[matched_study_id], rec)
            db.upsert_canonical_study(updated)
            by_id[matched_study_id] = updated
            # Backfill newly gained identifiers into indexes
            if updated.doi:
                doi_index.setdefault(normalize_doi(updated.doi), matched_study_id)  # type: ignore[arg-type]
            if updated.pmid:
                pmid_index.setdefault(normalize_pmid(updated.pmid), matched_study_id)  # type: ignore[arg-type]
            summary.duplicates_removed += 1
        else:
            canonical = CanonicalStudy(
                project_id=project_id,
                doi=norm_d,
                pmid=norm_p,
                openalex_id=_extract_openalex_id(rec),
                title=rec.title,
                abstract=rec.abstract,
                authors=list(rec.authors),
                year=rec.year,
                journal=rec.journal,
                sources=[rec.source_db.value],
                status=StudyStatus.PENDING_SCREEN,
            )
            db.upsert_canonical_study(canonical)
            _index_study(canonical)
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

    summary.canonical_count = len(by_id)
    return summary
