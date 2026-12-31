"""Reads the files of a review that was started outside Murph: tables with papers, decisions and data, and reference files.

Everything ends as a plain table of text. What each column means is guessed by fixed rules, and a person confirms it.
"""

from __future__ import annotations

import csv
import io
import re
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from meta_engine.analysis.dataset import GIVEN_ROLES, OUTCOME_ROLES
from meta_engine.analysis.models import OutcomeType
from meta_engine.connectors.file_importer import _detect_method, read_records
from meta_engine.core.models import SourceDB
from meta_engine.core.normalize import normalize_doi

MOST_ROWS = 20_000
MOST_COLUMNS = 200
REFERENCES = (".ris", ".txt", ".nbib", ".bib", ".xml", ".enw")
TABLES = (".xlsx", ".xlsm", ".xls", ".csv", ".tsv", ".rm5")

# What a column can hold, beside a result, a variable of one's own, or nothing of use
ROLES = {
    "study": "Name of the study", "title": "Title", "authors": "Authors", "year": "Year", "journal": "Journal", "doi": "DOI", "pmid": "PubMed number", "abstract": "Abstract",
    "decision_abstract": "Decision, title and abstract", "decision_fulltext": "Decision, full text", "reason": "Reason for exclusion", "arm": "Which group the row is about",
    "bias_domain": "Risk of bias, one part", "bias_overall": "Risk of bias, overall",
}
MANY = {"bias_domain"}  # roles that more than one column can have, one for each part of the tool

# The parts of the risk of bias tools as review tables and robvis name them
_BIAS_PART = re.compile(
    r"^(?:d|domain)\s?\d{1,2}\b|\bbias\b|randomi[sz]|deviation|missing (?:outcome )?data|measurement of|selection of (?:the )?report|reported result|confounding|selection of participants"
    r"|classification of intervention|patient selection|index test|reference standard|flow and timing|applicability|post exposure|interventions after"
    r"|sequence generation|random sequence|allocation|blinding|incomplete outcome|selective (?:outcome )?reporting"
    r"|participation|attrition|prognostic factor|study confounding|statistical analysis|predictors?\b|carry ?over|period effect|recruitment"
)
_BIAS_WORDS = {
    "low": "low", "l": "low", "+": "low", "green": "low", "high": "high", "h": "high", "x": "high", "red": "high",
    # “-” is left out on purpose: RevMan means high by it, robvis some concerns
    "some concerns": "some concerns", "some concern": "some concerns", "some": "some concerns", "yellow": "some concerns", "!": "some concerns",
    "unclear": "unclear", "?": "unclear", "moderate": "moderate", "serious": "serious", "critical": "critical",
    "no information": "no information", "no info": "no information", "ni": "no information", "very high": "very high",
}


def bias_word(text: str) -> str | None:
    """A judgement of risk of bias in the words of Murph, from “Low risk”, “+” or “Some concerns”."""
    w = " ".join(str(text).lower().replace("_", " ").split()).strip(" .")
    w = re.sub(r"\s*\((?:low|high|some|unclear)[^)]*\)$", "", w)
    w = re.sub(r"^(?:risk of bias:?\s*)|\s+(?:risk(?: of bias)?|concerns? about bias)$", "", w).strip()
    return _BIAS_WORDS.get(w)


_ROB1 = re.compile(r"sequence generation|random sequence|allocation conceal|blinding|incomplete outcome|selective (?:outcome )?reporting|other (?:sources of )?bias")
_QUADAS = re.compile(r"patient selection|index test|reference standard|flow and timing|applicability")
ROB1 = "rob1"  # Cochrane's first tool, which Murph does not have


def bias_tool(parts: int, words: set[str], names: list[str] | None = None) -> str:
    """The tool that a table of judgements was made with, from how many parts it has, their names and the words used. Empty: a person has to say."""
    names = names or []
    if sum(bool(_ROB1.search(n)) for n in names) >= 3:
        return ROB1
    named = lambda pattern: sum(bool(re.search(pattern, n)) for n in names)  # noqa: E731
    if parts == 6 and named(r"participation|attrition|prognostic factor|study confounding") >= 2:
        return "quips"
    if parts == 7 and named(r"predictors?\b|analysis") >= 2:
        return "probast"
    if parts == 6 and not words & {"moderate", "serious", "critical", "very high"}:
        if named(r"carry ?over|period"):
            return "rob2_crossover"
        if named(r"identification|recruitment|timing"):
            return "rob2_cluster"
    if parts == 5 and not words & {"moderate", "serious", "critical", "very high"}:
        return "rob2"
    if parts == 7:
        if words & {"moderate", "serious", "critical", "no information"}:
            return "robins_i"
        if words & {"some concerns", "very high"}:
            return "robins_e"
        if sum(bool(_QUADAS.search(n)) for n in names) >= 3:
            return "quadas2"
    return ""


def bias_answer(word: str, options: tuple[str, ...]) -> str | None:
    """The answer of the tool that a word stands for."""
    w = bias_word(word)
    if w in options:
        return w
    if w == "low" and options[0].startswith("low"):
        return options[0]  # ROBINS-E: low, except for uncontrolled confounding
    if w == "high" and "at risk" in options:
        return "at risk"
    return None
