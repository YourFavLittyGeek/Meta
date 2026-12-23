"""OpenAlex API client with cursor pagination, abstract reconstruction, and 429 handling."""

from __future__ import annotations

import re
import time
from typing import Any

import httpx

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB

OPENALEX_WORKS_URL = "https://api.openalex.org/works"
KEYLESS_PREVIEW_LIMIT = 25
_YEARS = re.compile(r"\s+AND\s+publication_year:(\d{4}-\d{4}|\d{4}-|-\d{4}|\d{4})\s*$", re.IGNORECASE)


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    """Reconstruct plain-text abstract from OpenAlex's `abstract_inverted_index`."""
    if not inverted_index:
        return None
    positioned: dict[int, str] = {}
    for token, positions in inverted_index.items():
        if not positions:
            continue
        for pos in positions:
            if isinstance(pos, int) and pos >= 0:
                positioned[pos] = token
    if not positioned:
        return None
    ordered_words = [positioned[idx] for idx in sorted(positioned)]
    text = " ".join(ordered_words).strip()
    return text or None


def _normalize_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", raw.strip(), flags=re.IGNORECASE)
    return cleaned.strip().lower() or None


def _extract_pmid(work: dict[str, Any]) -> str | None:
    ids = work.get("ids") or {}
    pmid_url = ids.get("pmid")
    if not pmid_url:
        return None
    match = re.search(r"(\d+)$", str(pmid_url).strip())
    return match.group(1) if match else None


def parse_openalex_work(
    work: dict[str, Any],
    *,
    run_id: str,
    project_id: str,
) -> RawRecord:
    """Normalize a single OpenAlex work JSON object into a RawRecord."""
    external_id = work.get("id")
    if isinstance(external_id, str):
        external_id = external_id.rstrip("/").split("/")[-1]

    doi = _normalize_doi(work.get("doi") or (work.get("ids") or {}).get("doi"))
    pmid = _extract_pmid(work)
    title = (work.get("title") or work.get("display_name") or "").strip()
    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))

    authors: list[str] = []
    for authorship in work.get("authorships") or []:
        author_obj = authorship.get("author") or {}
        name = (author_obj.get("display_name") or "").strip()
        if name:
            authors.append(name)

    year = work.get("publication_year")
    if not isinstance(year, int):
        year = None

    primary_loc = work.get("primary_location") or {}
    source_obj = primary_loc.get("source") or {}
    journal = (source_obj.get("display_name") or "").strip() or None

    biblio = work.get("biblio") or {}

    return RawRecord(
        run_id=run_id,
        project_id=project_id,
        source_db=SourceDB.OPENALEX,
        external_id=external_id,
        doi=doi,
        pmid=pmid,
        title=title,
        abstract=abstract,
        authors=authors,
        year=year,
        journal=journal,
        raw_payload={
            "id": work.get("id"), "doi": doi, "source": "openalex", "type": work.get("type"), "volume": biblio.get("volume"), "issue": biblio.get("issue"),
            "start_page": biblio.get("first_page"), "end_page": biblio.get("last_page"),
        },
    )


