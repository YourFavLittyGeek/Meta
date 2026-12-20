"""Base class for gated institutional API connectors (Scopus, WoS, Embase)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB


class GatedConnector(ABC):
    """Enforces runtime gating: requires both *_ENABLED=true AND non-empty *_API_KEY.

    Boolean query generation and .ris/.nbib/.csv/.xlsx imports remain ALWAYS ON
    for these databases regardless of this gate.
    """

    source_db: SourceDB

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.require_connector(self.source_db.value)
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=30.0)

    @property
    def api_key(self) -> str:
        self.settings.require_connector(self.source_db.value)
        key = getattr(self.settings, f"{self.source_db.value}_api_key")
        return str(key).strip()

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> GatedConnector:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    @abstractmethod
    def search(
        self,
        query: str,
        *,
        max_records: int | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        """Execute an authenticated API search and return (total_hits, raw_items)."""

    @abstractmethod
    def normalize_item(
        self,
        item: dict[str, Any],
        *,
        run_id: str,
        project_id: str,
    ) -> RawRecord:
        """Convert a vendor JSON record into a normalized RawRecord."""

    def fetch_and_store(
        self,
        db: Database,
        project_id: str,
        query: str,
        *,
        max_records: int | None = None,
    ) -> tuple[SearchRun, list[RawRecord]]:
        """Execute gated search, record SearchRun, and persist RawRecords."""
        self.settings.require_connector(self.source_db.value)
        total_hits, items = self.search(query, max_records=max_records)
        run = db.create_search_run(
            SearchRun(
                project_id=project_id,
                source_db=self.source_db,
                method=SearchMethod.API,
                query_string=query,
                raw_hit_count=total_hits,
            )
        )
        records = [
            self.normalize_item(item, run_id=run.run_id, project_id=project_id)
            for item in items
        ]
        db.insert_raw_records(records)
        return run, records
