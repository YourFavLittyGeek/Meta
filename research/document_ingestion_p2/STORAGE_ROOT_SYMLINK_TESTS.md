# DALIL P2 — Storage-Root Symlink Rejection Tests

**Defect:** `resolve_confined_path()` previously called `storage_root.resolve()` before validating `storage_root`, allowing a symlinked `sources/` directory to become the trusted root.

**Correction (`meta_engine/documents/storage.py`):** Added `validate_storage_root(storage_root, *, expected_parent=None, create=False)` and enforced it in `resolve_confined_path()`, `write_immutable_source()`, `_verify_or_restore_existing()`, and `read_source_bytes()`. Rejects symlinked roots, dangling symlinks, non-directories, symlinked `expected_parent`, and roots escaping `expected_parent` (re-validating after creation).

## Test Results (`tests/test_p2_final_security_corrections.py`)
- `test_normal_storage_root_works_and_verifies`: **PASS**
- `test_symlinked_storage_root_rejected_on_write_and_read`: **PASS** (verified zero files created outside root)
- `test_dangling_and_nondir_storage_root_rejected`: **PASS**
- `test_replacing_existing_root_with_symlink_blocks_read_and_write`: **PASS**

*Residual limitation:* POSIX `O_NOFOLLOW` protects only the leaf component against symlink races, not arbitrary concurrent parent-directory swaps.
