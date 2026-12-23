# DALIL P2 — Transaction Ownership and Partial-Ingestion Recovery Report

## Transaction Ownership Model
- `register_source_document()`, `ingest_jats_document()`, and `record_human_verification_status()` **NEVER call `conn.commit()` or bare `conn.rollback()`**.
- Every reusable function wraps its writes in a uniquely named SQLite `SAVEPOINT` (`sp_src_*`, `sp_ing_*`, `sp_can_*`, `sp_ver_*`).
- **Callers own the outer transaction boundary**, so unrelated pending caller work is neither prematurely committed nor wiped out on failure, and nested calls compose predictably.

## Ingestion Lifecycle (`extraction_runs.status`)
Implemented using `IngestionLifecycleState`:
`registered` → `processing` → (`complete` | `partial` | `failed`)
- Source registration + run record happen inside `sp_ing_*`.
- Parse + `canonical_documents` insertion + run completion happen inside `sp_can_*`.
- On parse/canonical failure, `sp_can_*` rolls back, the run is updated to `failed` with a sanitized truncated error (`TypeName: msg[:240]`), prior successful `canonical_documents` remain untouched, and retries reuse the existing `source_documents` row without duplication.

## Executable Tests (`tests/test_p2_security_transactions_recovery.py`)
- `test_caller_owned_commit_and_rollback`: **PASS** (outer rollback reverts both caller + ingested rows; failed call preserves unrelated caller pending work)
- `test_failure_boundaries_retry_and_version_preservation`: **PASS** (DB-fail orphan cleanup, v1 complete, duplicate idempotency, v2 parse failure leaves v1 intact & marks run `failed`, v2 retry succeeds reusing v2 source)
