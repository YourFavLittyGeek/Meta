# Final Test Results

## Environment

Linux, Python 3.12.3, SQLite 3.45.1, expat 2.6.1. A new virtual environment from `requirements.lock.txt`: pytest 9.2.0, pydantic 2.14.4,
starlette 1.11.2, pypdf 7.4.2, pdfplumber 0.11.11, pypdfium2 5.16.0.

## Automated tests

| Run | Passed | Failed | Skipped |
| --- | --- | --- | --- |
| `df8069c`, full suite | 388 | 0 | 0 |
| Final code, full suite | **438** | 0 | 0 |
| Final code, `tests/test_p2_*.py` (part of the above) | 72 | 0 | 0 |

The reported baseline of 388 was reproduced. The difference is the 50 new tests.

Baseline command: `python -m pytest tests -q --tb=short -o addopts="" -p no:cacheprovider`

The final suite ran as four parallel processes with the same options, each given part of the files. The parts were checked to cover all
35 test files exactly once: 87 + 70 + 105 + 176 = 438. No warnings or errors.

A full pass shows less than it seems: all 388 tests also passed while every defect in this review was present.

## Upgrade and startup

A database was created with `main`'s code and opened with the final code: schema 1 to 2, integrity `ok`, no foreign-key errors, project
kept. The real server then answered `/` and `/api/projects` with 200. `main`'s code could still open the upgraded file.

## Real documents

- **Unseen set**: 12 open-access articles fetched for this review from Europe PMC (PLOS ONE, BMJ Open, eLife, BMC Medicine, Frontiers).
- **P0 corpus**: 20 articles, read from the P0.1 branch. The parser was developed on these.

"Lost" counts paragraphs, headings and cells that a separate script finds in the source but not in the parsed document. References are excluded.

| | Unseen, before | Unseen, after | P0 corpus, before | P0 corpus, after |
| --- | --- | --- | --- | --- |
| Lost blocks | 90 of 3387 | 16 of 3387 | 48 of 3465 | 1 of 3465 |
| Papers with a wrong author count | 3 of 12 | 0 of 12 | 1 of 20 | 0 of 20 |
| Sampled anchors not verified (up to 60 per paper) | 17 invalid | 0 | 123 invalid | 1 ambiguous |
| Author anchors not verified | 116 of 117 | 0 | nearly all | 0 |

The 16 remaining are the heading "Abstract", the boilerplate "Click here for additional data file", and one figure caption that is kept
under its own figure.

Against Europe PMC's own records for the unseen set: title, DOI, PMID, year and number of authors agree for 12 of 12.

Against the P0.1 reference set (10 articles, nine fields): six agree fully. Three have one more body section because text outside
sections is now kept. For PMC11809628 **the reference set itself is wrong**: it lists 12 authors and 29 references, which includes the
peer reviews; the paper has 6 and 26. The "independent" reference had the same error as the parser it was meant to check.

One table (PMC9753386, Table 3, first six data rows) was compared with the published PDF's text: sample sizes, cases, person-years, hazard ratios and
intervals agree.

PDF: two born-digital papers, see section D of `INDEPENDENT_AUDIT_REPORT.md`.

## What these results do not show

- The unseen set was looked at while the fixes were made, so it is no longer unseen. It is small, open access and English.
- Block, author and anchor checks measure structure, not scientific extraction. None exists to measure.
- Not tested: scanned PDF and OCR through the engine, Windows and macOS file behaviour, the packaged desktop app, live downloads
  through `security.py`, power loss during a write, files close to 15 MB, any use through DALIL's interface.
- No scientific domain expert has checked any output.
