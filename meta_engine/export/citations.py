"""Write studies as files that Zotero, EndNote, Mendeley and spreadsheets can open."""

from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from meta_engine.core.models import CanonicalStudy

FORMATS = {
    "ris": ("ris", "application/x-research-info-systems"),
    "bib": ("bib", "application/x-bibtex"),
    "endnote": ("xml", "application/xml"),
    "csv": ("csv", "text/csv"),
}
_GROUP = re.compile(r"\b(?:group|collaborat\w*|consortium|investigators|network|committee|organi[sz]ation|association|society|initiative|trialists)\b", re.I)
_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da", "dos", "la", "le", "el", "al", "bin", "ibn", "ter", "ten"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


@dataclass
class Citation:
    study: CanonicalStudy
    details: dict[str, str]  # volume, number, pages
    decision: str = ""
    reason: str = ""


def details(payload: dict[str, Any]) -> dict[str, str]:
    """Volume, issue and pages, as each source names them."""
    def first(*names: str) -> str:
        for name in names:
            value = payload.get(name)
            value = value[0] if isinstance(value, list) and value else value
            if value not in (None, "", []):
                return str(value).strip()
        return ""

    start, end = first("start_page"), first("end_page")
    pages = first("pages", "Pages", "PG", "page_range") or (f"{start}-{end}" if start and end and end != start else start)
    return {"volume": first("volume", "Volume", "VI"), "number": first("issue", "number", "Issue", "IP"), "pages": pages.replace("--", "-")}


def is_group(name: str) -> bool:
    return bool(_GROUP.search(name))


def last_first(name: str) -> str:
    """'Smith J' and 'John Smith' both become 'Smith, J' style, which reference managers expect."""
    name = " ".join(name.split())
    words = name.split(" ")
    if "," in name or len(words) < 2:
        return name
    if re.fullmatch(r"(?:[^\W\d_]\.?-?){1,4}", words[-1]) and words[-1].upper() == words[-1]:
        return f"{' '.join(words[:-1])}, {words[-1]}"
    at = len(words) - 1
    while at > 1 and words[at - 1].lower() in _PARTICLES:
        at -= 1
    return f"{' '.join(words[at:])}, {' '.join(words[:at])}"


def _line(text: str | None) -> str:
    return " ".join(_CONTROL.sub("", text or "").split())


def to_ris(rows: Iterable[Citation]) -> str:
    out = []
    for r in rows:
        s, start, _, end = r.study, *r.details["pages"].partition("-")
        fields = [
            ("TY", "JOUR"), ("TI", s.title), *(("AU", f"{a}," if is_group(a) else last_first(a)) for a in s.authors), ("PY", str(s.year or "")),
            ("T2", s.journal), ("VL", r.details["volume"]), ("IS", r.details["number"]), ("SP", start), ("EP", end), ("DO", s.doi), ("AN", s.pmid),
            ("UR", f"https://doi.org/{s.doi}" if s.doi else f"https://pubmed.ncbi.nlm.nih.gov/{s.pmid}/" if s.pmid else ""), ("AB", s.abstract),
        ]
        out += [f"{tag}  - {_line(value)}" for tag, value in fields if _line(value)] + ["ER  - ", ""]
    return "\r\n".join(out)


def _tex(text: str | None) -> str:
    return re.sub(r"[&%$#_{}]", lambda m: f"\\{m[0]}", _line(text).replace("\\", " "))


def to_bibtex(rows: Iterable[Citation]) -> str:
    out, used = [], set()
    for r in rows:
        s = r.study
        family = last_first(s.authors[0]).split(",")[0] if s.authors else "study"
        base = re.sub(r"\W", "", family.lower()) + str(s.year or "")
        key, n = base, 1
        while key in used:
            n += 1
            key = f"{base}-{n}"
        used.add(key)
        fields = [
            ("title", _tex(s.title)), ("author", " and ".join(f"{{{_tex(a)}}}" if is_group(a) else _tex(last_first(a)) for a in s.authors)),
            ("year", str(s.year or "")), ("journal", _tex(s.journal)), ("volume", _tex(r.details["volume"])), ("number", _tex(r.details["number"])),
            ("pages", _tex(r.details["pages"].replace("-", "--"))), ("doi", _line(s.doi)), ("pmid", _line(s.pmid)), ("abstract", _tex(s.abstract)),
        ]
        out.append(f"@article{{{key},\n" + ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v) + "\n}\n")
    return "\n".join(out)


def to_endnote(rows: Iterable[Citation]) -> str:
    root = ET.Element("xml")
    records = ET.SubElement(root, "records")
    for r in rows:
        s, record = r.study, ET.SubElement(records, "record")

        def put(path: str, value: str | None, under: ET.Element = record) -> None:
            text = _line(value)
            if not text:
                return
            *parents, name = path.split("/")
            for p in parents:
                found = under.find(p)
                under = found if found is not None else ET.SubElement(under, p)
            ET.SubElement(under, name).text = text

        ET.SubElement(record, "ref-type", name="Journal Article").text = "17"
        for a in s.authors:
            put("contributors/authors/author", f"{a}," if is_group(a) else last_first(a))
        put("titles/title", s.title)
        put("titles/secondary-title", s.journal)
        put("periodical/full-title", s.journal)
        put("pages", r.details["pages"])
        put("volume", r.details["volume"])
        put("number", r.details["number"])
        put("dates/year", str(s.year or ""))
        put("accession-num", s.pmid)
        put("abstract", s.abstract)
        put("electronic-resource-num", s.doi)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def to_csv(rows: Iterable[Citation]) -> str:
    def safe(value: Any) -> str:
        text = _line(str(value or ""))
        return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text  # a spreadsheet would run it as a formula

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Title", "Authors", "Year", "Journal", "Volume", "Issue", "Pages", "DOI", "PMID", "Abstract", "Decision", "Reason"])
    for r in rows:
        s = r.study
        writer.writerow([safe(v) for v in (
            s.title, "; ".join(last_first(a) if not is_group(a) else a for a in s.authors), s.year, s.journal, r.details["volume"], r.details["number"],
            r.details["pages"], s.doi, s.pmid, s.abstract, r.decision, r.reason,
        )])
    return "\ufeff" + out.getvalue()


WRITERS = {"ris": to_ris, "bib": to_bibtex, "endnote": to_endnote, "csv": to_csv}
