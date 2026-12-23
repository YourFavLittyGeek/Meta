# DALIL P2 — Evidence and Provenance Report

Implementation: `meta_engine/documents/anchors.py` (`resolve_anchor()`) and `EvidenceAnchor` in `models.py`.

- **Anchor fields:** `source_sha256`, `source_document_id`, `source_version`, `parser_name`, `parser_version`, `extraction_run_id`, `anchor_kind`, structural path (`xpath` / `dom_path` / `page_number` / `table_id`+`row`+`col`), `byte_start`/`byte_end`, `bbox`, and `source_text`.
- **Explicit resolution states:** `verified`, `unverified`, `ambiguous`, `invalid`, `unavailable`.
- **Key invariant:** A matching SHA-256 alone **never** returns `verified` — structural location and text content must resolve cleanly. Duplicate matches on a PDF page return `ambiguous`. Missing anchors or source bytes return `unavailable`.
- **Verified in tests:** `test_anchor_resolution_states` passed all 8 cases; `20/20` real CC BY JATS title anchors verified against raw bytes.
