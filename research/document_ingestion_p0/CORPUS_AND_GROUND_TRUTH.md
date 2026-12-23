# DALIL P0 — Corpus and Ground Truth

**Actual Corpus Size:** **26 real open-access JATS XML articles** across **21 distinct journals** (target was 30–50; stopped at 26 after Europe PMC returned HTTP 500 on several newly deposited PMCIDs — a real-world finding documented below).
**Manifest:** [manifest.json](corpus/manifest.json) (every entry records `pmcid`, `pmid`, `doi`, `journal`, `pub_year`, `source_url`, `local_path`, `format`, `sha256`, and `byte_size`).

## Real OA Corpus Coverage (Measured)

| Structural Feature | Articles Present | Denominator | Share |
| --- | ---: | ---: | ---: |
| `> 10` authors | 3 | 26 | 11.5% |
| Tables (`<table-wrap>`) | 11 | 26 | 42.3% |
| Merged-cell tables (`rowspan`/`colspan`) | 4 | 26 | 15.4% |
| Figures (`<fig>`) | 11 | 26 | 42.3% |
| Display equations (`<disp-formula>`) | 1 | 26 | 3.8% |
| References (`<ref-list>/ref`) | 17 | 26 | 65.4% |
| Funding statements | 8 | 26 | 30.8% |
| COI / disclosure statements | 6 | 26 | 23.1% |
| Ethics statements (detected by prototype) | 4 | 26 | 15.4% |
| Supplementary materials | 5 | 26 | 19.2% |

## Ground-Truth & Labelling Limitation (Explicit)

- **Not human-verified yet:** Automated XML extraction of 26 real articles does **not** constitute human-verified ground truth. Per P0 rules, none of these 26 articles are labelled "clinically validated" solely because parsing succeeded.
- **Partial/stub XML discovery:** Roughly 9 of the 26 Europe PMC XML files (4–14 KB) lack `<ref-list>`, reflecting metadata-only, editorial, or truncated deposits. Future P1/P2 ingestion MUST detect stub XML (`<body>` missing or `<ref-list>` empty when references exist) and fall back to PDF/HTML.
- **Missing real-world formats in this sandbox:** Live publisher HTML behind bot checks/paywalls, real scanned PDFs, and paired PDFs of the same 26 articles were **not** downloaded or manually annotated in this phase.
- **Journals represented (21 distinct, sample):** *Alzheimer's & Dementia*, *Brain Sciences*, *Cureus*, *Current Obesity Reports*, *Depression and Anxiety*, *European Heart Journal. Digital Health*, *F1000Research*, *Frontiers in Human Neuroscience*, *Frontiers in Rehabilitation Sciences*, *Health Science Reports*, *JMIR Medical Education*, *JMIR Research Protocols*, *JMIR mHealth and uHealth*, *Journal of Pain Research*, *Journal of Rhinology* (full list in [BENCHMARK_RESULTS.json](results/BENCHMARK_RESULTS.json)).
