"""Gated Clarivate Web of Science API connector (OFF by default)."""

from __future__ import annotations

from typing import Any

from meta_engine.connectors.gated.base import GatedConnector
from meta_engine.core.models import RawRecord, SourceDB

WOS_SEARCH_URL = "https://api.clarivate.com/apis/wos-starter/v1/documents"


class WoSConnector(GatedConnector):
    """Institutional Web of Science API client. Locked unless WOS_ENABLED=true and WOS_API_KEY is set."""

    source_db = SourceDB.WOS

    def search(
        self,
        query: str,
        *,
        max_records: int | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        self.settings.require_connector(self.source_db.value)
        headers = {
            "X-ApiKey": self.api_key,
            "Accept": "application/json",
        }
        limit = min(max_records, 50) if max_records is not None else 50
        params = {"q": query, "limit": limit, "page": 1}
        resp = self.client.get(WOS_SEARCH_URL, headers=headers, params=params)
        resp.raise_for_status()
        payload = resp.json()
        total = int((payload.get("metadata") or {}).get("total", 0))
        hits = list(payload.get("hits") or [])
        if max_records is not None:
            hits = hits[:max_records]
        return total, hits

    def normalize_item(
        self,
        item: dict[str, Any],
        *,
        run_id: str,
        project_id: str,
    ) -> RawRecord:
        identifiers = item.get("identifiers") or {}
        doi = (identifiers.get("doi") or "").strip().lower() or None
        pmid = str(identifiers.get("pmid") or "").strip() or None
        source_info = item.get("source") or {}
        year = source_info.get("publishYear")
        if not isinstance(year, int):
            year = int(year) if str(year or "").isdigit() else None

        names = item.get("names") or {}
        authors = [
            str(a.get("displayName") or "").strip()
            for a in (names.get("authors") or [])
            if str(a.get("displayName") or "").strip()
        ]

        return RawRecord(
            run_id=run_id,
            project_id=project_id,
            source_db=SourceDB.WOS,
            external_id=str(item.get("uid") or "") or None,
            doi=doi,
            pmid=pmid if (pmid and pmid.isdigit()) else None,
            title=str(item.get("title") or "").strip(),
            abstract=None,
            authors=authors,
            year=year,
            journal=source_info.get("sourceTitle"),
            raw_payload=item,
        )
