"""Universal file importer (.ris, .nbib, .bib, EndNote .xml and .enw, .csv, .xlsx) -> RawRecord + SearchRun.

Always ON for every database and register,
regardless of automated API connector gating flags.
"""

from __future__ import annotations

import io
import re
import unicodedata
import xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path
from typing import Any

import pandas as pd
import rispy

from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB

_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")

_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "title": ("title", "ti", "article title", "document title", "primary_title"),
    "abstract": ("abstract", "ab", "summary", "abstract note"),
    "doi": ("doi", "di", "do"),
    "pmid": ("pmid", "pubmed id", "pubmed_id", "accession number", "pm"),
    "authors": ("authors", "author", "au", "author full names"),
    "year": ("year", "py", "publication year", "pub_year", "date"),
    "journal": ("journal", "so", "source title", "source", "secondary_title", "journal title", "jt", "publication title"),
    "external_id": ("external_id", "id", "eid", "ut", "ut (unique wos id)", "accession"),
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


_INITIALS = re.compile(r"(?:[^\W\d_]\.?[\s-]?){1,4}")
_PARTICLE = re.compile(r"(?:van|von|der|den|de|del|della|di|da|dos|la|le|el|al|bin|ibn|ter|ten)\s", re.I)


def _is_initials(text: str) -> bool:
    return text == text.upper() and bool(_INITIALS.fullmatch(text))


def _split_at_commas(text: str) -> list[str]:
    """'Smith, John' is one author, 'Smith J, Doe K' and 'John Smith, Jane Doe' are two."""
    parts = [p.strip() for p in text.split(",") if p.strip()]
    pairs = list(zip(parts[::2], parts[1::2], strict=False))
    if len(parts) % 2 == 0 and all(_is_initials(b) and not _is_initials(a.split()[-1]) for a, b in pairs):
        return [f"{a}, {b}" for a, b in pairs]  # Smith, J., Doe, K.
    if len(parts) == 2 and not _is_initials(parts[0].split()[-1]) and (_PARTICLE.match(parts[0]) or any(" " not in p for p in parts)):
        return [", ".join(parts)]
    return parts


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
        parts = _split_at_commas(text)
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
    if col_map["title"] is None:  # otherwise every row would become a paper without a name
        raise ValueError("This table has no column named “Title”. The first row has to hold the names of the columns, and one of them has to be Title.")

    # Zotero, Murph and the full names of Scopus and Web of Science put ";" between authors, so "Last, First" is one author
    one_name = col_map["abstract"] == "Abstract Note" or {"Decision", "Reason"} <= set(columns) or str(col_map["authors"]).strip().lower() == "author full names"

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
        if one_name and ";" not in str(_get("authors")):
            authors = [a for a in [_clean_str(_get("authors"))] if a]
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


