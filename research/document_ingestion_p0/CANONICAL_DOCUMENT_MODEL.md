# DALIL P0 — Canonical Document Model & Evidence Anchors

**Status:** Scratch-only prototype (`research/document_ingestion_p0/prototypes/canonical_model.py`). No production code or database migrations modified.

## Core Design Principle

**Markdown is an export/display format ONLY — never the canonical scientific representation.**
Converting tables, merged cells, equations, footnotes, or structured disclosures to Markdown destroys row/column topology, detaches footnotes from tables, and invalidates character offsets.

## Unified Model Structure

Implemented in [canonical_model.py](../prototypes/canonical_model.py):

- **`SourceProvenance`**: `source_format` (`jats_xml`, `html`, `pdf`, `scanned_pdf`, `supplement`), `source_sha256`, `byte_size`, `parser_name`, `parser_version`, `parser_config`, `extracted_at_utc`, `source_version`, `human_verified`.
- **`ValueState`**: Explicit semantic states `PRESENT`, `MISSING`, `NOT_REPORTED`, `NOT_APPLICABLE`. Missing content must **never** be coerced into zero or negative evidence.
- **`EvidenceAnchor`** (frozen, format-independent):
  - `source_sha256`: cryptographic tie to immutable raw bytes.
  - `anchor_kind`: `xml_xpath`, `html_dom`, `pdf_page`, `table_cell`, `figure`, `equation`.
  - XML fields: `xpath`, `element_id`.
  - HTML fields: `dom_path`, `char_start`, `char_end`, `element_id`.
  - PDF fields: `page_number` (1-indexed), `bbox` `(x0, y0, x1, y1)`.
  - Table fields: `table_id`, `table_row`, `table_col`.
- **`CanonicalDocument`**:
  - Bibliographic identity (`title`, `doi`, `pmid`, `pmcid`, `journal`, `pub_year`) — **note:** canonical bibliographic metadata remains owned by PubMed/OpenAlex/RIS connectors; full-text parsers MUST NOT silently overwrite it.
  - `authors: list[Author]` (NO truncation) + `affiliations: dict[str, str]`
  - `abstract_sections: list[SectionNode]` + hierarchical `sections: list[SectionNode]`
  - `tables: list[TableBlock]` with individual `TableCell` (`row`, `col`, `rowspan`, `colspan`, `is_header`, `anchor`) + attached `footnotes`
  - `figures: list[FigureBlock]` (`figure_id`, `label`, `caption`, `asset_ref`, `anchor`)
  - `equations: list[EquationBlock]` (`latex_or_text`, `mathml_raw`, `is_display`, `anchor`)
  - `footnotes`, `references`
  - Explicit governance disclosures: `funding_statements`, `coi_statements`, `ethics_statements`
  - `supplements: list[SupplementLink]` (kept **linked**, never silently merged into body prose)
  - Completeness & observability: `warnings`, `errors`, `completeness` (`complete | partial | failed`), `dropped_node_count`.

## Mapping to Future Production Schema (Proposal Only — Not Implemented)

1. Additive `source_documents` table storing immutable content-addressed raw files (`sources/<project_id>/<report_id>-<sha256>.<ext>`).
2. `extraction_runs` extended with `source_document_id`, `parser_config_json`, `warnings_json`, `errors_json`, `completeness_status`, `dropped_node_count`.
3. `extraction_value_versions` extended with nullable `evidence_anchor_json` (retaining `page_number` for backward compatibility with existing PDF workflows).
4. Existing SQLite append-only immutability triggers (`trg_extraction_value_versions_no_update`, `trg_audit_events_no_update`) preserved intact.
