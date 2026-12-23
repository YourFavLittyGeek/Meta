# DALIL P0 — Executive Report (Scientific Document Ingestion Validation Gate)

## 1. Repository & Branch Isolation State

- **Starting branch:** `main` (clean working tree)
- **Starting HEAD commit:** `6345ec2c53c6c64687c92e6601799bf35df2e5a6` (`Merge DALIL 1.5 into main [skip ci]`)
- **Testing branch:** `testing/document-ingestion-p0` (branched directly from `6345ec2c53c6c64687c92e6601799bf35df2e5a6`)
- **Commits / Pushes / Merges:** **None** (per strict instructions).
- **Production files modified:** **None.** All work is isolated under `research/document_ingestion_p0/`.

## 2. Exact Scope of Work & Files Created

All created strictly inside `research/document_ingestion_p0/`:
- `scripts/fetch_oa_corpus.py` — Europe PMC OA JATS XML fetcher (allowlisted host, size cap, rate pacing)
- `scripts/run_p0_benchmarks.py` — offline benchmark, derived cross-format check, and security suite
- `prototypes/canonical_model.py` — DALIL-native `CanonicalDocument`, `EvidenceAnchor`, `ValueState`
- `prototypes/jats_parser.py` — stdlib `xml.etree.ElementTree` JATS XML parser with security guards
- `prototypes/html_parser.py` — stdlib `html.parser` lossless HTML parser retaining hidden/disclosure nodes
- `corpus/jats/*.xml` (26 real OA JATS XML files) & `corpus/manifest.json`
- `results/BENCHMARK_RESULTS.json`
- Deliverable reports: `P0_EXECUTIVE_REPORT.md`, `CORPUS_AND_GROUND_TRUTH.md`, `PARSER_COMPARISON.md`, `SCIENTIFIC_INTEGRITY_RESULTS.md`, `CROSS_FORMAT_VALIDATION.md`, `SECURITY_TEST_RESULTS.md`, `CANONICAL_DOCUMENT_MODEL.md`, `ARCHITECTURE_RECOMMENDATION.md`

**Dependencies installed into DALIL:** **None.** All executed experiments used **Python 3.12.16 stdlib only**. Defuddle `0.19.13` was inspected from source in scratch (no `npm install`, no production integration).

## 3. Summary of Actual Measured Results

- **Real OA JATS XML Corpus:** **26 articles** across **21 distinct journals** (median **3.895 ms**, p95 **82.454 ms**, max **209.817 ms**, peak Python memory **2.93 MB**).
- **Parse reliability:** **0/26 failed, 0/26 partial, 0/26 empty output**.
- **Scientific elements observed in real XML:** `3/26` with >10 authors, `11/26` with tables (`4/26` merged cells), `11/26` with figures, `1/26` with display equations, `17/26` with references, `8/26` with funding, `6/26` with COI, `4/26` with ethics, `5/26` with supplements.
- **Derived Cross-Format Check (`n=10`):** Lossless HTML matched JATS author counts **10/10** and retained hidden/disclosure sections; simulated Defuddle 10-author cap lost authors on **1/10** real articles.
- **Security & Reliability Suite:** **11/11 passed** (XXE/ENTITY blocking, depth cap, 15 MB size caps, malformed XML/HTML handling, empty XML partial flag, dangerous tag stripping, hidden content retention, SSRF URL guard, corrupt PDF header rejection).

## 4. Known Limitations & Unresolved Risks

1. **Human-verified ground truth not yet created:** We did not manually verify every cell/value of the 26 articles, so real-world precision/recall with CIs is **not yet established**.
2. **Untested in this container:** Live `PyPDFParser`, `DoclingPDFParser`, `RapidOCR`, `Defuddle` CLI, `beautifulsoup4`/`lxml`/`trafilatura`, and live publisher HTML/PDF pairs (per strict rule not to install dependencies into DALIL's main env).
3. **Stub/partial XML deposits:** Several Europe PMC XML files (4–14 KB) lack `<ref-list>`, and newly deposited PMCIDs returned `HTTP 500` on `fullTextXML`.
4. **Disclosure classification recall:** Heading/type-based matching for ethics/COI/funding missed nested/non-standard headings.

## 5. Final Decision Gate

# **CONDITIONAL PASS**

**Rationale:** The architectural direction (**JATS XML first → lossless Python-native HTML → existing PDF/OCR pipeline → linked supplements**, backed by a unified `EvidenceAnchor` model and immutable `source_documents` storage) is **strongly supported** by real OA JATS XML parsing performance, 11/11 security passes, and source-verified defects in Defuddle (silent removal heuristics, 10-author truncation, default `useAsync: true` network fallback, Node.js packaging mismatch).

However, **before authorizing production implementation**, close these **explicit P0→P1 gaps** in an isolated test environment:
1. Build a **human-verified ground-truth subset** (e.g., 10–15 paired JATS + HTML + PDF articles including scanned PDFs and zero-event/CI outcomes) to measure true extraction precision/recall.
2. Run **live side-by-side comparisons** of `PyPDFParser`, `DoclingPDFParser`, `RapidOCR`, and `Defuddle (useAsync: false, debug: true)` in isolated virtualenvs.
3. Define **stub-XML fallback detection** rules (handling metadata-only XML and transient Europe PMC HTTP 500s).

*Per P0 governance, this report does NOT authorize production code, database schema, dependency, packaging, or UI changes.*
