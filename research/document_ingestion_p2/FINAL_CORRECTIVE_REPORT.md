# DALIL P2 — Final Corrective Report

- **Branch:** `implementation/document-intelligence-p2`
- **P2 Baseline before corrective pass:** `d84560cb13397da7811e840683902932d1f3eed4`
- **`main` unchanged:** `6345ec2c53c6c64687c92e6601799bf35df2e5a6`
- **P0 / P0.1 / P1 unchanged:** `f07baee2aafd128c4a8ab2f658a4c7b4406bd76e`, `9e0074cba98c13c8897b2cdb8386eb4137c57ddf`, `cc53f8f245c10fb1020d8f9e1ec3729c13e28e69`

## Corrective Changes Applied
1. **Correction A — Filesystem path confinement (`meta_engine/documents/storage.py`):** Added `PathConfinementError`, `validate_storage_identifier()`, `resolve_confined_path()`, symlink rejection on every segment, `O_NOFOLLOW` leaf opens, `0o600` atomic temp writes with `fsync`, and fail-closed `read_source_bytes()`.
2. **Correction B — Transaction ownership (`storage.py`, `service.py`):** Removed all internal `conn.commit()` and bare `conn.rollback()` calls; reusable functions use uniquely named SQLite `SAVEPOINT`s so callers own the outer transaction.
3. **Correction C — Partial-ingestion recovery (`models.py`, `service.py`):** Added `IngestionLifecycleState` (`registered` → `processing` → `complete` | `partial` | `failed`) tracked on `extraction_runs.status`, sanitized error summaries (`TypeName: msg[:240]`), savepoint-isolated canonical insertion, and safe idempotent retries preserving prior successful versions.
4. **Correction D — Full DALIL regression suite:** Ran inside isolated scratch venv (`379 passed, 0 failed, 0 skipped` in `74.91s`).
5. **Exports & targeted tests:** Updated `meta_engine/documents/__init__.py` and added `tests/test_p2_security_transactions_recovery.py`.

*Original `P2_IMPLEMENTATION_REPORT.md` is preserved untouched as historical documentation.*
