"""Translate a PICO protocol or raw query into database-specific Boolean search strings.

Always ON for all 6 databases (PubMed, OpenAlex, Europe PMC, Scopus, Web of Science, Embase),
regardless of automated API connector gating flags.
"""

from __future__ import annotations

import re
from pydantic import BaseModel, Field

from meta_engine.core.frameworks import FRAMEWORKS
from meta_engine.core.models import DATABASES, PICO, REGISTERS, SourceDB

_BOOLEAN_OPS = {"AND", "OR", "NOT"}


class QueryValidationResult(BaseModel):
    """Deterministic syntax check for a Boolean search query."""

    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class QueryTranslation(BaseModel):
    """Inspectable query translation record preserving original query and diagnostics."""

    source_db: SourceDB
    original_query: str
    translated_query: str
    include_controlled_vocab: bool = False
    is_valid: bool = True
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _split_terms(raw: str) -> list[str]:
    """Split a PICO slot on top-level commas, semicolons, or explicit OR tokens.

    Preserves delimiters inside balanced quotes or parentheses so phrases like
    `"heart failure, chronic"` or `(type 1 OR type 2) diabetes` are not corrupted.
    """
    if not raw or not raw.strip():
        return []

    text = raw.strip()
    parts: list[str] = []
    buf: list[str] = []
    in_double = False
    in_single = False
    paren_depth = 0
    i = 0
    n = len(text)

    def _flush() -> None:
        chunk = "".join(buf).strip()
        buf.clear()
        if chunk:
            parts.append(chunk)

    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and (in_double or in_single):
            buf.append(ch)
            buf.append(text[i + 1])
            i += 2
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            i += 1
            continue
        if ch == "'" and not in_double:
            prev_alnum = i > 0 and text[i - 1].isalnum()
            next_alnum = i + 1 < n and text[i + 1].isalnum()
            if not in_single and (prev_alnum and next_alnum):
                buf.append(ch)
                i += 1
                continue
            in_single = not in_single
            buf.append(ch)
            i += 1
            continue
        if not in_double and not in_single:
            if ch == "(":
                paren_depth += 1
                buf.append(ch)
                i += 1
                continue
            if ch == ")" and paren_depth > 0:
                paren_depth -= 1
                buf.append(ch)
                i += 1
                continue
            if paren_depth == 0:
                if ch in (",", ";"):
                    _flush()
                    i += 1
                    continue
                # Check top-level explicit ` OR ` operator
                if text[i : i + 2].upper() == "OR":
                    prev_ok = i == 0 or text[i - 1].isspace()
                    next_ok = i + 2 >= n or text[i + 2].isspace()
                    if prev_ok and next_ok:
                        _flush()
                        i += 2
                        continue
        buf.append(ch)
        i += 1

    _flush()

    cleaned: list[str] = []
    for part in parts:
        term = part.strip()
        # Strip only matching outer quotes while preserving internal punctuation/quotes
        if len(term) >= 2 and ((term[0] == '"' and term[-1] == '"') or (term[0] == "'" and term[-1] == "'")):
            term = term[1:-1].strip()
        if term:
            cleaned.append(term)
    return cleaned


def _escape_double_quoted(term: str) -> str:
    return term.replace("\\", "\\\\").replace('"', '\\"')


def _escape_single_quoted(term: str) -> str:
    return term.replace("\\", "\\\\").replace("'", "\\'")


def _contains_boolean_group(term: str) -> bool:
    """Return True if term already contains a parenthesized Boolean sub-expression."""
    return "(" in term and ")" in term


def _quote_phrase(term: str, quote_char: str = '"') -> str:
    """Wrap multi-word or hyphenated terms in quotes with proper escaping.

    Leaves already-parenthesized Boolean expressions untouched to preserve meaning.
    """
    stripped = term.strip()
    if _contains_boolean_group(stripped):
        return stripped
    if " " in stripped or "-" in stripped or "," in stripped or ":" in stripped:
        if quote_char == "'":
            return f"'{_escape_single_quoted(stripped)}'"
        return f'"{_escape_double_quoted(stripped)}"'
    if quote_char == "'" and "'" in stripped:
        return f"'{_escape_single_quoted(stripped)}'"
    if quote_char == '"' and '"' in stripped:
        return f'"{_escape_double_quoted(stripped)}"'
    return stripped


