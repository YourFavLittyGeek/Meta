"""Format-aware evidence anchor resolution with explicit verification states.

A matching SHA-256 alone NEVER establishes that an anchor resolves correctly.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import xml.etree.ElementTree as ET

from meta_engine.documents.jats import safe_parse_xml, strip_ns
from meta_engine.documents.models import (
    AnchorKind,
    AnchorResolutionState,
    AnchorVerificationResult,
    EvidenceAnchor,
)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip().lower()


def _text_of(elem: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


def resolve_anchor(
    raw_bytes: bytes | None,
    anchor: EvidenceAnchor | None,
    *,
    expected_text: str | None = None,
    page_texts: dict[int, str] | None = None,
) -> AnchorVerificationResult:
    """Verify an `EvidenceAnchor` against original source bytes (or PDF page texts)."""
    if anchor is None:
        return AnchorVerificationResult(
            state=AnchorResolutionState.UNAVAILABLE,
            reason="anchor_missing",
            anchor=EvidenceAnchor(source_sha256="", anchor_kind=AnchorKind.XML_XPATH),
        )
    if raw_bytes is None:
        return AnchorVerificationResult(
            state=AnchorResolutionState.UNAVAILABLE,
            reason="source_bytes_unavailable",
            anchor=anchor,
        )

    actual_sha = hashlib.sha256(raw_bytes).hexdigest()
    if actual_sha != anchor.source_sha256:
        return AnchorVerificationResult(
            state=AnchorResolutionState.INVALID,
            reason=f"source_sha256_mismatch (expected {anchor.source_sha256[:12]}, got {actual_sha[:12]})",
            anchor=anchor,
        )

    needle = _norm(expected_text if expected_text is not None else (anchor.source_text or ""))

    if anchor.anchor_kind in (AnchorKind.XML_XPATH, AnchorKind.TABLE_CELL, AnchorKind.FIGURE, AnchorKind.EQUATION, AnchorKind.REFERENCE, AnchorKind.SUPPLEMENT_REF) and anchor.xpath:
        return _resolve_xml_xpath(raw_bytes, anchor, needle)

    if anchor.anchor_kind == AnchorKind.PDF_PAGE:
        if not anchor.page_number or not page_texts or anchor.page_number not in page_texts:
            return AnchorVerificationResult(state=AnchorResolutionState.UNAVAILABLE, reason="pdf_page_text_unavailable", anchor=anchor)
        haystack = _norm(page_texts[anchor.page_number])
        if not needle:
            return AnchorVerificationResult(state=AnchorResolutionState.UNVERIFIED, reason="no_expected_text_for_pdf_page", anchor=anchor, resolved_text=page_texts[anchor.page_number][:200])
        hits = haystack.count(needle)
        if hits == 0:
            return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason="text_not_found_on_page", anchor=anchor)
        if hits > 1:
            return AnchorVerificationResult(state=AnchorResolutionState.AMBIGUOUS, reason=f"duplicate_text_on_page ({hits} occurrences)", anchor=anchor, match_count=hits)
        return AnchorVerificationResult(state=AnchorResolutionState.VERIFIED, reason="pdf_page_exact_match", anchor=anchor, resolved_text=needle, match_count=1)

    if anchor.anchor_kind == AnchorKind.HTML_DOM:
        if anchor.byte_start is not None and anchor.byte_end is not None and 0 <= anchor.byte_start <= anchor.byte_end <= len(raw_bytes):
            sliced = raw_bytes[anchor.byte_start:anchor.byte_end].decode("utf-8", errors="replace")
            if needle and needle not in _norm(sliced):
                return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason="html_byte_slice_mismatch", anchor=anchor, resolved_text=sliced[:200])
            return AnchorVerificationResult(state=AnchorResolutionState.VERIFIED if needle else AnchorResolutionState.UNVERIFIED, reason="html_byte_slice_resolved", anchor=anchor, resolved_text=sliced[:200], match_count=1)
        return AnchorVerificationResult(state=AnchorResolutionState.UNVERIFIED, reason="html_missing_byte_offsets", anchor=anchor)

    return AnchorVerificationResult(state=AnchorResolutionState.UNVERIFIED, reason="unsupported_anchor_kind_or_missing_location", anchor=anchor)


def _resolve_xml_xpath(raw_bytes: bytes, anchor: EvidenceAnchor, needle: str) -> AnchorVerificationResult:
    xpath = anchor.xpath or ""
    if not xpath.startswith("/"):
        return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason="non_absolute_xpath", anchor=anchor)
    try:
        root = safe_parse_xml(raw_bytes)
    except Exception as exc:
        return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason=f"xml_parse_error:{exc}", anchor=anchor)

    parts = [p for p in xpath.split("/") if p]
    node: ET.Element | None = None
    for idx, part in enumerate(parts):
        m = re.fullmatch(r"([A-Za-z0-9_.-]+)\[(\d+)\]", part)
        if not m:
            return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason=f"invalid_xpath_segment:{part}", anchor=anchor)
        name, pos = m.group(1), int(m.group(2))
        if idx == 0:
            if strip_ns(root.tag) != name or pos != 1:
                return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason=f"root_mismatch:{part}", anchor=anchor)
            node = root
        else:
            assert node is not None
            matches = [ch for ch in node if strip_ns(ch.tag) == name]
            if pos < 1 or pos > len(matches):
                return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason=f"segment_out_of_range:{part}", anchor=anchor)
            node = matches[pos - 1]
    if node is None:
        return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason="xpath_target_not_found", anchor=anchor)

    resolved = _text_of(node)
    if needle and needle not in _norm(resolved):
        return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason="content_mismatch_at_xpath", anchor=anchor, resolved_text=resolved[:200])
    return AnchorVerificationResult(state=AnchorResolutionState.VERIFIED, reason="xml_xpath_verified", anchor=anchor, resolved_text=resolved[:200], match_count=1)
