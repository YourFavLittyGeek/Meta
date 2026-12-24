"""Tools of My papers: add by number, correct a reference, find and join duplicates, keep searches, and PDFs of papers that are in no project."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import Any

import httpx
from rapidfuzz import fuzz
from starlette.requests import Request
from starlette.responses import FileResponse, Response

from meta_engine.connectors.open_access import OpenAccessClient
from meta_engine.connectors.openalex import OpenAlexClient, parse_openalex_work
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, new_id, utc_now_iso
from meta_engine.core.normalize import can_be_looked_up, normalize_doi, normalize_pmid, normalize_title
from meta_engine.export.citations import KINDS, NO_DETAILS
from meta_engine.pipeline.pdf_parser import PDFProcessingError
from meta_engine.web.common import NotFound, require_project

SEARCHES = "library_search"
AT_ONCE = 100
_DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>,;]+")


# --- Add by number -------------------------------------------------------------------------------


def read_numbers(text: str) -> tuple[list[str], list[str]]:
    """The DOIs and PubMed numbers in a pasted text, also inside links."""
    dois = list(dict.fromkeys(d for m in _DOI.findall(text) if (d := normalize_doi(m.rstrip(".)]"))) and can_be_looked_up(d)))
    rest = re.sub(r"PMC\d+|\S*pubmed\S*/(\d+)\S*", r" \1 ", _DOI.sub(" ", text), flags=re.I)
    pmids = list(dict.fromkeys(n for n in re.findall(r"(?<![\w./-])\d{4,8}(?![\w/-])", rest) if (len(n) > 4 or not 1800 <= int(n) <= 2100) and normalize_pmid(n)))
    return dois, pmids


def _look_up(dois: list[str], pmids: list[str]) -> tuple[list[RawRecord], list[str]]:
    """PubMed first, because it knows volume and pages, then OpenAlex for what is not in medicine."""
    found: list[RawRecord] = []
    missing: list[str] = []
    failed: Exception | None = None
    wanted = dict.fromkeys(pmids, "")
    left = list(dois)
    try:
        with PubMedClient() as pubmed:
            for doi in dois:
                count, ids = pubmed.esearch(f'"{doi}"[aid]', retmax=2)
                if count == 1:
                    wanted[ids[0]] = doi
            records = {r.pmid: r for r in pubmed.efetch(list(wanted), run_id="", project_id="")} if wanted else {}
        for pmid, doi in wanted.items():
            r = records.get(pmid)
            if r and (not doi or (normalize_doi(r.doi) or "").lower() == doi.lower()):  # PubMed also matches parts of a DOI
                found.append(r)
                if doi:
                    left.remove(doi)
            elif not doi:
                missing.append(pmid)
    except httpx.HTTPError as exc:
        failed, missing = exc, []
        found, left, pmids_left = [], list(dois), list(pmids)
    else:
        pmids_left = []
    if left or pmids_left:
        client = OpenAlexClient()
        try:
            for value, kind in [*((d, "doi") for d in left), *((p, "pmid") for p in pmids_left)]:
                data = client._get_with_retry(client._params(**{"filter": f"{kind}:{value}", "per-page": 1}))
                if works := data.get("results"):
                    found.append(parse_openalex_work(works[0], run_id="", project_id=""))
                else:
                    missing.append(value)
        except httpx.HTTPError as exc:
            if failed or not found:
                raise ValueError("The papers could not be looked up. Check the internet connection and try again.") from exc
            missing += [d for d in left if d not in {(normalize_doi(r.doi) or "") for r in found}]
        finally:
            client.close()
    return found, list(dict.fromkeys(missing))


def add(db: Database, request: Request, body: Any) -> Any:
    """Add papers by DOI or PubMed number, to a library, a project, or only to My papers."""
    from meta_engine.web import libraries

    dois, pmids = read_numbers(str(body.get("text") or "")[:20_000])
    if not dois and not pmids:
        raise ValueError("Paste at least one DOI, such as 10.1000/xyz123, or PubMed number, such as 31452104.")
    if len(dois) + len(pmids) > AT_ONCE:
        raise ValueError(f"Add at most {AT_ONCE} at once.")
    library, project = str(body.get("library") or ""), str(body.get("project") or "")
    if library:
        libraries._library(db, library)
    if project:
        require_project(db, project)
    records, missing = _look_up(dois, pmids)
    added = 0
    ids: list[str] = []
    if records:
        ids, added = libraries.add_records(db, library, records)
        if project:
            rows = libraries._choose(libraries._rows(db), ids)
            libraries._fill(db, rows)
            added = libraries._copy_to_project(db, project, rows, "My papers")
    return {"added": added, "already": len(records) - added, "missing": missing, "ids": ids}


# --- Correct a reference -------------------------------------------------------------------------


def edit(db: Database, request: Request, body: Any) -> Any:
    """Correct a reference for My papers and its citations. The record of a project stays as it was found."""
    from meta_engine.web import libraries

    rows = libraries._choose(libraries._rows(db), [body.get("id")])
    row, values = rows[0], body.get("values")
    if body.get("undo") is True:
        with db.transaction():
            for pid in row.saved:
                libraries.mark(db, pid, libraries.EDITED, {})
            libraries._tidy(db, rows)
        return {}
    if not isinstance(values, dict):
        raise ValueError("Request refused.")

    def text(key: str, most: int = 1000) -> str:
        return " ".join(str(values.get(key) or "").split())[:most]

    title, year, doi, pmid = text("title", 2000), text("year"), text("doi"), text("pmid")
    if not title:
        raise ValueError("A reference needs a title.")
    if year and not (year.isdigit() and 1400 <= int(year) <= 2200):
        raise ValueError("Type the year with four digits, or leave it empty.")
    if doi and not (doi_ := normalize_doi(doi)) or doi and not re.match(r"10\.\d{4,9}/\S+$", doi_ or ""):
        raise ValueError("This does not look like a DOI. It starts with 10. and has a slash.")
    if pmid and not normalize_pmid(pmid):
        raise ValueError("A PubMed number has only digits.")
    if (kind := text("kind")) and kind not in KINDS:
        raise ValueError("Choose the kind of publication.")
    authors = [a for line in str(values.get("authors") or "").replace(";", "\n").split("\n") if (a := " ".join(line.split()))][:3000]
    new: dict[str, Any] = {
        "title": title, "authors": authors, "year": int(year) if year else None, "journal": text("journal") or None, "doi": normalize_doi(doi) if doi else None,
        "pmid": normalize_pmid(pmid) if pmid else None, "abstract": str(values.get("abstract") or "").strip()[:50_000] or None, "kind": kind,
    } | {k: text(k) for k in ("volume", "number", "pages", "publisher", "place", "issn", "isbn") if k in values}
    libraries._fill(db, rows)
    now = {k: getattr(row.about, k) for k in libraries.ABOUT} | NO_DETAILS | row.details
    changed = row.edited | {k: v for k, v in new.items() if (v or None) != (now.get(k) or None)}
    with db.transaction():
        own = libraries._own(db, row)
        libraries.mark(db, own, libraries.EDITED, changed)
    return {}


# --- Duplicates ----------------------------------------------------------------------------------


def duplicates(db: Database, request: Request, body: Any) -> Any:
    """Papers with nearly the same title. Those with the same DOI, PubMed number or exact title are one paper already."""
    from meta_engine.web import libraries

    rows = libraries._rows(db)
    titles = [normalize_title(r.about.title) for r in rows]
    blocks: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        if len(titles[i]) < 20:
            continue
        words = titles[i].split()
        blocks[" ".join(words[:2])].append(i)
        blocks[" ".join(words[-2:]) + "$"].append(i)
        if r.about.authors:
            blocks[f"{r.about.authors[0].split(',')[0].split()[0].lower()}@{r.about.year}"].append(i)
    parent = list(range(len(rows)))

    def top(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    for group in blocks.values():
        for n, a in enumerate(group[:400]):
            for b in group[n + 1 : 400]:
                x, y = rows[a].about, rows[b].about
                if top(a) == top(b) or (x.year and y.year and abs(x.year - y.year) > 1):
                    continue
                if x.pmid and y.pmid and normalize_pmid(x.pmid) != normalize_pmid(y.pmid):
                    continue  # PubMed says that they are two papers
                if fuzz.ratio(titles[a], titles[b]) >= 93 and re.findall(r"\d+", titles[a]) == re.findall(r"\d+", titles[b]):
                    parent[top(b)] = top(a)
    found: dict[int, list[int]] = defaultdict(list)
    for i in range(len(rows)):
        found[top(i)].append(i)
    # Papers of projects are joined in the project, where PRISMA counts them
    groups = [[rows[i].view["id"] for i in g] for g in found.values() if len(g) > 1 and any(not rows[i].view["in"] for i in g)]
    return {"groups": groups, "in_projects": sum(1 for g in found.values() if len(g) > 1 and all(rows[i].view["in"] for i in g))}


def merge(db: Database, request: Request, body: Any) -> Any:
    """Join duplicates into one. The tags, notes, libraries and PDF go along, and the others go to the trash."""
    from meta_engine.web import libraries

    rows = libraries._choose(libraries._rows(db), body.get("ids"))
    if len(rows) < 2:
        raise ValueError("Choose at least two papers.")
    if sum(1 for r in rows if r.view["in"]) > 1:
        raise ValueError("Two of these are in projects. Join them in the project, under Search, because PRISMA counts them.")
    libraries._fill(db, rows)
    keep = next((r for r in rows if r.view["in"]), None) or next((r for r in rows if r.view["id"] == body.get("keep")), rows[0])
    others = [r for r in rows if r is not keep]
    with db.transaction():
        own = libraries._own(db, keep)
        notes = list(keep.notes)
        for r in others:
            for lid in r.libraries:
                db.conn.execute("INSERT OR IGNORE INTO library_papers (library_id, paper_id) VALUES (?, ?)", (lid, own))
            for tag in r.tags.values():
                if tag.lower() not in keep.tags:
                    db.conn.execute("INSERT OR IGNORE INTO paper_tags (paper_id, tag) VALUES (?, ?)", (own, tag))
            notes += [n for n in r.notes if n not in notes]
            for pid in r.saved:
                libraries.mark(db, pid, libraries.TRASHED, utc_now_iso())
        if notes != keep.notes:
            for pid in keep.saved:
                db.conn.execute("UPDATE saved_papers SET note = ? WHERE paper_id = ?", ("\n\n".join(notes) if pid == own else "", pid))
        gaps = {k: v for k in libraries.ABOUT if not getattr(keep.about, k) and (v := next((getattr(r.about, k) for r in others if getattr(r.about, k)), None))}
        if gaps:
            libraries.mark(db, own, libraries.EDITED, keep.edited | gaps)
    if not keep.view["pdf"] and (path := next((p for r in others for s in r.saved if (p := libraries.own_pdf(db, s))), None)):
        path.with_name(f"{own}.pdf").write_bytes(path.read_bytes())
    return {"id": keep.view["id"]}


# --- Saved searches ------------------------------------------------------------------------------


def searches(db: Database) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for e in db.conn.execute("SELECT entity_id, action, payload_json FROM audit_events WHERE entity_type = ? ORDER BY event_id", (SEARCHES,)):
        if e["action"] == "removed":
            found.pop(e["entity_id"], None)
        else:
            found[e["entity_id"]] = {"id": e["entity_id"], **json.loads(e["payload_json"])}
    return sorted(found.values(), key=lambda s: str(s["name"]).lower())


def change_searches(db: Database, request: Request, body: Any) -> Any:
    if body.get("remove"):
        db.append_audit_event(entity_type=SEARCHES, entity_id=str(body["remove"]), action="removed")
        return {}
    name, look = " ".join(str(body.get("name") or "").split())[:80], body.get("look")
    if not name:
        raise ValueError("Give the search a name.")
    if not isinstance(look, dict) or not any(look.values()):
        raise ValueError("Type a search or choose a filter first.")
    sid = new_id()
    db.append_audit_event(entity_type=SEARCHES, entity_id=sid, action="saved", payload={"name": name, "look": {str(k)[:20]: str(v)[:300] for k, v in look.items() if v}})
    return {"id": sid}


# --- PDFs of papers that are in no project -------------------------------------------------------


def _keep(db: Database, row: Any, content: bytes) -> None:
    from meta_engine.pipeline.pdf_parser import inspect_pdf
    from meta_engine.web import libraries

    if db.is_memory:
        raise ValueError("PDFs cannot be stored with an in-memory database.")
    if row.view["in"]:
        raise ValueError("This paper is in a project. Add the PDF there.")
    own = libraries._own(db, row)
    folder = db.db_path.resolve().parent / "pdfs" / "library"
    folder.mkdir(parents=True, exist_ok=True)
    fresh = folder / f".{own}-{new_id()}.pdf"  # checked before it takes the place of an earlier one
    fresh.write_bytes(content)
    try:
        if inspect_pdf(fresh)["kind"] in ("encrypted", "corrupt", "empty"):
            raise ValueError("This PDF cannot be read. It is damaged or locked with a password.")
        fresh.replace(folder / f"{own}.pdf")
    except PDFProcessingError as exc:
        raise ValueError("This PDF cannot be read. It is damaged or locked with a password.") from exc
    finally:
        fresh.unlink(missing_ok=True)


def add_own_pdf(db: Database, request: Request, body: bytes) -> Any:
    from meta_engine.web import libraries

    _keep(db, libraries._choose(libraries._rows(db), [request.query_params.get("id", "")])[0], body)
    return {}


def get_own_pdf(db: Database, request: Request, body: Any) -> Response:
    from meta_engine.web import libraries

    key = request.path_params["key"]
    path = libraries.own_pdf(db, key) if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key) else None
    if path is None:
        raise NotFound("There is no PDF of this paper.")
    return FileResponse(path, media_type="application/pdf")


def find_pdf(db: Database, request: Request, body: Any) -> Any:
    """Look for a free, legal PDF of one paper that is in no project."""
    from meta_engine.web import autopilot, libraries

    row = libraries._choose(libraries._rows(db), [body.get("id")])[0]
    doi, pmid = normalize_doi(row.about.doi), normalize_pmid(row.about.pmid)
    if not doi and not pmid:
        raise ValueError("DALIL needs the DOI or the PubMed number to look for the PDF. Add it with Edit.")
    client = OpenAccessClient()
    try:
        for content in client.pdfs(doi, pmid):
            if not autopilot._usable(row.about.title, content):
                continue
            try:
                _keep(db, row, content)
                return {"found": True}
            except ValueError:
                continue
    except httpx.HTTPError as exc:
        raise ValueError("The free PDFs could not be looked up. Check the internet connection and try again.") from exc
    finally:
        client.close()
    return {"found": False}
