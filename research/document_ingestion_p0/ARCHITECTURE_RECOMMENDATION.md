# DALIL P0 — Architecture Recommendation

## Evaluated Ingestion Priority Order

1. **JATS XML** (when available, OA-licensed, and version-equivalent) — **Confirmed strongest primary source**: lossless structured hierarchy, explicit tables/merged cells/footnotes, equations, references, funding/COI/ethics, >10 authors, and XPath + element-id anchors with zero added dependencies.
2. **Structured Publisher HTML (lossless DOM)** — **Viable secondary source** when JATS XML is unavailable, *only* if hidden/collapsed/disclosure/supplementary nodes are **retained and flagged** rather than silently removed.
3. **PDF (`PyPDFParser` + `pdfplumber` + optional `DoclingPDFParser`)** — Essential universal fallback, especially for subscription/legacy papers without OA XML or clean HTML.
4. **OCR (`RapidOCR` local)** — Required for scanned PDFs; extracted pages MUST remain explicitly marked as OCR-derived (`ocr_needed_pages`) so reviewers know character/digit errors are possible.
5. **Supplementary Materials** — Independently preserved as content-addressed `source_documents` linked to the parent `report_id` via `ReportStudyRelationship.SUPPLEMENT`. **Never silently merged** into main-article text.

## Challenge to the Proposed Priority

- **Version mismatch caveat:** A PMC JATS XML file can lag behind or differ from a publisher's Version of Record (e.g., post-publication errata or author-accepted manuscript). DALIL MUST record `source_version`, `pub_year`/`pub_date`, and DOI/PMCID, and flag discrepancies rather than assuming JATS == PDF == HTML.
- **Newest deposits caveat:** During P0 acquisition, newly deposited PMCIDs returned `HTTP 500` on Europe PMC's `fullTextXML` endpoint before full indexing completed. The acquisition layer must gracefully fall back to PDF/later retry without marking a study unavailable.

## Component Architecture

```mermaid
flowchart TD
    A["Controlled Acquisition\n(OpenAccessClient + SSRF _public() + allowlist + size caps)"] --> B["Immutable Raw Store\nsources/<project_id>/<report_id>-<sha256>.<ext>"]
    B --> C{"Format Router\n(magic bytes + MIME)"}
    C -->|JATS XML| D["JATSXMLParser (stdlib ET, DTD/ENTITY/depth guards)"]
    C -->|HTML| E["Lossless HTML DOM Parser (retain hidden/disclosure)"]
    C -->|PDF| F["PyPDFParser + pdfplumber + RapidOCR\n(optional DoclingPDFParser)"]
    C -->|Supplements| G["Supplement Registry\n(linked to parent Report)"]
    D & E & F & G --> H["CanonicalDocument\n(Structured Tables/Cells, Figures, Equations, Disclosures + EvidenceAnchor)"]
    H --> I["Deterministic Validation\n(exact anchor match, types, ValueState, completeness warnings)"]
    I --> J["Append-Only Provenance DB\n(extraction_runs + extraction_value_versions + audit_events)"]
    J --> K["Human Verification Workflow"]
```

## Division of Responsibility

| Task | Mechanism | Rationale |
| --- | --- | --- |
| Acquisition, SSRF blocking, hashing, deduplication, format detection | **Deterministic algorithms** | Security & reproducibility require zero ambiguity. |
| JATS XML / lossless HTML / PDF text & table parsing | **Deterministic algorithms** | Lossless structural fidelity & exact source anchors. |
| Scanned-page OCR & optional complex PDF layout | **Existing local ML models** (`RapidOCR`, optional `Docling`) | Necessary only when vector text/XML is absent; no new model training justified. |
| Schema-driven variable extraction & evidence quoting | **LLM-assisted interpretation** (existing consent-gated backends) | Maps unstructured prose/tables to project PICO variables, always quote-grounded. |
| Screening finality, conflict resolution, value sign-off | **Human-reviewed decisions** | Mandatory for PRISMA 2020 & systematic review integrity. |

*Do NOT train a custom extraction model in this phase:* deterministic JATS/HTML parsing and existing OCR/LLM tools already cover the structural gap without training-data maintenance or black-box drift.
