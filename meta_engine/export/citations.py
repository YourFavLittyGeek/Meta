"""Write studies as files that Zotero, EndNote, Mendeley and spreadsheets can open."""

from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from meta_engine.connectors.file_importer import split_bibtex_names, untex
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
    details: dict[str, str]  # see DETAILS
    decision: str = ""
    reason: str = ""


# Editors and keywords are lists, joined with "; "
DETAILS = ("volume", "number", "pages", "kind", "editors", "publisher", "place", "issn", "isbn", "keywords", "notes")
NO_DETAILS = dict.fromkeys(DETAILS, "")

# Kind of publication: its name in RIS, BibTeX, EndNote (name and number) and in the table
KINDS = {
    "article": ("JOUR", "article", "Journal Article", "17", "Journal article"),
    "book": ("BOOK", "book", "Book", "6", "Book"),
    "chapter": ("CHAP", "incollection", "Book Section", "5", "Book chapter"),
    "conference": ("CPAPER", "inproceedings", "Conference Paper", "47", "Conference paper"),
    "thesis": ("THES", "phdthesis", "Thesis", "32", "Thesis"),
    "report": ("RPRT", "techreport", "Report", "27", "Report"),
    "manuscript": ("MANSCPT", "unpublished", "Unpublished Work", "34", "Manuscript"),
    "webpage": ("ELEC", "online", "Web Page", "12", "Web page"),
    "other": ("GEN", "misc", "Generic", "13", "Other"),
}
_OTHER_NAMES = {
    "article": "EJOUR JFULL ABST MGZN NEWS review magazinearticle newspaperarticle electronicarticle",
    "book": "EBOOK EDBOOK mvbook collection proceedings booklet manual editedbook electronicbook",
    "chapter": "ECHAP inbook electronicbooksection",
    "conference": "CONF conference conferenceproceedings proceedingspaper",
    "thesis": "mastersthesis dissertation",
    "report": "GOVDOC STAND governmentdocument",
    "manuscript": "UNPB UNPD INPR preprint",
    "webpage": "WEB BLOG electronic www blogpost",
    "other": "document",
}
_KIND_OF = {re.sub(r"[^a-z]", "", name.lower()): kind for kind, names in KINDS.items() for name in (kind, *names[:3], names[4])}
_KIND_OF |= {name.lower(): kind for kind, names in _OTHER_NAMES.items() for name in names.split()}


def _items(value: Any, *, names: bool = False) -> list[str]:
    """The parts of a list of keywords or names, however the source writes it."""
    if isinstance(value, list):
        return [text for v in value if (text := str(v).strip().strip("*"))]
    text = str(value or "").strip()
    if names:  # a comma belongs to the name
        return [v.strip() for v in re.split(r";|\n", text) if v.strip()]
    return [v.strip() for v in re.split(r"[;\n]" if re.search(r"[;\n]", text) else ",", text) if v.strip()]


