# `meta_engine`

A 100% free, local-first, **PRISMA 2020-compliant** meta-analysis and systematic review engine written in Python.

## Features

1. **Protocol Setup (PICO + Rules):** Structured `PICO` definitions and coded inclusion/exclusion criteria (`I1`, `E1`, etc.) stored in local SQLite (WAL mode, foreign keys enabled).
2. **Multi-Database Query Generation (Always ON):** Generates syntax-valid Boolean search strings for **PubMed** (`[tiab]`/`[Mesh]`/`[dp]`), **OpenAlex**, **Scopus** (`TITLE-ABS-KEY`), **Web of Science** (`TS=`), and **Embase** (`:ti,ab,kw`/`/exp`).
3. **Default-ON Free APIs + Universal File Importer:**
   - **PubMed (NCBI E-utilities):** Rate-paced (3 req/s keyless; 10 req/s with free NCBI key), automatic recursive `[dp]` date-range splitting above the 9,999 `ESearch` cap.
   - **OpenAlex:** `abstract_inverted_index` reconstruction, cursor pagination, keyless preview mode warning, and `Retry-After` HTTP 429 handling.
   - **Scopus / WoS / Embase API Connectors:** OFF by default and strictly locked at runtime unless *both* `*_ENABLED=true` and a non-empty `*_API_KEY` are configured.
   - **File Importer (Always ON):** `.ris`, `.nbib`, `.csv`, and `.xlsx` exports normalized into `raw_records` with full `search_runs` provenance.
4. **Multi-Pass Deduplication:** Normalized DOI → normalized PMID → fuzzy title (`rapidfuzz.fuzz.ratio >= 92%`) + year ±1 + first author surname. Merges `sources`, backfills richer abstracts/IDs, and logs every record in `dedup_log`.
5. **High-Recall 3-State Title/Abstract Screening:**
   - Default free LLM backend: **Gemini API Free Tier** (`google-genai`; default `gemini-3.5-flash-lite` for screening, `gemini-4-hydrogen` for extraction).
   - Offline switch: local **Ollama** (`LLM_PROVIDER=ollama`).
   - Batches 10–15 abstracts per API call with strict Pydantic JSON validation and immediate SQLite checkpointing for clean resume after interruption.
   - Human-in-the-loop: AI decisions are proposals; human overrides always take precedence (`effective_decision = human_decision or ai_decision`) and survive AI re-runs.
6. **Full-Text PDF Parsing & Quote-Grounded Extraction:**
   - Pluggable adapter interface (`DoclingPDFParser` default via optional `[pdf]` extra; `GROBIDPDFParser` stub).
   - Dynamic runtime Pydantic models compiled from user-defined `ExtractionField` rows, storing `raw_value`, `source_quote`, `page_number`, `confidence`, and `verified_by_human`.
   - Full-text screening enforces mandatory exclusion reason (`rule_code`) per PRISMA 2020.
7. **PRISMA 2020 Reporting & Exports:**
   - Mathematically reconciled PRISMA 2020 flow counts (`JSON` + self-contained `SVG` diagram).
   - Tidy `.csv`/`.xlsx` dataset ready for R (`meta`/`metafor`) or Python.
   - 6-sheet **Provenance & Audit Workbook** (`PRISMA_Summary`, `Search_Log`, `Dedup_Log`, `Screening_Audit`, `Extraction_Audit`, `Analysis_Dataset`).

## Directory Structure

```text
meta_engine/
├── core/          # config.py, models.py, db.py (8 provenance tables in SQLite)
├── connectors/    # query_builder.py, pubmed.py, openalex.py, file_importer.py, gated/
├── pipeline/      # deduplicator.py, screener.py, pdf_parser.py, extractor.py
├── export/        # prisma.py, tabular.py
└── ui/            # app.py (5-tab Streamlit UI, decoupled from core logic)
tests/             # test_stage0.py .. test_stage5.py
data/              # Local SQLite DB, uploaded PDFs, exports (gitignored)
```

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Optional local table-aware PDF parsing:
pip install -e ".[pdf]"

# Configure environment (optional free GEMINI_API_KEY / OPENALEX_API_KEY / NCBI key)
cp .env.example .env

# Run Streamlit UI (5 tabs)
streamlit run meta_engine/ui/app.py

# Or use the headless CLI
meta-engine status
meta-engine project create --title "SGLT2i Review" --p "heart failure" --i "SGLT2i"
meta-engine queries --project-id <id>
meta-engine dedup --project-id <id>
meta-engine export --project-id <id> --out-dir data/exports
```

## Running Tests

```bash
pytest -v
```

All 45 unit and end-to-end tests across Stages 0–5 pass with mocked HTTP/LLM fixtures (no API keys required to run the test suite).

## Configuration & Connector Gating

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `gemini` | `gemini` (Free Tier) or `ollama` (offline) |
| `GEMINI_API_KEY` | empty | Google AI Studio Free Tier key |
| `GEMINI_SCREENING_MODEL` | `gemini-3.5-flash-lite` | Batched abstract screening model |
| `GEMINI_EXTRACTION_MODEL` | `gemini-4-hydrogen` | Full-text extraction model |
| `PUBMED_ENABLED` | `true` | NCBI E-utilities API (ON by default) |
| `PUBMED_API_KEY` | empty | Optional free NCBI key (3 → 10 req/s) |
| `OPENALEX_ENABLED` | `true` | OpenAlex API (ON by default) |
| `OPENALEX_API_KEY` | empty | Optional free key for full cursor pagination |
| `SCOPUS_ENABLED` / `SCOPUS_API_KEY` | `false` / empty | Locked unless both are set |
| `WOS_ENABLED` / `WOS_API_KEY` | `false` / empty | Locked unless both are set |
| `EMBASE_ENABLED` / `EMBASE_API_KEY` | `false` / empty | Locked unless both are set |