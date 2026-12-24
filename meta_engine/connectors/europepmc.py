"""Europe PMC search: preprints, and papers that PubMed does not have. Free and without a key."""

from __future__ import annotations

import re
import time
from html import unescape
from typing import Any

import httpx

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB
from meta_engine.core.normalize import normalize_doi

EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PAGE = 200
_TAG = re.compile(r"</?[A-Za-z][^<>]{0,80}>")


def _plain(text: Any) -> str:
    """Titles and abstracts hold HTML. A heading must not run into the sentence after it."""
    text = re.sub(r"</h\d>", ": ", str(text or ""))
    text = re.sub(r"</?(?:i|b|em|strong|sub|sup|u)>", "", text, flags=re.IGNORECASE)
    return " ".join(unescape(_TAG.sub(" ", text)).split())


def parse_result(result: dict[str, Any], *, run_id: str, project_id: str) -> RawRecord:
    authors = []
    for a in (result.get("authorList") or {}).get("author") or []:
        last = str(a.get("lastName") or "").strip()
        name = f"{last} {a.get('initials') or a.get('firstName') or ''}".strip() if last else str(a.get("collectiveName") or a.get("fullName") or "").strip()
        if name:
            authors.append(name)
    info = result.get("journalInfo") or {}
    preprint = result.get("source") == "PPR"
    journal = (info.get("journal") or {}).get("title") or ((result.get("bookOrReportDetails") or {}).get("publisher") if preprint else None)
    year = str(result.get("pubYear") or "")
    doi, pmid = normalize_doi(result.get("doi")), result.get("pmid")
    kinds = [str(k) for k in (result.get("pubTypeList") or {}).get("pubType") or []]
    return RawRecord(
        run_id=run_id, project_id=project_id, source_db=SourceDB.EUROPEPMC, external_id=f"{result.get('source')}:{result.get('id')}",
        doi=doi, pmid=str(pmid) if pmid else None, title=_plain(result.get("title")), abstract=_plain(result.get("abstractText")) or None,
        authors=authors, year=int(year) if year.isdigit() else None, journal=journal or None,
        raw_payload={
            "id": result.get("id"), "doi": doi, "source": "europepmc", "type": "preprint" if preprint else "article", "publication_types": kinds,
            "volume": info.get("volume"), "issue": info.get("issue"), "pages": result.get("pageInfo"),
        },
    )


class EuropePMCClient:
    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None, *, max_retries: int = 3, sleep_fn: Any = time.sleep) -> None:
        self.settings = settings or get_settings()
        self.settings.require_connector("europepmc")
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=60.0)
        self.max_retries = max_retries
        self._sleep = sleep_fn

    def __enter__(self) -> EuropePMCClient:
        return self

    def __exit__(self, *_: Any) -> None:
        if self._owns_client:
            self.client.close()

    def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        for attempt in range(self.max_retries + 1):
            response = self.client.get(EUROPE_PMC_URL, params=params)
            if attempt < self.max_retries and response.status_code in (429, 500, 502, 503, 504):
                self._sleep(1.0 + attempt)
                continue
            break
        response.raise_for_status()
        data = response.json()
        if "hitCount" not in data:  # a refused search also answers with 200
            raise RuntimeError(str(data.get("errMsg") or "Europe PMC did not understand this search."))
        return data

    def search(self, query: str, *, max_records: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        """Without synonyms, so that the search does exactly what it says and can be repeated."""
        total, found, cursor = 0, [], "*"
        while True:
            size = PAGE if max_records is None else min(PAGE, max_records - len(found))
            data = self._get({"query": query, "resultType": "core", "format": "json", "synonym": "false", "pageSize": size, "cursorMark": cursor})
            total = total or int(data["hitCount"])
            rows = (data.get("resultList") or {}).get("result") or []
            found += rows
            following = data.get("nextCursorMark")
            if not rows or not following or following == cursor or len(found) >= total or (max_records is not None and len(found) >= max_records):
                return total, found[:max_records]
            cursor = following

    def fetch_and_store(self, db: Database, project_id: str, query: str, *, max_records: int | None = None) -> tuple[SearchRun, list[RawRecord]]:
        total, found = self.search(query, max_records=max_records)
        run = db.create_search_run(SearchRun(
            project_id=project_id, source_db=SourceDB.EUROPEPMC, method=SearchMethod.API, query_string=query, raw_hit_count=total,
        ))
        records = [parse_result(r, run_id=run.run_id, project_id=project_id) for r in found]
        db.insert_raw_records(records)
        return run, records
