# DALIL P2 — Full Regression Suite Results

**Environment:** Isolated temporary virtual environment (`scratch/dalil_test_venv`, Python `3.12.16`, `pytest 9.2.0`, `meta-engine 1.5.0`, `pydantic 2.14.4`, `pypdf 7.4.2`, `pdfplumber 0.11.11`, `rapidocr 3.10.1`, `httpx 0.29.0`, `onnxruntime 1.32.0`, `pandas 3.1.2`, `numpy 2.5.5`). No global packages or application dependencies were modified.

**Command:**
```bash
"$VENV/bin/pytest" tests/ --tb=short -q
```

**Result:**
```text
379 passed in 74.91s (0:01:14)
```
- **Total collected:** `379`
- **Passed:** `379`
- **Failed:** `0`
- **Errors:** `0`
- **Skipped:** `0`

Includes all pre-existing DALIL suites (`test_cli`, `test_phase1_db` through `test_phase24_extraction`, `test_stage0` through `test_stage5`) **plus** `tests/test_p2_document_intelligence.py` (`8`) and `tests/test_p2_security_transactions_recovery.py` (`5`).
