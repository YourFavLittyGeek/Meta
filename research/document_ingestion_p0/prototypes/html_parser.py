"""Scratch-only lossless HTML DOM parser prototype using Python stdlib html.parser.

Key scientific-integrity guarantees:
- NEVER silently removes hidden/collapsed/disclosure/footer/supplementary nodes.
- Flags hidden/collapsed nodes in warnings while retaining them in canonical output.
- Strips <script>/<style> execution content only, recording stripped counts in warnings.
- Records DOM path and character offsets (char_start, char_end) in EvidenceAnchor.
- Extracts ALL citation_author / dc.creator meta tags with NO 10-author truncation.
"""

from __future__ import annotations

import hashlib
import re
import time
from html.parser import HTMLParser
from typing import Any

from .canonical_model import (
    AnchorKind,
    Author,
    CanonicalDocument,
    DocumentFormat,
    EvidenceAnchor,
    FigureBlock,
    SectionNode,
    SourceProvenance,
    SupplementLink,
    TableBlock,
    TableCell,
)

PARSER_NAME = "dalil_lossless_html_prototype"
PARSER_VERSION = "0.1.0-p0"
MAX_HTML_BYTES = 15 * 1024 * 1024

_DANGEROUS_TAGS = {"script", "style", "iframe", "object", "embed", "noscript"}
_VOID_TAGS = {"meta", "link", "img", "br", "hr", "input", "source", "area", "base", "col"}


