# P0.1 — Corpus and Licensing

Two strictly separated registries replace P0's mixed 26-record manifest:

1. **`corpus/eligible_manifest.json` (`n=20`):** Only the 20 committed `CC BY` XML files under `research/document_ingestion_p0/corpus/jats/`. Every entry records verified `sha256`, `byte_size`, `licence`, `licence_version`, `pmcid`, `pmid`, `doi`, `pub_year`, `source_url`, `repo_relative_path`, and `retrieved_at_utc`.
2. **`corpus/excluded_registry.json` (`n=6`):** Historical metadata for the 6 `CC BY-NC` / `CC BY-NC-ND` documents (`PMC11608469`, `PMC11625435`, `PMC13770952`, `PMC13855339`, `PMC13871218`, `PMC13876743`). Marked `available_in_repo: false`; excluded from all benchmark denominators and automated tests fail if any enters the benchmark.

Automated checks in `scripts/run_p01.py` (`verify_corpus_integrity()`) and `tests/test_p01_acceptance.py` abort on missing paths, SHA-256 mismatch, excluded IDs, or count mismatches. Historical P0 results remain untouched under `research/document_ingestion_p0/`.
