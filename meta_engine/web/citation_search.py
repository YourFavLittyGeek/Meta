"""Citation searching: the reference lists of the papers of a review, and the papers that cite them. PRISMA counts them apart from databases.

OpenAlex gets the DOIs and PubMed numbers of these papers and nothing else.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import httpx
from starlette.requests import Request

from meta_engine.connectors.openalex import OpenAlexClient, parse_openalex_work
from meta_engine.core import network
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    SearchMethod,
    SearchRun,
    SearchRunStatus,
    SourceDB,
)
from meta_engine.core.normalize import normalize_doi, normalize_pmid
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.web.common import require_project
from meta_engine.web.starmap import _verdicts

_AT_ONCE = 50
MOST = 5000  # papers that cite, in one go. A famous paper has tens of thousands
WAYS = {"back": "Reference lists of", "forward": "Papers that cite"}


def _seeds(db: Database, pid: str) -> tuple[list[CanonicalStudy], bool]:
    """The included papers, and before the full texts are read, those that passed screening."""
    verdicts = _verdicts(db, pid)
    studies = db.list_canonical_studies(pid)
    if included := [s for s in studies if verdicts.get(s.study_id) == "include"]:
        return included, True
    return [s for s in studies if verdicts.get(s.study_id) == "screened"], False


def _pages(client: OpenAlexClient, condition: str, select: str = "") -> Iterator[dict[str, Any]]:
    """Without a key OpenAlex gives numbered pages only, which reach the first 10,000."""
    at: Any = "*" if client.has_api_key else 1
    while at:
        asked = {"filter": condition, "per-page": 100, "cursor" if client.has_api_key else "page": at} | ({"select": select} if select else {})
        data = client._get_with_retry(client._params(**asked))
        found, meta = data.get("results") or [], data.get("meta") or {}
        yield from found
        if client.has_api_key:
            at = meta.get("next_cursor") if found else None
        else:
            at = at + 1 if found and at * 100 < min(int(meta.get("count") or 0), 10_000) else None


def _parts(ids: list[str]) -> Iterator[str]:
    for at in range(0, len(ids), _AT_ONCE):
        yield "|".join(ids[at : at + _AT_ONCE])


def _id(work: dict[str, Any]) -> str:
    return str(work["id"]).rsplit("/", 1)[-1]


def _look(client: OpenAlexClient, seeds: list[CanonicalStudy]) -> tuple[list[str], list[str]]:
    """The OpenAlex numbers of the papers, and of everything in their reference lists."""
    mine: dict[str, None] = {}
    refs: dict[str, None] = {}
    dois = [d.lower() for s in seeds if (d := normalize_doi(s.doi)) and "," not in d and "|" not in d]  # both have a meaning in a filter
    pmids = [p for s in seeds if not (normalize_doi(s.doi) or "") and (p := normalize_pmid(s.pmid))]
    for kind, ids in (("doi", dois), ("pmid", pmids)):
        for part in _parts(ids):
            for work in _pages(client, f"{kind}:{part}", "id,referenced_works"):
                mine[_id(work)] = None
                refs.update(dict.fromkeys(r.rsplit("/", 1)[-1] for r in work.get("referenced_works") or []))
    return list(mine), list(refs)


def _ask(use: Any) -> Any:
    client = OpenAlexClient()
    try:
        return use(client)
    except httpx.HTTPStatusError as exc:
        busy = exc.response.status_code in (401, 403, 429)
        raise ValueError("OpenAlex allows no more questions today without a key. Get a free key at openalex.org and add it in Plugins." if busy and not client.has_api_key
                         else f"OpenAlex refused the question (error {exc.response.status_code}). Try again later.") from exc
    except httpx.HTTPError as exc:
        raise ValueError(f"OpenAlex could not be reached. {network.explain(exc)}") from exc
    finally:
        client.close()


def look(db: Database, request: Request, body: Any) -> Any:
    """How much there is to find. It saves nothing."""
    pid = require_project(db, request.path_params["pid"]).project_id
    seeds, final = _seeds(db, pid)
    if not seeds:
        raise ValueError("No paper has passed screening yet.")

    def use(client: OpenAlexClient) -> dict[str, Any]:
        mine, refs = _look(client, seeds)
        citing = sum(int((client._get_with_retry(client._params(**{"filter": f"cites:{part}", "per-page": 1, "select": "id"})).get("meta") or {}).get("count") or 0) for part in _parts(mine))
        return {"papers": len(seeds), "included": final, "known": len(mine), "back": len(refs), "forward": citing, "most": MOST}

    return _ask(use)


def run(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web import setup

    pid = require_project(db, request.path_params["pid"]).project_id
    ways = [w for w in WAYS if body.get(w) is True]
    if not ways:
        raise ValueError("Choose the reference lists, the citing papers, or both.")
    seeds, final = _seeds(db, pid)
    if not seeds:
        raise ValueError("No paper has passed screening yet.")
    runs = db.list_search_runs(pid)
    earlier = {r.run_id for r in runs if r.method == SearchMethod.CITATIONS}
    have = {r.external_id for r in db.list_raw_records(pid) if r.run_id in earlier}  # found through citations before, so it is counted already

    def use(client: OpenAlexClient) -> dict[str, tuple[list[dict[str, Any]], bool]]:
        mine, refs = _look(client, seeds)
        found: dict[str, tuple[list[dict[str, Any]], bool]] = {}
        got = set(have)
        for way in ways:
            works, more = [], False
            conditions = [f"ids.openalex:{p}" for p in _parts([r for r in refs if r not in got])] if way == "back" else [f"cites:{p}" for p in _parts(mine)]
            for work in (w for c in conditions for w in _pages(client, c)):
                if len(works) == MOST:
                    more = True
                    break
                if _id(work) not in got and (work.get("title") or "").strip():
                    works.append(work)
                    got.add(_id(work))
            found[way] = (works, more)
        return found

    found = _ask(use)  # everything is fetched before anything is saved
    with db.transaction():
        for way, (works, more) in found.items():
            saved = db.create_search_run(SearchRun(
                project_id=pid, source_db=SourceDB.OPENALEX, method=SearchMethod.CITATIONS, raw_hit_count=len(works), is_partial=more,
                status=SearchRunStatus.PARTIAL if more else SearchRunStatus.COMPLETE, error_details=f"Only the first {MOST:,} were saved." if more else None,
                query_string=f"{WAYS[way]} {len(seeds)} {'included' if final else 'screened'} {'paper' if len(seeds) == 1 else 'papers'}",
            ))
            db.insert_raw_records([parse_openalex_work(w, run_id=saved.run_id, project_id=pid) for w in works])
            db.append_audit_event(project_id=pid, entity_type="citation_search", entity_id=saved.run_id, action="searched", payload={"way": way, "papers": [s.study_id for s in seeds]})
    deduplicate_project(db, pid, auto_merge_fuzzy=False)
    return setup.get_search(db, request, None)