def validate_query_syntax(query: str) -> QueryValidationResult:
    """Validate balanced parentheses, quotes, empty groups, and dangling Boolean operators."""
    errors: list[str] = []
    warnings: list[str] = []

    if not query or not query.strip():
        return QueryValidationResult(is_valid=True, errors=[], warnings=["Query string is empty."])

    in_double = False
    in_single = False
    paren_depth = 0
    empty_group_check = False

    i = 0
    n = len(query)
    while i < n:
        ch = query[i]
        if ch == "\\" and i + 1 < n and (in_double or in_single):
            i += 2
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            empty_group_check = False
            i += 1
            continue
        if ch == "'" and not in_double:
            # Treat intra-word apostrophes (Alzheimer's) and plural possessives (patients') as non-delimiters
            prev_alnum = i > 0 and query[i - 1].isalnum()
            next_alnum = i + 1 < n and query[i + 1].isalnum()
            next_ws_or_end = i + 1 >= n or query[i + 1].isspace() or query[i + 1] in ",;)"
            if not in_single and prev_alnum and (next_alnum or next_ws_or_end):
                i += 1
                continue
            in_single = not in_single
            empty_group_check = False
            i += 1
            continue
        if not in_double and not in_single:
            if ch == "(":
                paren_depth += 1
                empty_group_check = True
            elif ch == ")":
                if empty_group_check:
                    errors.append("Query contains an empty parenthesis group '()'.")
                paren_depth -= 1
                if paren_depth < 0:
                    errors.append("Unbalanced parentheses: extra closing ')'.")
                    paren_depth = 0
                empty_group_check = False
            elif not ch.isspace():
                empty_group_check = False
        i += 1

    if paren_depth > 0:
        errors.append(f"Unbalanced parentheses: missing {paren_depth} closing ')'.")
    if in_double:
        errors.append('Unbalanced double quotes: missing closing \'"\'.')
    if in_single:
        errors.append("Unbalanced single quotes: missing closing \"'\".")

    stripped = query.strip()
    first_tok = stripped.split(None, 1)[0].strip("()").upper() if stripped else ""
    last_tok = stripped.rsplit(None, 1)[-1].strip("()").upper() if stripped else ""
    if first_tok in ("AND", "OR"):
        errors.append(f"Query cannot start with Boolean operator '{first_tok}'.")
    if last_tok in _BOOLEAN_OPS:
        errors.append(f"Query cannot end with dangling Boolean operator '{last_tok}'.")

    # Detect malformed adjacent or dangling Boolean operators inside groups
    if re.search(r"\b(?:AND|OR)\s+(?:AND|OR)\b", stripped, flags=re.IGNORECASE):
        errors.append("Query contains adjacent Boolean operators.")
    if re.search(r"\b(?:AND|OR|NOT)\s*\)", stripped, flags=re.IGNORECASE):
        errors.append("Query contains a dangling Boolean operator before ')'.")
    if re.search(r"\(\s*(?:AND|OR)\b", stripped, flags=re.IGNORECASE):
        errors.append("Query contains a leading Boolean operator right after '('.")

    return QueryValidationResult(is_valid=not errors, errors=errors, warnings=warnings)


def _pico_groups(pico: PICO) -> list[list[str]]:
    """Collect non-empty concept groups from the question.

    Only the parts that abstracts reliably name are searched. The place, the comparison
    and the time are often missing there, so requiring them would lose eligible studies.
    """
    raw_fields = [getattr(pico, name) for name in FRAMEWORKS[pico.framework]["searched"]]
    groups: list[list[str]] = []
    for field in raw_fields:
        terms = _split_terms(field)
        if terms:
            groups.append(terms)
    return groups


def _pico_summary(pico: PICO) -> str:
    if pico.framework != "pico":
        return " | ".join(f"{name}={value}" for name, value in pico.elements() if value.strip())
    parts = [
        f"P={pico.population}" if pico.population.strip() else "",
        f"I={pico.intervention}" if pico.intervention.strip() else "",
        f"C={pico.comparison}" if pico.comparison.strip() else "",
        f"O={pico.outcome}" if pico.outcome.strip() else "",
        f"S={pico.study_design}" if pico.study_design.strip() else "",
    ]
    return " | ".join(p for p in parts if p)


