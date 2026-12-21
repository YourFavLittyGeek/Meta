"""Gated Elsevier Scopus Search API connector (OFF by default) with full pagination."""

from __future__ import annotations

import re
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

SCOPUS_SEARCH_URL = "https://api.elsevier.com/content/search/scopus"
SCOPUS_MAX_PAGE_SIZE = 25


class ScopusConnector(GatedConnector):
    """Institutional Scopus API client. Locked unless SCOPUS_ENABLED=true and SCOPUS_API_KEY is set."""

    source_db = SourceDB.SCOPUS

    def search_paginated(
        self,
        query: str,
        *,
        max_records: int | None = None,
        page_size: int = SCOPUS_MAX_PAGE_SIZE,
    ) -> SearchBatchResult:
        self.settings.require_connector(self.source_db.value)
        headers = {
            "X-ELS-APIKey": self.api_key,
            "Accept": "application/json",
        }
        batch_size = max(1, min(page_size, SCOPUS_MAX_PAGE_SIZE))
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
                SCOPUS_SEARCH_URL, headers=headers, params=params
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
                errors.append(fail_err or "Scopus request failed.")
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
                msg = f"Malformed JSON response from Scopus on page {page_idx}: {exc}"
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
            # Elsevier emits a sentinel error entry {"error": "Result set was empty"} on 0 hits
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
                        f"Scopus returned an empty page ({page_idx}) with {len(collected)}/{total_reported} records retrieved."
                    )
                    final_status = ProviderOutcomeStatus.PARTIAL
                    stopped_reason = "empty_page_before_total"
                else:
                    stopped_reason = "completed"
                break

            fp = _batch_fingerprint(entries, ("eid", "dc:identifier", "prism:doi", "dc:title"))
            if fp in seen_fingerprints:
                warnings.append(f"Repeated Scopus batch detected on page {page_idx}; stopping to prevent infinite loop.")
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
                    warnings.append(f"Repeated Scopus cursor '{next_cursor}' detected; stopping.")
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
                    f"Reached max_pages={self.max_pages} safety limit with {len(collected)}/{total_reported} Scopus records."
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

        # Never represent fewer retrieved items than reported total as COMPLETE
        if final_status == ProviderOutcomeStatus.COMPLETE and total_reported > len(collected):
            final_status = ProviderOutcomeStatus.PARTIAL
            if max_records is not None and total_reported > max_records:
                warnings.append(
                    f"Retrieval capped by max_records={max_records} (Scopus reported {total_reported} total)."
                )
            else:
                warnings.append(
                    f"Scopus reported {total_reported} results but only {len(collected)} were retrieved."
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
        year_match = re.search(r"\b(19|20)\d{2}\b", str(item.get("prism:coverDate") or ""))
        year = int(year_match.group(0)) if year_match else None
        creator = (item.get("dc:creator") or "").strip()
        authors = [creator] if creator else []
        pmid = str(item.get("pubmed-id") or "").strip() or None

        return RawRecord(
            run_id=run_id,
            project_id=project_id,
            source_db=SourceDB.SCOPUS,
            external_id=str(item.get("eid") or item.get("dc:identifier") or "") or None,
            doi=doi,
            pmid=pmid if (pmid and pmid.isdigit()) else None,
            title=str(item.get("dc:title") or "").strip(),
            abstract=item.get("dc:description"),
            authors=authors,
            year=year,
            journal=item.get("prism:publicationName"),
            raw_payload=item,
        )
