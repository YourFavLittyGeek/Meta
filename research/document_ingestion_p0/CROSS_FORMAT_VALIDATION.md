# DALIL P0 — Cross-Format Validation

**Evidence Type:** **DERIVED HTML FIXTURES** built from 10 real OA JATS XML articles (NOT live publisher-scraped HTML; paired publisher HTML and PDFs were not downloaded in this phase).

## Measured Disagreement Check (`n=10`)

| Metric | Result |
| --- | --- |
| Articles compared (JATS XML vs. derived lossless HTML) | `10` |
| Exact author-count match (JATS vs. lossless HTML) | **`10 / 10`** |
| Articles losing authors under Defuddle's 10-author cap (`slice(0, 10)`) | **`1 / 10`** |
| COI & funding retained when marked `.disclosure` / `hidden` (lossless HTML) | **`100%`** (with explicit retention warnings) |

## Untested Cross-Format Comparisons (Required Before P2/P3 Production)

1. **Real JATS XML vs. Live Publisher HTML** (same DOI/version) — needed to verify publisher DOM differences, MathJax/KaTeX rendering, and lazy-loaded tables.
2. **Real JATS XML vs. Publisher PDF** (same DOI/version) — needed to catch version drift (author-accepted manuscript vs. Version of Record, errata, missing figures/supplements).
3. **Publisher HTML vs. PDF** — needed to quantify table-cell and numerical accuracy differences across `PyPDFParser`, `DoclingPDFParser`, and lossless HTML.

## Version-Control Policy Recommended

Do **not** assume two formats of the same DOI are identical. Every `source_documents` record must store `source_version`, `pub_date`, `source_url`, `format`, and `sha256` independently.