WHAT = {
    "events": "Events", "total": "Total", "mean": "Mean", "sd": "SD", "hr": "Hazard ratio", "low": "HR 95% CI lower", "high": "HR 95% CI upper", "r": "Correlation",
    "tp": "True positives", "fp": "False positives", "fn": "False negatives", "tn": "True negatives",
    "events_total": "Events / total in one cell", "mean_sd": "Mean (SD) in one cell", "hr_ci": "Hazard ratio (CI) in one cell",
    "estimate": "Estimate as the paper gives it (adjusted)", "se": "SE of the estimate",
}
_NAMES = {
    "title": ("title", "article title", "paper title", "study title", "document title", "ti", "primary title"),
    "authors": ("author", "authors", "author s", "first author", "au", "author full names", "lead author"),
    "year": ("year", "publication year", "year of publication", "pub year", "py", "date", "date of publication", "published year"),
    "journal": ("journal", "source title", "publication title", "journal title", "jt", "so", "journal book", "journal/book"),
    "doi": ("doi", "di", "doi number", "doi link"), "pmid": ("pmid", "pubmed id", "pubmed", "pubmed number", "pm id", "pub med number", "pub med id", "pub med"),
    "abstract": ("abstract", "abstract note", "ab"),
    "study": ("study", "study id", "study name", "studies", "author year", "author year of publication", "authors year", "first author year", "reference", "paper", "citation", "study author", "study year"),
    "arm": ("arm", "group", "study arm", "study group", "treatment arm", "treatment group", "allocation"),
}
# Columns that databases and reference managers add to every export. Murph keeps none of them, and asks about none
_BIBLIOGRAPHIC = {
    "volume", "issue", "pages", "page start", "page end", "page count", "art no", "article number", "cited by", "times cited", "link", "url", "issn", "eissn", "isbn", "publisher",
    "author keywords", "index keywords", "keywords", "mesh terms", "document type", "publication type", "source", "eid", "ut", "unique wos id", "accession number", "author s id", "author full names",
    "publication stage", "open access", "language", "language of original document", "pmcid", "nihms id", "create date", "entry date", "first author", "key", "affiliations",
    "authors with affiliations", "correspondence address", "funding details", "funding texts", "references", "abbreviated source title", "conference name", "conference date",
    "conference location", "conference code", "coden", "editors", "sponsors", "chemicals cas", "tradenames", "manufacturers", "molecular sequence numbers", "label", "labels", "user notes",
    # Web of Science
    "ut unique wos id", "book authors", "book editors", "book group authors", "book author full names", "group authors", "book series title", "book series subtitle",
    "conference title", "conference sponsor", "conference host", "keywords plus", "addresses", "reprint addresses", "email addresses", "researcher ids", "orcids",
    "funding orgs", "funding name preferred", "funding text", "cited references", "cited reference count", "times cited wos core", "times cited all databases",
    "180 day usage count", "since 2013 usage count", "publisher city", "publisher address", "journal abbreviation", "journal iso abbreviation", "publication date",
    "part number", "supplement", "special issue", "meeting abstract", "start page", "end page", "book doi", "early access date", "number of pages", "wos categories",
    "web of science index", "research areas", "ids number", "open access designations", "highly cited status", "hot paper status", "date of export", "web of science record",
    # Covidence and ASReview
    "covidence", "covidence #", "covidence id", "ref", "record id", "asreview ranking", "asreview prior", "asreview time", "exported notes", "tags", "published month",
}
_TREAT = re.compile(r"\b(?:treat(?:ment|ed)?|tx|trt|intervention|interv|int|exp|experimental|active|exposed|(?:group|arm) ?(?:1|a)|t|tg|ig|eg)\b")
_CONTROL = re.compile(r"\b(?:controls?|ctrl|ctl|cont|con|placebo|comparator|comparison|sham|usual care|standard care|soc|unexposed|(?:group|arm) ?(?:2|b)|c|cg|pg)\b")
_MEANING = (  # the first that fits counts
    ("low", re.compile(r"\b(?:lower|lcl|ll|lci|ci low|low ci|95 low)\b")), ("high", re.compile(r"\b(?:upper|ucl|ul|uci|ci high|high ci|95 high)\b")),
    ("hr", re.compile(r"\b(?:hr|hazard ratio)\b")), ("sd", re.compile(r"\b(?:sd|std|stdev|standard deviation)\b")), ("mean", re.compile(r"\bmean\b")),
    ("tp", re.compile(r"\b(?:tp|true positives?)\b")), ("fp", re.compile(r"\b(?:fp|false positives?)\b")), ("fn", re.compile(r"\b(?:fn|false negatives?)\b")), ("tn", re.compile(r"\b(?:tn|true negatives?)\b")),
    ("events", re.compile(r"\b(?:n of |no of |number of )?(?:events?|cases|responders?)\b")),
    ("total", re.compile(r"\b(?:total(?: n)?|n total|sample size|sample|(?:number of |no of |n )?(?:participants|patients|people|subjects)|randomi[sz]ed|analy[sz]ed)\b")),
    ("se", re.compile(r"\b(?:se|standard error)\b")),
    ("estimate", re.compile(r"\b(?:estimate|adjusted (?:or|rr|hr|odds ratio|risk ratio|hazard ratio|mean difference)|aor|arr|ahr|effect size|odds ratio|risk ratio|relative risk|mean difference|or|rr)\b")),
)
_COUNTED = re.compile(r"\b(?:deaths?|died|dead|mortality|relapses?|recurrences?|bleeds?|strokes?|infections?)\b")
_PAIR = re.compile(r"^\s*(\d[\d,]*)\s*(?:/|of|out of)\s*(\d[\d,]*)\s*(?:\(.*\))?\s*$")
_SPREAD = re.compile(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(?:±|\+/-|\+-|\()\s*(?:SD\s*)?(\d+(?:[.,]\d+)?)\s*\)?\s*$", re.I)
_INTERVAL = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*[\[(]\s*(?:95\s*%\s*CI:?\s*)?(\d+(?:[.,]\d+)?)\s*(?:-|–|to|,|;)\s*(\d+(?:[.,]\d+)?)\s*[\])]\s*$", re.I)
MISSING = {"", "-", "–", "—", "na", "n/a", "nr", "n.r.", "n.a.", "not reported", "not available", "none", "nan", "null", "missing", "?"}

_YES = {"include", "included", "includes", "inc", "incl", "in", "yes", "y", "1", "true", "accept", "accepted", "eligible", "selected", "relevant", "✓", "✔", "x included", "keep"}
_NO = {"exclude", "excluded", "excludes", "exc", "excl", "ex", "out", "no", "n", "0", "false", "reject", "rejected", "not eligible", "ineligible", "irrelevant", "not relevant", "✗", "✘", "x", "remove", "removed"}
_LOST = {"not retrieved", "not found", "no full text", "full text not found", "full text not available", "no access", "unavailable", "not accessible"}
_OPEN = {"?", "-1", "not seen", "not_seen", "maybe", "unclear", "unsure", "undecided", "pending", "conflict", "to discuss", "discuss", "waiting", "awaiting", "check"}


def plain(text: str) -> str:
    return " ".join(re.sub(r"[_\-/.,;:()\[\]#%&+*'\"]+", " ", re.sub(r"(?<=[a-z])(?=[A-Z][a-z])", " ", str(text))).lower().split())


def meaning_of(word: str) -> str | None:
    """What a word in a decision column stands for. None: a person has to say."""
    w = " ".join(word.lower().split()).strip(" .!")
    if w in _LOST:
        return "not_retrieved"
    if w in _OPEN or not w:
        return "open"
    if w in _YES or re.match(r"^included?\b(?! ?\?)", w):
        return "include"
    if w in _NO or re.match(r"^excluded?\b(?! ?\?)", w):
        return "exclude"
    return None


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.10g}"
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return " ".join(str(value).split())


