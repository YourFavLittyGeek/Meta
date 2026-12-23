# DALIL P2 — Final Regression Results

- **Repository:** `YourFavLittyGeek/Meta`
- **Branch:** `implementation/document-intelligence-p2`
- **Baseline commit:** `3f01608c3c9bfee48ece3d3f7ba9d102ebb640f2`
- **Date:** 2026-12-23
- **Environment:** Isolated virtual environment `scratch/dalil_test_venv` (Linux, Python `3.12.16`, `pytest 9.2.0`, `pluggy 1.7.0`, `anyio 4.16.0`)

## Targeted P2 Suite

Command:

```bash
"$VENV/bin/pytest" tests/test_p2_document_intelligence.py tests/test_p2_security_transactions_recovery.py tests/test_p2_final_security_corrections.py -v
```

Result:

- **22 passed in 1.75s** (`0` failed, `0` errors, `0` skipped, exit code `0`).
- Covers:
  - `tests/test_p2_document_intelligence.py` (8 tests)
  - `tests/test_p2_security_transactions_recovery.py` (5 tests)
  - `tests/test_p2_final_security_corrections.py` (9 new tests for storage-root symlink rejection and duplicate-source integrity verification)

## Full DALIL Regression Suite

Command:

```bash
VENV="/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/1f353424-2f1a-4943-b372-f64e8d0aeb64/scratch/dalil_test_venv" && "$VENV/bin/pytest" tests/ --tb=short -q
```

Result:

- **Collected:** `388` items (`379` prior baseline + `9` new P2 final security correction tests)
- **Passed:** `388`
- **Failed:** `0`
- **Errors:** `0`
- **Skipped:** `0`
- **Duration:** `74.62s (0:01:14)`
- **Exit code:** `0`

## Output Summary

```text
tests/test_cli.py .                                                      [  0%]
tests/test_p2_document_intelligence.py ........                          [  2%]
tests/test_p2_final_security_corrections.py .........                    [  4%]
tests/test_p2_security_transactions_recovery.py .....                    [  5%]
tests/test_phase10_single_arm.py .............                           [  9%]
tests/test_phase11_fulltext_dataset.py ........                          [ 11%]
tests/test_phase12_web.py ..................                             [ 15%]
tests/test_phase13_web_start.py ...........                              [ 18%]
tests/test_phase14_assistant.py .......                                  [ 20%]
tests/test_phase15_metafor.py .......................................... [ 31%]
..............................                                           [ 39%]
tests/test_phase16_appraisal.py ..........                               [ 41%]
tests/test_phase17_desktop.py ...............                            [ 45%]
tests/test_phase18_autopilot.py .........                                [ 47%]
tests/test_phase19_trust.py ...............                              [ 51%]
tests/test_phase1_db.py ...............                                  [ 55%]
tests/test_phase20_today.py ......                                       [ 57%]
tests/test_phase21_network.py ........                                   [ 59%]
tests/test_phase22_planner.py ...................                        [ 64%]
tests/test_phase23_citations.py .....                                    [ 65%]
tests/test_phase24_extraction.py ......................                  [ 71%]
tests/test_phase2_screening.py ................                          [ 75%]
tests/test_phase3_prisma.py .......                                      [ 77%]
tests/test_phase4_pdf_extraction.py ..............                       [ 80%]
tests/test_phase5_search_dedup.py .........                              [ 82%]
tests/test_phase6_gui_cli.py ...                                         [ 83%]
tests/test_phase7_meta_analysis.py ......                                [ 85%]
tests/test_phase8_release.py ...                                         [ 86%]
tests/test_phase9_review_flow.py .........                               [ 88%]
tests/test_stage0.py ..................                                  [ 93%]
tests/test_stage1.py .........                                           [ 95%]
tests/test_stage2.py ......                                              [ 96%]
tests/test_stage3.py ......                                              [ 98%]
tests/test_stage4.py ....                                                [ 99%]
tests/test_stage5.py ..                                                  [100%]

======================== 388 passed in 74.62s (0:01:14) ========================
```

## Notes

- No tests were skipped, weakened, or modified to pass.
- No unrelated production code or earlier reports were altered.
