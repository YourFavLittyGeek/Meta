# Murph (`meta_engine`) — Local-First Systematic Review & Meta-Analysis Platform

A free, local-first, PRISMA 2020-compliant systematic review and meta-analysis application built in Python with SQLite provenance, dual-reviewer screening, quote-grounded PDF extraction, deterministic/reversible deduplication, statistical meta-analysis, and thin shared Streamlit GUI + CLI interfaces.

---

## Mac and Windows app

Download the file for your computer from the [Releases page](https://github.com/YourFavLittyGeek/Meta/releases). Python and all libraries are inside. The release page explains the warning you see the first time, because the app is not signed.

When Murph finds no AI at the start, it shows a list to choose from and downloads the one you pick. **Settings** in the left sidebar can download an AI model and run it on your computer, or save a Gemini key. **Plugins** turns the databases on and off and saves their keys.

**Check references** in the left sidebar looks up a list of references in Crossref, DataCite, doi.org, Europe PMC and OpenAlex, and shows which are real, which have a wrong detail and which nobody knows. Inside a project, **Test and improve this search** counts what a search finds and changes it step by step, and **Numbers about your papers** shows years, journals, countries, topics and citations. Journal numbers come from OpenAlex. They are not the official impact factor and never decide about a paper. **Plugins** also has four extra free databases, which are off until you turn them on: Semantic Scholar, arXiv, Crossref and DataCite.

### Build the Mac app yourself

You need [Python 3.12](https://www.python.org/downloads/) and Git. In Terminal:

```bash
git clone https://github.com/YourFavLittyGeek/Meta.git && cd Meta
python3.12 -m venv .venv && source .venv/bin/activate
pip install -c requirements.lock.txt -r packaging/requirements.txt
pip install --no-deps .
mkdir -p build && cp packaging/icon.png build/icon.png
pyinstaller --noconfirm --distpath dist --workpath build/work packaging/meta.spec
open dist
```

Drag `Murph.app` from the window that opens into Applications. After an update, run `git pull` and then the same commands from `pip install --no-deps .` on.

To make a release: change `__version__` in `meta_engine/__init__.py`, then create a release on GitHub with the matching new tag (`v1.1.0`). The *Desktop apps* workflow builds each app, opens it, and attaches the files to the release only if every check passes. The commit that gets the tag must not have `[skip ci]` in its message, or GitHub starts no build. `packaging/` holds the build files.

---

## 1. Installation & Environment Setup

Requires **Python 3.11+**.

```bash
# Create virtual environment and install locked dependencies
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.lock.txt
uv pip install --python .venv/bin/python --no-deps -e .

# Optional heavy PDF table-aware parser (Docling)
# uv pip install --python .venv/bin/python 'meta-engine[pdf]'

# Verify CLI & run test suite
.venv/bin/meta-engine status
.venv/bin/pytest -v
```

Copy `.env.example` to `.env` if customizing defaults. Do **not** commit `.env` or API keys.

### Optional External Dependencies
- **Ollama** (local offline LLM screening/extraction): set `LLM_PROVIDER=ollama` in `.env` (default loopback endpoint requires no cloud consent).
- **Gemini API Free Tier**: requires `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, and explicit per-run user consent (`--allow-cloud` on CLI or checkbox in GUI).
- **Docling** (`pip install 'meta-engine[pdf]'`): optional table-aware PDF parser. Built-in `pypdf` parser works out of the box.
- **OCR**: scanned pages are read on this computer with RapidOCR in background jobs, saved beside the PDF, and stay flagged, so that each value from them asks for a look at the picture. Without RapidOCR they stay `OCRStatus.NEEDED_NOT_RUN` (Murph never pretends OCR ran). Tables are read with `pdfplumber`.
- **Exports**: `extracted.xlsx` (clean data, evidence for each value, variables) and `extracted.csv` (confirmed values only, `NA` for missing). **Library map** (`/api/library`, for all projects or one): similar ideas are worked out on the computer from titles and abstracts, citations come from OpenAlex, which gets only DOIs and PubMed numbers; drawn on a canvas by `frontend/src/stars.ts`, grouped with `graphology`.
- **Ask all papers** (`web/ask_papers.py`): one question to every PDF of a project. Only points whose quote is found in the paper are shown. **Slides** (`slides.pptx`): written by fixed rules from the saved project, without an AI and without a PowerPoint library. **New papers**: `SEARCH_MONTHLY` (on by default) repeats the saved searches when the app opens and the last one is over 30 days old; it only tells what is new and adds nothing.
- **Printed numbers** (`pipeline/number_checks.py`): counts with percentages, ratios with their interval and p value, and t, F, chi-square and z tests are calculated again from the text of each paper. A doubt is shown on the extraction page and is no proof of a mistake. **Size in print**: every picture can be saved 89 or 183 mm wide at 600 dots per inch, with a check of the smallest letters and of text on text. **Visual summary** (`visual-summary.svg`): the review on one picture, by fixed rules.
- **Full text against the criteria** (`web/criteria_check.py`): reads the text, the tables, and the words in pictures such as flow diagrams (read on this computer and kept beside the PDF as `.figures.json`). Criteria that stay open are asked once more with only the tables and figures. Words from a picture alone never lead to a suggestion to exclude.
- **GROBID**: reserved adapter interface (`GROBIDPDFParser`), not required for core workflows.
- **Institutional APIs** (Scopus, Web of Science, Embase): **OFF by default**; unlocked only when both `*_ENABLED=true` and `*_API_KEY` are configured. Query generation and `.ris`/`.nbib`/`.csv`/`.xlsx` file imports are always ON for all 5 databases.
- **R / `metafor`**: optional external reference software; needed only to regenerate `tests/reference/` (see Section 6).

---

## 2. Launching GUI & CLI

Both interfaces share the exact same underlying engines and `meta_engine/core/services.py` layer (zero direct SQL writes in UI code).

```bash
# Launch Streamlit GUI (8 tabs)
.venv/bin/streamlit run meta_engine/ui/app.py

# New browser app: the whole review, from question to forest plot (http://127.0.0.1:8600)
.venv/bin/meta-engine app

# Headless CLI examples
.venv/bin/meta-engine project create --title "My Review" --rq "Does X reduce Y?" --p "adults" --i "drug X"
.venv/bin/meta-engine project create --title "Prevalence" --framework cocopop --condition "hypertension" --context "Egypt" --p "adults"
.venv/bin/meta-engine project inspect --project-id <id>
.venv/bin/meta-engine protocol versions --project-id <id>
.venv/bin/meta-engine queries --project-id <id> --detailed
.venv/bin/meta-engine import --project-id <id> --source scopus --file export.ris
.venv/bin/meta-engine dedup run --project-id <id> --review-only
.venv/bin/meta-engine dedup candidates --project-id <id>
.venv/bin/meta-engine reviewer add --project-id <id> --name "Dr. A" --role reviewer_a
.venv/bin/meta-engine screen status --project-id <id>
.venv/bin/meta-engine screen decide --project-id <id> --study-id <sid> --reviewer-id <rid> --decision include
.venv/bin/meta-engine screen fulltext --project-id <id> --study-id <sid> --file paper.pdf
.venv/bin/meta-engine screen fulltext --project-id <id> --study-id <sid> --not-retrieved "No library access"
.venv/bin/meta-engine pdf inspect --file paper.pdf
.venv/bin/meta-engine extract verify --project-id <id> --report-id <rid> --field-id <fid> --reviewer-id <rev> --value 120 --quote "n=120" --page 2
.venv/bin/meta-engine prisma --project-id <id> --json prisma.json --svg prisma.svg
.venv/bin/meta-engine analyze run --project-id <id> --input studies.json --outcome-type binary --measure OR --estimator REML --out-dir out/
.venv/bin/meta-engine analyze run --project-id <id> --from-extraction --outcome-name "HTN" --outcome-type proportion --measure PLOGIT --out-dir out/
.venv/bin/meta-engine analyze history --project-id <id>
.venv/bin/meta-engine analyze reproduce --project-id <id> --analysis-id <aid>
.venv/bin/meta-engine export --project-id <id> --out-dir data/exports
.venv/bin/meta-engine db integrity
.venv/bin/meta-engine db backup --out data/backups/manual.db
.venv/bin/meta-engine db restore --from data/backups/manual.db --to data/meta_engine.db --yes
```

---

Murph also has a place to learn statistics, **Learn** (the Stats Galaxy): lessons, labs and pathways. Its guide is [docs/STATSGALAXY_GUIDE.md](docs/STATSGALAXY_GUIDE.md).

## 3. Core Workflow Summary

1. **Project & Protocol Versioning:** Immutable `protocol_versions` preserve PICO, inclusion/exclusion rules, and amendment notes. Changes always create a new version. Prevalence questions use condition, context and population (CoCoPop); context is left out of generated searches because abstracts often omit it.
2. **Search & File Import:** PubMed (recursive `[dp]` splitting above 9,999 hits), OpenAlex (cursor pagination + inverted-index reconstruction), Europe PMC (preprints and papers PubMed lacks), gated Scopus/WoS/Embase (multi-page pagination, bounded retries, loop guards), and `.ris`/`.nbib`/`.csv`/`.xlsx` imports. Partial/capped runs are explicitly labeled `partial` (`is_partial=True`), never `complete`.
3. **Deduplication:** Deterministic ordering; exact passes (`doi` → `pmid` → `scopus_eid` → `wos_ut`) run before fuzzy matching (`fuzzy_title_year_author`, `0–100` RapidFuzz scale). Fuzzy auto-merge is blocked on conflicting DOIs/PMIDs and respects rejected pairs. Merges are reviewable and reversible via `record_report_links` (`is_active=0`) and append-only `audit_events`.
4. **Dual Screening & Adjudication:** AI proposals are kept strictly separate from human decisions and never count as completed human screening. Independent Reviewer A/B decisions detect disagreements and route to formal adjudication. An AI exclusion is only suggested with a sentence from the abstract, a part that is clearly not met, and the agreement of a second reading (`SCREEN_TWICE=false` turns the second reading off); otherwise the paper is unsure, with the question that would settle it. Corrections by the reviewer are shown to the AI as examples, suggestions from before a protocol change can be read again, and a random sample of the suggested exclusions can be checked before the rest is confirmed. At the full text, the AI gives its own opinion of the whole paper, looks for a sentence about each criterion, with its page, and checks whether that sentence proves it. The reviewer sets how much each criterion counts (must, important, nice to have). Exclude is suggested only when the opinion and a clear sentence against a must agree; what it would exclude is read twice here as well, and it learns from corrections. When a stage is done, the reviewer can judge a random part of their own exclusions again, with the first reason and the AI hidden. A decision that goes against strong evidence is asked about once, after it was made. Each project shows how often the suggestions were right (share of kept papers found, with its interval, and Cohen's kappa), and the statement on the use of AI reports it.
5. **PDF Parsing, OCR & Extraction Verification:** Built-in `pypdf` classifies `text_based`, `scanned`, `mixed`, `corrupt`, `encrypted`, and partial page failures. Extraction validates types, finite bounds, enums, strict `YYYY-MM-DD` dates, semicolon-preferred lists, page numbers, and verbatim quotes (`>= 3` alnum chars). Human-verified values are never overwritten or downgraded by AI reruns. PDFs are stored with their study. "Add the fields an outcome needs" creates fields named `<outcome>: <label>`, which the analysis then fills from extracted values without a JSON file.
6. **PRISMA 2020 Reporting:** Event-based accounting strictly separates **Records**, **Reports**, and **Studies**. Pending/AI-only records never count as screened; unretrieved reports never count as assessed. Exports dynamic non-truncating SVG and JSON atomically.
7. **Statistical Meta-Analysis:** Supports binary (`OR`, `RR`, `RD`), continuous (`MD`, `SMD`, Hedges' `g`), time-to-event (`HR`), and single-arm outcomes (proportions via binomial GLMM, logit, or Freeman-Tukey; means), with 95% prediction intervals; inverse-variance Fixed-Effect (`FE`), DerSimonian–Laird (`DL`), and exact `REML` random-effects models; Cochran's `Q`, `τ²`, `I²`, `H²`; subgroup interaction (`Q_between`); leave-one-out, estimator, and risk-of-bias sensitivity analyses; safeguarded Egger's regression & two-sided iterative Duval–Tweedie `L0` trim-and-fill (`k >= 10` minimum); deterministic SVG forest/funnel plots; atomic JSON/CSV/XLSX/SVG exports; and immutable reproducibility snapshots.

---

### New browser app

`meta-engine app` runs only on this computer and works on the same database as the Streamlit GUI, so both can be used side by side. Type your question and what to collect in one box. That makes a project, and planning goes on there as a conversation: a few questions, then a plan that you change by clicking or typing, built on the framework that fits (PICO, PICOT, PICOS, PECO, CoCoPop, PIRD, PFO, PICo, SPIDER or PCC, see `meta_engine/core/frameworks.json`). Without an AI, plain rules ask the same questions. Confirming the plan starts a full review, an extraction from PDFs, or an analysis of numbers you already have. Studies can be exported as RIS, BibTeX, EndNote XML or CSV, and libraries from Zotero, EndNote or Mendeley imported. **My papers** has a library for every project, named after it, and libraries of your own that you can create, rename, duplicate, delete and import files into. Papers can be copied or moved between them, tagged, given a note, exported, and copied as references in several styles. **Find full text** looks for legal copies only (`meta_engine/connectors/open_access.py`): PubMed Central, OpenAlex, Semantic Scholar, Crossref and preprint servers, and with a key or email address Unpaywall, CORE, Elsevier and Wiley. Papers of a project can be copied but not taken out, because PRISMA counts them (`meta_engine/web/libraries.py`). It covers the protocol, search, duplicates, screening, full text, extraction, risk of bias (JBI prevalence, RoB 2, ROBINS-I), analysis, GRADE with a summary of findings table, and the PRISMA diagram. With **Let Murph do the steps**, you type the question and what to collect from each paper. The AI drafts the plan, searches PubMed and OpenAlex, suggests decisions on the abstracts, and collects each value with its quote. In between, Murph gets the free PDFs (PubMed Central open collection and open-access links from OpenAlex) and lists the rest for you to add. It stops after each step until you confirm it, and only confirmed decisions and values are used. Before the AI reads everything you can practise: you and the AI judge the same 20 abstracts and 3 papers separately and compare. **Test on real reviews** in Settings measures how many of the right papers each AI finds in 120 abstracts of three published reviews (`meta_engine/web/screening_test.py`; the authors' decisions come from [SYNERGY+](https://github.com/asreview/synergy-dataset), CC0). **Test the search first** checks that PubMed and OpenAlex return papers you already know. A paper can hold several results, such as men, women or 12 months, and the analysis refuses to pool results that share people. The AI reads each number twice, and Murph checks that the numbers add up. **Final check** lists weak points by fixed rules (`meta_engine/web/final_check.py`) and, when asked, looks up retractions and details that do not fit a DOI in OpenAlex and PubMed (`meta_engine/web/paper_check.py`). **Today** in the sidebar lists what every project needs from you. In the **PDF drop box** you add many PDFs at once: Murph reads the first page of each, finds the paper by DOI and title, and saves nothing until you have checked the matches. The assistant in the side panel answers questions about the project and suggests synonyms, protocol rules, outcomes, searches, screening suggestions and values from a paper. Nothing changes until you approve its card, and it cannot include or exclude studies or verify values. It uses the model set in `.env` (Gemini, or Ollama to keep everything on this computer) and asks before it sends anything out. The app opens in dark mode; the button at the top switches to light. Reviewer disagreements, backups and the full export bundle are still only in the Streamlit GUI and CLI. Screening shortcuts: `I` include, `U` unsure, `E` exclude, `1`-`9` exclude for a listed reason, `B` back to the last record. The built app is committed in `meta_engine/web/static`, so Node.js is only needed to change it:

```bash
cd frontend && npm ci && npm run build   # rebuilds meta_engine/web/static
npm run dev                              # live reload, with `meta-engine app` running
```

---

## 4. Database Backup, Restore & Recovery

- SQLite database runs in WAL mode with `PRAGMA foreign_keys = ON`, `busy_timeout`, and versioned migrations via `PRAGMA user_version`.
- Always create a verified backup before upgrades or manual restores (`meta-engine db backup --out ...`).
- `restore` verifies the backup's `PRAGMA integrity_check` and `foreign_key_check`, refuses to overwrite an existing database without `--yes`, creates a timestamped pre-restore safety backup, restores into a temporary file, verifies it, and atomically replaces the target file.
- **PDFs are not part of `db backup`.** They are stored in a `pdfs/` folder next to the database file; copy that folder as well.

---

## 5. Privacy, Security & Cloud Consent

- Local-first by default: no study abstracts, PDFs, or clinical text leave the machine unless the user explicitly configures a cloud provider **and** grants explicit consent (`--allow-cloud` or GUI checkbox).
- Non-loopback Ollama URLs are treated as external providers and also require explicit consent.
- Structured JSON logging (`meta_engine/core/logging_utils.py`) recursively redacts API keys, bearer tokens, passwords, and auth headers **before** truncating messages.
- Note: Passing passwords via CLI arguments (e.g., `pdf inspect --password`) may be visible in local process listings; avoid doing so on shared hosts.

---

## 6. Statistical Validation Statement

Analytical and textbook closed-form validation was executed in `tests/test_phase7_meta_analysis.py` covering `OR`, `RR`, `RD`, `MD`, `SMD`, Hedges' `g` (exact Gamma `J(df)`), `HR`, fixed-effect, `DL`, `REML` (exact score equation residual `<= 1e-4`), `Q`/`τ²`/`I²`/`H²`, subgroup `Q_between`, distribution functions, Egger regression, and mirror-symmetric two-sided trim-and-fill.

**External validation:** single-arm proportions (GLMM, logit REML, Freeman-Tukey), single-arm means, and prediction intervals are tested against stored **R / `metafor`** output, regenerated with `Rscript tests/reference/single_arm_metafor.R`. Two-arm results (`OR`, `RR`, `RD`, `MD`, `SMD`, Hedges' `g`, `HR`) with `FE`, `DL` and `REML`, Hartung-Knapp intervals, prediction intervals, Egger's test, `L0` trim-and-fill and the subgroup test are checked the same way (`tests/reference/two_arm_metafor.R`). Trim-and-fill results from versions before this check were wrong: run those analyses again. `I²` is calculated from `Q`, so it differs from the `I²` that `metafor` prints for `REML`.

---

## 7. Known Limitations Register

- **External Env:** Live institutional API calls (Scopus, WoS, Embase) are tested with `httpx.MockTransport` (no live credentials available).
- **Trim-and-fill** imputes a different number of studies than `metafor` on asymmetric data.
- **Single-arm subgroups (GLMM):** a subgroup where every study is 0% (or 100%) stops the analysis with an explanatory error.
- **External Env:** `docling` is optional and not installed in the base environment; built-in `pypdf` is the active parser.
- **Phase 7 LOW #1:** Unassigned subgroup studies (`subgroup=None`/blank) are omitted from `Q_between` without an explicit warning when `>= 2` named subgroups exist.
- **Phase 7 LOW #2:** `HR` point estimate is not checked against `[ci_lower_hr, ci_upper_hr]` bounds during `StudyInput` validation.
- **Phase 7 LOW #3:** Double-all `RR` studies receive a generic non-positive variance exclusion message rather than an RR-specific label.
- **Phase 7 LOW #4:** Reproduced analyses via `reproduce_analysis()` do not record a `reproduced_from_analysis_id` link.
- **One row per paper:** two papers reporting the same trial are not combined, so exclude one of them or its participants are counted twice in the analysis.
- **Phase 4 LOW:** `classify_value_state` intercepts `"unknown"` / `"N/A"` before checking `allowed_values`.
## Licence

All rights reserved, see [LICENSE](LICENSE). The tools Murph is built with keep their own licences, listed in the app under Settings.