def number(text: str) -> str | None:
    """The number in a cell as Murph writes it, or None when it is not one."""
    t = str(text).strip().replace("−", "-").replace("\u00a0", " ")
    t = re.sub(r"\s*\(\s*\d+(?:[.,]\d+)?\s*%\s*\)$", "", t).rstrip("*†‡ ")
    if re.fullmatch(r"-?\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?", t):
        t = re.sub(r"[ ,]", "", t)
    elif re.fullmatch(r"-?\d+,\d{1,2}", t):
        t = t.replace(",", ".")
    return t if re.fullmatch(r"-?(?:\d+(?:\.\d+)?|\.\d+)", t) else None


def split(what: str, text: str) -> dict[str, str] | None:
    """The numbers of a cell that holds more than one, such as 12/100 or 5.2 (1.1)."""
    form, names = {"events_total": (_PAIR, ("events", "total")), "mean_sd": (_SPREAD, ("mean", "sd")), "hr_ci": (_INTERVAL, ("hr", "low", "high"))}[what]
    found = form.match(text.replace("−", "-"))
    values = [number(g) for g in found.groups()] if found else []
    return dict(zip(names, values)) if values and all(values) else None  # type: ignore[arg-type]


def _header(rows: list[list[str]], merged: list[tuple[int, int, int]]) -> tuple[int, list[str]]:
    """Where the names of the columns are, and what they are. A title above the table is passed over, and names on two lines are joined."""
    known = {n for names in _NAMES.values() for n in names}

    def points(row: list[str]) -> float:
        filled = [c for c in row if c]
        words = [c for c in filled if number(c) is None]
        return len(words) + 2 * sum(plain(c) in known for c in filled) - 2 * (len(filled) - len(words)) if len(filled) > 1 else 0

    top = rows[:15]
    at = max(range(len(top)), key=lambda i: (points(top[i]), -i))
    names = list(rows[at])

    def spread(i: int) -> list[str]:
        line = list(rows[i])
        for r, first, last in merged:
            if r == i:
                line[first:last + 1] = [line[first]] * (last + 1 - first)
        return line

    wide = [m for m in merged if m[0] == at]
    if wide and at + 1 < len(rows) and (below := rows[at + 1]) and all(number(c) is None for c in below if c) and all(any(below[first:last + 1]) for _, first, last in wide):
        names = [f"{a} {b}".strip() for a, b in zip(spread(at), below)]
        at += 1
    elif at > 0 and (any(m[0] == at - 1 for m in merged) or len({n for n in names if n}) < len([n for n in names if n])):
        above = spread(at - 1)
        if not any(m[0] == at - 1 for m in merged):  # not merged, so a name counts until the next one
            for i in range(1, len(above)):
                above[i] = above[i] or above[i - 1]
        if sum(bool(c) for c in rows[at - 1]) > 1 or any(m[0] == at - 1 and m[2] - m[1] < len(names) - 1 for m in merged):
            names = [f"{a} {b}".strip() if a != b else b for a, b in zip(above, names)]
    seen: dict[str, int] = {}
    for i, n in enumerate(names):
        n = n or f"Column {get_column_letter(i + 1)}"
        seen[n] = seen.get(n, 0) + 1
        names[i] = n if seen[n] == 1 else f"{n} ({seen[n]})"
    return at, names


