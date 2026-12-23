# Scientific Capability Matrix

Applies to JATS/XML through the Python API. **None of it is available in DALIL's interface.** For PDF only the page text is preserved.

| Domain | Status | What that means |
| --- | --- | --- |
| Study identity | Supported | Title, DOI, PMID, authors, year, journal. Agreed with Europe PMC for 12 of 12 papers |
| Publication type | Partial | From the article type and title words |
| Study design | Preserved, not extracted | An RCT and a cohort study are both `research_article` |
| Population, eligibility, setting | Preserved, not extracted | In sections and tables |
| Intervention and comparator | Preserved, not extracted | Table columns are not linked to study arms |
| Sample sizes and denominators | Preserved, not extracted | Randomized, analyzed and followed-up are not told apart |
| Outcomes, primary or secondary | Preserved, not extracted | |
| Timepoints | Preserved, not extracted | |
| Means, SDs, counts, effect estimates | Preserved, not extracted | Exact cell text with row, column, merged cells and header; not parsed as numbers |
| Confidence intervals, SE, p-values | Preserved, not extracted | |
| Adverse events | Preserved, not extracted | |
| Missing data, attrition | Preserved, not extracted | |
| Provenance, XML | Supported | Element and cell anchors checked against the original bytes |
| Provenance, PDF | Partial | Page only, against extracted text |
| Funding, conflicts, ethics | Partial | Text collected by heading and markup; what is missed appears in `not_located`. Recall not measured |
| Figures | Partial | Label, caption and file name; no image content |
| Supplementary files | Partial | Links listed, not downloaded or parsed |
| Corrections, retractions | Partial | Type and links; "RETRACTED:" titles do not change the type |
| Scanned PDF, OCR | Not validated | Existing DALIL code, only flagged here |
| HTML | Not implemented | |
| Human verification | Partial | One status per document, not per value; people only |

## Reading this correctly

The engine reads structure. It does not understand a study. `complete` and `verified` describe parsing and location, never scientific correctness.

DALIL's AI extraction in `pipeline/extractor.py` already covers many "not extracted" rows from PDFs. The engine's real opportunity is to give
it cleaner input and exact anchors. That connection does not exist and its benefit has not been measured.
