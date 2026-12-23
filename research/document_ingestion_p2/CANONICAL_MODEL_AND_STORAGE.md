# DALIL P2 — Canonical Model and Storage

- **Canonical models:** `meta_engine/documents/models.py` (Pydantic v2, `schema_version = "1.0"`). Separates `parse_status`, `structural_completeness`, `publication_type`, `extraction_completeness`, `human_verification_status`, and user-facing `document_status`. Markdown (`to_markdown_view()`) is display/LLM context only.
- **SQLite v2 additive migration:** `meta_engine/core/migrations.py` (`_apply_v2_document_intelligence`):
  - `source_documents` table with `UNIQUE (project_id, COALESCE(report_id, ''), format, document_version)` and FK to `parent_source_id` (`ON DELETE RESTRICT`) for supplements.
  - `canonical_documents` table linked to `source_document_id` and `extraction_run_id`.
  - Nullable provenance columns added to `extraction_runs` and `extraction_value_versions`.
  - All existing v0/v1 tables and immutability triggers (`trg_audit_events_no_update`, etc.) preserved and verified active.
- **Immutable storage (`meta_engine/documents/storage.py`):** Content-addressed `sources/<project_id>/<owner>-<sha256[:16]>.<ext>`, atomic `.tmp` → `replace()`, SHA-256 verification on read, deduplication by `(project_id, report_id, sha256)`, version increment on new hashes, and orphan-file cleanup on DB failure.