def _table(name: str, rows: list[list[str]], merged: list[tuple[int, int, int]] | None = None, letters: bool = True) -> dict[str, Any] | None:
    width = max((i + 1 for r in rows for i, c in enumerate(r) if c), default=0)
    if width < 1 or width > MOST_COLUMNS:
        if width:
            raise ValueError(f"The sheet {name} has {width} columns. Murph reads up to {MOST_COLUMNS}.")
        return None
    rows = [(r + [""] * width)[:width] for r in rows]
    at, columns = _header(rows, merged or [])
    kept = [(i + 1, r) for i, r in enumerate(rows) if i > at and any(r)]
    if not kept or (width == 1 and plain(columns[0]) not in {n for v in _NAMES.values() for n in v}):
        return None
    if len(kept) > MOST_ROWS:
        raise ValueError(f"This table has {len(kept):,} rows. Murph reads up to {MOST_ROWS:,}.")
    used = [i for i in range(width) if any(r[i] for _, r in kept) or not columns[i].startswith("Column ")]
    return {
        "name": name, "columns": [columns[i] for i in used], "rows": [[r[i] for i in used] for _, r in kept], "at": [n for n, _ in kept],
        "letters": [get_column_letter(i + 1) for i in used] if letters else [],
    }


def _decode(body: bytes) -> str:
    for coding in ("utf-8-sig", "utf-16") if body[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return body.decode(coding)
        except UnicodeDecodeError:
            continue
    return body.decode("cp1252", errors="replace")


def from_text(text: str, name: str = "", loose: bool = False) -> dict[str, Any] | None:
    """A table typed or pasted into the chat, or a CSV file."""
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    marks = "\t|" if loose else "\t;,|"
    mark = max(marks, key=lambda m: min(line.count(m) for line in lines[:5]) * 100 + lines[0].count(m))
    if not lines[0].count(mark):
        return None if loose or len(lines[0]) > 60 else _table(name, [[_cell(line)] for line in lines])
    if mark == "|":
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines if not re.fullmatch(r"[\s|:\-]+", line)]
    else:
        rows = [[_cell(c) for c in r] for r in csv.reader(io.StringIO(text), delimiter=mark)]
    return _table(name, rows)


_INCLUSION = re.compile(r"RAYYAN-INCLUSION:\s*\{([^}]*)\}")
_REASONS = re.compile(r"RAYYAN-EXCLUSION-REASONS:\s*([^|\n]+)")
_ASREVIEW = re.compile(r"\bASReview_(relevant|irrelevant|not_seen)\b", re.I)


def _mark(payload: dict[str, Any]) -> tuple[str, str]:
    """The decision that Rayyan writes into the notes, or a label, tag or keyword such as “included”."""
    notes = " | ".join(str(v) for k in ("notes", "note", "N1", "research_notes", "custom1") if payload.get(k) for v in (payload[k] if isinstance(payload[k], list) else [payload[k]]))
    if found := _ASREVIEW.search(notes):  # ASReview writes its label into the notes of its RIS file
        return {"relevant": "included", "irrelevant": "excluded"}.get(found[1].lower(), ""), ""
    if found := _INCLUSION.search(notes):
        said = list(dict.fromkeys(re.findall(r"=>\s*\"([^\"]+)\"", found[1])))
        reason = _REASONS.search(notes)
        return " / ".join(said) if len(said) == 1 else "conflict" if said else "", reason[1].strip() if reason else ""
    for k in ("label", "labels", "keywords", "tags"):
        for v in payload[k] if isinstance(payload.get(k), list) else [payload.get(k)]:
            if (w := " ".join(str(v or "").lower().split())) in ("include", "included", "exclude", "excluded") or re.match(r"^exclud(?:e|ed)\s*[:\-–]", w):
                word, _, why = re.sub(r"[:\-–]", ":", str(v), count=1).partition(":")
                return word.strip(), why.strip()
    return "", ""


