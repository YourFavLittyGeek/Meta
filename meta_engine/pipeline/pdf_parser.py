"""Pluggable PDF parser adapters preserving tables and exact page numbers.

Default local table-aware backend: Docling (optional extra `[pdf]`).
Future server backend interface: GROBID.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ParsedPage(BaseModel):
    """Structured content extracted from a single PDF page."""

    page_number: int = Field(..., ge=1)
    markdown: str = ""
    tables: list[str] = Field(default_factory=list)


class ParsedDocument(BaseModel):
    """Page-indexed document representation fed into schema-driven extraction."""

    source_path: str
    parser_name: str
    pages: list[ParsedPage] = Field(default_factory=list)

    def full_markdown(self) -> str:
        """Render all pages with explicit `[PAGE N]` anchors for quote/page grounding."""
        blocks: list[str] = []
        for page in self.pages:
            section = [f"[[PAGE {page.page_number}]]"]
            if page.markdown.strip():
                section.append(page.markdown.strip())
            if page.tables:
                for idx, tbl in enumerate(page.tables, start=1):
                    section.append(f"\n[TABLE {idx} on PAGE {page.page_number}]\n{tbl.strip()}")
            blocks.append("\n".join(section))
        return "\n\n".join(blocks)


class PDFParser(ABC):
    """Abstract PDF parser adapter."""

    name: str

    @abstractmethod
    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        """Parse a local PDF into a page-indexed ParsedDocument."""


class DoclingPDFParser(PDFParser):
    """Local table-aware PDF parser backed by Docling (`pip install 'meta-engine[pdf]'`)."""

    name = "docling"

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {path}")
        try:
            from docling.document_converter import DocumentConverter  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "Docling is not installed. Install optional PDF dependencies with:\n"
                "  pip install 'meta-engine[pdf]'\n"
                "(or `uv pip install docling`)."
            ) from exc

        converter = DocumentConverter()
        result = converter.convert(str(path))
        doc = result.document

        pages_map: dict[int, list[str]] = {}
        tables_map: dict[int, list[str]] = {}

        # Extract text items grouped by page when provenance metadata is available.
        for item, _level in doc.iterate_items():
            page_no = 1
            prov = getattr(item, "prov", None)
            if prov and len(prov) > 0:
                page_no = int(getattr(prov[0], "page_no", 1) or 1)
            export_md = getattr(item, "export_to_markdown", None)
            item_type = type(item).__name__.lower()
            if "table" in item_type and callable(export_md):
                tables_map.setdefault(page_no, []).append(str(export_md()))
            else:
                text = getattr(item, "text", None)
                if text and str(text).strip():
                    pages_map.setdefault(page_no, []).append(str(text).strip())

        if not pages_map and not tables_map:
            full_md = doc.export_to_markdown() if hasattr(doc, "export_to_markdown") else ""
            pages_map[1] = [full_md] if full_md else []

        all_pages = sorted(set(pages_map.keys()) | set(tables_map.keys()))
        pages = [
            ParsedPage(
                page_number=pno,
                markdown="\n\n".join(pages_map.get(pno, [])),
                tables=tables_map.get(pno, []),
            )
            for pno in all_pages
        ]
        return ParsedDocument(source_path=str(path), parser_name=self.name, pages=pages)


class GROBIDPDFParser(PDFParser):
    """Adapter placeholder for an optional external GROBID server."""

    name = "grobid"

    def __init__(self, grobid_url: str = "http://localhost:8070") -> None:
        self.grobid_url = grobid_url.rstrip("/")

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        raise NotImplementedError(
            f"GROBID adapter ({self.grobid_url}) is reserved for future integration. "
            "Use DoclingPDFParser (default) for local table-aware PDF parsing."
        )


def parse_pdf(pdf_path: str | Path, parser: PDFParser | None = None) -> ParsedDocument:
    """Parse a PDF using the provided adapter (defaults to DoclingPDFParser)."""
    active_parser: PDFParser = parser if parser is not None else DoclingPDFParser()
    return active_parser.parse(pdf_path)