def details(payload: dict[str, Any]) -> dict[str, str]:
    """What a source says besides title, authors, year and journal, as each source names it."""
    bibtex = "entry_type" in payload or ("id" in payload and isinstance(payload.get("author"), str))

    def first(*names: str) -> Any:
        for name in names:
            value = payload.get(name)
            if value not in (None, "", []):
                return value
        return ""

    def text(*names: str) -> str:
        value = first(*names)
        value = str(value[0] if isinstance(value, list) else value).strip()
        return untex(value) if bibtex else value

    def kind() -> str:
        for name in ("type_of_reference", "entry_type", "Item Type", "Document Type", "Type", "type"):
            value = payload.get(name)
            if isinstance(value, str) and (found := _KIND_OF.get(re.sub(r"[^a-z]", "", value.lower()))):
                return found
        return "article" if payload.get("source") == "pubmed_efetch" or isinstance(payload.get("PMID"), list) else ""

    kind_ = kind()
    start, end = text("start_page"), text("end_page")
    pages = text("pages", "Pages", "PG", "page_range") or (f"{start}-{end}" if start and end and end != start else start)
    if bibtex:
        editors = split_bibtex_names(str(first("editor")))
        keywords = [untex(k) for k in _items(first("keywords"))]
    else:
        # In RIS, the second authors of a book edit its series, and the third ones the book
        ris = ("tertiary_authors", "secondary_authors") if kind_ == "book" else ("secondary_authors",) if kind_ != "thesis" else ()
        editors = _items(first("editors", "Editors", "Editor", "FED", "ED", *ris), names=True)
        keywords = [k for name in ("Manual Tags", "Automatic Tags") for k in _items(payload.get(name))]
        keywords = keywords or _items(first("keywords", "Keywords", "Author Keywords")) or _items(payload.get("OT")) + _items(payload.get("MH"))
    # RIS and EndNote have one place for both numbers. An ISSN has 8 digits.
    issn, isbn = (re.sub(r"\s*\((?:print|electronic|linking)\).*", "", text(*n), flags=re.I | re.S) for n in (("issn", "ISSN", "IS"), ("isbn", "ISBN")))
    if issn and not isbn and not re.match(r"\d{4}-?\d{3}[\dXx]\b(?!-)", issn):
        issn, isbn = "", issn
    notes = first("notes", "Notes", "note", "annote", "annotation")
    return {
        "volume": text("volume", "Volume", "VI"), "number": text("issue", "number", "Issue", "IP"), "pages": pages.replace("--", "-"), "kind": kind_,
        "editors": "; ".join(e.rstrip(",") for e in editors), "publisher": text("publisher", "Publisher", "school", "institution", "organization", "PB"),
        "place": text("place_published", "place", "Place", "address", "location", "PL"), "issn": issn, "isbn": isbn, "keywords": "; ".join(dict.fromkeys(keywords)),
        "notes": "; ".join(untex(str(n)) if bibtex else str(n).strip() for n in (notes if isinstance(notes, list) else [notes]) if str(n).strip()),
    }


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


def _names(joined: str) -> list[str]:
    return [n for n in joined.split("; ") if n]


def _ris_name(name: str) -> str:
    return f"{name}," if is_group(name) else last_first(name)


def _names_of(r: Citation) -> tuple[str, str, str, str, str]:
    return KINDS[r.details["kind"] or "article"]


def _line(text: str | None) -> str:
    return " ".join(_CONTROL.sub("", text or "").split())


def to_ris(rows: Iterable[Citation]) -> str:
    out = []
    for r in rows:
        s, d = r.study, r.details
        start, _, end = d["pages"].partition("-")
        fields = [
            ("TY", _names_of(r)[0]), ("TI", s.title), *(("AU", _ris_name(a)) for a in s.authors),
            *(("A3" if d["kind"] == "book" else "A2", _ris_name(e)) for e in _names(d["editors"])), ("PY", str(s.year or "")),
            ("T2", s.journal), ("VL", d["volume"]), ("IS", d["number"]), ("SP", start), ("EP", end), ("PB", d["publisher"]), ("CY", d["place"]),
            ("SN", d["issn"] or d["isbn"] if d["kind"] in ("", "article") else d["isbn"] or d["issn"]), ("DO", s.doi), ("AN", s.pmid),
            ("UR", f"https://doi.org/{s.doi}" if s.doi else f"https://pubmed.ncbi.nlm.nih.gov/{s.pmid}/" if s.pmid else ""), ("AB", s.abstract),
            *(("KW", k) for k in _names(d["keywords"])), ("N1", d["notes"]),
        ]
        out += [f"{tag}  - {_line(value)}" for tag, value in fields if _line(value)] + ["ER  - ", ""]
    return "\r\n".join(out)


def _tex(text: str | None) -> str:
    return re.sub(r"[&%$#_{}]", lambda m: f"\\{m[0]}", _line(text).replace("\\", " "))


def _bib_names(names: list[str]) -> str:
    return " and ".join(f"{{{_tex(n)}}}" if is_group(n) else _tex(last_first(n)) for n in names)


