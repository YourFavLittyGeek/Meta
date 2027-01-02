"""Pluggable PDF parser adapters with structural validation, page provenance, and OCR hooks.

Built-in lightweight parser: PyPDFParser (pure-Python `pypdf`).
Optional heavy table-aware parser: DoclingPDFParser (`pip install 'meta-engine[pdf]'`).
Future server adapter interface: GROBIDPDFParser.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from meta_engine.core.config import CloudLLMConsentError, Settings, get_settings

PDF_SIGNATURE = b"%PDF-"
MIN_TEXT_CHARS_FOR_TEXT_PAGE = 20
FEW_TEXT_CHARS = 400  # a page with an image and no more than this can be a scan with a line of real text
_TABLE = re.compile(r"\btable\s*(\d|[ivx]+\b)", re.IGNORECASE)


class PDFDocumentKind(str, Enum):
    """Classification of a PDF document after inspection/parsing."""

    TEXT_BASED = "text_based"
    SCANNED = "scanned"
    MIXED = "mixed"
    CORRUPT = "corrupt"
    ENCRYPTED = "encrypted"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class OCRStatus(str, Enum):
    """Explicit OCR execution status (never pretends OCR ran when it did not)."""

    NOT_NEEDED = "not_needed"
    NEEDED_NOT_RUN = "needed_not_run"
    COMPLETED = "completed"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class PDFProcessingError(RuntimeError):
    """Raised when a PDF cannot be safely parsed (missing, corrupt, encrypted, unsupported)."""

    def __init__(self, message: str, *, kind: PDFDocumentKind) -> None:
        super().__init__(message)
        self.kind = kind


class ParsedPage(BaseModel):
    """Structured content extracted from a single PDF page."""

    page_number: int = Field(..., ge=1)
    markdown: str = ""
    tables: list[str] = Field(default_factory=list)
    figures: list[str] = Field(default_factory=list)  # words read from pictures. Filled only where they are asked for: letters can be wrong
    char_count: int = Field(default=0, ge=0)
    has_images: bool = False
    ocr_needed: bool = False
    ocr_status: OCRStatus = OCRStatus.NOT_NEEDED
    error: str | None = None


class ParsedDocument(BaseModel):
    """Page-indexed document representation fed into schema-driven extraction."""

    source_path: str
    parser_name: str
    parser_version: str | None = None
    document_kind: PDFDocumentKind = PDFDocumentKind.TEXT_BASED
    total_pages: int = Field(default=0, ge=0)
    pages: list[ParsedPage] = Field(default_factory=list)
    processing_errors: list[str] = Field(default_factory=list)
    ocr_needed_pages: list[int] = Field(default_factory=list)
    ocr_status: OCRStatus = OCRStatus.NOT_NEEDED
    is_partial: bool = False

    def page_text(self, page_number: int) -> str | None:
        """Return combined text + tables for a 1-indexed page number, or None if absent."""
        for page in self.pages:
            if page.page_number == page_number:
                parts = [page.markdown.strip()] if page.markdown.strip() else []
                parts.extend(tbl.strip() for tbl in [*page.tables, *page.figures] if tbl.strip())
                return "\n".join(parts)
        return None

    def full_markdown(self) -> str:
        """Render all pages with explicit `[[PAGE N]]` anchors for quote/page grounding."""
        blocks: list[str] = []
        for page in self.pages:
            section = [f"[[PAGE {page.page_number}]]"]
            if page.markdown.strip():
                section.append(page.markdown.strip())
            if page.tables:
                for idx, tbl in enumerate(page.tables, start=1):
                    section.append(f"\n[TABLE {idx} on PAGE {page.page_number}]\n{tbl.strip()}")
            for idx, words in enumerate(page.figures, start=1):
                section.append(f"\n[PICTURE {idx} on PAGE {page.page_number}, its words read by the computer, so letters can be wrong]\n{words.strip()}")
            blocks.append("\n".join(section))
        return "\n\n".join(blocks)


class OCRAdapter(ABC):
    """Pluggable OCR adapter interface (local-first; cloud adapters require consent)."""

    name: str = "ocr"
    is_cloud: bool = False

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if OCR engine dependencies/runtime are available locally."""

    @abstractmethod
    def ocr_page(self, pdf_path: Path, page_number: int) -> str:
        """Extract text from a single 1-indexed page via OCR."""