def build_pubmed_query(pico: PICO, *, include_mesh: bool = True) -> str:
    """Build a PubMed Boolean query using [tiab] and optional [Mesh] field tags."""
    groups = _pico_groups(pico)
    clauses: list[str] = []
    for terms in groups:
        parts: list[str] = []
        for term in terms:
            if _contains_boolean_group(term):
                parts.append(term.strip())
                continue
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
    """Build a title/abstract Boolean search, ending in the years when the protocol sets them."""
    groups = _pico_groups(pico)
    clauses: list[str] = []
    for terms in groups:
        formatted = [_quote_phrase(term, '"') for term in terms]
        clauses.append("(" + " OR ".join(formatted) + ")")
    query = " AND ".join(clauses)
    if query and (pico.start_year is not None or pico.end_year is not None):
        query += f" AND publication_year:{pico.start_year or ''}-{pico.end_year or ''}"
    return query


def build_europepmc_query(pico: PICO) -> str:
    """Search titles and abstracts for what PubMed does not have, mainly preprints. Without the last part it finds the PubMed papers again."""
    clauses = []
    for terms in _pico_groups(pico):
        parts = [t.strip() if _contains_boolean_group(t) else f"TITLE_ABS:{_quote_phrase(t, chr(34))}" for t in terms]
        clauses.append("(" + " OR ".join(parts) + ")")
    if not clauses:
        return ""
    query = " AND ".join(clauses)
    if pico.start_year is not None or pico.end_year is not None:
        query += f" AND PUB_YEAR:[{pico.start_year or 1800} TO {pico.end_year or 2100}]"
    return query + " NOT SRC:MED"


def build_register_query(pico: PICO, db: SourceDB) -> str:
    """Without the years of the protocol: a trial is registered long before its paper."""
    groups = _pico_groups(pico)[:2]  # the outcome and the comparison are often missing in a register
    if db == SourceDB.ICTRP:  # its search has no brackets and looks for synonyms itself
        return " AND ".join(_quote_phrase(terms[0], '"') for terms in groups)
    return " AND ".join("(" + " OR ".join(t.strip() if _contains_boolean_group(t) else _quote_phrase(t, '"') for t in terms) + ")" for terms in groups)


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
            stripped = term.strip()
            if _contains_boolean_group(stripped):
                parts.append(stripped)
                continue
            quoted = f"'{_escape_single_quoted(stripped)}'"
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


def build_site_query(pico: PICO, db: SourceDB) -> str:
    """The search for a database that is searched on its own site: CENTRAL, CINAHL, PsycInfo, LILACS and Google Scholar."""
    groups = _pico_groups(pico)
    if not groups:
        return ""
    quoted = [[_quote_phrase(t, '"') for t in terms] for terms in groups]
    start, end = pico.start_year, pico.end_year
    years = start is not None or end is not None
    if db == SourceDB.CENTRAL:  # the years go in the date box of the Cochrane Library
        return " AND ".join("(" + " OR ".join(f"{t}:ti,ab,kw" for t in terms) + ")" for terms in quoted)
    if db in (SourceDB.CINAHL, SourceDB.PSYCINFO):
        query = " AND ".join("(" + " OR ".join(f"TI {t} OR AB {t}" for t in terms) + ")" for terms in quoted)
        return query + (f" AND DT {start or 1900}-{end or 2100}" if years else "")
    if db == SourceDB.LILACS:
        query = " AND ".join("tw:(" + " OR ".join(terms) + ")" for terms in quoted) + ' AND db:("LILACS")'
        return query + (f" AND year_cluster:[{start or 1900} TO {end or 2100}]" if years else "")
    return " ".join("(" + " OR ".join(terms[:3]) + ")" for terms in quoted)[:256]  # Google Scholar


