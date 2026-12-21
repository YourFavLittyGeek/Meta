"""Gated Elsevier Embase API connector (OFF by default) with full pagination."""

from __future__ import annotations

from typing import Any

from meta_engine.connectors.gated.base import (
    GatedConnector,
    PageMetadata,
    ProviderOutcomeStatus,
    SearchBatchResult,
    _batch_fingerprint,
    _extract_request_id,
)
from meta_engine.core.models import RawRecord, SourceDB

EMBASE_SEARCH_URL = "https://api.elsevier.com/content/embase/article/search"
EMBASE_MAX_PAGE_SIZE = 25


class EmbaseConnector(GatedConnector):
    """Institutional Embase API client. Locked unless EMBASE_ENABLED=true and EMBASE_API_KEY is set."""

    source_db = SourceDB.EMBASE

    def search_paginated(
        self,
        query: str,
        *,
        max_records: int | None = None,
        page_size: int = EMBASE_MAX_PAGE_SIZE,
    ) -> SearchBatchResult:
        self.settings.require_connector(self.source_db.value)
        headers = {
            "X-ELS-APIKey": self.api_key,
            "Accept": "application/json",
        }
        batch_size = max(1, min(page_size, EMBASE_MAX_PAGE_SIZE))
        collected: list[dict[str, Any]] = []
        pages: list[PageMetadata] = []
        errors: list[str] = []
        warnings: list[str] = []
        request_ids: list[str] = []
        seen_fingerprints: set[str] = set()
        seen_cursors: set[str] = set()
        retries_total = 0

        total_reported = 0
        start = 0
        cursor: str | None = None
        stopped_reason = "completed"
        final_status = ProviderOutcomeStatus.COMPLETE

        for page_idx in range(1, self.max_pages + 1):
            remaining = (max_records - len(collected)) if max_records is not None else batch_size
            if remaining <= 0:
                stopped_reason = "max_records_reached"
                break
            req_count = min(batch_size, remaining)
            params: dict[str, Any] = {"query": query, "count": req_count}
            if cursor is not None:
                params["cursor"] = cursor
                offset_label = cursor
            else:
                params["start"] = start
                offset_label = str(start)

            resp, retries_used, fail_status, fail_err = self._request_with_retry(
                EMBASE_SEARCH_URL, headers=headers, params=params
            )
            retries_total += retries_used
            req_id = _extract_request_id(resp) if resp is not None else None
            if req_id:
                request_ids.append(req_id)

            if fail_status is not None or resp is None:
                pages.append(
                    PageMetadata(
                        page_index=page_idx,
                        offset_or_cursor=offset_label,
                        requested_count=req_count,
                        returned_count=0,
                        http_status=resp.status_code if resp is not None else None,
                        request_id=req_id,
                        retries_used=retries_used,
                        error=fail_err,
                    )
                )
                errors.append(fail_err or "Embase request failed.")
                if collected:
                    final_status = ProviderOutcomeStatus.PARTIAL
                    stopped_reason = f"error_after_partial:{fail_status.value if fail_status else 'error'}"
                else:
                    final_status = fail_status or ProviderOutcomeStatus.PROVIDER_ERROR
                    stopped_reason = fail_status.value if fail_status else "provider_error"
                break

            try:
                payload = resp.json().get("search-results", {})
            except Exception as exc:
                msg = f"Malformed JSON response from Embase on page {page_idx}: {exc}"
                pages.append(
                    PageMetadata(
                        page_index=page_idx,
                        offset_or_cursor=offset_label,
                        requested_count=req_count,
                        returned_count=0,
                        http_status=resp.status_code,
                        request_id=req_id,
                        retries_used=retries_used,
                        error=msg,
                    )
                )
                errors.append(msg)
                final_status = ProviderOutcomeStatus.PARTIAL if collected else ProviderOutcomeStatus.PROVIDER_ERROR
                stopped_reason = "malformed_json"
                break

            if page_idx == 1:
                total_reported = int(payload.get("opensearch:totalResults", 0) or 0)
            entries = list(payload.get("entry") or [])
            entries = [e for e in entries if not (len(e) == 1 and "error" in e)]

            pages.append(
                PageMetadata(
                    page_index=page_idx,
                    offset_or_cursor=offset_label,
                    requested_count=req_count,
                    returned_count=len(entries),
                    http_status=resp.status_code,
                    request_id=req_id,
                    retries_used=retries_used,
                )
            )

            if not entries:
                if len(collected) < total_reported:
                    warnings.append(
                        f"Embase returned an empty page ({page_idx}) with {len(collected)}/{total_reported} records."
                    )
                    final_status = ProviderOutcomeStatus.PARTIAL
                    stopped_reason = "empty_page_before_total"
                else:
                    stopped_reason = "completed"
                break

            fp = _batch_fingerprint(entries, ("dc:identifier", "prism:doi", "dc:title"))
            if fp in seen_fingerprints:
                warnings.append(f"Repeated Embase batch detected on page {page_idx}; stopping to prevent infinite loop.")
                final_status = ProviderOutcomeStatus.PARTIAL
                stopped_reason = "repeated_page_detected"
                break
            seen_fingerprints.add(fp)

            collected.extend(entries[:remaining])
            if total_reported == 0 or len(collected) >= total_reported:
                stopped_reason = "completed"
                break
            if max_records is not None and len(collected) >= max_records:
                stopped_reason = "max_records_reached"
                break

            next_cursor = (payload.get("cursor") or {}).get("@next")
            if next_cursor:
                if next_cursor in seen_cursors:
                    warnings.append(f"Repeated Embase cursor '{next_cursor}' detected; stopping.")
                    final_status = ProviderOutcomeStatus.PARTIAL
                    stopped_reason = "repeated_cursor_detected"
                    break
                seen_cursors.add(next_cursor)
                cursor = next_cursor
            else:
                start += len(entries)
        else:
            if len(collected) < total_reported:
                warnings.append(
                    f"Reached max_pages={self.max_pages} safety limit with {len(collected)}/{total_reported} Embase records."
                )
                final_status = ProviderOutcomeStatus.PARTIAL
                stopped_reason = "max_pages_reached"

        if max_records is not None and max_records < 0:
            raise ValueError("max_records must be non-negative.")
        if max_records == 0:
            return SearchBatchResult(
                source_db=self.source_db,
                original_query=query,
                translated_query=query,
                total_reported=0,
                requested_count=0,
                returned_count=0,
                items=[],
                pages=[],
                status=ProviderOutcomeStatus.PARTIAL,
                is_complete=False,
                warnings=["Retrieval skipped because max_records=0."],
                pagination_state={"pages_fetched": 0, "stopped_reason": "max_records_zero", "retries_total": 0},
            )

        if final_status == ProviderOutcomeStatus.COMPLETE and total_reported > len(collected):
            final_status = ProviderOutcomeStatus.PARTIAL
            if max_records is not None and total_reported > max_records:
                warnings.append(
                    f"Retrieval capped by max_records={max_records} (Embase reported {total_reported} total)."
                )
            else:
                warnings.append(
                    f"Embase reported {total_reported} results but only {len(collected)} were retrieved."
                )

        return SearchBatchResult(
            source_db=self.source_db,
            original_query=query,
            translated_query=query,
            total_reported=total_reported,
            requested_count=max_records,
            returned_count=len(collected),
            items=collected,
            pages=pages,
            status=final_status,
            is_complete=(final_status == ProviderOutcomeStatus.COMPLETE and len(collected) >= total_reported),
            errors=errors,
            warnings=warnings,
            request_ids=request_ids,
            pagination_state={
                "pages_fetched": len(pages),
                "last_offset": start,
                "last_cursor": cursor,
                "stopped_reason": stopped_reason,
                "retries_total": retries_total,
            },
        )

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
