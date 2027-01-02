"""Numbers about the papers of a project, from OpenAlex: when, where and by whom they were published, and how often they are cited.

They describe a field. They say nothing about whether a study was done well, so they are never used to include or exclude a paper.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import httpx
from starlette.requests import Request

from meta_engine.connectors.openalex import OPENALEX_WORKS_URL, OpenAlexClient
from meta_engine.core import network
from meta_engine.core.db import Database
from meta_engine.core.models import utc_now_iso
from meta_engine.core.normalize import can_be_looked_up, normalize_doi, normalize_pmid
from meta_engine.web.common import require_project
from meta_engine.web.paper_check import papers

MOST, AT_ONCE = 3000, 50
KIND = "paper_numbers"
_FIELDS = "id,doi,ids,type,cited_by_count,publication_year,primary_location,authorships,primary_topic,open_access"
_SCOPES = {"include": ("include",), "screened": ("include", "screened"), "open": ("include", "screened", "open")}


def _short(work: dict[str, Any]) -> dict[str, Any]:
    source = (work.get("primary_location") or {}).get("source") or {}
    people = work.get("authorships") or []
    return {
        "cited": int(work.get("cited_by_count") or 0), "year": work.get("publication_year"), "type": str(work.get("type") or ""), "free": bool((work.get("open_access") or {}).get("is_oa")),
        "journal": str(source.get("id") or "").rsplit("/", 1)[-1] if source.get("type") in (None, "journal") else "", "journal_name": str(source.get("display_name") or ""),
        "authors": [str(a["author"]["display_name"]) for a in people if (a.get("author") or {}).get("display_name")][:60],
        "countries": sorted({str(c) for a in people for c in a.get("countries") or []}), "topic": str((work.get("primary_topic") or {}).get("display_name") or ""),
    }


def _ask(client: OpenAlexClient, rows: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    works: dict[str, Any] = {}
    for kind in ("doi", "pmid"):
        mine: dict[str, list[str]] = {}
        for r in rows:
            doi = r["doi"] if can_be_looked_up(r["doi"]) else None
            key = doi if kind == "doi" else None if doi and r["id"] in works else r["pmid"]
            if key:
                mine.setdefault(key.lower(), []).append(r["id"])
        keys = list(mine)
        for at in range(0, len(keys), AT_ONCE):
            data = client._get_with_retry(client._params(**{"filter": f"{kind}:{'|'.join(keys[at : at + AT_ONCE])}", "per-page": 200, "select": _FIELDS}))
            for work in data.get("results") or []:
                key = (normalize_doi(work.get("doi")) or "").lower() if kind == "doi" else normalize_pmid((work.get("ids") or {}).get("pmid")) or ""
                for paper in mine.get(key, []):
                    works[paper] = _short(work)
    journals: dict[str, Any] = {}
    ids = sorted({w["journal"] for w in works.values() if w["journal"]})
    for at in range(0, len(ids), AT_ONCE):
        response = client.client.get(OPENALEX_WORKS_URL.replace("/works", "/sources"), params=client._params(**{
            "filter": f"ids.openalex:{'|'.join(ids[at : at + AT_ONCE])}", "per-page": 200, "select": "id,display_name,summary_stats,is_in_doaj"}))
        response.raise_for_status()
        for s in response.json().get("results") or []:
            stats = s.get("summary_stats") or {}
            journals[str(s["id"]).rsplit("/", 1)[-1]] = {
                "name": str(s.get("display_name") or ""), "cites": round(float(stats.get("2yr_mean_citedness") or 0), 1), "h": int(stats.get("h_index") or 0), "doaj": bool(s.get("is_in_doaj"))}
    return works, journals


def look_up(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    rows = [r for r in papers(db, pid) if r["doi"] or r["pmid"]][:MOST]
    if not rows:
        raise ValueError("None of these papers has a DOI or a PubMed number, so they cannot be looked up.")
    try:
        with OpenAlexClient() as client:
            works, journals = _ask(client, rows)
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"OpenAlex refused to answer (error {exc.response.status_code}). Try again later.") from exc
    except httpx.HTTPError as exc:
        raise ValueError(f"OpenAlex could not be reached. {network.explain(exc)}") from exc
    db.append_audit_event(project_id=pid, entity_type=KIND, entity_id=pid, action="looked_up", payload={"date": utc_now_iso(), "papers": works, "journals": journals})
    return get(db, request, None)


def _top(names: Counter[str], most: int = 10) -> list[dict[str, Any]]:
    return [{"name": n, "count": c} for n, c in sorted(names.items(), key=lambda x: (-x[1], x[0]))[:most]]


def get(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    every = papers(db, pid)
    wanted = request.query_params.get("papers", "")
    counts = {name: sum(p["verdict"] in verdicts for p in every) for name, verdicts in _SCOPES.items()}
    scope = wanted if wanted in _SCOPES else next((s for s in _SCOPES if counts[s]), "open")
    rows = [p for p in every if p["verdict"] in _SCOPES[scope]]
    events = db.list_audit_events(pid, entity_type=KIND)
    saved = events[-1].payload if events else {"date": None, "papers": {}, "journals": {}}
    found = [(p, saved["papers"][p["id"]]) for p in rows if p["id"] in saved["papers"]]
    years = Counter(int(p["year"]) for p in rows if p["year"])
    journals = Counter(w["journal"] for _, w in found if w["journal"])
    return {
        "scope": scope, "scopes": counts, "date": saved["date"], "papers": len(rows), "known": len(found), "without": sum(not (p["doi"] or p["pmid"]) for p in rows),
        "years": [{"name": str(y), "count": years.get(y, 0)} for y in range(min(years), max(years) + 1)] if years else [],
        "journals": [
            {"id": j, "count": n, **saved["journals"].get(j, {"name": next(w["journal_name"] for _, w in found if w["journal"] == j), "cites": None, "h": None, "doaj": False})}
            for j, n in sorted(journals.items(), key=lambda x: (-x[1], x[0]))[:20]],
        "authors": [a for a in _top(Counter(a for _, w in found for a in set(w["authors"]))) if a["count"] > 1], "countries": _top(Counter(c for _, w in found for c in w["countries"])),
        "topics": _top(Counter(w["topic"] for _, w in found if w["topic"])), "free": sum(w["free"] for _, w in found),
        "cited": [{"id": p["id"], "title": p["title"], "year": p["year"], "count": w["cited"]} for p, w in sorted(found, key=lambda x: -x[1]["cited"])[:10] if w["cited"]],
    }