def build_query(
    pico: PICO,
    source_db: SourceDB | str,
    *,
    include_controlled_vocab: bool = True,
) -> str:
    """Generate a syntax-valid Boolean query for the requested database."""
    db = source_db if isinstance(source_db, SourceDB) else SourceDB(source_db.strip().lower())
    if db == SourceDB.PUBMED:
        return build_pubmed_query(pico, include_mesh=include_controlled_vocab)
    if db == SourceDB.OPENALEX:
        return build_openalex_query(pico)
    if db == SourceDB.EUROPEPMC:
        return build_europepmc_query(pico)
    if db in REGISTERS:
        return build_register_query(pico, db)
    if db == SourceDB.SCOPUS:
        return build_scopus_query(pico)
    if db == SourceDB.WOS:
        return build_wos_query(pico)
    if db == SourceDB.EMBASE:
        return build_embase_query(pico, include_emtree=include_controlled_vocab)
    if db in (SourceDB.SEMANTIC, SourceDB.ARXIV, SourceDB.CROSSREF, SourceDB.DATACITE):
        from meta_engine.connectors.search_builder import suggest  # it uses this module

        return str(suggest(pico, db)["query"])
    if db in (SourceDB.CENTRAL, SourceDB.CINAHL, SourceDB.PSYCINFO, SourceDB.LILACS, SourceDB.SCHOLAR):
        return build_site_query(pico, db)
    raise ValueError(f"Unsupported database: {source_db}")


def build_query_translation(
    pico: PICO,
    source_db: SourceDB | str,
    *,
    include_controlled_vocab: bool = False,
) -> QueryTranslation:
    """Build an inspectable, validated query translation from PICO.

    Controlled vocabulary tagging (`[Mesh]` / `/exp`) defaults to False here so
    mappings are explicit rather than silently invented.
    """
    db = source_db if isinstance(source_db, SourceDB) else SourceDB(source_db.strip().lower())
    translated = build_query(pico, db, include_controlled_vocab=include_controlled_vocab)
    validation = validate_query_syntax(translated)
    warnings = list(validation.warnings)
    if include_controlled_vocab and db in (SourceDB.PUBMED, SourceDB.EMBASE):
        vocab = "MeSH" if db == SourceDB.PUBMED else "Emtree"
        warnings.append(
            f"Controlled vocabulary ({vocab}) tags were applied verbatim to protocol terms; "
            "verify official subject headings before final retrieval."
        )
    return QueryTranslation(
        source_db=db,
        original_query=_pico_summary(pico),
        translated_query=translated,
        include_controlled_vocab=include_controlled_vocab,
        is_valid=validation.is_valid,
        errors=validation.errors,
        warnings=warnings,
    )


def translate_raw_query(query: str, source_db: SourceDB | str) -> QueryTranslation:
    """Validate and inspect a user-supplied raw query for a target database without altering meaning."""
    db = source_db if isinstance(source_db, SourceDB) else SourceDB(source_db.strip().lower())
    preserved = query.strip()
    validation = validate_query_syntax(preserved)
    warnings = list(validation.warnings)

    # Detect provider-specific syntax mismatches without silently rewriting meaning
    low = preserved.lower()
    if db != SourceDB.PUBMED and re.search(r"\[(?:mesh|tiab|dp|pt|tw)\]", low):
        warnings.append(
            f"PubMed field tag detected in query targeting '{db.value}'; review syntax before submission."
        )
    if db != SourceDB.SCOPUS and "title-abs-key(" in low:
        warnings.append(
            f"Scopus 'TITLE-ABS-KEY()' wrapper detected in query targeting '{db.value}'."
        )
    if db != SourceDB.WOS and re.search(r"\bts\s*=\s*\(", low):
        warnings.append(
            f"Web of Science 'TS=()' syntax detected in query targeting '{db.value}'."
        )
    if db != SourceDB.EMBASE and re.search(r"(?:/exp\b|:ti,ab,kw\b)", low):
        warnings.append(
            f"Embase syntax ('/exp' or ':ti,ab,kw') detected in query targeting '{db.value}'."
        )

    return QueryTranslation(
        source_db=db,
        original_query=query,
        translated_query=preserved,
        include_controlled_vocab=False,
        is_valid=validation.is_valid,
        errors=validation.errors,
        warnings=warnings,
    )


def build_all_queries(pico: PICO, *, include_controlled_vocab: bool = True) -> dict[SourceDB, str]:
    """Generate Boolean queries for all 6 supported databases."""
    return {db: build_query(pico, db, include_controlled_vocab=include_controlled_vocab) for db in DATABASES}