def _rayyan(table: dict[str, Any]) -> dict[str, Any]:
    """Rayyan's CSV keeps each decision in its notes column. It gets two columns of its own, as in its RIS file."""
    rows, columns = table["rows"], table["columns"]
    at = next((i for i in range(len(columns)) if any("RAYYAN-INCLUSION" in r[i] for r in rows[:2000])), None)
    if at is None or "Screening decision" in columns:
        return table
    marks = [_mark({"notes": r[at]}) for r in rows]
    table["columns"] = [*columns, "Screening decision", "Reason"]
    table["tool"] = "Rayyan"
    table["rows"] = [[*r, _cell(d), _cell(why)] for r, (d, why) in zip(rows, marks)]
    if table.get("letters"):
        table["letters"] = [*table["letters"], "", ""]
    return table


def references(records: list[Any]) -> dict[str, Any]:
    columns = ["Title", "Authors", "Year", "Journal", "DOI", "PubMed number", "Abstract", "Decision", "Reason"]
    rows = [[r.title, "; ".join(r.authors), str(r.year or ""), r.journal or "", r.doi or "", r.pmid or "", r.abstract or "", *_mark(r.raw_payload)] for r in records]
    tool = "Rayyan" if any("RAYYAN" in str(r.raw_payload) for r in records) else "ASReview" if any(_ASREVIEW.search(str(r.raw_payload)) for r in records) else ""
    if tool:
        columns[7] = "Screening decision"  # both are used for titles and abstracts
    used = [i for i in range(len(columns)) if i == 0 or any(r[i] for r in rows)]
    return {"name": "", "columns": [columns[i] for i in used], "rows": [[_cell(r[i]) for i in used] for r in rows], "at": list(range(1, len(rows) + 1)), "letters": [], "tool": tool}


def sheets(name: str, body: bytes) -> list[dict[str, Any]]:
    """The tables of a file."""
    kind = Path(name).suffix.lower()
    if kind == ".enl":
        raise ValueError("Murph cannot read this EndNote library directly. In EndNote, choose File, Export, and save as XML or RIS.")
    if kind not in REFERENCES + TABLES:
        raise ValueError("Murph reads Excel, CSV, RIS, EndNote (XML or ENW), BibTeX, NBIB, RevMan 5, Word and PDF files.")
    try:
        if kind in (".csv", ".tsv"):
            found = [from_text(_decode(body))]
        elif kind == ".rm5":  # a RevMan 5 review: its studies, and the data of each outcome
            from meta_engine.web import revman

            made, left = revman.tables(body)
            found = [_table(t["name"], t["rows"], letters=False) for t in made]
            for t in found:
                if t is not None:
                    t["left"], t["tool"] = left, "RevMan"
        elif kind == ".xls":  # the old Excel format, which Web of Science still exports
            import pandas as pd

            book = pd.read_excel(io.BytesIO(body), sheet_name=None, header=None, dtype=str, engine="xlrd")
            found = [_table(str(name), [[_cell(None if pd.isna(c) else c) for c in r] for r in frame.itertuples(index=False)]) for name, frame in book.items()]
        elif kind in TABLES:
            book = load_workbook(io.BytesIO(body), data_only=True)
            found = []
            for s in book.worksheets:
                if s.sheet_state != "visible" or (s.max_row or 0) > MOST_ROWS * 2:
                    continue
                merged = [(m.min_row - 1, m.min_col - 1, m.max_col - 1) for m in s.merged_cells.ranges if m.max_col > m.min_col]
                tall = [m for m in s.merged_cells.ranges if m.max_row > m.min_row and m.max_row > 2]
                rows = [[_cell(c) for c in r] for r in s.iter_rows(values_only=True, max_col=min(s.max_column or 1, MOST_COLUMNS + 1))]
                for m in tall:  # one name beside several rows belongs to each of them
                    for r in range(m.min_row, m.max_row):
                        for c in range(m.min_col - 1, m.max_col):
                            if r < len(rows) and c < len(rows[r]):
                                rows[r][c] = rows[m.min_row - 1][m.min_col - 1]
                found.append(_table(s.title, rows, merged))
        else:
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / ("file" + kind)
                path.write_bytes(body)
                records = read_records(path, _detect_method(path.name), run_id="", project_id="", source_db=SourceDB.LIBRARY)
            found = [references(records)] if records else []
        found = [_rayyan(t) if t else t for t in found]
    except ValueError:
        raise
    except Exception as exc:  # the readers raise many unrelated types on damaged files
        raise ValueError("This file could not be read. Save it again, or as CSV, and add that.") from exc
    good = [t for t in found if t]
    if not good:
        raise ValueError("No table with papers or data was found in this file.")
    return good


# --- What the columns mean -----------------------------------------------------------------------


