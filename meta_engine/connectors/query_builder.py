"""Translate a PICO protocol into database-specific Boolean search strings.

Always ON for all 5 databases (PubMed, OpenAlex, Scopus, Web of Science, Embase),
regardless of automated API connector gating flags.
"""

from __future__ import annotations

import re

from meta_engine.core.models import PICO, SourceDB

_SPLIT_RE = re.compile(r"\s*(?:\bOR\b|;|,)\s*", flags=re.IGNORECASE)


def _split_terms(raw: str) -> list[str]:
    """Split a PICO slot on commas, semicolons, or explicit OR tokens."""
    if not raw or not raw.strip():
        return []
    cleaned: list[str] = []
    for part in _SPLIT_RE.split(raw.strip()):
        term = part.strip().strip('"').strip("'")
        if term:
            cleaned.append(term)
    return cleaned


def _quote_phrase(term: str, quote_char: str = '"') -> str:
    """Wrap multi-word terms in quotes if not already quoted."""
    if " " in term or "-" in term:
        return f"{quote_char}{term}{quote_char}"
    return term


def _pico_groups(pico: PICO) -> list[list[str]]:
    """Collect non-empty concept groups from PICO fields."""
    raw_fields = [
        pico.population,
        pico.intervention,
        pico.comparison,
        pico.outcome,
        pico.study_design,
    ]
    groups: list[list[str]] = []
    for field in raw_fields:
        terms = _split_terms(field)
        if terms:
            groups.append(terms)
    return groups


def build_pubmed_query(pico: PICO, *, include_mesh: bool = True) -> str:
    """Build a PubMed Boolean query using [tiab] and optional [Mesh] field tags."""
    groups = _pico_groups(pico)
    clauses: list[str] = []
    for terms in groups:
        parts: list[str] = []
        for term in terms:
            quoted = _quote_phrase(term, '"')
            if include_mesh:
                parts.append(f"({quoted}[tiab] OR {quoted}[Mesh])")
            else:
                parts.append(f"{quoted}[tiab]")
        clauses.append("(" + " OR ".join(parts) + ")")

    if not clauses:
        return ""

    query = " AND ".join(clauses)
    if pico.start_year is not None or pico.end_year is not None:
        start = pico.start_year if pico.start_year is not None else 1900
        end = pico.end_year if pico.end_year is not None else 3000
        query += f' AND ("{start}"[dp] : "{end}"[dp])'
    return query


def build_openalex_query(pico: PICO) -> str:
    """Build a Boolean search string compatible with OpenAlex's `search` parameter."""
    groups = _pico_groups(pico)
    clauses: list[str] = []
    for terms in groups:
        formatted = [_quote_phrase(term, '"') for term in terms]
        clauses.append("(" + " OR ".join(formatted) + ")")
    return " AND ".join(clauses)


def build_scopus_query(pico: PICO) -> str:
    """Build a Scopus TITLE-ABS-KEY(...) Boolean search string."""
    groups = _pico_groups(pico)
    if not groups:
        return ""
    clauses: list[str] = []
    for terms in groups:
        formatted = [_quote_phrase(term, '"') for term in terms]
        clauses.append("(" + " OR ".join(formatted) + ")")
    query = "TITLE-ABS-KEY(" + " AND ".join(clauses) + ")"
    if pico.start_year is not None:
        query += f" AND PUBYEAR > {pico.start_year - 1}"
    if pico.end_year is not None:
        query += f" AND PUBYEAR < {pico.end_year + 1}"
    return query


def build_wos_query(pico: PICO) -> str:
    """Build a Web of Science TS=(...) topic search string."""
    groups = _pico_groups(pico)
    if not groups:
        return ""
    clauses: list[str] = []
    for terms in groups:
        formatted = [_quote_phrase(term, '"') for term in terms]
        clauses.append("(" + " OR ".join(formatted) + ")")
    query = "TS=(" + " AND ".join(clauses) + ")"
    if pico.start_year is not None or pico.end_year is not None:
        start = pico.start_year if pico.start_year is not None else 1900
        end = pico.end_year if pico.end_year is not None else 2100
        query += f" AND PY=({start}-{end})"
    return query


def build_embase_query(pico: PICO, *, include_emtree: bool = True) -> str:
    """Build an Embase Boolean search string using :ti,ab,kw and optional /exp."""
    groups = _pico_groups(pico)
    if not groups:
        return ""
    clauses: list[str] = []
    for terms in groups:
        parts: list[str] = []
        for term in terms:
            # Embase prefers single-quoted phrases.
            quoted = f"'{term}'"
            if include_emtree:
                parts.append(f"({quoted}/exp OR {quoted}:ti,ab,kw)")
            else:
                parts.append(f"{quoted}:ti,ab,kw")
        clauses.append("(" + " OR ".join(parts) + ")")
    query = " AND ".join(clauses)
    if pico.start_year is not None or pico.end_year is not None:
        start = pico.start_year if pico.start_year is not None else 1900
        end = pico.end_year if pico.end_year is not None else 2100
        query += f" AND [{start}-{end}]/py"
    return query


def build_query(pico: PICO, source_db: SourceDB | str) -> str:
    """Generate a syntax-valid Boolean query for the requested database."""
    db = source_db if isinstance(source_db, SourceDB) else SourceDB(source_db.strip().lower())
    if db == SourceDB.PUBMED:
        return build_pubmed_query(pico)
    if db == SourceDB.OPENALEX:
        return build_openalex_query(pico)
    if db == SourceDB.SCOPUS:
        return build_scopus_query(pico)
    if db == SourceDB.WOS:
        return build_wos_query(pico)
    if db == SourceDB.EMBASE:
        return build_embase_query(pico)
    raise ValueError(f"Unsupported database: {source_db}")


def build_all_queries(pico: PICO) -> dict[SourceDB, str]:
    """Generate Boolean queries for all 5 supported databases."""
    return {db: build_query(pico, db) for db in SourceDB}
