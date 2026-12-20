"""Universal file importer (.ris, .nbib, .csv, .xlsx) -> RawRecord + SearchRun.

Always ON for all 5 databases (PubMed, OpenAlex, Scopus, WoS, Embase)
regardless of automated API connector gating flags.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pandas as pd
import rispy

from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB

_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")

_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "title": ("title", "ti", "article title", "document title", "primary_title"),
    "abstract": ("abstract", "ab", "summary"),
    "doi": ("doi", "di", "do"),
    "pmid": ("pmid", "pubmed id", "pubmed_id", "accession number"),
    "authors": ("authors", "author", "au", "author full names"),
    "year": ("year", "py", "publication year", "pub_year", "date"),
    "journal": ("journal", "so", "source title", "source", "secondary_title", "journal title", "jt"),
    "external_id": ("external_id", "id", "eid", "ut", "accession"),
}


def _normalize_doi(raw: Any) -> str | None:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    text = str(raw).strip()
    if not text:
        return None
    text = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^doi:\s*", "", text, flags=re.IGNORECASE)
    return text.strip().lower() or None


def _clean_str(raw: Any) -> str | None:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    text = str(raw).strip()
    return text or None


def _parse_year(raw: Any) -> int | None:
    text = _clean_str(raw)
    if not text:
        return None
    match = _YEAR_RE.search(text)
    return int(match.group(0)) if match else None


def _split_authors(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(a).strip() for a in raw if str(a).strip()]
    text = _clean_str(raw)
    if not text:
        return []
    # Split on semicolon or newline first (common in Scopus/WoS/Embase exports)
    if ";" in text or "\n" in text:
        parts = re.split(r"[;\n]+", text)
    else:
        parts = text.split(",")
    return [p.strip() for p in parts if p.strip()]


def parse_ris(
    content: str,
    *,
    run_id: str,
    project_id: str,
    source_db: SourceDB,
) -> list[RawRecord]:
    """Parse RIS content using rispy into RawRecord models."""
    entries = rispy.load(io.StringIO(content))
    records: list[RawRecord] = []
    for entry in entries:
        title = (
            _clean_str(entry.get("title"))
            or _clean_str(entry.get("primary_title"))
            or ""
        )
        abstract = (
            _clean_str(entry.get("abstract"))
            or _clean_str(entry.get("notes_abstract"))
        )
        doi = _normalize_doi(entry.get("doi"))
        authors = _split_authors(entry.get("authors") or entry.get("first_authors"))
        year = _parse_year(entry.get("year") or entry.get("publication_year"))
        journal = (
            _clean_str(entry.get("journal_name"))
            or _clean_str(entry.get("secondary_title"))
            or _clean_str(entry.get("alternate_title1"))
        )
        pmid = _clean_str(entry.get("accession_number"))
        external_id = _clean_str(entry.get("id")) or pmid or doi

        records.append(
            RawRecord(
                run_id=run_id,
                project_id=project_id,
                source_db=source_db,
                external_id=external_id,
                doi=doi,
                pmid=pmid if (pmid and pmid.isdigit()) else None,
                title=title,
                abstract=abstract,
                authors=authors,
                year=year,
                journal=journal,
                raw_payload=dict(entry),
            )
        )
    return records


def parse_nbib(
    content: str,
    *,
    run_id: str,
    project_id: str,
    source_db: SourceDB,
) -> list[RawRecord]:
    """Parse PubMed MEDLINE/.nbib tagged text format into RawRecord models."""
    blocks = re.split(r"\r?\n\s*\r?\n", content.strip())
    records: list[RawRecord] = []

    for block in blocks:
        if not block.strip():
            continue
        fields: dict[str, list[str]] = {}
        current_tag: str | None = None
        for line in block.splitlines():
            match = re.match(r"^([A-Z]{2,4})\s*-\s?(.*)$", line)
            if match:
                current_tag = match.group(1)
                fields.setdefault(current_tag, []).append(match.group(2).strip())
            elif current_tag and (line.startswith("      ") or line.startswith("\t")):
                fields[current_tag][-1] += " " + line.strip()

        if not fields:
            continue

        pmid = _clean_str(fields.get("PMID", [None])[0])
        title = " ".join(fields.get("TI", [])).strip()
        abstract = " ".join(fields.get("AB", [])).strip() or None
        authors = [a.strip() for a in (fields.get("FAU") or fields.get("AU") or []) if a.strip()]
        year = _parse_year(fields.get("DP", [None])[0])
        journal = _clean_str(fields.get("JT", [None])[0]) or _clean_str(fields.get("TA", [None])[0])

        doi: str | None = None
        for aid in fields.get("AID", []) + fields.get("LID", []):
            if "[doi]" in aid.lower():
                doi = _normalize_doi(re.sub(r"\s*\[doi\]\s*$", "", aid, flags=re.IGNORECASE))
                break

        records.append(
            RawRecord(
                run_id=run_id,
                project_id=project_id,
                source_db=source_db,
                external_id=pmid or doi,
                doi=doi,
                pmid=pmid,
                title=title,
                abstract=abstract,
                authors=authors,
                year=year,
                journal=journal,
                raw_payload=fields,
            )
        )

    return records


def _resolve_column(columns: list[str], canonical_name: str) -> str | None:
    lower_map = {col.strip().lower(): col for col in columns}
    for alias in _COLUMN_ALIASES[canonical_name]:
        if alias in lower_map:
            return lower_map[alias]
    return None


def parse_dataframe(
    df: pd.DataFrame,
    *,
    run_id: str,
    project_id: str,
    source_db: SourceDB,
) -> list[RawRecord]:
    """Normalize a pandas DataFrame (from CSV/XLSX) into RawRecord models."""
    columns = [str(c) for c in df.columns]
    col_map = {name: _resolve_column(columns, name) for name in _COLUMN_ALIASES}

    records: list[RawRecord] = []
    for row_dict in df.to_dict(orient="records"):
        def _get(field: str) -> Any:
            col = col_map[field]
            return row_dict.get(col) if col is not None else None

        doi = _normalize_doi(_get("doi"))
        pmid_raw = _clean_str(_get("pmid"))
        pmid = pmid_raw if (pmid_raw and pmid_raw.isdigit()) else None
        title = _clean_str(_get("title")) or ""
        abstract = _clean_str(_get("abstract"))
        authors = _split_authors(_get("authors"))
        year = _parse_year(_get("year"))
        journal = _clean_str(_get("journal"))
        external_id = _clean_str(_get("external_id")) or pmid or doi

        safe_payload = {
            str(k): (None if (isinstance(v, float) and pd.isna(v)) else v)
            for k, v in row_dict.items()
        }

        records.append(
            RawRecord(
                run_id=run_id,
                project_id=project_id,
                source_db=source_db,
                external_id=external_id,
                doi=doi,
                pmid=pmid,
                title=title,
                abstract=abstract,
                authors=authors,
                year=year,
                journal=journal,
                raw_payload=safe_payload,
            )
        )
    return records


def _detect_method(filename: str) -> SearchMethod:
    ext = Path(filename).suffix.lower()
    if ext == ".ris":
        return SearchMethod.RIS
    if ext == ".nbib":
        return SearchMethod.NBIB
    if ext == ".csv":
        return SearchMethod.CSV
    if ext in (".xlsx", ".xls"):
        return SearchMethod.XLSX
    raise ValueError(
        f"Unsupported import format '{ext}' for '{filename}'. "
        "Supported formats: .ris, .nbib, .csv, .xlsx"
    )


def import_records_from_path(
    db: Database,
    project_id: str,
    file_path: str | Path,
    source_db: SourceDB | str,
    *,
    query_string: str | None = None,
) -> tuple[SearchRun, list[RawRecord]]:
    """Import a .ris, .nbib, .csv, or .xlsx export file into SQLite and log a SearchRun."""
    path = Path(file_path)
    source = source_db if isinstance(source_db, SourceDB) else SourceDB(source_db.strip().lower())
    method = _detect_method(path.name)

    run = SearchRun(
        project_id=project_id,
        source_db=source,
        method=method,
        query_string=query_string,
        source_filename=path.name,
        raw_hit_count=0,
    )

    if method == SearchMethod.RIS:
        text = path.read_text(encoding="utf-8-sig")
        records = parse_ris(text, run_id=run.run_id, project_id=project_id, source_db=source)
    elif method == SearchMethod.NBIB:
        text = path.read_text(encoding="utf-8-sig")
        records = parse_nbib(text, run_id=run.run_id, project_id=project_id, source_db=source)
    elif method == SearchMethod.CSV:
        df = pd.read_csv(path, dtype=str)
        records = parse_dataframe(df, run_id=run.run_id, project_id=project_id, source_db=source)
    else:  # XLSX
        df = pd.read_excel(path, dtype=str)
        records = parse_dataframe(df, run_id=run.run_id, project_id=project_id, source_db=source)

    run = run.model_copy(update={"raw_hit_count": len(records)})
    db.create_search_run(run)
    db.insert_raw_records(records)
    return run, records
