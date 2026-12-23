# DALIL P0 — Scientific Integrity Results

**Evidence Source:** [BENCHMARK_RESULTS.json](results/BENCHMARK_RESULTS.json) (26 real OA JATS XML articles + 10 derived HTML fixtures + 11 security/fault-injection tests).

## Measured Findings

| Check | JATS XML Prototype (`n=26` real OA) | Lossless HTML Prototype (`n=10` derived) | Defuddle Risk (Source-Verified) |
| --- | --- | --- | --- |
| Author completeness (>10 authors) | **No truncation** (3/26 have >10 authors) | **10/10 exact match** to JATS | **Truncates at 10** (`src/metadata.ts:135-137, 196-198`); 1/10 real articles loses authors |
| Merged table cells (`rowspan`/`colspan`) | **Preserved** (4/26 real articles) | Preserved as cell attrs | Preserved as inert HTML (`src/markdown.ts:328-337`) |
| Funding & COI retention | 8/26 funding, 6/26 COI extracted | **Retained** even when `hidden` or `.disclosure` | **High drop risk:** `'disclosure'` in `PARTIAL_SELECTORS` (`src/constants.ts:527`); `hidden.ts` removes collapsed nodes |
| Supplementary links | 5/26 kept separately (`SupplementLink`) | Retained inside `display:none` containers | High drop risk if inside hidden/accordion DOM |
| Empty / silent failure rate | **0/26 failed, 0/26 partial, 0/26 empty** | 0/10 failed (warnings emitted for retained hidden tags) | Retries only when `wordCount < 200` (`src/defuddle.ts:113-185`) |
| Evidence-anchor traceability | XPath + `element_id` + `table_row`/`table_col` | `dom_path` + `char_start`/`char_end` | None (flat HTML/MD output) |

## Explicit Gaps & Caveats

1. **Precision/Recall against human ground truth:** **NOT YET MEASURED.** Because human-verified ground truth was not manually curated for the 26 real OA articles in this session, clinical precision/recall and confidence intervals for numerical outcomes, zero-event studies, CIs, denominators, and units remain **untested** on real data.
2. **Ethics & COI recall risk in JATS prototype:** Only 4/26 real articles triggered our prototype's `_ETHICS_RE` title heuristic, and 6/26 triggered COI detection. Many real papers place ethics/COI inside nested `<notes>`, `<ack>`, or subsections titled "Declarations" or "Institutional Review Board Statement" — meaning **heading-based heuristics alone miss valid statements** unless full-text `<notes>`/`<fn>` preservation is kept intact.
3. **Never infer missing values:** Explicit `ValueState` (`PRESENT`, `MISSING`, `NOT_REPORTED`, `NOT_APPLICABLE`) is enforced in the canonical model prototype so missing content never becomes zero or negative evidence.
