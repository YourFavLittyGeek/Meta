# DALIL P2 — Duplicate Source Integrity Tests

**Defect:** `register_source_document()` previously returned an existing DB row immediately on `(project_id, report_id, sha256)` match without verifying the underlying file on disk.

**Correction (`meta_engine/documents/storage.py`):** Added `SourceIntegrityError` and `_verify_or_restore_existing()`:
1. Compares DB `sha256` and `byte_size` against incoming bytes.
2. Validates `sources/` prefix, storage root, and path confinement (rejecting symlinks and escapes).
3. If the file **exists**: verifies regular file type, `byte_size`, and `sha256` via `_safe_read_file()` (`O_NOFOLLOW`). Fails explicitly with `SourceIntegrityError` on mismatch (never overwrites corrupted evidence).
4. If the file is **missing**: safely restores atomically (`0o600` + `fsync` + `os.replace()`) from verified incoming bytes and re-reads/re-verifies `byte_size` and `sha256`.

## Test Results (`tests/test_p2_final_security_corrections.py`)
- `test_duplicate_valid_file_returns_existing_idempotently`: **PASS**
- `test_duplicate_missing_file_safely_restores_and_verifies`: **PASS**
- `test_duplicate_corrupted_file_fails_explicitly`: **PASS** (both wrong-hash same-size and wrong-size tested; corrupted disk bytes preserved)
- `test_duplicate_tampered_db_path_and_byte_size_rejected`: **PASS**
- `test_duplicate_recovery_preserves_caller_transaction_and_prior_versions`: **PASS**
