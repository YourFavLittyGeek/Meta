"""Are these references real? Each one is looked up in Crossref, DataCite, doi.org, Europe PMC and OpenAlex.

Fixed rules compare, no AI. "Not found" is no proof that a reference was made up: books, reports and old or local papers are often in none of them.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

import httpx
from rapidfuzz import fuzz
from starlette.requests import Request

from meta_engine.connectors.europepmc import EUROPE_PMC_URL, parse_result
from meta_engine.connectors.file_importer import _detect_method, read_records, text_kind
from meta_engine.connectors.more_sources import crossref_details
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SourceDB
from meta_engine.core.normalize import normalize_doi, normalize_pmid, normalize_title
from meta_engine.web.libraries import add_records, change_library
from meta_engine.web.paper_check import _MARKED, differences
from meta_engine.web.setup import read_upload

MOST, AT_ONCE = 500, 6
SURE, MAYBE = 88, 62  # how alike two titles are, of 100
_DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.I)
_PMID = re.compile(r"\bPMID:?\s*(\d{4,9})\b|pubmed\.ncbi\.nlm\.nih\.gov/(\d{4,9})", re.I)
_ARXIV = re.compile(r"\barxiv(?:\.org/(?:abs|pdf)/|[:.\s]\s*)(\d{4}\.\d{4,5})", re.I)
_NUMBER = re.compile(r"^\s*(?:\[\d{1,3}\]|\(\d{1,3}\)|\d{1,3}[.)])\s+")
_YEAR = re.compile(r"\b(1[89]\d\d|20\d\d)\b")


# --- Reading a list -------------------------------------------------------------------------------


def split_list(text: str) -> list[str]:
    """One text for each reference, from a list with numbers, with empty lines between, or with one on each line."""
    lines = [line.rstrip() for line in text.replace("\r", "").replace("\u00a0", " ").split("\n")]
    full = [line for line in lines if line.strip()]
    if len([line for line in full if _NUMBER.match(line)]) >= max(2, len(full) * 0.2) or (full and _NUMBER.match(full[0])):
        begins = [i for i, line in enumerate(lines) if _NUMBER.match(line)]
        groups = [lines[a:b] for a, b in zip(begins, [*begins[1:], len(lines)])]
    elif any(not line.strip() for line in lines[1:-1]) and len(full) > len(re.split(r"\n\s*\n", text.strip())):
        groups = [g.split("\n") for g in re.split(r"\n\s*\n", "\n".join(lines))]
    else:
        groups = [[line] for line in full]
    found = [" ".join(_NUMBER.sub("", " ".join(g)).split()) for g in groups]
    return [f.strip("•* \t-") for f in found if len(f) > 5 and not re.fullmatch(r"(?i)(?:references|bibliography|works cited)\W*", f)]


def _clean_doi(text: str) -> str | None:
    """The DOI in a line, without the full stop or the bracket that follows it."""
    m = _DOI.search(text)
    if not m:
        return None
    doi = m[0].rstrip(".,;:'")
    while doi.endswith((")", "]")) and doi.count(")") + doi.count("]") > doi.count("(") + doi.count("["):
        doi = doi[:-1].rstrip(".,;")
    return normalize_doi(doi)


def from_line(line: str) -> dict[str, Any]:
    pmid, arxiv = _PMID.search(line), _ARXIV.search(line)
    return {
        "text": line[:1500], "title": "", "authors": [], "year": None, "journal": "", "pmid": (pmid[1] or pmid[2]) if pmid else None,
        "doi": _clean_doi(line) or (f"10.48550/arxiv.{arxiv[1]}" if arxiv else None),
    }


def _from_record(r: RawRecord) -> dict[str, Any]:
    who = f"{r.authors[0]}{' et al.' if len(r.authors) > 1 else ''}. " if r.authors else ""
    text = f"{who}{r.title or ''}. {r.journal or ''} {r.year or ''}".strip()
    return {"text": text[:1500], "title": r.title or "", "authors": r.authors[:30], "year": r.year, "journal": r.journal or "", "pmid": normalize_pmid(r.pmid), "doi": normalize_doi(r.doi)}


def _list(entries: list[dict[str, Any]]) -> dict[str, Any]:
    if not entries:
        raise ValueError("No references were found in this text.")
    return {"entries": entries[:MOST], "left": max(0, len(entries) - MOST)}


def _read(name: str, body: bytes) -> list[dict[str, Any]]:
    records = read_upload(name, body, lambda path: read_records(path, _detect_method(path.name), run_id="", project_id="", source_db=SourceDB.LIBRARY))
    return [_from_record(r) for r in records if r.title or r.doi or r.pmid]


def read_text(db: Database, request: Request, body: Any) -> Any:
    text = str(body.get("text") or "")[:600_000]
    if not text.strip():
        raise ValueError("Paste your references first.")
    if re.search(r"^\s*@\w+\s*\{", text, re.M):
        return _list(_read("pasted.bib", text.encode()))
    if re.search(r"^TY  - ", text, re.M):
        return _list(_read("pasted.ris", text.encode()))
    return _list([from_line(t) for t in split_list(text)])


def read_file(db: Database, request: Request, body: bytes) -> Any:
    name = request.query_params.get("name", "")
    if name.lower().endswith(".txt"):  # either an export of a database or a plain list
        text = body.decode("utf-8-sig", errors="replace")
        if text_kind(text) is None:
            return read_text(db, request, {"text": text})
    return _list(_read(name, body))


# --- Looking them up ------------------------------------------------------------------------------


class _Web:
    """The services. Says which of them could not be reached, so that a gap is never shown as "not found"."""

    def __init__(self, client: httpx.Client) -> None:
        self.client, self.failed = client, set[str]()

    def ask(self, name: str, url: str, **params: Any) -> Any:
        """The answer, None when the service does not know it, and also None, with its name noted, when it failed."""
        for _ in range(2):
            try:
                response = self.client.get(url, params=params or None)
                if response.status_code in (400, 404):
                    return None
                if response.status_code == 429 or response.status_code >= 500:
                    continue
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, ValueError):
                continue
        self.failed.add(name)
        return None

    def doi(self, doi: str) -> dict[str, Any] | None:
        """What a DOI belongs to. {} when it exists but nobody describes it."""
        path = quote(doi, safe="/:;().")
        if data := self.ask("Crossref", f"https://api.crossref.org/works/{path}"):
            return crossref_details(data["message"]) | {"from": "Crossref"}
        if data := self.ask("DataCite", f"https://api.datacite.org/dois/{path}"):
            a = (data.get("data") or {}).get("attributes") or {}
            return {
                "doi": doi, "title": next((str(t["title"]) for t in a.get("titles") or [] if t.get("title")), ""), "year": a.get("publicationYear"), "journal": None, "retracted": False,
                "authors": [str(c.get("name") or "") for c in a.get("creators") or []], "from": "DataCite",
            }
        known = self.ask("doi.org", f"https://doi.org/api/handles/{path}")
        return {} if known and known.get("responseCode") == 1 else None

    def _europe(self, query: str) -> list[dict[str, Any]]:
        data = self.ask("Europe PMC", EUROPE_PMC_URL, query=query, resultType="core", format="json", pageSize=3) or {}
        out = []
        for row in (data.get("resultList") or {}).get("result") or []:
            r = parse_result(row, run_id="", project_id="")
            out.append({"doi": r.doi, "pmid": r.pmid, "title": r.title, "year": r.year, "journal": r.journal, "authors": r.authors, "volume": r.raw_payload.get("volume"),
                        "issue": r.raw_payload.get("issue"), "pages": r.raw_payload.get("pages"), "from": "Europe PMC", "retracted": any("retracted" in k.lower() for k in r.raw_payload["publication_types"])})
        return out

    def pmid(self, pmid: str) -> dict[str, Any] | None:
        return next(iter(self._europe(f"EXT_ID:{pmid} AND SRC:MED")), None)

    def by_words(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        words = " ".join(filter(None, (entry["title"], (entry["authors"] or [""])[0], str(entry["year"] or "")))) if entry["title"] else _DOI.sub(" ", entry["text"])
        data = self.ask("Crossref", "https://api.crossref.org/works", **{"query.bibliographic": words[:600], "rows": 5}) or {}
        found = [crossref_details(i) | {"from": "Crossref"} for i in (data.get("message") or {}).get("items") or []]
        if any(alike(entry, f) >= SURE for f in found):
            return found
        title = normalize_title(entry["title"] or _title_in(entry["text"]))
        if len(title.split()) >= 3:
            found += self._europe(f'TITLE:"{title}"')
            works = self.ask("OpenAlex", "https://api.openalex.org/works", filter=f"title.search:{title}", **{"per-page": 3, "select": "doi,ids,title,publication_year,authorships,is_retracted,primary_location"}) or {}
            for w in works.get("results") or []:
                found.append({
                    "doi": normalize_doi(w.get("doi")), "pmid": normalize_pmid((w.get("ids") or {}).get("pmid")), "title": w.get("title") or "", "year": w.get("publication_year"),
                    "journal": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"), "authors": [(a.get("author") or {}).get("display_name") or "" for a in w.get("authorships") or []],
                    "retracted": w.get("is_retracted") is True, "from": "OpenAlex",
                })
        return found


def _title_in(text: str) -> str:
    """The part of a typed reference that is most likely its title: the longest sentence that is not a list of names."""
    if quoted := re.search(r"[\"“]([^\"”]{15,})[\"”]", text):
        return quoted[1]
    parts = [p.strip() for p in re.split(r"(?<=[a-z\d)?!])[.?!]\s+|\(\d{4}[a-z]?\)\.?\s*", _DOI.sub(" ", re.sub(r"https?://\S+", " ", text))) if p and p.strip()]
    return max(parts, key=lambda p: len(re.findall(r"\b[a-z]{2,}\b", p)), default="")


def alike(entry: dict[str, Any], work: dict[str, Any]) -> float:
    """How well the title of a work fits, from 0 to 100. In a typed line the title may stand anywhere."""
    there = normalize_title(_MARKED.sub("", work.get("title") or ""))
    if not there:
        return 0
    short = normalize_title((work.get("title") or "").split(":")[0])
    if entry["title"]:
        mine = normalize_title(_MARKED.sub("", entry["title"]))
        best = fuzz.ratio(mine, there)
        return max(best, fuzz.ratio(mine, short)) if len(short.split()) >= 4 else best
    text = normalize_title(entry["text"])
    if len(there) > len(text):
        return fuzz.ratio(normalize_title(_title_in(entry["text"])), there)
    wrong = {d["what"] for d in _wrong(entry, work)}
    if len(there.split()) < 7 and ("Authors" in wrong or not any(work.get("authors") or [])):  # a short title is in many texts, such as the name of a publisher
        return 0
    if len(there.split()) < 4:
        return 100 if f" {there} " in f" {text} " and not wrong and work.get("year") else 0
    best = fuzz.partial_ratio(there, text)
    return max(best, fuzz.partial_ratio(short, text)) if len(short.split()) >= 5 else best


def _only_number(entry: dict[str, Any]) -> bool:
    return not entry["title"] and len(normalize_title(_ARXIV.sub("", _PMID.sub("", _DOI.sub("", entry["text"])))).split()) < 5


def _wrong(entry: dict[str, Any], work: dict[str, Any]) -> list[dict[str, str]]:
    """What differs, besides the title of a typed line, which `alike` compares."""
    about = {"title": work.get("title"), "publication_year": work.get("year"), "authorships": [{"author": {"display_name": a}} for a in work.get("authors") or []]}
    if entry["title"]:
        return differences(entry, about)
    found, text = [], entry["text"]
    years = [int(y) for y in _YEAR.findall(_DOI.sub(" ", text))]
    if years and isinstance(work.get("year"), int) and not any(abs(y - work["year"]) <= 1 for y in years):
        found.append({"what": "Year", "here": str(years[0]), "there": str(work["year"])})
    names = [a for a in work.get("authors") or [] if a]
    plain = normalize_title(text)
    # Any of the first three names, since services write family names first or last. Groups are often left out
    if names and len(plain.split()) >= 5 and not any(part in f" {plain} " for name in names[:3] for part in (f" {w} " for w in normalize_title(name).split() if len(w) > 2)):
        found.append({"what": "Authors", "here": text[:60] + ("…" if len(text) > 60 else ""), "there": ", ".join(names[:3])})
    return found


def _paper(work: dict[str, Any]) -> dict[str, Any]:
    return {k: work.get(k) for k in ("title", "authors", "year", "journal", "doi", "pmid", "volume", "issue", "pages", "retracted", "from")}


def look_up(web: _Web, entry: dict[str, Any]) -> dict[str, Any]:
    """state: ok, differs (real, but something in it is wrong), near (something similar exists), none, or failed (a service did not answer)."""
    web.failed = set()
    notes: list[str] = []
    work = None
    if entry["doi"]:
        there = web.doi(entry["doi"])
        if there is None and "Crossref" not in web.failed and "doi.org" not in web.failed:
            notes.append("This DOI does not exist.")
        elif there == {}:
            notes.append("The DOI exists, but no service says what it belongs to.")
        elif there:
            if _only_number(entry) or alike(entry, there) >= MAYBE:
                work = there
            else:
                notes.append(f"This DOI belongs to another paper: “{there['title'][:160]}”.")
    if work is None and entry["pmid"]:
        there = web.pmid(entry["pmid"])
        if there and (_only_number(entry) or alike(entry, there) >= MAYBE):
            work = there
        elif there:
            notes.append(f"This PubMed number belongs to another paper: “{there['title'][:160]}”.")
        elif "Europe PMC" not in web.failed:
            notes.append("This PubMed number was not found.")
    score = 100.0
    if work is None and (entry["title"] or not _only_number(entry)):
        ranked = sorted(((alike(entry, f), not _wrong(entry, f), f) for f in web.by_words(entry)), key=lambda r: (r[0] >= SURE, r[1], r[0]), reverse=True)
        if ranked and ranked[0][0] >= MAYBE:
            score, _, work = ranked[0]
    if work is None:
        return {"state": "failed" if web.failed else "none", "notes": notes, "differs": [], "paper": None, "failed": sorted(web.failed)}
    differs = [] if _only_number(entry) else _wrong(entry, work)
    if not _only_number(entry) and not entry["title"] and score == 100.0 and alike(entry, work) < SURE:
        differs.insert(0, {"what": "Title", "here": _title_in(entry["text"])[:200], "there": str(work["title"])})
    # A similar title with other authors or another year is another paper, or one that was made up from it
    state = "near" if score < SURE or (len(differs) > 1 and not entry["doi"] and not entry["pmid"]) else "differs" if differs or notes else "ok"
    return {"state": state, "notes": notes, "differs": differs, "paper": _paper(work), "failed": sorted(web.failed)}


def _entry(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Request refused.")
    year = raw.get("year")
    return {
        "text": str(raw.get("text") or "")[:1500], "title": str(raw.get("title") or "")[:600], "authors": [str(a)[:200] for a in raw.get("authors") or []][:30],
        "year": year if isinstance(year, int) else None, "journal": str(raw.get("journal") or "")[:300], "doi": normalize_doi(raw.get("doi")), "pmid": normalize_pmid(raw.get("pmid")),
    }


def check(db: Database, request: Request, body: Any) -> Any:
    """A few at a time: the page asks again for the next ones, so it can show how far it is and stop."""
    entries = [_entry(e) for e in body.get("entries") or []]
    if not 1 <= len(entries) <= AT_ONCE:
        raise ValueError(f"Check 1 to {AT_ONCE} references at a time.")
    with httpx.Client(timeout=25.0, follow_redirects=True) as client, ThreadPoolExecutor(3) as pool:  # Crossref asks for no more at once
        return {"results": list(pool.map(lambda e: look_up(_Web(client), e), entries))}


def keep(db: Database, request: Request, body: Any) -> Any:
    """The papers that were found, with their correct details, as a library of their own."""
    records = []
    for p in (body.get("papers") or [])[:MOST]:
        e = _entry(p)
        if e["title"]:
            records.append(RawRecord(run_id="", project_id="", source_db=SourceDB.LIBRARY, title=e["title"], authors=e["authors"], year=e["year"], journal=e["journal"] or None, doi=e["doi"], pmid=e["pmid"],
                                     raw_payload={k: str(p[k])[:60] for k in ("volume", "issue", "pages") if p.get(k)}))
    if not records:
        raise ValueError("There are no papers to save.")
    library = change_library(db, request, {"action": "create", "name": str(body.get("name") or "Checked references")})["id"]
    _, added = add_records(db, library, records)
    return {"library": library, "added": added}