def _result(name: str) -> dict[str, str] | None:
    p = plain(name)
    what = next((w for w, form in _MEANING if form.search(p)), None)
    side = "control" if _CONTROL.search(p) else "treat" if _TREAT.search(p) else ""
    rest = p
    if what:
        rest = dict(_MEANING)[what].sub(" ", rest, count=1)
    elif re.search(r"(?:^|[\s_(])N(?:$|[\s_)=])", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)):
        what, rest = "total", re.sub(r"\bn\b", " ", rest, count=1)
    elif re.search(r"\bn\b", p):
        what, rest = "n", re.sub(r"\bn\b", " ", rest, count=1)
    elif _COUNTED.search(p):
        what = "events"
    if what is None:
        return None
    rest = re.sub(r"\b(?:in|the|of|per|group|arm|ci|95|number|no|n|value|at)\b", " ", _CONTROL.sub(" ", _TREAT.sub(" ", rest)))
    return {"what": what, "side": side, "outcome": " ".join(rest.split())}


def _shape(values: list[str]) -> str | None:
    values = [v for v in values if v.lower() not in MISSING]
    for what, form in (("events_total", _PAIR), ("hr_ci", _INTERVAL), ("mean_sd", _SPREAD)):
        if values and sum(bool(form.match(v)) for v in values) >= 0.6 * len(values) and (what != "mean_sd" or not all("%" in v for v in values)):
            return what
    return None


def guess(table: dict[str, Any]) -> list[dict[str, Any]]:
    """One meaning for every column."""
    columns, rows = table["columns"], table["rows"]
    found: list[dict[str, Any] | None] = [None] * len(columns)
    taken: set[str] = set()
    words = [[r[i] for r in rows if r[i]] for i in range(len(columns))]
    names = [plain(re.sub(r" \(\d+\)$", "", c)) for c in columns]

    def take(i: int, role: str) -> None:
        if role not in taken:
            found[i] = {"role": role}
            taken.add(role)

    for i, n in enumerate(names):
        for role, known in _NAMES.items():
            if n in known and found[i] is None:
                if role == "authors" and words[i] and sum(bool(re.search(r"\b(?:19|20)\d\d[a-z]?\)?$", w)) for w in words[i]) > len(words[i]) / 2:
                    role = "study"  # “Smith 2019” under the heading Author
                if role == "arm" and len({w.lower() for w in words[i]}) > 4:
                    continue
                take(i, role)
    for i, n in enumerate(names):
        if found[i] is None and (n in _BIBLIOGRAPHIC or (n == "notes" and "Screening decision" in columns)):
            found[i] = {"role": "skip"}
        elif found[i] and found[i]["role"] == "study" and n == "citation" and "title" in taken:
            found[i] = {"role": "skip"}  # PubMed's citation is the journal and pages, not the name of a study
            taken.discard("study")
    # A table of risk of bias, as robvis and most reviews make it: one column for each part, and the overall judgement
    judged = [i for i in range(len(columns)) if found[i] is None and words[i] and sum(bias_word(w) is not None or w.strip() == "-" for w in words[i]) >= 0.8 * len(words[i])]
    bias_parts = [i for i in judged if _BIAS_PART.search(names[i]) and "overall" not in names[i]]
    if len(bias_parts) >= 3:
        for i in bias_parts:
            found[i] = {"role": "bias_domain"}
        if overall := [i for i in judged if "overall" in names[i]]:
            found[overall[0]] = {"role": "bias_overall"}
        for i, n in enumerate(names):
            if found[i] is None and n in ("weight", "weights"):
                found[i] = {"role": "skip"}  # robvis sizes the figure by it
    for i, n in enumerate(names):
        if found[i] is not None or not words[i]:
            continue
        if re.search(r"\b(?:reason|why)\b", n) and re.search(r"exclu|reason", n):
            take(i, "reason")
        elif re.search(r"\b(?:decision|status|included?|excluded?|inclusion|eligib\w*|verdict|screening|full ?text|selected)\b", n):
            judged = [meaning_of(w) for w in words[i]]
            if len(set(words[i])) <= 12 and sum(m is not None for m in judged) >= 0.6 * len(judged):
                # A long list with decisions comes from titles and abstracts, a short one from full texts
                abstract = not re.search(r"full|final", n) and (re.search(r"abstract|title|\bta\b|tiab|screening|first|stage 1", n) or len(rows) > 150 or any(x.startswith("asreview") for x in names))
                take(i, "decision_abstract" if abstract else "decision_fulltext")
    parts = {i: r for i, n in enumerate(columns) if found[i] is None and words[i] and (r := _result(re.sub(r" \(\d+\)$", "", n)))}
    for i in range(len(columns)):
        if found[i] is None and (shape := _shape(words[i])):
            r = parts.get(i) or {"what": "", "side": "control" if _CONTROL.search(names[i]) else "treat" if _TREAT.search(names[i]) else "", "outcome": " ".join(_CONTROL.sub(" ", _TREAT.sub(" ", names[i])).split())}
            parts[i] = r | {"what": shape}
        elif i in parts and sum(number(w) is not None or w.lower() in MISSING for w in words[i]) < 0.6 * len(words[i]):
            del parts[i]  # words, not numbers
    big = {p["side"] for p in parts.values() if p["what"] == "total"}
    has_events = any(p["what"] == "events" for p in parts.values())
    for p in parts.values():
        if p["what"] == "n":
            p["what"] = "total" if has_events or not big else "events"
    # “Death, drug A” beside “Death, placebo”: the control group names the other one
    for i, p in parts.items():
        if p["side"]:
            continue
        mine = p["outcome"].split()
        for other in parts.values():
            theirs = other["outcome"].split()
            if other["side"] == "control" and other["what"] == p["what"] and len(mine) > len(theirs) and all(w in mine for w in theirs):
                p |= {"side": "treat", "outcome": other["outcome"]}
                break
    sided = any(p["side"] for p in parts.values())
    arm = "arm" in taken
    names_of = {p["outcome"] for p in parts.values() if p["what"] not in ("total", "low", "high")}
    kinds: dict[str, set[str]] = {}
    for p in parts.values():
        if not p["outcome"] and len(names_of) == 1 and p["what"] != "total":
            p["outcome"] = next(iter(names_of))
        kinds.setdefault(p["outcome"], set()).add(p["what"])
    capitals = {w.lower(): w for c in columns for w in re.findall(r"\w+", c) if w.isupper() and len(w) > 1}
    for i, p in parts.items():
        with_it = kinds[p["outcome"]]
        shared = kinds.get("", set()) | with_it
        every = {x for k in kinds.values() for x in k}
        whole = {
            "events": bool({"total"} & shared), "total": bool(any(k & {"events", "mean", "r", "estimate"} for k in kinds.values())), "mean": "sd" in with_it, "sd": "mean" in with_it,
            "low": bool({"hr", "estimate"} & every), "high": bool({"hr", "estimate"} & every), "hr": bool({"low", "high"} & every),
            "estimate": bool({"low", "high", "se"} & every), "se": "estimate" in every,
        }.get(p["what"], True)
        alone = ("hr", "low", "high", "hr_ci", "estimate", "se")  # one number for the whole study, with no group
        if whole and (p["side"] or not sided or arm or p["what"] in alone):
            found[i] = {"role": "result", "what": p["what"], "side": "" if p["what"] in alone else p["side"], "outcome": " ".join(capitals.get(w, w) for w in p["outcome"].split())}
            found[i]["outcome"] = found[i]["outcome"][:1].upper() + found[i]["outcome"][1:]  # type: ignore[index]
    # An estimate as the paper gives it, beside the counts or means of the groups, is a result of its own: “Death (adjusted)”
    results = [f for f in found if f and f["role"] == "result"]
    for name in {f["outcome"] for f in results}:
        mine = [f for f in results if f["outcome"] == name]
        if any(f["what"] == "estimate" for f in mine) and any(f["what"] in ("events", "mean", "sd", "hr", "events_total", "mean_sd") for f in mine):
            with_hr = any(f["what"] in ("hr", "hr_ci") for f in mine)
            for f in mine:
                if f["what"] in ("estimate", "se") or f["what"] in ("low", "high") and not with_hr:
                    f["outcome"] = f"{name} (adjusted)" if name else "Adjusted result"
    return [f or ({"role": "variable", "unsure": True} if words[i] and not columns[i].startswith("Column ") else {"role": "skip"}) for i, f in enumerate(found)]