class UnavailableOCRAdapter(OCRAdapter):
    """Default adapter when no OCR binary/library is installed (honestly reports unavailable)."""

    name = "none"
    is_cloud = False

    def is_available(self) -> bool:
        return False

    def ocr_page(self, pdf_path: Path, page_number: int) -> str:
        raise RuntimeError("No local OCR adapter is installed.")


class PDFParser(ABC):
    """Abstract PDF parser adapter."""

    name: str

    @abstractmethod
    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        """Parse a local PDF into a page-indexed ParsedDocument."""


def _validate_pdf_file(path: Path) -> None:
    """Validate existence, readability, non-empty size, and PDF magic signature."""
    if not path.exists():
        raise FileNotFoundError(f"PDF file not found: {path}")
    if not path.is_file():
        raise PDFProcessingError(f"PDF path is not a regular file: {path}", kind=PDFDocumentKind.UNSUPPORTED)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise PDFProcessingError(f"Unable to stat PDF file: {exc}", kind=PDFDocumentKind.FAILED) from exc
    if size == 0:
        raise PDFProcessingError(f"PDF file is empty (0 bytes): {path.name}", kind=PDFDocumentKind.CORRUPT)
    try:
        with path.open("rb") as fh:
            header = fh.read(1024)
    except OSError as exc:
        raise PDFProcessingError(f"PDF file is unreadable: {exc}", kind=PDFDocumentKind.FAILED) from exc
    if PDF_SIGNATURE not in header:
        raise PDFProcessingError(
            f"File '{path.name}' does not contain a valid PDF header signature (%PDF-).",
            kind=PDFDocumentKind.CORRUPT,
        )


def _page_has_images(page: Any) -> bool:
    """Best-effort detection of image XObjects on a pypdf PageObject."""
    try:
        resources = page.get("/Resources")
        if resources is None:
            return False
        res_obj = resources.get_object() if hasattr(resources, "get_object") else resources
        xobjs = res_obj.get("/XObject") if hasattr(res_obj, "get") else None
        if xobjs is None:
            return False
        xobj_dict = xobjs.get_object() if hasattr(xobjs, "get_object") else xobjs
        for item in xobj_dict.values():
            obj = item.get_object() if hasattr(item, "get_object") else item
            if hasattr(obj, "get") and obj.get("/Subtype") == "/Image":
                return True
    except Exception:
        return False
    return False


def _classify_document_kind(pages: list[ParsedPage]) -> PDFDocumentKind:
    if not pages:
        return PDFDocumentKind.CORRUPT
    ocr_pages = [p for p in pages if p.ocr_needed]
    text_pages = [p for p in pages if not p.ocr_needed and p.error is None]
    if not ocr_pages and text_pages:
        return PDFDocumentKind.TEXT_BASED
    if ocr_pages and not text_pages:
        return PDFDocumentKind.SCANNED
    if ocr_pages and text_pages:
        return PDFDocumentKind.MIXED
    return PDFDocumentKind.FAILED


