# Fixes Made After the Research

Approved by the owner on 2026-12-23. The other documents describe v1.8.0, **before** these changes. No database or screen layout was changed.

| Fix | What changed | Limit |
| --- | --- | --- |
| Number in quote | `validate_extracted_cell` returns "flagged" when a number is not in its quote. The review screen uses the same check | A warning, not a refusal: papers write numbers as words, and a person may confirm them. The flag is returned, not stored in the database |
| Low `±` | `72 ± 8` stays together when the sign is drawn lower | Only `±` |
| First column | A long table title no longer hides the space between label and first number | |
| Ollama's cloud off | DALIL starts Ollama with `OLLAMA_NO_CLOUD=1` | Does not apply to an Ollama that was started by the user. Not tried with a running Ollama |
| Exact model saved | The digest from Ollama goes into `extraction_runs.model_version` | Only for Ollama. Older results stay empty |

Tests: 424 passed, 1 skipped (before: 410 and 1). New tests: `tests/test_phase29_checks.py`.

## Effect of the two table fixes

The second set was collected afterwards: 27 other trials, not used to find the faults.

| Numeric cells correct | Before | After | Papers better / worse |
| --- | --- | --- | --- |
| First 19 papers (faults were found here) | 62.0% | 66.8% | 5 / 1 (by one cell) |
| **27 new papers** | **69.7%** | **70.1%** | **2 / 0** |

**The two faults are rare.** The fixes help the papers that have them, but they do not solve table reading in general. The case for XML and
Docling remains. Docling was not run on the new papers.

## The two Macs

| Chip | Memory that Apple offers | Memory speed |
| --- | --- | --- |
| M3 Pro | 18 or 36 GB | 150 GB/s |
| M4 Pro | 24, 48 or 64 GB | 273 GB/s |

Neither is listed with 32 GB (support.apple.com/en-us/117736, 121553, 121554, 121555).

| Real memory | Model to test |
| --- | --- |
| 18 GB | `gemma4:e4b-it-qat` (6.2 GB) |
| 24 GB | `gemma4:12b-it-qat` (7.2 GB) |
| 36 GB or more | `gemma4:26b-a4b-it-qat` (15.6 GB) |

With the same model, the M4 Pro can write up to 1.8 times as fast as the M3 Pro (calculated from memory speed, not measured).
