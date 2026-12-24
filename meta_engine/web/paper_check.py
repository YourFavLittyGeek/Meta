"""Was a paper retracted, and do its details fit its DOI? Asked from OpenAlex and PubMed, which get only DOIs and PubMed numbers.

The answers only warn. A person decides what happens to a paper.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import httpx
from rapidfuzz import fuzz
from starlette.requests import Request

from meta_engine.analysis.dataset import list_standalone_reports
from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import utc_now_iso
from meta_engine.core.normalize import (
    can_be_looked_up,
    normalize_doi,
    normalize_pmid,
    normalize_title,
    surname,
)
from meta_engine.pipeline import trials
from meta_engine.pipeline.planted import planted_orders
from meta_engine.web.common import require_project

MOST = 3000
_AT_ONCE = 50
_MARKED = re.compile(r"^\W*(?:retracted|withdrawn)(?:\s+article)?\s*[:.\]\u2013\u2014-]\s*", re.IGNORECASE)
_LEAST_ALIKE = 75
_GROUP = re.compile(r"\b(?:group|investigators|collaborat\w*|consortium|committee|network|team)\b", re.IGNORECASE)


def papers(db: Database, pid: str) -> list[dict[str, Any]]:
    """The papers that were not excluded, the included ones first. The id is the one the analysis uses."""
    from meta_engine.web.starmap import _verdicts

    verdicts = _verdicts(db, pid)
    rows = [
        {"id": s.study_id, "title": s.title, "year": s.year, "authors": s.authors, "doi": normalize_doi(s.doi), "pmid": normalize_pmid(s.pmid), "verdict": verdicts.get(s.study_id, "open")}
        for s in db.list_canonical_studies(pid)
    ]
    rows += [
        {"id": r.report_id, "title": r.title, "year": r.year, "authors": list(getattr(r, "authors", None) or []), "doi": normalize_doi(r.doi), "pmid": normalize_pmid(r.pmid), "verdict": "include"}
        for r in list_standalone_reports(db, pid)
    ]
    order = {"include": 0, "screened": 1, "open": 2}
    return sorted((r for r in rows if r["verdict"] != "exclude"), key=lambda r: order[r["verdict"]])


def _letters(name: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", name).casefold() if ch.isalpha())


def differences(paper: dict[str, Any], work: dict[str, Any]) -> list[dict[str, str]]:
    """What does not fit between a paper here and the one its DOI belongs to."""
    found = []
    here, there = _MARKED.sub("", paper["title"] or ""), _MARKED.sub("", work.get("title") or "")
    # A missing subtitle is no difference, so the best of two ways to compare counts
    mine, theirs = normalize_title(here), normalize_title(there)
    if mine and theirs and max(fuzz.ratio(mine, theirs), fuzz.token_set_ratio(mine, theirs)) < _LEAST_ALIKE:
        found.append({"what": "Title", "here": here, "there": there})
    year = work.get("publication_year")
    if paper["year"] and isinstance(year, int) and abs(paper["year"] - year) > 1:  # online in one year and in print in the next is normal
        found.append({"what": "Year", "here": str(paper["year"]), "there": str(year)})
    names = [(a.get("author") or {}).get("display_name") or "" for a in work.get("authorships") or []]
    if paper["authors"] and any(names) and not _GROUP.search(f"{paper['authors'][0]} {names[0]}"):  # one source names the group, another its people
        first = _letters(surname(paper["authors"][0]))
        # Family names stand first in some languages, so the name may be anywhere among the authors
        if first and first not in _letters(" ".join(names)):
            found.append({"what": "First author", "here": paper["authors"][0], "there": names[0]})
    return found


def _ask_openalex(rows: list[dict[str, Any]], results: dict[str, dict[str, Any]]) -> None:
    with OpenAlexClient() as client:
        for kind in ("doi", "pmid"):
            mine: dict[str, list[dict[str, Any]]] = {}
            for row in rows:
                doi = row["doi"] if can_be_looked_up(row["doi"]) else None
                key = doi if kind == "doi" else None if doi else row["pmid"]
                if key:
                    mine.setdefault(key.lower(), []).append(row)
            keys = list(mine)
            for at in range(0, len(keys), _AT_ONCE):
                data = client._get_with_retry(client._params(**{
                    "filter": f"{kind}:{'|'.join(keys[at : at + _AT_ONCE])}", "per-page": 200, "select": "id,doi,ids,title,publication_year,is_retracted,authorships",
                }))
                for work in data.get("results") or []:
                    pmid = normalize_pmid((work.get("ids") or {}).get("pmid"))
                    for row in mine.get((normalize_doi(work.get("doi")) or "").lower() if kind == "doi" else pmid or "", []):
                        result = results[row["id"]]
                        result["known"] = True
                        result["pmid"] = result["pmid"] or pmid
                        if work.get("is_retracted") is True and "OpenAlex" not in result["retracted"]:
                            result["retracted"].append("OpenAlex")
                        result["differs"] = result["differs"] or differences(row, work)


def _ask_pubmed(rows: list[dict[str, Any]], results: dict[str, dict[str, Any]]) -> None:
    """By PubMed number, and by DOI for the papers whose number is not known, so that this does not depend on OpenAlex."""
    by_pmid: dict[str, list[dict[str, Any]]] = {}
    by_doi: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if not results[row["id"]]["pmid"] and can_be_looked_up(row["doi"]):
            by_doi.setdefault(row["doi"], []).append(results[row["id"]])
    for result in results.values():
        if result["pmid"]:
            by_pmid.setdefault(result["pmid"], []).append(result)
    numbers = list(by_pmid)
    with PubMedClient() as client:
        for at in range(0, len(numbers), _AT_ONCE):
            part = numbers[at : at + _AT_ONCE]
            term = f'({" OR ".join(f"{n}[uid]" for n in part)}) AND "retracted publication"[pt]'
            for n in client.esearch(term, retmax=len(part))[1]:
                for result in by_pmid.get(str(n), []):
                    result["retracted"].append("PubMed")
        dois = list(by_doi)
        while dois:  # the answer does not say which DOI it is about, so a group with a retracted paper is split
            part, dois = dois[:_AT_ONCE], dois[_AT_ONCE:]
            parts = [part]
            while parts:
                some = parts.pop()
                ids = " OR ".join(f'"{d}"[aid]' for d in some)
                if client.esearch(f'({ids}) AND "retracted publication"[pt]', retmax=1)[0]:
                    if len(some) == 1:
                        for result in by_doi[some[0]]:
                            result["retracted"].append("PubMed")
                    else:
                        parts += [some[: len(some) // 2], some[len(some) // 2 :]]


def check(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web import final_check

    pid = request.path_params["pid"]
    require_project(db, pid)
    rows = [r for r in papers(db, pid) if r["doi"] or r["pmid"]][:MOST]
    if not rows:
        raise ValueError("None of these papers has a DOI or a PubMed number, so they cannot be looked up.")
    settings = get_settings()
    results: dict[str, dict[str, Any]] = {r["id"]: {"pmid": r["pmid"], "retracted": [], "differs": [], "known": False} for r in rows}
    asked, failed = [], []
    # OpenAlex first: it knows the PubMed number of papers that have only a DOI
    for source, name, ask in (("openalex", "OpenAlex", lambda: _ask_openalex(rows, results)), ("pubmed", "PubMed", lambda: _ask_pubmed(rows, results))):
        if not settings.is_connector_active(source):
            continue
        try:
            ask()
            asked.append(name)
        except (httpx.HTTPError, RuntimeError, ValueError):
            failed.append(name)
    if not asked:
        raise ValueError(f"{' and '.join(failed)} could not be reached. Check the internet connection and try again." if failed else "Turn on PubMed or OpenAlex in Plugins first.")
    db.append_audit_event(project_id=pid, entity_type="paper_check", entity_id=pid, action="checked", payload={
        "date": utc_now_iso(), "asked": asked, "failed": failed,
        "papers": {k: {"retracted": v["retracted"], "differs": v["differs"], "known": v["known"] or "PubMed" in asked and bool(v["pmid"])} for k, v in results.items()},
    })
    return final_check.get(db, request, None)


def saved(db: Database, pid: str) -> dict[str, Any]:
    events = db.list_audit_events(pid, entity_type="paper_check")
    return events[-1].payload if events else {"date": None, "asked": [], "failed": [], "papers": {}}


def retracted(db: Database, pid: str, titles: dict[str, str]) -> dict[str, list[str]]:
    """Who says that a paper was retracted. Some databases write it in front of the title, which needs no internet."""
    known = saved(db, pid)["papers"]
    found = {}
    for key, title in titles.items():
        who = [*known.get(key, {}).get("retracted", []), *(["its title"] if _MARKED.match(title or "") else [])]
        if who:
            found[key] = who
    return found


def preprints(db: Database, pid: str) -> set[str]:
    """Studies that are known only as a preprint. One that a database also has as an article is no longer one."""
    rows = db.conn.execute(
        """SELECT l.canonical_study_id AS study, MIN(CASE WHEN lower(COALESCE(json_extract(r.raw_payload_json, '$.type'), '')) = 'preprint' THEN 1 ELSE 0 END) AS only_preprint
           FROM dedup_log l JOIN raw_records r ON r.raw_id = l.raw_id WHERE l.project_id = ? GROUP BY l.canonical_study_id""", (pid,),
    ).fetchall()
    return {r["study"] for r in rows if r["only_preprint"]}


def marks(db: Database, pid: str, studies: list[Any]) -> Any:
    """Adds to a record what the lists show beside its title."""
    gone = retracted(db, pid, {s.study_id: s.title for s in studies})
    early = preprints(db, pid)
    orders = {s.study_id: found for s in studies if (found := planted_orders(f"{s.title}\n{s.abstract or ''}"))}
    notes = trials.paper_notes(db, pid)
    for study_id, report in db.map_study_reports(pid).items():
        if found := notes.get(report.report_id, {}).get("orders"):
            orders[study_id] = list(dict.fromkeys([*orders.get(study_id, []), *found]))
    return lambda view: view | {"retracted": gone.get(view["id"], []), "preprint": view["id"] in early, "orders": orders.get(view["id"], [])}