class PyPDFParser(PDFParser):
    """Built-in lightweight local PDF parser using pure-Python `pypdf`."""

    name = "pypdf"

    def __init__(
        self,
        *,
        password: str | None = None,
        min_text_chars: int = MIN_TEXT_CHARS_FOR_TEXT_PAGE,
        ocr_adapter: OCRAdapter | None = None,
        cloud_ocr_consent_granted: bool = False,
        settings: Settings | None = None,
        tables: bool = False,
    ) -> None:
        self.tables = tables
        self.password = password
        self.min_text_chars = min_text_chars
        self.ocr_adapter = ocr_adapter or UnavailableOCRAdapter()
        self.cloud_ocr_consent_granted = cloud_ocr_consent_granted
        self.settings = settings

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        path = Path(pdf_path).expanduser().resolve()
        _validate_pdf_file(path)

        import pypdf
        from meta_engine.pipeline.ocr import is_picture
        from meta_engine.pipeline.symbols import mend
        from pypdf.errors import FileNotDecryptedError, PdfReadError

        try:
            reader = pypdf.PdfReader(str(path), strict=False)
        except Exception as exc:
            raise PDFProcessingError(
                f"Failed to read PDF structure for '{path.name}': {exc}",
                kind=PDFDocumentKind.CORRUPT,
            ) from exc

        if reader.is_encrypted:
            if not self.password:
                raise PDFProcessingError(
                    f"PDF '{path.name}' is encrypted/password-protected. Provide password to parse.",
                    kind=PDFDocumentKind.ENCRYPTED,
                )
            try:
                decrypted = reader.decrypt(self.password)
            except Exception as exc:
                raise PDFProcessingError(
                    f"Failed to decrypt PDF '{path.name}': {exc}",
                    kind=PDFDocumentKind.ENCRYPTED,
                ) from exc
            if decrypted == 0:
                raise PDFProcessingError(
                    f"Incorrect password for encrypted PDF '{path.name}'.",
                    kind=PDFDocumentKind.ENCRYPTED,
                )

        try:
            total_pages = len(reader.pages)
        except (FileNotDecryptedError, PdfReadError, Exception) as exc:
            raise PDFProcessingError(
                f"Unable to read page tree for '{path.name}': {exc}",
                kind=PDFDocumentKind.CORRUPT,
            ) from exc

        if total_pages == 0:
            raise PDFProcessingError(
                f"PDF '{path.name}' contains zero pages.",
                kind=PDFDocumentKind.CORRUPT,
            )

        parsed_pages: list[ParsedPage] = []
        errors: list[str] = []
        ocr_needed_pages: list[int] = []
        any_ocr_completed = False
        any_ocr_failed = False
        any_ocr_not_run = False

        for idx in range(total_pages):
            page_no = idx + 1
            try:
                page = reader.pages[idx]
                try:
                    mend(page)
                except Exception:  # an odd font is read as before
                    pass
                raw_text = (page.extract_text() or "").strip()
                has_images = _page_has_images(page)
                char_count = len(raw_text)
                ocr_needed = char_count < self.min_text_chars or (has_images and char_count < FEW_TEXT_CHARS and is_picture(path, page_no))
                ocr_status = OCRStatus.NOT_NEEDED

                if ocr_needed:
                    ocr_needed_pages.append(page_no)
                    if self.ocr_adapter.is_available():
                        if self.ocr_adapter.is_cloud:
                            cfg = self.settings or get_settings()
                            cfg.require_cloud_llm_consent(
                                f"ocr:{self.ocr_adapter.name}",
                                consent_granted=self.cloud_ocr_consent_granted,
                            )
                        try:
                            ocr_text = (self.ocr_adapter.ocr_page(path, page_no) or "").strip()
                            if ocr_text:
                                raw_text = f"{raw_text}\n{ocr_text}".strip()
                                char_count = len(raw_text)
                                ocr_status = OCRStatus.COMPLETED
                                any_ocr_completed = True
                            else:
                                ocr_status = OCRStatus.FAILED
                                any_ocr_failed = True
                        except Exception as ocr_exc:
                            ocr_status = OCRStatus.FAILED
                            any_ocr_failed = True
                            errors.append(f"Page {page_no} OCR failed: {ocr_exc}")
                    else:
                        ocr_status = OCRStatus.NEEDED_NOT_RUN
                        any_ocr_not_run = True

                parsed_pages.append(
                    ParsedPage(
                        page_number=page_no,
                        markdown=raw_text,
                        tables=[],
                        char_count=char_count,
                        has_images=has_images,
                        ocr_needed=ocr_needed,
                        ocr_status=ocr_status,
                    )
                )
            except CloudLLMConsentError:
                raise
            except Exception as exc:
                errors.append(f"Page {page_no} extraction failed: {exc}")
                parsed_pages.append(
                    ParsedPage(
                        page_number=page_no,
                        markdown="",
                        tables=[],
                        char_count=0,
                        has_images=False,
                        ocr_needed=False,
                        ocr_status=OCRStatus.NOT_NEEDED,
                        error=str(exc),
                    )
                )

        with_tables = [p.page_number for p in parsed_pages if not p.ocr_needed and _TABLE.search(p.markdown)]
        if with_tables and self.tables:
            from meta_engine.pipeline.tables import tables_by_page

            for number, tables in tables_by_page(path, with_tables).items():
                parsed_pages[number - 1].tables = tables

        doc_kind = _classify_document_kind(parsed_pages)
        if not ocr_needed_pages:
            doc_ocr_status = OCRStatus.NOT_NEEDED
        elif any_ocr_not_run and not any_ocr_completed and not any_ocr_failed:
            doc_ocr_status = OCRStatus.NEEDED_NOT_RUN
        elif any_ocr_failed:
            doc_ocr_status = OCRStatus.FAILED
        elif any_ocr_not_run:
            doc_ocr_status = OCRStatus.NEEDED_NOT_RUN
        else:
            doc_ocr_status = OCRStatus.COMPLETED

        return ParsedDocument(
            source_path=str(path),
            parser_name=self.name,
            parser_version=getattr(pypdf, "__version__", None),
            document_kind=doc_kind,
            total_pages=total_pages,
            pages=parsed_pages,
            processing_errors=errors,
            ocr_needed_pages=ocr_needed_pages,
            ocr_status=doc_ocr_status,
            is_partial=any(p.error is not None or p.ocr_status == OCRStatus.FAILED for p in parsed_pages),
        )


