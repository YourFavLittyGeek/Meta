"""Gated Elsevier Embase API connector (OFF by default)."""

from __future__ import annotations

from typing import Any

from meta_engine.connectors.gated.base import GatedConnector
from meta_engine.core.models import RawRecord, SourceDB

EMBASE_SEARCH_URL = "https://api.elsevier.com/content/embase/article/search"


class EmbaseConnector(GatedConnector):
    """Institutional Embase API client. Locked unless EMBASE_ENABLED=true and EMBASE_API_KEY is set."""

    source_db = SourceDB.EMBASE

    def search(
        self,
        query: str,
        *,
        max_records: int | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        self.settings.require_connector(self.source_db.value)
        headers = {
            "X-ELS-APIKey": self.api_key,
            "Accept": "application/json",
        }
        count = min(max_records, 25) if max_records is not None else 25
        params = {"query": query, "count": count}
        resp = self.client.get(EMBASE_SEARCH_URL, headers=headers, params=params)
        resp.raise_for_status()
        payload = resp.json().get("search-results", {})
        total = int(payload.get("opensearch:totalResults", 0))
        entries = list(payload.get("entry") or [])
        if max_records is not None:
            entries = entries[:max_records]
        return total, entries

    def normalize_item(
        self,
        item: dict[str, Any],
        *,
        run_id: str,
        project_id: str,
    ) -> RawRecord:
        doi = (item.get("prism:doi") or "").strip().lower() or None
        pmid = str(item.get("pubmed-id") or "").strip() or None
        year_raw = str(item.get("prism:coverDate") or "")[:4]
        year = int(year_raw) if year_raw.isdigit() else None
        creator = (item.get("dc:creator") or "").strip()
        authors = [creator] if creator else []

        return RawRecord(
            run_id=run_id,
            project_id=project_id,
            source_db=SourceDB.EMBASE,
            external_id=str(item.get("dc:identifier") or "") or None,
            doi=doi,
            pmid=pmid if (pmid and pmid.isdigit()) else None,
            title=str(item.get("dc:title") or "").strip(),
            abstract=item.get("dc:description"),
            authors=authors,
            year=year,
            journal=item.get("prism:publicationName"),
            raw_payload=item,
        )
