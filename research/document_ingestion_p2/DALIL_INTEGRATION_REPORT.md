# DALIL P2 — DALIL Integration Report

Implementation: `meta_engine/documents/service.py`.

- **Supported vertical slice:**
  1. `register_source_document()` — immutable content-addressed registration + version increment + deduplication + crash-safe file cleanup.
  2. `ingest_jats_document()` — registers source, records `extraction_runs` (`provider='deterministic'`, `model_name='none'`, parser config/warnings/errors/completeness), parses JATS, persists `canonical_documents`.
  3. `get_canonical_document()` — loads `CanonicalDocument` and overlays authoritative `human_verification_status` column from SQLite.
  4. `verify_stored_anchor()` — verifies anchors against SHA-256-checked raw bytes on disk.
  5. `record_human_verification_status()` — appends human verification to `audit_events` and explicitly blocks AI reviewers (`PermissionError`).
- **Existing workflows preserved:** Screening, data extraction, risk-of-bias, and meta-analysis modules are untouched. Document-level extraction remains distinct from study-level and outcome-level data.
- **Corrective pass fix:** `get_canonical_document()` previously returned stale `human_verification_status` from `canonical_json` instead of the authoritative DB column; fixed and verified.