def inspect_pdf(pdf_path: str | Path, *, password: str | None = None) -> dict[str, Any]:
    """Quickly classify a PDF without raising on corrupt/encrypted/scanned states."""
    path = Path(pdf_path).expanduser().resolve()
    try:
        doc = PyPDFParser(password=password).parse(path)
        return {
            "path": str(path),
            "kind": doc.document_kind.value,
            "total_pages": doc.total_pages,
            "ocr_needed_pages": doc.ocr_needed_pages,
            "ocr_status": doc.ocr_status.value,
            "is_partial": doc.is_partial,
            "errors": doc.processing_errors,
        }
    except FileNotFoundError:
        return {"path": str(path), "kind": PDFDocumentKind.FAILED.value, "errors": [f"File not found: {path}"]}
    except PDFProcessingError as exc:
        return {"path": str(path), "kind": exc.kind.value, "errors": [str(exc)]}


class DoclingPDFParser(PDFParser):
    """Optional local table-aware PDF parser backed by Docling (`pip install 'meta-engine[pdf]'`)."""

    name = "docling"

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        path = Path(pdf_path).expanduser().resolve()
        _validate_pdf_file(path)
        try:
            import docling  # type: ignore[import-not-found]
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
        pages = []
        for pno in all_pages:
            body_text = "\n\n".join(pages_map.get(pno, []))
            page_tables = tables_map.get(pno, [])
            combined_len = len(body_text.strip()) + sum(len(t.strip()) for t in page_tables)
            needs_ocr = combined_len < MIN_TEXT_CHARS_FOR_TEXT_PAGE
            pages.append(
                ParsedPage(
                    page_number=pno,
                    markdown=body_text,
                    tables=page_tables,
                    char_count=combined_len,
                    ocr_needed=needs_ocr,
                    ocr_status=OCRStatus.NEEDED_NOT_RUN if needs_ocr else OCRStatus.NOT_NEEDED,
                )
            )
        ocr_needed_pages = [p.page_number for p in pages if p.ocr_needed]
        return ParsedDocument(
            source_path=str(path),
            parser_name=self.name,
            parser_version=getattr(docling, "__version__", None),
            document_kind=_classify_document_kind(pages),
            total_pages=len(pages),
            pages=pages,
            ocr_needed_pages=ocr_needed_pages,
            ocr_status=OCRStatus.NEEDED_NOT_RUN if ocr_needed_pages else OCRStatus.NOT_NEEDED,
        )


class GROBIDPDFParser(PDFParser):
    """Adapter placeholder for an optional external GROBID server."""

    name = "grobid"

    def __init__(self, grobid_url: str = "http://localhost:8070") -> None:
        self.grobid_url = grobid_url.rstrip("/")

    def parse(self, pdf_path: str | Path) -> ParsedDocument:
        raise NotImplementedError(
            f"GROBID adapter ({self.grobid_url}) is reserved for future integration. "
            "Use PyPDFParser (built-in) or DoclingPDFParser (optional [pdf] extra)."
        )


def parse_pdf(pdf_path: str | Path, parser: PDFParser | None = None) -> ParsedDocument:
    """Parse a PDF using the provided adapter. The default also gives tables, and scanned pages that were read before."""
    if parser is None:
        from meta_engine.pipeline.ocr import SavedOCR

        parser = PyPDFParser(ocr_adapter=SavedOCR(pdf_path), tables=True)
    return parser.parse(pdf_path)
