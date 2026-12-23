# DALIL P2 — Filesystem Security Tests

Implemented in `meta_engine/documents/storage.py`:
- `validate_storage_identifier()`: strictly rejects `None`, empty/whitespace, null bytes, `/`, `\`, `..`, Windows drive prefixes (`C:`), URL-encoded traversal (`%2e`, `%2f`, `%5c`), leading `.`/`-`, and disallowed characters (`PathConfinementError`). Never silently sanitizes.
- `resolve_confined_path()`: rejects absolute Unix/Windows/UNC paths, null bytes, backslashes, encoded sequences, checks **every** path component for symlinks (`is_symlink()`), and enforces `resolved.is_relative_to(root_resolved)`.
- Leaf I/O uses `os.O_NOFOLLOW` where supported (`_safe_read_file`, `_safe_write_atomic` with `0o600` + `fsync` + `os.replace`). *Note:* POSIX `O_NOFOLLOW` hardens the final path component against symlink races, not arbitrary concurrent parent-directory swaps.
- `read_source_bytes()` requires DB-stored `relative_path` to begin with `sources/` and re-verifies confinement + SHA-256 on every read.

**Executable tests (`tests/test_p2_security_transactions_recovery.py`):**
- `test_malicious_identifiers_rejected_explicitly`: **PASS** (19 invalid IDs rejected + valid ID accepted)
- `test_resolve_confined_path_rejects_traversal_and_symlinks`: **PASS** (11 bad paths + symlink pointing outside root rejected)
- `test_tampered_db_path_and_write_escape_blocked`: **PASS** (tampered DB `../outside.txt`, write escape `../evil`, and symlink under `sources/proj_1/` all rejected)
