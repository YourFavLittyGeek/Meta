"""Backward-compatible adapter mapping DALIL's existing ParsedDocument (PDF) to CanonicalDocument."""

from __future__ import annotations

from typing import Any

from meta_engine.documents.models import (
    AnchorKind,
    CanonicalDocument,
    DocumentFormat,
    DocumentStatus,
    EvidenceAnchor,
    ExtractionCompleteness,
    ParseStatus,
    SectionBlock,
    SectionNode,
    StructuralCompleteness,
)

PARSER_ADAPTER_NAME = "dalil_pdf_adapter"
PARSER_ADAPTER_VERSION = "1.0.0"


def pdf_to_canonical(
    parsed_doc: Any,
    *,
    source_sha256: str,
    byte_size: int,
    source_document_id: str | None = None,
    extraction_run_id: str | None = None,
    source_version: str = "",
) -> CanonicalDocument:
    """Wrap an existing `meta_engine.pipeline.pdf_parser.ParsedDocument` into `CanonicalDocument`.

    Preserves native-text vs scanned-PDF distinction and explicit OCR limitations.
    Never claims complete structural extraction when only page text is available.
    """
    kind_val = str(getattr(getattr(parsed_doc, "document_kind", ""), "value", getattr(parsed_doc, "document_kind", "text_based")))
    is_scanned = kind_val in ("scanned", "mixed")
    fmt = DocumentFormat.SCANNED_PDF if is_scanned else DocumentFormat.PDF
    ocr_pages = list(getattr(parsed_doc, "ocr_needed_pages", []) or [])
    ocr_status = str(getattr(getattr(parsed_doc, "ocr_status", ""), "value", getattr(parsed_doc, "ocr_status", "not_needed")))
    errors = list(getattr(parsed_doc, "processing_errors", []) or [])
    is_partial = bool(getattr(parsed_doc, "is_partial", False)) or is_scanned

    sections: list[SectionNode] = []
    warnings: list[str] = ["PDF adapter provides page-level text extraction only; full structural/XML semantics are not inferred."]
    if is_scanned:
        warnings.append(f"Document contains scanned/image pages ({ocr_pages}); OCR status={ocr_status}.")

    for page in getattr(parsed_doc, "pages", []) or []:
        pno = int(getattr(page, "page_number", 1))
        md = (getattr(page, "markdown", "") or "").strip()
        anchor = EvidenceAnchor(
            source_sha256=source_sha256,
            source_document_id=source_document_id,
            source_version=source_version,
            parser_name=str(getattr(parsed_doc, "parser_name", PARSER_ADAPTER_NAME)),
            parser_version=str(getattr(parsed_doc, "parser_version", None) or PARSER_ADAPTER_VERSION),
            extraction_run_id=extraction_run_id,
            anchor_kind=AnchorKind.PDF_PAGE,
            page_number=pno,
            source_text=md[:500] if md else None,
        )
        # The page anchor quotes the page text, so it must not vouch for a separately reconstructed table
        table_anchor = anchor.model_copy(update={"source_text": None})
        blocks = [SectionBlock(block_type="paragraph", text=md, anchor=anchor)] if md else []
        for idx, tbl in enumerate(getattr(page, "tables", []) or [], start=1):
            blocks.append(SectionBlock(block_type="table_ref", text=str(tbl), ref_id=f"page-{pno}-table-{idx}", anchor=table_anchor))
        sections.append(SectionNode(section_id=f"page-{pno}", title=f"Page {pno}", level=1, blocks=blocks, anchor=anchor))

    parse_status = ParseStatus.FAILED if (not sections and errors) else (ParseStatus.PARTIAL if is_partial else ParseStatus.SUCCESS)
    structural = StructuralCompleteness.EMPTY if not sections else StructuralCompleteness.MINIMAL
    extraction = ExtractionCompleteness.FAILED if parse_status == ParseStatus.FAILED else ExtractionCompleteness.PARTIAL
    doc_status = DocumentStatus.VERIFICATION_FAILED if parse_status == ParseStatus.FAILED else DocumentStatus.PARTIALLY_EXTRACTED

    return CanonicalDocument(
        source_document_id=source_document_id,
        extraction_run_id=extraction_run_id,
        source_format=fmt,
        source_sha256=source_sha256,
        byte_size=byte_size,
        source_version=source_version,
        parser_name=str(getattr(parsed_doc, "parser_name", PARSER_ADAPTER_NAME)),
        parser_version=str(getattr(parsed_doc, "parser_version", None) or PARSER_ADAPTER_VERSION),
        parse_status=parse_status,
        structural_completeness=structural,
        extraction_completeness=extraction,
        document_status=doc_status,
        sections=sections,
        ocr_status=ocr_status,
        ocr_needed_pages=ocr_pages,
        warnings=warnings,
        errors=errors,
    )