def to_bibtex(rows: Iterable[Citation]) -> str:
    out, used = [], set()
    for r in rows:
        s, d, kind = r.study, r.details, r.details["kind"]
        family = last_first(s.authors[0]).split(",")[0] if s.authors else "study"
        base = re.sub(r"\W", "", family.lower()) + str(s.year or "")
        key, n = base, 1
        while key in used:
            n += 1
            key = f"{base}-{n}"
        used.add(key)
        fields = [
            ("title", _tex(s.title)), ("author", _bib_names(s.authors)), ("editor", _bib_names(_names(d["editors"]))), ("year", str(s.year or "")),
            ({"chapter": "booktitle", "conference": "booktitle", "book": "series"}.get(kind, "journal"), _tex(s.journal)),
            ("volume", _tex(d["volume"])), ("number", _tex(d["number"])), ("pages", _tex(d["pages"].replace("-", "--"))),
            ({"thesis": "school", "report": "institution"}.get(kind, "publisher"), _tex(d["publisher"])), ("address", _tex(d["place"])),
            ("issn", _tex(d["issn"])), ("isbn", _tex(d["isbn"])), ("doi", _line(s.doi)), ("pmid", _line(s.pmid)), ("abstract", _tex(s.abstract)),
            ("keywords", _tex(d["keywords"])), ("note", _tex(d["notes"])),
        ]
        out.append(f"@{_names_of(r)[1]}{{{key},\n" + ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v) + "\n}\n")
    return "\n".join(out)


def to_endnote(rows: Iterable[Citation]) -> str:
    root = ET.Element("xml")
    records = ET.SubElement(root, "records")
    for r in rows:
        s, d, record = r.study, r.details, ET.SubElement(records, "record")
        _, _, name, number, _ = _names_of(r)

        def put(path: str, value: str | None, under: ET.Element = record) -> None:
            text = _line(value)
            if not text:
                return
            *parents, name = path.split("/")
            for p in parents:
                found = under.find(p)
                under = found if found is not None else ET.SubElement(under, p)
            ET.SubElement(under, name).text = text

        ET.SubElement(record, "ref-type", name=name).text = number
        for a in s.authors:
            put("contributors/authors/author", _ris_name(a))
        for e in _names(d["editors"]):
            put("contributors/secondary-authors/author", _ris_name(e))
        put("titles/title", s.title)
        put("titles/secondary-title", s.journal)
        if d["kind"] in ("", "article"):
            put("periodical/full-title", s.journal)
        put("pages", d["pages"])
        put("volume", d["volume"])
        put("number", d["number"])
        for k in _names(d["keywords"]):
            put("keywords/keyword", k)
        put("dates/year", str(s.year or ""))
        put("pub-location", d["place"])
        put("publisher", d["publisher"])
        put("isbn", d["issn"] or d["isbn"] if d["kind"] in ("", "article") else d["isbn"] or d["issn"])
        put("accession-num", s.pmid)
        put("abstract", s.abstract)
        put("notes", d["notes"])
        put("electronic-resource-num", s.doi)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def to_csv(rows: Iterable[Citation]) -> str:
    def safe(value: Any) -> str:
        text = _line(str(value or ""))
        return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text  # a spreadsheet would run it as a formula

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Title", "Authors", "Year", "Journal", "Volume", "Issue", "Pages", "DOI", "PMID", "Abstract", "Decision", "Reason", "Type", "Editors", "Publisher", "Place", "ISSN", "ISBN", "Keywords", "Notes"])
    for r in rows:
        s, d = r.study, r.details
        writer.writerow([safe(v) for v in (
            s.title, "; ".join(last_first(a) if not is_group(a) else a for a in s.authors), s.year, s.journal, d["volume"], d["number"],
            d["pages"], s.doi, s.pmid, s.abstract, r.decision, r.reason, _names_of(r)[4] if d["kind"] else "", d["editors"], d["publisher"], d["place"],
            d["issn"], d["isbn"], d["keywords"], d["notes"],
        )])
    return "\ufeff" + out.getvalue()


WRITERS = {"ris": to_ris, "bib": to_bibtex, "endnote": to_endnote, "csv": to_csv}