class _LosslessHTMLCollector(HTMLParser):
    def __init__(self, source_sha: str, raw_text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.sha = source_sha
        self.raw_text = raw_text
        self.stack: list[tuple[str, str, dict[str, str]]] = []
        self.line_offsets = self._compute_line_offsets(raw_text)
        self.meta_authors: list[str] = []
        self.title_parts: list[str] = []
        self.doi: str | None = None
        self.paragraphs: list[dict[str, Any]] = []
        self.tables: list[TableBlock] = []
        self.figures: list[FigureBlock] = []
        self.supplements: list[SupplementLink] = []
        self.coi: list[str] = []
        self.funding: list[str] = []
        self.ethics: list[str] = []
        self.hidden_retained = 0
        self.dangerous_skipped = 0
        self._in_title = False
        self._in_dangerous = 0
        self._cur_table: TableBlock | None = None
        self._cur_row = 0
        self._cur_col = 0
        self._cur_cell_text: list[str] = []
        self._cur_cell_meta: dict[str, Any] | None = None
        self._in_fig: FigureBlock | None = None
        self._in_figcaption = False
        self._fig_caption_parts: list[str] = []

    @staticmethod
    def _compute_line_offsets(text: str) -> list[int]:
        offsets = [0]
        for idx, ch in enumerate(text):
            if ch == "\n":
                offsets.append(idx + 1)
        return offsets

    def _offset(self) -> int:
        line, col = self.getpos()
        if 1 <= line <= len(self.line_offsets):
            return self.line_offsets[line - 1] + col
        return 0

    def _dom_path(self) -> str:
        return "/".join(t + (f"#{eid}" if eid else "") for t, eid, _ in self.stack)

    def _anchor(self, kind: AnchorKind, elem_id: str | None = None, start: int | None = None, end: int | None = None, **kw: Any) -> EvidenceAnchor:
        return EvidenceAnchor(
            source_sha256=self.sha,
            anchor_kind=kind,
            dom_path=self._dom_path(),
            element_id=elem_id,
            char_start=start,
            char_end=end,
            **kw,
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        d = {k.lower(): (v or "") for k, v in attrs}
        if t in _DANGEROUS_TAGS:
            self._in_dangerous += 1
            self.dangerous_skipped += 1
            return
        if self._in_dangerous:
            return
        if t == "meta":
            name = d.get("name", "").lower()
            content = d.get("content", "").strip()
            if name in ("citation_author", "dc.creator") and content:
                self.meta_authors.append(content)
            elif name == "citation_doi" and content:
                self.doi = content.lower()
            return

        if "hidden" in d or "display:none" in d.get("style", "").replace(" ", "").lower():
            self.hidden_retained += 1

        if t not in _VOID_TAGS:
            self.stack.append((t, d.get("id", ""), d))

        if t == "title":
            self._in_title = True
        elif t == "table":
            tid = d.get("id") or f"table-{len(self.tables) + 1}"
            self._cur_table = TableBlock(table_id=tid, anchor=self._anchor(AnchorKind.TABLE_CELL, tid, self._offset(), None, table_id=tid))
            self._cur_row = 0
        elif t == "tr" and self._cur_table is not None:
            self._cur_row += 1
            self._cur_col = 0
        elif t in ("td", "th") and self._cur_table is not None:
            self._cur_col += 1
            rs = int(d["rowspan"]) if d.get("rowspan", "").isdigit() else 1
            cs = int(d["colspan"]) if d.get("colspan", "").isdigit() else 1
            if rs > 1 or cs > 1:
                self._cur_table.has_merged_cells = True
            self._cur_cell_text = []
            self._cur_cell_meta = {"row": self._cur_row, "col": self._cur_col, "rs": rs, "cs": cs, "header": t == "th", "start": self._offset()}
        elif t == "figure":
            fid = d.get("id") or f"fig-{len(self.figures) + 1}"
            self._in_fig = FigureBlock(figure_id=fid, anchor=self._anchor(AnchorKind.FIGURE, fid, self._offset(), None))
            self._fig_caption_parts = []
        elif t == "figcaption" and self._in_fig is not None:
            self._in_figcaption = True
        elif t == "img" and self._in_fig is not None:
            self._in_fig.asset_ref = d.get("src", "")
        elif t == "a" and d.get("href"):
            href = d["href"]
            if re.search(r"(?:supplement|table_s\d|fig_s\d|\.(?:xlsx|csv|zip|docx)$)", href, re.IGNORECASE):
                sid = f"supp-{len(self.supplements) + 1}"
                self.supplements.append(SupplementLink(supplement_id=sid, label=sid, href=href, anchor=self._anchor(AnchorKind.HTML_DOM, sid, self._offset(), None)))

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in _DANGEROUS_TAGS and self._in_dangerous > 0:
            self._in_dangerous -= 1
            return
        if self._in_dangerous:
            return
        if t == "title":
            self._in_title = False
        elif t in ("td", "th") and self._cur_table is not None and self._cur_cell_meta is not None:
            m = self._cur_cell_meta
            self._cur_table.cells.append(
                TableCell(
                    text=re.sub(r"\s+", " ", " ".join(self._cur_cell_text)).strip(),
                    row=m["row"],
                    col=m["col"],
                    rowspan=m["rs"],
                    colspan=m["cs"],
                    is_header=m["header"],
                    anchor=self._anchor(AnchorKind.TABLE_CELL, self._cur_table.table_id, m["start"], self._offset(), table_id=self._cur_table.table_id, table_row=m["row"], table_col=m["col"]),
                )
            )
            self._cur_table.col_count = max(self._cur_table.col_count, m["col"])
            self._cur_cell_meta = None
        elif t == "table" and self._cur_table is not None:
            self._cur_table.row_count = self._cur_row
            self.tables.append(self._cur_table)
            self._cur_table = None
        elif t == "figcaption":
            self._in_figcaption = False
        elif t == "figure" and self._in_fig is not None:
            self._in_fig.caption = re.sub(r"\s+", " ", " ".join(self._fig_caption_parts)).strip()
            self.figures.append(self._in_fig)
            self._in_fig = None
        while self.stack:
            st, _, _ = self.stack.pop()
            if st == t:
                break

    def handle_data(self, data: str) -> None:
        if self._in_dangerous:
            return
        s = data.strip()
        if not s:
            return
        if self._in_title:
            self.title_parts.append(s)
        if self._cur_cell_meta is not None:
            self._cur_cell_text.append(s)
        if self._in_figcaption:
            self._fig_caption_parts.append(s)
        start = self._offset()
        classes = " ".join(a.get("class", "") + " " + eid for _, eid, a in self.stack).lower()
        if "disclosure" in classes or "conflict" in classes:
            self.coi.append(s)
        if "funding" in classes:
            self.funding.append(s)
        if "ethics" in classes or "irb" in s.lower():
            self.ethics.append(s)
        self.paragraphs.append({"text": s, "anchor": self._anchor(AnchorKind.HTML_DOM, None, start, start + len(data))})


def parse_html_lossless(raw_bytes: bytes, *, source_version: str = "") -> CanonicalDocument:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    prov = SourceProvenance(
        source_format=DocumentFormat.HTML,
        source_sha256=sha,
        byte_size=len(raw_bytes),
        parser_name=PARSER_NAME,
        parser_version=PARSER_VERSION,
        parser_config={"retain_hidden": True, "strip_dangerous_only": True, "author_truncation": None},
        extracted_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        source_version=source_version,
    )
    doc = CanonicalDocument(provenance=prov)
    if len(raw_bytes) > MAX_HTML_BYTES:
        doc.errors.append(f"HTML exceeds max size ({len(raw_bytes)} > {MAX_HTML_BYTES})")
        doc.completeness = "failed"
        return doc
    text = raw_bytes.decode("utf-8", errors="replace")
    collector = _LosslessHTMLCollector(sha, text)
    collector.feed(text)
    doc.title = " ".join(collector.title_parts).strip()
    doc.doi = collector.doi
    doc.authors = [Author(name=a) for a in collector.meta_authors]
    doc.tables = collector.tables
    doc.figures = collector.figures
    doc.supplements = collector.supplements
    doc.coi_statements = collector.coi
    doc.funding_statements = collector.funding
    doc.ethics_statements = collector.ethics
    doc.sections = [SectionNode(section_id="html-body", title="HTML Document", level=1, paragraphs=collector.paragraphs)]
    if collector.hidden_retained:
        doc.warnings.append(f"Retained {collector.hidden_retained} hidden/collapsed HTML element(s) for scientific completeness.")
    if collector.dangerous_skipped:
        doc.warnings.append(f"Skipped {collector.dangerous_skipped} non-content/dangerous tag(s) (script/style/iframe/object/embed/noscript).")
    return doc
