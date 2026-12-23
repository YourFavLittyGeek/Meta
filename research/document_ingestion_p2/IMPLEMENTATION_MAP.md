# DALIL P2 — Implementation Map

| Category | Component / File | Role in P2 |
| --- | --- | --- |
| **Modified (minimal additive)** | `meta_engine/core/migrations.py` | Bumped `LATEST_SCHEMA_VERSION = 2`; added `_apply_v2_document_intelligence()` |
| **New production package** | `meta_engine/documents/__init__.py` | Public API exports |
| **New production package** | `meta_engine/documents/models.py` | Pydantic v2 canonical scientific document & anchor models |
| **New production package** | `meta_engine/documents/storage.py` | Immutable content-addressed `source_documents` persistence |
| **New production package** | `meta_engine/documents/security.py` | DNS-rebinding-safe SSRF fetcher with IP pinning & TLS SNI |
| **New production package** | `meta_engine/documents/jats.py` | Production JATS/XML parser with streaming depth & entity guards |
| **New production package** | `meta_engine/documents/anchors.py` | Format-aware `resolve_anchor()` (`verified`/`unverified`/`ambiguous`/`invalid`/`unavailable`) |
| **New production package** | `meta_engine/documents/pdf_adapter.py` | Backward-compatible `pdf_to_canonical()` adapter |
| **New production package** | `meta_engine/documents/service.py` | Integration service (`ingest_jats_document`, `get_canonical_document`, `verify_stored_anchor`, `record_human_verification_status`) |
| **New acceptance tests** | `tests/test_p2_document_intelligence.py` | Executable verification of all 6 P2 test categories |
| **Reused unchanged** | `meta_engine/pipeline/{pdf_parser.py, ocr.py, tables.py, extractor.py, checks.py, results.py, deduplicator.py}`, `meta_engine/analysis/`, `meta_engine/connectors/`, `meta_engine/core/{models.py, db.py, normalize.py}` | Zero breaking changes |
