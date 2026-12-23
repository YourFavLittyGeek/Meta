# P0.1 — Ground Truth Validation Results

- **Dataset:** `ground_truth/ground_truth_10.json` (`n=10` representative real documents, verified directly from raw XML separately from parser predictions).
- **Agreement:**
  - Title exact match: **10 / 10**
  - Author count exact match: **10 / 10**
  - Editor count exact match: **10 / 10**
  - Body section count exact match: **10 / 10**
  - Table count & presence: **10 / 10**
  - Figure count & presence: **10 / 10**
  - Reference count & presence: **10 / 10**
  - Funding presence: **10 / 10**
  - COI presence: **8 / 10** (2 discrepancies where COI wording appeared outside the parser's `<sec>`/`<fn>`/`<notes>` patterns)
- **Independent OA HTML/JATS Pair (`corpus/independent_html_pairs.json`):**
  - `PMC13885525` (`journals.plos.org`, CC BY 4.0): Title **exact match**, DOI **exact match** (`10.1371/journal.pone.0363348`), author count **exact match** (`6 == 6`), tables `0` HTML vs `3` JATS, figures `0` HTML vs `2` JATS (PLOS renders figures/tables outside bare `<figure>`/`<table>`).
  - 4 PMC web URLs (`PMC11674304`, `PMC11682608`, `PMC11701459`, `PMC11809628`) returned reCAPTCHA browser checks and were excluded (never saved or bypassed).
- This is a limited validation set (`n=10` XML, `n=1` independent HTML pair), not a claim of clinical-grade accuracy.
