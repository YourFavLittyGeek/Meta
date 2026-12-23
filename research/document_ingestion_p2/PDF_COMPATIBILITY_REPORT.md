# DALIL P2 — PDF Compatibility Report

Implementation: `meta_engine/documents/pdf_adapter.py` (`pdf_to_canonical()`).

- Existing `meta_engine/pipeline/pdf_parser.py`, `tables.py`, `ocr.py`, and `fulltext.py` are **100% untouched**.
- `pdf_to_canonical()` maps any existing `ParsedDocument` to `CanonicalDocument`:
  - Preserves native-text (`DocumentFormat.PDF`) vs scanned/mixed (`DocumentFormat.SCANNED_PDF`) distinction.
  - Preserves `ocr_needed_pages` and `ocr_status` explicitly.
  - Attaches `AnchorKind.PDF_PAGE` anchors with `source_sha256` and `page_number`.
  - Reports `extraction_completeness = PARTIAL` and emits an explicit warning noting page-level text extraction only (never claims full structural XML equivalence).
- Verified by `test_pdf_adapter_native_and_scanned`.
