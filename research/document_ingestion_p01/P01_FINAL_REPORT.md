# DALIL P0.1 — Final Acceptance Report

## Branch & Scope
- **Repository:** `YourFavLittyGeek/Meta`
- **Starting P0 branch/commit:** `testing/document-ingestion-p0` (`f07baee2aafd128c4a8ab2f658a4c7b4406bd76e`)
- **P0.1 branch:** `testing/document-ingestion-p01` (isolated exclusively under `research/document_ingestion_p01/`)
- **`main` unchanged:** `6345ec2c53c6c64687c92e6601799bf35df2e5a6`
- **What changed:** Corrected corpus manifests/exclusions, JATS contributor classification, publication-type & 5-state completeness separation, verifiable XPath anchors, table grid coordinates, streaming XML depth guard, full-document `<!ENTITY>` scan, real fetcher redirect SSRF test, independent PLOS HTML/JATS pair check, 10-doc ground truth, and automated `unittest` suite.
- **What did NOT change:** Zero production application files, zero DB/migrations, zero dependencies installed, zero P0 artifacts overwritten.

## Summary Results
- **Eligible committed corpus:** **20** CC BY XML files (6 NC/ND excluded in `excluded_registry.json`, excluded from all denominators).
- **Parsed successfully:** **20 / 20** (`0` failed; `13` extraction-complete, `7` partial).
- **Authors extracted:** **189** total (`7/20` articles have >10 authors); **4** editors separated; **0** unclassified.
- **Publication types:** `6` abstract, `5` review, `4` correction, `2` study_protocol, `1` research_article, `1` erratum, `1` retraction.
- **Ground truth (`n=10`):** title `10/10`, author_count `10/10`, editor_count `10/10`, body_sections `10/10`, tables `10/10`, figures `10/10`, references `10/10`, funding `10/10`, COI `8/10`.
- **Evidence anchors:** **6 / 6** representative anchors resolved and verified against raw `PMC11701459.xml` bytes.
- **Security & reliability:** **13 / 13** passed; **6 / 6** `unittest` acceptance tests passed.
- **Independent HTML/JATS pairs:** **1 / 5** genuine pair fetched (`PMC13885525` PLOS One: title/DOI/author-count exact match; HTML table/figure count `0` vs JATS `3`/`2`). **4 / 5** PMC web URLs blocked by reCAPTCHA.

## Acceptance Criteria Table

| Requirement | Status | Evidence / Reason |
| --- | --- | --- |
| Corpus reproducibility | **PASS** | 20/20 files exist and match SHA-256 (`eligible_manifest.json`) |
| Licensing | **PASS** | Actual CC BY version recorded; 6 NC/ND strictly excluded (`excluded_registry.json`) |
| Author extraction | **PASS** | 189 authors, 4 editors separated, 0 silent drops; regression tests pass |
| Publication classification | **PASS** | All 20 classified with raw `article-type` + evidence |
| Completeness | **PASS** | 5 separate status fields; title-only/empty never marked complete |
| Benchmark | **PASS** | Exactly 20 eligible files; R-7 percentiles; aggregate mem labeled separately |
| Cross-format validation | **PARTIAL / BOUNDED** | 1 real independent pair (`PMC13885525`); 4 PMC URLs blocked by reCAPTCHA; no circular synthetic HTML claimed as independent |
| Evidence anchors | **PASS** | 6/6 resolved by `verify_anchor()` against original bytes; mismatch returns `verified=False` |
| Security | **PASS** | Real `_fetch_html_pair` redirect SSRF, streaming depth abort, full-doc `<!ENTITY>` tested |
| Ground truth | **PASS** | Separate `ground_truth_10.json`; COI `8/10` discrepancy reported honestly |
| Isolation | **PASS** | Only `research/document_ingestion_p01/` created; no production files touched |

## Final Decision

# **CONDITIONAL GO**

**What can proceed:** Planning the next bounded DALIL ingestion phase around **JATS XML via Europe PMC API** as primary structured source, with separate `parse_status`/`structural_completeness`/`publication_type`/`extraction_completeness`/`human_verification_status`, deliberate contributor classification, streaming XML guards, and `source_documents` hashing.
**Remaining noncritical limitations (explicitly bounded):**
1. Only **1** independent live HTML/JATS pair obtained (4 PMC web pages gated by reCAPTCHA); publisher HTML table/figure parsing needs a dedicated multi-publisher fixture set before HTML becomes a production parser.
2. COI title-matching scored `8/10` on the ground-truth set; non-standard headings should be flagged/reviewed rather than assumed absent.
3. No production code, schema, dependency, or UI changes are authorized by this report.
