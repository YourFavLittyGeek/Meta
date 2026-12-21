"""Base class and shared pagination/provenance contract for gated institutional API connectors."""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

import httpx
from pydantic import BaseModel, Field

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    RawRecord,
    SearchMethod,
    SearchRun,
    SearchRunStatus,
    SourceDB,
    utc_now_iso,
)


class ProviderOutcomeStatus(str, Enum):
    """Explicit outcome classification for a search provider request."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    AUTH_FAILED = "auth_failed"
    RATE_LIMITED = "rate_limited"
    PROVIDER_ERROR = "provider_error"
    NOT_CONFIGURED = "not_configured"
    UNSUPPORTED = "unsupported"


class PageMetadata(BaseModel):
    """Per-page retrieval provenance captured during pagination."""

    page_index: int = Field(..., ge=1)
    offset_or_cursor: str | None = None
    requested_count: int = Field(default=0, ge=0)
    returned_count: int = Field(default=0, ge=0)
    http_status: int | None = None
    request_id: str | None = None
    retries_used: int = Field(default=0, ge=0)
    error: str | None = None


class SearchBatchResult(BaseModel):
    """Complete, inspectable outcome of a paginated search execution."""

    source_db: SourceDB
    original_query: str
    translated_query: str
    total_reported: int = Field(default=0, ge=0)
    requested_count: int | None = None
    returned_count: int = Field(default=0, ge=0)
    items: list[dict[str, Any]] = Field(default_factory=list)
    pages: list[PageMetadata] = Field(default_factory=list)
    status: ProviderOutcomeStatus = ProviderOutcomeStatus.COMPLETE
    is_complete: bool = True
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    request_ids: list[str] = Field(default_factory=list)
    pagination_state: dict[str, Any] = Field(default_factory=dict)


def _redact_secret(text: str, secret: str | None) -> str:
    if secret and secret.strip():
        return text.replace(secret.strip(), "[REDACTED]")
    return text


def _batch_fingerprint(items: list[dict[str, Any]], id_keys: tuple[str, ...]) -> str:
    """Compute a deterministic fingerprint for a returned page to detect repeated batches."""
    tokens: list[str] = []
    for item in items:
        found = ""
        for k in id_keys:
            val = item.get(k)
            if val is not None and str(val).strip():
                found = f"{k}:{str(val).strip()}"
                break
        if not found:
            found = json.dumps(item, sort_keys=True, default=str)[:200]
        tokens.append(found)
    digest = hashlib.sha256("\n".join(tokens).encode("utf-8")).hexdigest()
    return digest[:16]


def _extract_request_id(resp: httpx.Response) -> str | None:
    for header in ("x-request-id", "x-els-reqid", "x-correlation-id", "request-id"):
        val = resp.headers.get(header)
        if val and val.strip():
            return val.strip()
    return None


def _parse_retry_after(resp: httpx.Response, default_delay: float) -> float:
    raw = resp.headers.get("retry-after") or resp.headers.get("Retry-After")
    if raw:
        try:
            parsed = float(raw.strip())
            if parsed >= 0:
                return min(parsed, 30.0)
        except ValueError:
            pass
    return default_delay


def _outcome_to_search_status(status: ProviderOutcomeStatus) -> SearchRunStatus:
    if status == ProviderOutcomeStatus.COMPLETE:
        return SearchRunStatus.COMPLETE
    if status == ProviderOutcomeStatus.PARTIAL:
        return SearchRunStatus.PARTIAL
    return SearchRunStatus.FAILED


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
        *,
        max_retries: int = 3,
        retry_backoff_seconds: float = 0.5,
        max_pages: int = 200,
        sleep_enabled: bool = True,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.require_connector(self.source_db.value)
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=30.0)
        self.max_retries = max(0, max_retries)
        self.retry_backoff_seconds = max(0.0, retry_backoff_seconds)
        self.max_pages = max(1, max_pages)
        self._sleep_enabled = sleep_enabled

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

    def _sleep(self, seconds: float) -> None:
        if self._sleep_enabled and seconds > 0:
            time.sleep(seconds)

    def _request_with_retry(
        self,
        url: str,
        *,
        headers: dict[str, str],
        params: dict[str, Any],
    ) -> tuple[httpx.Response | None, int, ProviderOutcomeStatus | None, str | None]:
        """Execute a GET request with bounded retries and explicit failure classification.

        Returns `(response, retries_used, failure_status, error_message)`.
        """
        secret = self.api_key
        retries_used = 0
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.get(url, headers=headers, params=params)
            except httpx.TransportError as exc:
                err = _redact_secret(str(exc), secret)
                if attempt < self.max_retries:
                    retries_used += 1
                    self._sleep(self.retry_backoff_seconds * (2**attempt))
                    continue
                return None, retries_used, ProviderOutcomeStatus.PROVIDER_ERROR, f"Transport error: {err}"

            if resp.status_code in (401, 403):
                return (
                    resp,
                    retries_used,
                    ProviderOutcomeStatus.AUTH_FAILED,
                    f"Authentication failed (HTTP {resp.status_code}) for '{self.source_db.value}'.",
                )
            if resp.status_code == 429:
                if attempt < self.max_retries:
                    retries_used += 1
                    delay = _parse_retry_after(resp, self.retry_backoff_seconds * (2**attempt))
                    self._sleep(delay)
                    continue
                return (
                    resp,
                    retries_used,
                    ProviderOutcomeStatus.RATE_LIMITED,
                    f"Rate limit exhausted (HTTP 429) for '{self.source_db.value}' after {retries_used} retries.",
                )
            if 500 <= resp.status_code < 600:
                if attempt < self.max_retries:
                    retries_used += 1
                    self._sleep(self.retry_backoff_seconds * (2**attempt))
                    continue
                return (
                    resp,
                    retries_used,
                    ProviderOutcomeStatus.PROVIDER_ERROR,
                    f"Provider server error (HTTP {resp.status_code}) for '{self.source_db.value}' after {retries_used} retries.",
                )
            if resp.status_code >= 400:
                body_preview = _redact_secret(resp.text, secret)[:200]
                return (
                    resp,
                    retries_used,
                    ProviderOutcomeStatus.PROVIDER_ERROR,
                    f"Provider rejected request (HTTP {resp.status_code}): {body_preview}",
                )
            return resp, retries_used, None, None

        return None, retries_used, ProviderOutcomeStatus.PROVIDER_ERROR, "Unknown request failure."

    @abstractmethod
    def search_paginated(
        self,
        query: str,
        *,
        max_records: int | None = None,
    ) -> SearchBatchResult:
        """Execute a paginated authenticated API search with full provenance."""

    def search(
        self,
        query: str,
        *,
        max_records: int | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        """Backward-compatible helper returning (total_reported, raw_items)."""
        result = self.search_paginated(query, max_records=max_records)
        if result.status in (
            ProviderOutcomeStatus.AUTH_FAILED,
            ProviderOutcomeStatus.RATE_LIMITED,
            ProviderOutcomeStatus.PROVIDER_ERROR,
        ) and not result.items:
            raise RuntimeError("; ".join(result.errors) or f"{self.source_db.value} search failed: {result.status.value}")
        return result.total_reported, result.items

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
        protocol_version_id: str | None = None,
    ) -> tuple[SearchRun, list[RawRecord]]:
        """Execute paginated gated search, persist SearchRun provenance and any retrieved RawRecords."""
        self.settings.require_connector(self.source_db.value)
        started_at = utc_now_iso()
        pv_id = protocol_version_id
        if pv_id is None:
            latest_pv = db.get_latest_protocol_version(project_id)
            pv_id = latest_pv.protocol_version_id if latest_pv else None

        result = self.search_paginated(query, max_records=max_records)
        completed_at = utc_now_iso()
        run_status = _outcome_to_search_status(result.status)

        pagination_state = {
            **result.pagination_state,
            "provider_outcome": result.status.value,
            "request_ids": result.request_ids,
            "pages": [p.model_dump() for p in result.pages],
            "warnings": result.warnings,
        }
        with db.transaction():
            run = db.create_search_run(
                SearchRun(
                    project_id=project_id,
                    source_db=self.source_db,
                    method=SearchMethod.API,
                    query_string=result.translated_query,
                    raw_hit_count=result.total_reported,
                    status=run_status,
                    retrieved_count=result.returned_count,
                    imported_count=0,
                    pagination_state=pagination_state,
                    error_details="; ".join(result.errors) if result.errors else None,
                    is_partial=not result.is_complete,
                    protocol_version_id=pv_id,
                    started_at=started_at,
                    completed_at=completed_at,
                )
            )
            records = [
                self.normalize_item(item, run_id=run.run_id, project_id=project_id)
                for item in result.items
            ]
            if records:
                db.insert_raw_records(records)
                db.conn.execute(
                    "UPDATE search_runs SET imported_count = ? WHERE run_id = ?",
                    (len(records), run.run_id),
                )
                run = run.model_copy(update={"imported_count": len(records)})
        return run, records
