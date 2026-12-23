"""P0.1 lossless HTML metadata & structural extractor (for independent cross-format comparison).

Note: Never deletes hidden/collapsed/disclosure nodes. Strips <script>/<style>/<iframe>/<object>/<embed>.
Uses ParseStatus / StructuralCompleteness / ExtractionCompleteness consistently.
"""

from __future__ import annotations

import hashlib
import re
import time
from html.parser import HTMLParser
from typing import Any

from .canonical_model import (
    AnchorKind,
    CanonicalDocument,
    Contributor,
    DocumentFormat,
    EvidenceAnchor,
    ExtractionCompleteness,
    FigureBlock,
    ParseStatus,
    SectionNode,
    SourceProvenance,
    StructuralCompleteness,
    TableBlock,
    TableCell,
)

PARSER_NAME = "dalil_html_lossless_p01"
PARSER_VERSION = "0.2.0-p01"
MAX_HTML_BYTES = 15 * 1024 * 1024
_DANGEROUS = {"script", "style", "iframe", "object", "embed"}
_VOID = {"meta", "link", "img", "br", "hr", "input", "source", "area", "base", "col"}


class _Collector(HTMLParser):
    def __init__(self, sha: str) -> None:
        super().__init__(convert_charrefs=True)
        self.sha = sha
        self.stack: list[str] = []
        self.meta_authors: list[str] = []
        self.meta_title: str = ""
        self.title_parts: list[str] = []
        self.doi: str | None = None
        self.paragraphs: list[dict[str, Any]] = []
        self.tables: list[TableBlock] = []
        self.figures: list[FigureBlock] = []
        self.hidden_retained = 0
        self.dangerous_skipped = 0
        self._in_title = False
        self._skip_depth = 0
        self._cur_tbl: TableBlock | None = None
        self._cur_row = 0
        self._cur_col = 0
        self._cur_cell: list[str] | None = None
        self._in_fig: FigureBlock | None = None
        self._in_fc = False
        self._fc_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        d = {k.lower(): (v or "") for k, v in attrs}
        if t in _DANGEROUS:
            self._skip_depth += 1
            self.dangerous_skipped += 1
            return
        if self._skip_depth:
            return
        if t == "meta":
            name = d.get("name", "").lower()
            content = d.get("content", "").strip()
            if name in ("citation_author", "dc.creator") and content:
                self.meta_authors.append(content)
            elif name == "citation_title" and content:
                self.meta_title = content
            elif name == "citation_doi" and content:
                self.doi = content.lower()
            return
        if "hidden" in d or "display:none" in d.get("style", "").replace(" ", "").lower():
            self.hidden_retained += 1
        if t not in _VOID:
            self.stack.append(t)
        if t == "title":
            self._in_title = True
        elif t == "table":
            self._cur_tbl = TableBlock(table_id=d.get("id") or f"tbl-{len(self.tables) + 1}")
            self._cur_row = 0
        elif t == "tr" and self._cur_tbl is not None:
            self._cur_row += 1
            self._cur_col = 0
        elif t in ("td", "th") and self._cur_tbl is not None:
            self._cur_col += 1
            self._cur_cell = []
        elif t == "figure":
            self._in_fig = FigureBlock(figure_id=d.get("id") or f"fig-{len(self.figures) + 1}")
            self._fc_parts = []
        elif t == "figcaption" and self._in_fig is not None:
            self._in_fc = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _DANGEROUS and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if t == "title":
            self._in_title = False
        elif t in ("td", "th") and self._cur_tbl is not None and self._cur_cell is not None:
            self._cur_tbl.cells.append(TableCell(text=re.sub(r"\s+", " ", " ".join(self._cur_cell)).strip(), row=self._cur_row, col=self._cur_col, is_header=(t == "th")))
            self._cur_tbl.col_count = max(self._cur_tbl.col_count, self._cur_col)
            self._cur_cell = None
        elif t == "table" and self._cur_tbl is not None:
            self._cur_tbl.row_count = self._cur_row
            self.tables.append(self._cur_tbl)
            self._cur_tbl = None
        elif t == "figcaption":
            self._in_fc = False
        elif t == "figure" and self._in_fig is not None:
            self._in_fig.caption = re.sub(r"\s+", " ", " ".join(self._fc_parts)).strip()
            self.figures.append(self._in_fig)
            self._in_fig = None
        while self.stack:
            if self.stack.pop() == t:
                break

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        s = data.strip()
        if not s:
            return
        if self._in_title:
            self.title_parts.append(s)
        if self._cur_cell is not None:
            self._cur_cell.append(s)
        if self._in_fc:
            self._fc_parts.append(s)
        self.paragraphs.append({"text": s, "anchor": EvidenceAnchor(source_sha256=self.sha, anchor_kind=AnchorKind.HTML_DOM, dom_path="/".join(self.stack))})


def parse_html_lossless(raw_bytes: bytes, *, source_version: str = "") -> CanonicalDocument:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    prov = SourceProvenance(
        source_format=DocumentFormat.HTML,
        source_sha256=sha,
        byte_size=len(raw_bytes),
        parser_name=PARSER_NAME,
        parser_version=PARSER_VERSION,
        parser_config={"retain_hidden": True, "strip_dangerous": True, "max_bytes": MAX_HTML_BYTES},
        extracted_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        source_version=source_version,
    )
    doc = CanonicalDocument(provenance=prov)
    if len(raw_bytes) > MAX_HTML_BYTES:
        doc.errors.append(f"HTML exceeds max size ({len(raw_bytes)} > {MAX_HTML_BYTES})")
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        return doc
    try:
        c = _Collector(sha)
        c.feed(raw_bytes.decode("utf-8", errors="replace"))
    except Exception as exc:
        doc.errors.append(f"HTML parse error: {exc}")
        doc.parse_status = ParseStatus.FAILED
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        return doc

    doc.title = c.meta_title or " ".join(c.title_parts).strip()
    doc.doi = c.doi
    doc.authors = [Contributor(name=a, role="author", classification_basis="meta:citation_author") for a in c.meta_authors]
    doc.tables = c.tables
    doc.figures = c.figures
    doc.sections = [SectionNode(section_id="html-body", title="HTML Document", level=1, paragraphs=c.paragraphs)] if c.paragraphs else []
    if c.hidden_retained:
        doc.warnings.append(f"Retained {c.hidden_retained} hidden/collapsed element(s).")
    if c.dangerous_skipped:
        doc.warnings.append(f"Stripped {c.dangerous_skipped} dangerous/non-content element(s).")
    if not doc.title and not doc.sections:
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        doc.parse_status = ParseStatus.PARTIAL
    else:
        doc.structural_completeness = StructuralCompleteness.FULL_TEXT if len(c.paragraphs) >= 20 else StructuralCompleteness.MINIMAL
        doc.extraction_completeness = ExtractionCompleteness.COMPLETE if doc.authors and doc.title else ExtractionCompleteness.PARTIAL
    return doc
