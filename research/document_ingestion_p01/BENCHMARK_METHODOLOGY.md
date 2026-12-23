# P0.1 — Benchmark Methodology & Reproducible Execution

- **Execution command (from repo root):**
  ```bash
  python3 -m unittest discover -s research/document_ingestion_p01/tests -v
  python3 research/document_ingestion_p01/scripts/run_p01.py
  ```
- **Inputs:** Exactly the **20** committed CC BY XML files in `corpus/eligible_manifest.json` (verified by SHA-256).
- **Percentile method:** Linear interpolation R-7 (`_percentile_linear()` in `scripts/run_p01.py`).
- **Memory metric:** Reported explicitly as `suite_aggregate_peak_python_mem_mb` (`5.68 MB` across the full 20-doc run via `tracemalloc`), never misrepresented as per-document memory.
- **Key timings (`n=20`, Python 3.12.16):** median `6.393 ms`, p95 (R-7) `136.813 ms`, max `302.784 ms`.
- **Output:** Deterministic JSON written to `results/BENCHMARK_RESULTS.json` (`sort_keys=True`).
- Historical P0 `26`-document results remain unmodified in `research/document_ingestion_p0/results/BENCHMARK_RESULTS.json`.