# Codes that BibTeX files use for accents: \"o, \'{e}, \~n
_ACCENTS = {'"': "\u0308", "'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", "c": "\u0327", "v": "\u030c", "=": "\u0304", ".": "\u0307", "u": "\u0306", "H": "\u030b", "k": "\u0328", "r": "\u030a"}
_LETTERS = {"ss": "ß", "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "ae": "æ", "AE": "Æ", "aa": "å", "AA": "Å", "i": "i"}


def untex(text: str) -> str:
    text = re.sub(r"\\(ss|ae|AE|aa|AA|o|O|l|L|i)(?![A-Za-z])\s?(?:\{\})?", lambda m: _LETTERS[m[1]], text)
    text = re.sub(
        r"""\\(?:(["'`^~=.])\s*\{?|([cvuHkr])(?:\s+|\s*\{))([^\W\d_])\}?""",
        lambda m: unicodedata.normalize("NFC", m[3] + _ACCENTS[m[1] or m[2]]), text,
    )
    text = re.sub(r"\\([&%$#_{}])", lambda m: {"{": "\x01", "}": "\x02"}.get(m[1], m[1]), text)
    return " ".join(re.sub(r"[{}]", "", text).replace("\x01", "{").replace("\x02", "}").replace("~", " ").split())


def _bib_entries(content: str) -> list[dict[str, str]]:
    """The entries of a BibTeX file. Braces are counted, because values may contain them."""
    entries = []
    for head in re.finditer(r"@(\w+)\s*[{(]\s*([^,\s]*)\s*,", content):
        if head[1].lower() in ("comment", "string", "preamble"):
            continue
        entry, at = {"id": head[2], "entry_type": head[1].lower()}, head.end()
        while name := re.compile(r"\s*,?\s*([\w-]+)\s*=\s*").match(content, at):
            at = name.end()
            begin, depth, quoted = at, 0, content[at : at + 1] == '"'
            if quoted:
                at += 1
            while at < len(content):
                ch = content[at]
                if ch == "\\":
                    at += 2
                    continue
                if quoted and ch == '"' and depth == 0:
                    at += 1
                    break
                if not quoted and depth == 0 and ch in ",})":
                    break
                depth += (ch == "{") - (ch == "}")
                at += 1
                if not quoted and depth == 0 and ch == "}":
                    break
            raw = content[begin:at].strip()
            entry[name[1].lower()] = raw[1:-1] if raw[:1] in ('"', "{") else raw
        entries.append(entry)
    return entries


def _record(run_id: str, project_id: str, source_db: SourceDB, payload: dict[str, Any], **values: Any) -> RawRecord:
    doi, pmid = _normalize_doi(values.pop("doi", None)), _clean_str(values.pop("pmid", None))
    pmid = pmid if pmid and pmid.isdigit() else None
    return RawRecord(
        run_id=run_id, project_id=project_id, source_db=source_db, external_id=payload.get("id") or pmid or doi, doi=doi, pmid=pmid,
        raw_payload=payload, **values,
    )


def split_bibtex_names(text: str) -> list[str]:
    return [a for a in map(untex, re.split(r"\s+and\s+(?![^{]*\})", text)) if a]


def parse_bibtex(content: str, *, run_id: str, project_id: str, source_db: SourceDB) -> list[RawRecord]:
    """Parse a BibTeX or BibLaTeX file, as exported by Zotero, Mendeley and EndNote."""
    records = []
    for e in _bib_entries(content):
        records.append(_record(
            run_id, project_id, source_db, e, doi=untex(e.get("doi", "")), pmid=e.get("pmid"), title=untex(e.get("title", "")),
            abstract=untex(e.get("abstract", "")) or None, year=_parse_year(e.get("year") or e.get("date")),
            authors=split_bibtex_names(e.get("author", "")),
            journal=untex(e.get("journal") or e.get("journaltitle") or e.get("booktitle") or e.get("series") or "") or None,
        ))
    return records


def parse_endnote_xml(content: bytes, *, run_id: str, project_id: str, source_db: SourceDB) -> list[RawRecord]:
    """Parse EndNote's XML export."""
    if b"<!ENTITY" in content:
        raise ValueError("This XML file contains definitions that are not allowed.")
    records = []
    for r in ET.fromstring(content).iter("record"):
        def text(path: str, r: ET.Element = r) -> str:
            found = r.find(path)
            return " ".join("".join(found.itertext()).split()) if found is not None else ""

        def texts(path: str, r: ET.Element = r) -> list[str]:
            return [t for found in r.findall(path) if (t := " ".join("".join(found.itertext()).split()))]

        kind = r.find("ref-type")
        payload = {k: v for k, v in (
            ("volume", text("volume")), ("number", text("number")), ("pages", text("pages")), ("type", kind.get("name") if kind is not None else ""),
            ("editors", texts("contributors/secondary-authors/author")), ("publisher", text("publisher")), ("place", text("pub-location")),
            ("issn", text("isbn")), ("keywords", texts("keywords/keyword")), ("notes", text("notes")),
        ) if v}
        records.append(_record(
            run_id, project_id, source_db, payload, doi=text("electronic-resource-num"), pmid=text("accession-num"), title=text("titles/title"),
            abstract=text("abstract") or None, year=_parse_year(text("dates/year")),
            authors=[t for a in r.findall("contributors/authors/author") if (t := " ".join("".join(a.itertext()).split()).rstrip(","))],
            journal=text("titles/secondary-title") or text("periodical/full-title") or None,
        ))
    return records


def parse_ictrp(content: bytes, *, run_id: str, project_id: str, source_db: SourceDB) -> list[RawRecord]:
    """The XML export of the WHO portal, with one <Trial> for each registration."""
    if b"<!ENTITY" in content:
        raise ValueError("This XML file contains definitions that are not allowed.")
    records = []
    for trial in ET.fromstring(content).iter("Trial"):
        # Its texts hold line breaks written as HTML, and lists end in a semicolon
        have = {c.tag.lower(): " ".join(re.sub(r"<[^<>]{1,40}>", " ", unescape(c.text or "")).split()).strip("; ") for c in trial}
        number = have.get("trialid", "")
        about = [
            f"{name}: {have[key]}." for name, key in (
                ("Conditions", "condition"), ("Interventions", "intervention"), ("Main outcomes", "primary_outcome"), ("Type of study", "study_type"), ("Design", "study_design"), ("People", "target_size"),
            ) if have.get(key)
        ]
        payload = {
            "id": number, "type": "trial registration", "registry": [n for n in (number, *re.split(r"[;,]\s*", have.get("secondary_id") or have.get("secondary_ids") or "")) if n],
            "status": have.get("recruitment_status", ""), "results": have.get("results_yes_no", "").lower().startswith("y") or bool(have.get("results_url_link")),
        }
        if re.match(r"https?://", link := have.get("web_address") or have.get("url") or ""):
            payload["url"] = link
        sponsor = have.get("primary_sponsor")
        records.append(_record(
            run_id, project_id, source_db, payload, title=have.get("scientific_title") or have.get("public_title") or number, abstract="\n".join(about) or None,
            year=_parse_year(have.get("date_registration") or have.get("date_registration3")), authors=[sponsor] if sponsor else [], journal=have.get("source_register") or "WHO ICTRP",
        ))
    return records


def parse_enw(content: str, *, run_id: str, project_id: str, source_db: SourceDB) -> list[RawRecord]:
    """Parse EndNote's tagged format (.enw)."""
    records = []
    for block in re.split(r"\n\s*\n(?=%0)", content.replace("\r\n", "\n").strip()):
        fields: dict[str, list[str]] = {}
        tag = ""
        for line in block.split("\n"):
            if m := re.match(r"%(\S)\s(.*)", line):
                tag = m[1]
                fields.setdefault(tag, []).append(m[2].strip())
            elif tag == "K" and line.strip():  # one keyword on each line
                fields[tag].append(line.strip())
            elif tag and line.strip():
                fields[tag][-1] += " " + line.strip()
        if not fields:
            continue
        one = {t: v[0] for t, v in fields.items()}
        payload = {k: one[t] for k, t in (("volume", "V"), ("number", "N"), ("pages", "P"), ("type", "0"), ("publisher", "I"), ("place", "C"), ("issn", "@"), ("notes", "Z")) if t in one}
        payload |= {k: fields[t] for k, t in (("editors", "E"), ("keywords", "K")) if t in fields}
        records.append(_record(
            run_id, project_id, source_db, payload, doi=one.get("R"), pmid=one.get("M"), title=one.get("T", ""), abstract=one.get("X"),
            year=_parse_year(one.get("D")), authors=[a.rstrip(",") for a in fields.get("A", [])], journal=one.get("J") or one.get("B"),
        ))
    return records


def parse_wos(content: str, *, run_id: str, project_id: str, source_db: SourceDB) -> list[RawRecord]:
    """Web of Science's plain text export: two letters, a space and the value; a value goes on in lines that start with three spaces."""
    records: list[RawRecord] = []
    fields: dict[str, list[str]] = {}
    tag = ""
    for line in content.splitlines():
        if re.match(r"^ER\s*$", line):
            if fields.get("TI") or fields.get("DI"):
                records.append(_wos_record(fields, run_id, project_id, source_db))
            fields, tag = {}, ""
        elif m := re.match(r"^([A-Z][A-Z0-9]) (.*)$", line):
            tag = m[1]
            fields.setdefault(tag, []).append(m[2].strip())
        elif tag and line.startswith("   "):
            # Authors and similar lists have one value on each line; the title and abstract go on as one text
            if tag in ("AU", "AF", "BA", "BF", "CA", "GP", "CR"):
                fields[tag].append(line.strip())
            else:
                fields[tag][-1] += " " + line.strip()
    return records


def _wos_record(fields: dict[str, list[str]], run_id: str, project_id: str, source_db: SourceDB) -> RawRecord:
    first = lambda tag: _clean_str((fields.get(tag) or [None])[0])  # noqa: E731
    pmid = first("PM")
    doi = _normalize_doi(first("DI"))
    ut = first("UT")
    return RawRecord(
        run_id=run_id, project_id=project_id, source_db=source_db, external_id=ut or pmid or doi, doi=doi, pmid=pmid if pmid and pmid.isdigit() else None,
        title=" ".join(fields.get("TI", [])).strip(), abstract=" ".join(fields.get("AB", [])).strip() or None,
        authors=[a for a in (fields.get("AF") or fields.get("AU") or []) if a], year=_parse_year(first("PY")), journal=first("SO"), raw_payload=fields,
    )


def text_kind(text: str) -> str | None:
    """Which reference format a text file holds: ris, medline (PubMed), wos (Web of Science plain text) or table (tab-delimited). None: none of them."""
    head = text[:20_000]
    if re.search(r"^TY  - ", head, re.M):
        return "ris"
    if re.search(r"^PMID- ?\d", head, re.M):
        return "medline"
    if re.search(r"^PT [A-Z]\s*$", head, re.M) and re.search(r"^ER\s*$", text, re.M):
        return "wos"
    first = head.lstrip("\ufeff").split("\n", 1)[0]
    if first.count("\t") >= 3 and re.search(r"(?:^|\t)(?:TI|Title|Article Title)(?:\t|$)", first):
        return "table"
    return None


def _read_text(path: Path) -> str:
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _detect_method(filename: str) -> SearchMethod:
    ext = Path(filename).suffix.lower()
    if ext == ".bib":
        return SearchMethod.BIB
    if ext in (".xml", ".enw"):
        return SearchMethod.ENDNOTE
    if ext in (".ris", ".txt"):  # EndNote saves its RIS export as .txt
        return SearchMethod.RIS
    if ext == ".nbib":
        return SearchMethod.NBIB
    if ext == ".csv":
        return SearchMethod.CSV
    if ext in (".xlsx", ".xls"):
        return SearchMethod.XLSX
    raise ValueError(
        f"Unsupported import format '{ext}' for '{filename}'. "
        "Supported formats: .ris, .txt, .nbib, .bib, .xml, .enw, .csv, .xlsx, .xls"
    )


def read_records(path: Path, method: SearchMethod, *, run_id: str, project_id: str, source_db: SourceDB) -> list[RawRecord]:
    """The records of an export file, without saving anything."""
    ids: dict[str, Any] = {"run_id": run_id, "project_id": project_id, "source_db": source_db}
    if method == SearchMethod.RIS:
        text = _read_text(path)
        kind = text_kind(text)
        # A .txt can be PubMed's MEDLINE file, or the plain text or tab-delimited export of Web of Science
        if kind == "medline":
            return parse_nbib(text, **ids)
        if kind == "wos":
            return parse_wos(text, **ids)
        if kind == "table":
            return parse_dataframe(pd.read_csv(io.StringIO(text.lstrip("\ufeff")), sep="\t", dtype=str, quoting=3, index_col=False), **ids)
        # Some programs write a heading before the first record
        if not (m := re.search(r"^TY  - ", text, re.M)):
            raise ValueError("Unsupported import format: this file has no RIS records.")
        return parse_ris(text[m.start():], **ids)
    if method == SearchMethod.NBIB:
        return parse_nbib(_read_text(path), **ids)
    if method == SearchMethod.BIB:
        return parse_bibtex(_read_text(path), **ids)
    if path.suffix.lower() == ".xml" and b"<Trials_downloaded_from_ICTRP" in path.read_bytes()[:2000]:
        return parse_ictrp(path.read_bytes(), **ids)
    if method == SearchMethod.ENDNOTE:
        return parse_endnote_xml(path.read_bytes(), **ids) if path.suffix.lower() == ".xml" else parse_enw(_read_text(path), **ids)
    return parse_dataframe(pd.read_csv(path, dtype=str) if method == SearchMethod.CSV else pd.read_excel(path, dtype=str, engine="xlrd" if path.suffix.lower() == ".xls" else None), **ids)


def import_records_from_path(
    db: Database,
    project_id: str,
    file_path: str | Path,
    source_db: SourceDB | str,
    *,
    query_string: str | None = None,
) -> tuple[SearchRun, list[RawRecord]]:
    """Import a .ris, .nbib, .bib, .xml, .enw, .csv, or .xlsx export file into SQLite and log a SearchRun."""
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

    records = read_records(path, method, run_id=run.run_id, project_id=project_id, source_db=source)
    run = run.model_copy(update={"raw_hit_count": len(records)})
    db.create_search_run(run)
    db.insert_raw_records(records)
    return run, records
