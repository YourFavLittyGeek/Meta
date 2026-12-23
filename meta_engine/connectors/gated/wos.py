"""Gated Clarivate Web of Science API connector (OFF by default) with full pagination."""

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

WOS_SEARCH_URL = "https://api.clarivate.com/apis/wos-starter/v1/documents"
WOS_MAX_PAGE_SIZE = 50


class WoSConnector(GatedConnector):
    """Institutional Web of Science API client. Locked unless WOS_ENABLED=true and WOS_API_KEY is set."""

    source_db = SourceDB.WOS

    def search_paginated(
        self,
        query: str,
        *,
        max_records: int | None = None,
        page_size: int = WOS_MAX_PAGE_SIZE,
    ) -> SearchBatchResult:
        self.settings.require_connector(self.source_db.value)
        headers = {
            "X-ApiKey": self.api_key,
            "Accept": "application/json",
        }
        batch_size = max(1, min(page_size, WOS_MAX_PAGE_SIZE))
        collected: list[dict[str, Any]] = []
        pages: list[PageMetadata] = []
        errors: list[str] = []
        warnings: list[str] = []
        request_ids: list[str] = []
        seen_fingerprints: set[str] = set()
        retries_total = 0

        total_reported = 0
        page_num = 1
        stopped_reason = "completed"
        final_status = ProviderOutcomeStatus.COMPLETE

        for page_idx in range(1, self.max_pages + 1):
            remaining = (max_records - len(collected)) if max_records is not None else batch_size
            if remaining <= 0:
                stopped_reason = "max_records_reached"
                break
            req_limit = min(batch_size, remaining)
            params = {"q": query, "limit": req_limit, "page": page_num}

            resp, retries_used, fail_status, fail_err = self._request_with_retry(
                WOS_SEARCH_URL, headers=headers, params=params
            )
            retries_total += retries_used
            req_id = _extract_request_id(resp) if resp is not None else None
            if req_id:
                request_ids.append(req_id)

            if fail_status is not None or resp is None:
                pages.append(
                    PageMetadata(
                        page_index=page_idx,
                        offset_or_cursor=f"page={page_num}",
                        requested_count=req_limit,
                        returned_count=0,
                        http_status=resp.status_code if resp is not None else None,
                        request_id=req_id,
                        retries_used=retries_used,
                        error=fail_err,
                    )
                )
                errors.append(fail_err or "Web of Science request failed.")
                if collected:
                    final_status = ProviderOutcomeStatus.PARTIAL
                    stopped_reason = f"error_after_partial:{fail_status.value if fail_status else 'error'}"
                else:
                    final_status = fail_status or ProviderOutcomeStatus.PROVIDER_ERROR
                    stopped_reason = fail_status.value if fail_status else "provider_error"
                break

            try:
                payload = resp.json()
            except Exception as exc:
                msg = f"Malformed JSON response from Web of Science on page {page_num}: {exc}"
                pages.append(
                    PageMetadata(
                        page_index=page_idx,
                        offset_or_cursor=f"page={page_num}",
                        requested_count=req_limit,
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
                total_reported = int((payload.get("metadata") or {}).get("total", 0) or 0)
            hits = list(payload.get("hits") or [])

            pages.append(
                PageMetadata(
                    page_index=page_idx,
                    offset_or_cursor=f"page={page_num}",
                    requested_count=req_limit,
                    returned_count=len(hits),
                    http_status=resp.status_code,
                    request_id=req_id,
                    retries_used=retries_used,
                )
            )

            if not hits:
                if len(collected) < total_reported:
                    warnings.append(
                        f"Web of Science returned an empty page ({page_num}) with {len(collected)}/{total_reported} records."
                    )
                    final_status = ProviderOutcomeStatus.PARTIAL
                    stopped_reason = "empty_page_before_total"
                else:
                    stopped_reason = "completed"
                break

            fp = _batch_fingerprint(hits, ("uid", "title"))
            if fp in seen_fingerprints:
                warnings.append(f"Repeated Web of Science page detected (page {page_num}); stopping to prevent loop.")
                final_status = ProviderOutcomeStatus.PARTIAL
                stopped_reason = "repeated_page_detected"
                break
            seen_fingerprints.add(fp)

            collected.extend(hits[:remaining])
            if total_reported == 0 or len(collected) >= total_reported:
                stopped_reason = "completed"
                break
            if max_records is not None and len(collected) >= max_records:
                stopped_reason = "max_records_reached"
                break

            page_num += 1
        else:
            if len(collected) < total_reported:
                warnings.append(
                    f"Reached max_pages={self.max_pages} safety limit with {len(collected)}/{total_reported} WoS records."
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
                    f"Retrieval capped by max_records={max_records} (WoS reported {total_reported} total)."
                )
            else:
                warnings.append(
                    f"Web of Science reported {total_reported} results but only {len(collected)} were retrieved."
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
                "last_page": page_num,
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