def kind_of(whats: set[tuple[str, str]]) -> OutcomeType | None:
    """The type of result that these numbers make: pairs of what and side."""
    names, sided = {w for w, _ in whats}, any(s for _, s in whats)
    if "estimate" in names:
        return OutcomeType.ADJUSTED
    if "tp" in names:
        return OutcomeType.ACCURACY
    if "hr" in names:
        return OutcomeType.TIME_TO_EVENT
    if "r" in names:
        return OutcomeType.CORRELATION
    if "mean" in names:
        return OutcomeType.CONTINUOUS if sided else OutcomeType.SINGLE_MEAN
    if "events" in names:
        return OutcomeType.BINARY if sided else OutcomeType.PROPORTION
    return None


def role_name(kind: OutcomeType, what: str, side: str) -> str | None:
    """The label of a number in Murph, such as “Events, treatment”."""
    if kind == OutcomeType.ADJUSTED:
        key = {"low": "ci_lower", "high": "ci_upper", "se": "se_estimate", "total": "n"}.get(what, what)
        roles = {**OUTCOME_ROLES[kind], **GIVEN_ROLES[kind]}
        return roles[key][0] if key in roles else None
    key = {"total": "total" if kind in (OutcomeType.BINARY, OutcomeType.PROPORTION) else "n", "low": "ci_lower_hr", "high": "ci_upper_hr"}.get(what, what)
    if side and kind in (OutcomeType.BINARY, OutcomeType.CONTINUOUS):
        key += "_treat" if side == "treat" else "_ctrl"
    return OUTCOME_ROLES[kind][key][0] if key in OUTCOME_ROLES[kind] else None


def person_year(label: str) -> tuple[str, str] | None:
    """“Smith et al., 2019a” is smith and 2019."""
    found = re.match(r"^\s*([^\W\d_][\w'’\-]*(?:\s+(?!et\b|and\b|&)[A-Z][\w'’\-]+)*).*?\b((?:19|20)\d\d)[a-z]?\b", label)
    return (found[1].split()[-1].lower() if found[1].split()[0].lower() in ("van", "de", "der", "von", "del", "la", "el", "al") else found[1].split()[0].lower(), found[2]) if found else None