class OpenAlexClient:
    """OpenAlex works client supporting keyless preview mode and full cursor pagination."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.Client | None = None,
        *,
        max_retries: int = 3,
        sleep_fn: Any = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.require_connector("openalex")
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=30.0)
        self.max_retries = max_retries
        self._sleep_fn = sleep_fn
        self.has_api_key = bool(self.settings.openalex_api_key and self.settings.openalex_api_key.strip())
        self.last_warning: str | None = None

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> OpenAlexClient:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _get_with_retry(self, params: dict[str, Any]) -> dict[str, Any]:
        attempt = 0
        while True:
            resp = self.client.get(OPENALEX_WORKS_URL, params=params)
            if resp.status_code == 429 and attempt < self.max_retries:
                retry_after_raw = resp.headers.get("Retry-After", "1")
                try:
                    delay = max(0.0, float(retry_after_raw))
                except ValueError:
                    delay = 1.0
                self._sleep_fn(delay)
                attempt += 1
                continue
            resp.raise_for_status()
            return resp.json()

    def search_works(
        self,
        query: str,
        *,
        max_records: int | None = None,
        per_page: int = 200,
    ) -> tuple[int, list[dict[str, Any]]]:
        """Fetch works using cursor pagination (with keyless preview guardrails)."""
        self.last_warning = None
        effective_max = max_records
        if not self.has_api_key:
            self.last_warning = (
                "No OPENALEX_API_KEY configured; running in keyless preview mode. "
                "Add a free OpenAlex API key to unlock full cursor pagination."
            )
            if effective_max is None or effective_max > KEYLESS_PREVIEW_LIMIT:
                effective_max = KEYLESS_PREVIEW_LIMIT

        page_size = min(per_page, 200)
        if effective_max is not None:
            page_size = min(page_size, max(1, effective_max))

        # The years are part of the saved query, so a recorded search can be repeated exactly
        years = _YEARS.search(query)
        text = query[: years.start()] if years else query

        cursor: str | None = "*"
        total_count = 0
        collected: list[dict[str, Any]] = []

        while cursor:
            params: dict[str, Any] = {
                "search.title_and_abstract": text,  # plain `search` also matches full text and reference lists
                "per-page": page_size,
                "cursor": cursor,
            }
            if years:
                params["filter"] = f"publication_year:{years[1]}"
            if self.has_api_key:
                params["api_key"] = self.settings.openalex_api_key.strip()  # type: ignore[union-attr]
            if self.settings.openalex_email and self.settings.openalex_email.strip():
                params["mailto"] = self.settings.openalex_email.strip()

            data = self._get_with_retry(params)
            meta = data.get("meta") or {}
            if total_count == 0:
                total_count = int(meta.get("count", 0))

            results = data.get("results") or []
            if not results:
                break
            collected.extend(results)

            if effective_max is not None and len(collected) >= effective_max:
                collected = collected[:effective_max]
                break

            next_cursor = meta.get("next_cursor")
            if not next_cursor or next_cursor == cursor:
                break
            cursor = next_cursor

        return total_count, collected

    def _params(self, **params: Any) -> dict[str, Any]:
        if self.has_api_key:
            params["api_key"] = self.settings.openalex_api_key.strip()  # type: ignore[union-attr]
        if self.settings.openalex_email and self.settings.openalex_email.strip():
            params["mailto"] = self.settings.openalex_email.strip()
        return params

    def find_work(self, condition: str) -> dict[str, Any] | None:
        """The best match for a filter such as `doi:10.1/x`, or None."""
        data = self._get_with_retry(self._params(**{"filter": condition, "per-page": 1, "select": "id,title,doi"}))
        return next(iter(data.get("results") or []), None)

    def matching(self, query: str, work_ids: list[str]) -> set[str]:
        """Which of these works a search returns, asked exactly as `search_works` asks."""
        years = _YEARS.search(query)
        only = f"openalex:{'|'.join(work_ids)}" + (f",publication_year:{years[1]}" if years else "")
        data = self._get_with_retry(self._params(**{
            "search.title_and_abstract": query[: years.start()] if years else query, "filter": only, "per-page": 100, "select": "id",
        }))
        return {str(w["id"]).rsplit("/", 1)[-1] for w in data.get("results") or []}

    def fetch_and_store(
        self,
        db: Database,
        project_id: str,
        query: str,
        *,
        max_records: int | None = None,
        per_page: int = 200,
    ) -> tuple[SearchRun, list[RawRecord]]:
        """Execute OpenAlex search, persist SearchRun + RawRecords, and return them."""
        total_hits, works = self.search_works(
            query, max_records=max_records, per_page=per_page
        )
        run = db.create_search_run(
            SearchRun(
                project_id=project_id,
                source_db=SourceDB.OPENALEX,
                method=SearchMethod.API,
                query_string=query,
                raw_hit_count=total_hits,
            )
        )
        records = [
            parse_openalex_work(work, run_id=run.run_id, project_id=project_id)
            for work in works
        ]
        db.insert_raw_records(records)
        return run, records
