"""Format-aware evidence anchor resolution with explicit verification states.

A matching SHA-256 alone NEVER establishes that an anchor resolves correctly, and neither does a
location without text to compare. Text that only matches part of a longer number, or only after
superscripts are flattened into the number, is AMBIGUOUS.

VERIFIED means "this text is at this place in the source". It says nothing about whether the value
was interpreted correctly; that remains a human decision (`HumanVerificationStatus`).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import xml.etree.ElementTree as ET

from meta_engine.documents.jats import _text_of, safe_parse_xml, strip_ns
from meta_engine.documents.models import (
    AnchorKind,
    AnchorResolutionState,
    AnchorVerificationResult,
    EvidenceAnchor,
)


_KEPT_FORMS = ("<super>", "<sub>", "<fraction>")  # NFKC would turn 10⁵ into 105 and ½ into 1⁄2
_LONG_EXCERPT = 300  # parsers cut `source_text` at 300 characters or more, possibly inside a word
_NUMERIC_MARKUP_RE = re.compile(r"\d[\^_]\{[-+\u2212]?\d")


def _norm(text: str) -> str:
    folded = "".join(
        ch if unicodedata.decomposition(ch).startswith(_KEPT_FORMS) else unicodedata.normalize("NFKC", ch)
        for ch in unicodedata.normalize("NFC", text)
    )
    return re.sub(r"\s+", " ", folded).strip().lower()


def _cuts_token(needle: str, before: str, after: str) -> bool:
    """True if this hit is only a piece of a longer word or number: 5 in 15.2, 0.5 in -0.5, 10 in 10^{-5}."""
    if needle[0].isdigit():
        if re.search(r"[a-z0-9]$|\d[.,]$|(?:^|[^a-z0-9%)\s])[-+\u2212\u2013]$|\s[-+\u2212\u2013]$|^[-+\u2212\u2013]$|^\.$|\D\.$", before):
            return True
    elif re.match(r"[a-z]", needle) and re.search(r"[a-z0-9]$", before):
        return True
    if needle[-1].isdigit():
        return bool(re.match(r"[a-z0-9]|[.,]\d|[\^_]\{[-+\u2212]?\d|[\u2070\u00b9\u00b2\u00b3\u2074-\u2079\u207b]", after))
    return bool(re.search(r"[a-z]$", needle) and re.match(r"[a-z0-9]", after))


def _find_hits(needle: str, haystack: str) -> tuple[int, int]:
    """`(whole-token hits, hits that only cut a longer word or number)`."""
    whole = cut = 0
    pos = haystack.find(needle)
    while pos >= 0:
        end = pos + len(needle)
        if _cuts_token(needle, haystack[max(0, pos - 3):pos], haystack[end:end + 4]):
            cut += 1
        else:
            whole += 1
        pos = haystack.find(needle, pos + 1)
    return whole, cut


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
    # The anchor's own excerpt names an element; a caller's text must be found at one clear spot in it
    own_excerpt = expected_text is None or needle == _norm(anchor.source_text or "")

    if anchor.anchor_kind in (AnchorKind.XML_XPATH, AnchorKind.TABLE_CELL, AnchorKind.FIGURE, AnchorKind.EQUATION, AnchorKind.REFERENCE, AnchorKind.SUPPLEMENT_REF) and anchor.xpath:
        return _resolve_xml_xpath(raw_bytes, anchor, needle, own_excerpt=own_excerpt)

    if anchor.anchor_kind == AnchorKind.PDF_PAGE:
        if not anchor.page_number or not page_texts or anchor.page_number not in page_texts:
            return AnchorVerificationResult(state=AnchorResolutionState.UNAVAILABLE, reason="pdf_page_text_unavailable", anchor=anchor)
        haystack = _norm(page_texts[anchor.page_number])
        if not needle:
            return AnchorVerificationResult(state=AnchorResolutionState.UNVERIFIED, reason="no_expected_text_for_pdf_page", anchor=anchor, resolved_text=page_texts[anchor.page_number][:200])
        hits, cut = _find_hits(needle, haystack)
        if own_excerpt and len(anchor.source_text or "") >= _LONG_EXCERPT and hits + cut == 1:
            hits, cut = 1, 0
        if hits + cut == 0:
            return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason="text_not_found_on_page", anchor=anchor)
        if hits == 0:
            return AnchorVerificationResult(state=AnchorResolutionState.AMBIGUOUS, reason="only_part_of_a_longer_word_or_number", anchor=anchor, match_count=cut)
        if hits > 1:
            return AnchorVerificationResult(state=AnchorResolutionState.AMBIGUOUS, reason=f"duplicate_text_on_page ({hits} occurrences)", anchor=anchor, match_count=hits)
        return AnchorVerificationResult(state=AnchorResolutionState.VERIFIED, reason="matches_extracted_page_text", anchor=anchor, resolved_text=needle, match_count=1)

    if anchor.anchor_kind == AnchorKind.HTML_DOM:
        if anchor.byte_start is not None and anchor.byte_end is not None and 0 <= anchor.byte_start <= anchor.byte_end <= len(raw_bytes):
            sliced = raw_bytes[anchor.byte_start:anchor.byte_end].decode("utf-8", errors="replace")
            hits, cut = _find_hits(needle, _norm(sliced)) if needle else (0, 0)
            if cut and not hits:
                return AnchorVerificationResult(state=AnchorResolutionState.AMBIGUOUS, reason="only_part_of_a_longer_word_or_number", anchor=anchor, resolved_text=sliced[:200], match_count=cut)
            if needle and not hits:
                return AnchorVerificationResult(state=AnchorResolutionState.INVALID, reason="html_byte_slice_mismatch", anchor=anchor, resolved_text=sliced[:200])
            return AnchorVerificationResult(state=AnchorResolutionState.VERIFIED if needle else AnchorResolutionState.UNVERIFIED, reason="html_byte_slice_resolved", anchor=anchor, resolved_text=sliced[:200], match_count=1)
        return AnchorVerificationResult(state=AnchorResolutionState.UNVERIFIED, reason="html_missing_byte_offsets", anchor=anchor)

    return AnchorVerificationResult(state=AnchorResolutionState.UNVERIFIED, reason="unsupported_anchor_kind_or_missing_location", anchor=anchor)


def _resolve_xml_xpath(raw_bytes: bytes, anchor: EvidenceAnchor, needle: str, *, own_excerpt: bool) -> AnchorVerificationResult:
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

    def result(state: AnchorResolutionState, reason: str, count: int = 0) -> AnchorVerificationResult:
        return AnchorVerificationResult(state=state, reason=reason, anchor=anchor, resolved_text=resolved[:200], match_count=count)

    if not needle:
        return result(AnchorResolutionState.UNVERIFIED, "no_expected_text_at_xpath")
    haystack = _norm(resolved)
    if own_excerpt:
        if haystack == needle or (len(anchor.source_text or "") >= _LONG_EXCERPT and haystack.startswith(needle)):
            return result(AnchorResolutionState.VERIFIED, "xml_xpath_verified", 1)
        if anchor.anchor_kind == AnchorKind.TABLE_CELL and anchor.table_row is not None and needle in haystack:
            return result(AnchorResolutionState.AMBIGUOUS, "only_part_of_the_cell")
    hits, cut = _find_hits(needle, haystack)
    if hits == 1 or (hits and own_excerpt and haystack.startswith(needle)):  # e.g. a section named by its heading
        return result(AnchorResolutionState.VERIFIED, "xml_xpath_verified", hits)
    if hits > 1:
        return result(AnchorResolutionState.AMBIGUOUS, f"duplicate_text_at_xpath ({hits} occurrences)", hits)
    if cut:
        return result(AnchorResolutionState.AMBIGUOUS, "only_part_of_a_longer_word_or_number", cut)
    # Quotes and older anchors do not carry the superscript markers
    plain = _norm(re.sub(r"\s+", " ", "".join(node.itertext())))
    if needle in plain:
        if _NUMERIC_MARKUP_RE.search(resolved):
            return result(AnchorResolutionState.AMBIGUOUS, "matches_only_with_superscripts_merged_into_numbers")
        hits, cut = _find_hits(needle, plain)
        if hits == 1 or (hits and own_excerpt and plain.startswith(needle)):
            return result(AnchorResolutionState.VERIFIED, "xml_xpath_verified_without_markup", hits)
        return result(AnchorResolutionState.AMBIGUOUS, "unclear_match_without_markup", hits or cut)
    return result(AnchorResolutionState.INVALID, "content_mismatch_at_xpath")