def doi_of(text: str) -> str | None:
    found = re.search(r"10\.\d{4,9}/\S+", text)
    return normalize_doi(found[0].rstrip(".,;)")) if found else None


# --- The design ----------------------------------------------------------------------------------

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def document(body: bytes) -> str:
    """The text of a Word file, one line for each paragraph, with a mark before the points of a list."""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            if z.getinfo("word/document.xml").file_size > 60_000_000:
                raise ValueError("This document is too long.")
            raw = z.read("word/document.xml")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise ValueError("This is not a Word file Murph can read. Save it as .docx.") from exc
    if b"<!DOCTYPE" in raw[:2000] or b"<!ENTITY" in raw:
        raise ValueError("This document could not be read.")
    lines = []
    for p in ElementTree.fromstring(raw).iter(f"{_W}p"):
        text = "".join(t.text or "" if t.tag == f"{_W}t" else "\t" if t.tag == f"{_W}tab" else "\n" if t.tag == f"{_W}br" else "" for t in p.iter())
        if text.strip():
            lines.append(("- " if p.find(f"{_W}pPr/{_W}numPr") is not None else "") + text.strip())
    if not lines:
        raise ValueError("There is no text in this document.")
    return "\n".join(lines)[:60_000]


_PARTS = {
    "title": r"(?:review |project |working )?title", "question": r"(?:review |research |clinical )?questions?(?: \(.*\))?|objectives?|aims?(?: and objectives)?",
    "population": r"p|populations?|participants?|patients?|participants?/population|types of participants", "intervention": r"i|interventions?|exposures?|interventions?(?:\(s\))?,? ?/? ?exposures?(?:\(s\))?|index tests?|types of interventions?",
    "comparison": r"c|compar(?:ison|ator)s?(?: ?/ ?control)?|controls?|reference standard|types of comparators?", "outcome": r"o|(?:main |primary |secondary )?outcomes?(?: measures?)?(?:\(s\))?|types of outcomes?",
    "context": r"context|setting", "condition": r"condition(?: or domain being studied)?", "study_design": r"s|study designs?|types? of stud(?:y|ies)(?: to be included)?",
    "inclusion": r"inclusion(?: criteria)?|include(?: if)?|eligible studies", "exclusion": r"exclusion(?: criteria)?|exclude(?: if)?|ineligible studies",
}
_HEAD = re.compile("^(?:\\d+(?:\\.\\d+)*\\.?\\s+)?(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _PARTS.items()) + r")(?:\s*\([^)]{1,30}\))?\s*(?:[:–]\s*(?P<rest>.*)|\s-\s+(?P<more>.*))?$", re.I)


def design(text: str) -> dict[str, Any]:
    """The parts of a protocol that stand under or beside a heading. What has no heading is left to the AI or the person."""
    found: dict[str, list[str]] = {}
    now, under = "", 0
    for line in text.splitlines():
        line = line.strip()
        bare = re.sub(r"^[-•*·▪◦]\s*", "", line)
        head = _HEAD.match(bare) if len(bare) < 60 or ":" in bare[:50] else None
        if head and (name := head.lastgroup if head.lastgroup in _PARTS else next((k for k in _PARTS if head[k]), "")):
            rest = (head["rest"] or head["more"] or "").strip()
            if len(head[name]) > 1 or rest:
                now, under = name, int(bool(rest))
                if rest:
                    found.setdefault(now, []).append(rest)
                continue
        listed = bare != line or bool(re.match(r"^(?:\d+[.)]|[a-z][.)])\s", bare))
        if not now or (not listed and under and now not in ("inclusion", "exclusion")) or (not listed and len(bare) < 40 and not re.search(r"[.,;]", bare) and now not in ("title", "question") and under):
            now = ""
            continue
        under += 1
        found.setdefault(now, []).append(re.sub(r"^(?:\d+[.)]|[a-z][.)])\s+", "", bare))
    out: dict[str, Any] = {k: " ".join(v)[:1000] for k, v in found.items() if k in ("title", "question")}
    first = next((x.strip() for x in text.splitlines() if x.strip()), "")
    if "title" not in out and 15 < len(first) < 250 and ". " not in first and re.search(r"systematic|meta-?analysis|protocol", first, re.I):
        out["title"] = re.sub(r"\s*(?:review)?\s*\bprotocol\b\s*$|^protocol\s*(?:for|of|:)\s*", lambda m: " review" if "review" in m[0].lower() else "", first, flags=re.I).strip()
    out |= {k: ", ".join(x.rstrip(".;, ") for x in v)[:1000] for k, v in found.items() if k not in ("title", "question", "inclusion", "exclusion")}
    for k in ("inclusion", "exclusion"):
        if rules := [r.strip(" .;") for line in found.get(k, []) for r in (line.split(";") if ";" in line else [line])]:
            out[k] = [r for r in dict.fromkeys(rules) if r][:40]
    return out
