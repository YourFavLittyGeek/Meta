"""Search check: does the search find the papers the reviewer already knows belong in the review?"""

from __future__ import annotations

import re
from typing import Any

import httpx
from rapidfuzz import fuzz
from starlette.requests import Request

from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import translate_raw_query
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import SourceDB
from meta_engine.core.normalize import normalize_doi, normalize_pmid, normalize_title
from meta_engine.web.common import require_project

MOST = 10
_DOI = re.compile(r"10\.\d+/\S+")
_PMID = re.compile(r"(?:pmid:?\s*|pubmed\.ncbi\.nlm\.nih\.gov/)?(\d{4,9})/?", re.IGNORECASE)


def parse_paper(line: str) -> dict[str, str | None]:
    line = " ".join(line.split())
    doi, pmid = _DOI.search(line), _PMID.fullmatch(line.removeprefix("https://"))
    if doi:
        return {"text": line, "doi": normalize_doi(doi[0].rstrip(".,;")), "pmid": None, "title": None}
    return {"text": line, "doi": None, "pmid": pmid[1] if pmid else None, "title": None if pmid else line}


def split_parts(query: str) -> list[str]:
    """The parts of a search that are joined by AND at the top level. Empty if it is not built like that."""
    parts, depth, quoted, start, i = [], 0, False, 0, 0
    while i < len(query):
        ch = query[i]
        if ch == '"':
            quoted = not quoted
        elif not quoted and ch in "([":
            depth += 1
        elif not quoted and ch in ")]":
            depth -= 1
        elif not quoted and depth == 0:
            if re.match(r"\s(OR|NOT)\s", query[i:]):
                return []
            if m := re.match(r"\s+AND\s+", query[i:]):
                parts.append(query[start:i].strip())
                i = start = i + m.end()
                continue
        i += 1
    parts.append(query[start:].strip())
    return parts if len(parts) > 1 and all(parts) else []


def _pubmed(client: PubMedClient, query: str, papers: list[dict[str, Any]]) -> None:
    for p in papers:
        if p["pmid"]:
            term = f"{p['pmid']}[uid]"
        elif p["doi"]:
            term = f'"{p["doi"]}"[aid]'
        else:
            words = [w for w in normalize_title(p["title"]).split() if len(w) > 3][:14]
            term = " AND ".join(f"{w}[ti]" for w in words)
        count, ids = client.esearch(term, retmax=2) if term else (0, [])
        if count != 1:  # not there, or the title fits several papers
            p["sources"]["pubmed"] = "absent"
            continue
        p["pmid"], p["sources"]["pubmed"] = ids[0], "found"

    def left_out(search: str, among: list[dict[str, Any]]) -> list[dict[str, Any]]:
        returned = client.esearch(f"({search}) AND ({' OR '.join(p['pmid'] + '[uid]' for p in among)})", retmax=len(among))[1]
        return [p for p in among if p["pmid"] not in returned]

    there = [p for p in papers if p["sources"]["pubmed"] == "found"]
    missed = left_out(query, there) if there else []
    for p in missed:
        p["sources"]["pubmed"] = "missed"
    for part in split_parts(query) if missed else []:
        for p in left_out(part, missed):
            p["because"].append(part)


def _openalex(client: OpenAlexClient, query: str, papers: list[dict[str, Any]]) -> None:
    works: dict[str, dict[str, Any]] = {}
    for p in papers:
        if p["doi"]:
            work = client.find_work(f"doi:{p['doi']}")
        elif p["pmid"]:
            work = client.find_work(f"pmid:{p['pmid']}")
        else:
            work = client.find_work(f"title.search:{normalize_title(p['title'])}")
            if work and fuzz.ratio(normalize_title(work.get("title")), normalize_title(p["title"])) < 90:
                work = None
        if work:
            works[work["id"].rsplit("/", 1)[-1]] = p
            p["title"] = p["title"] or work.get("title")
            p["doi"] = p["doi"] or normalize_doi(work.get("doi"))
        else:
            p["sources"]["openalex"] = "absent"
    if works:
        matched = client.matching(query, list(works))
        for work_id, p in works.items():
            p["sources"]["openalex"] = "found" if work_id in matched else "missed"


def check(db: Database, request: Request, body: Any) -> Any:
    """Look each paper up in the databases, then ask whether the search returns it. Saves the list, no records."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    lines = list(dict.fromkeys(line.strip(" \t-•*") for line in str(body.get("papers") or "").splitlines() if line.strip(" \t-•*")))
    if len(lines) > MOST:
        raise ValueError(f"Check at most {MOST} papers.")
    papers: list[dict[str, Any]] = [{**parse_paper(line[:500]), "sources": {}, "because": []} for line in lines]
    searches = []
    for row in body.get("searches") or []:
        source = SourceDB(row.get("source"))
        checked = translate_raw_query(str(row.get("query") or ""), source)
        if source in (SourceDB.PUBMED, SourceDB.OPENALEX) and checked.translated_query and checked.is_valid:
            searches.append((source, checked.translated_query))
    if papers and not searches:
        raise ValueError("There is no PubMed or OpenAlex search to check.")
    settings = get_settings()
    try:
        # OpenAlex first: it gives the DOI of a paper known by its title, which PubMed finds more surely
        for source, query in sorted(searches, key=lambda s: s[0] != SourceDB.OPENALEX) if papers else []:
            if source == SourceDB.OPENALEX:
                with OpenAlexClient(settings=settings) as client:
                    _openalex(client, query, papers)
            else:
                with PubMedClient(settings=settings) as client:
                    _pubmed(client, query, papers)
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"The database refused the check (error {exc.response.status_code}). Check the search, or try again later.") from exc
    except httpx.HTTPError as exc:
        raise ValueError("The database could not be reached. Check your internet connection and try again.") from exc
    db.append_audit_event(
        project_id=pid, entity_type="known_papers", entity_id=pid, action="checked",
        payload={"text": "\n".join(lines), "papers": [{k: p[k] for k in ("text", "doi", "pmid", "title")} for p in papers]},
    )
    return {"papers": [
        {
            "text": p["title"] or p["text"], "sources": p["sources"], "because": p["because"],
            "status": "found" if "found" in p["sources"].values() else "missed" if "missed" in p["sources"].values() else "absent",
        }
        for p in papers
    ]}


def saved(db: Database, project_id: str, records: list[Any] | None = None) -> dict[str, Any]:
    """The list as typed, and the papers on it that no search has brought in so far."""
    events = db.list_audit_events(project_id, entity_type="known_papers")
    if not events or not events[-1].payload["papers"]:
        return {"text": "", "missing": []}
    records = db.list_raw_records(project_id) if records is None else records
    dois, pmids = {normalize_doi(r.doi) for r in records}, {normalize_pmid(r.pmid) for r in records}
    titles = {normalize_title(r.title) for r in records}
    missing = [
        p["title"] or p["text"] for p in events[-1].payload["papers"]
        if not (p["doi"] and p["doi"] in dois) and not (p["pmid"] and p["pmid"] in pmids) and not (p["title"] and normalize_title(p["title"]) in titles)
    ]
    return {"text": events[-1].payload["text"], "missing": missing if records else []}
