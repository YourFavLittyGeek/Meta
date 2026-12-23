# P0.1 — JATS Contributor Extraction Policy

Implemented in `prototypes/jats_parser.py` (`_classify_contributor()`):

1. Explicit `contrib-type="author"` → `authors`.
2. Missing individual `contrib-type` inside `<contrib-group content-type="author">` → `authors` (`parent_contrib_group:author`).
3. Explicit or group-level editors (`editor`, `academic-editor`, etc.) → `editors` (never promoted to authors).
4. Translators and other explicit types → `other_contributors`.
5. Missing both individual and parent group type → `unclassified_contributors` + explicit warning (never dropped).
6. `<collab>` without `<name>` → `corporate_author` (when author-typed) with `is_corporate=True`.
7. Affiliations, ORCID IDs, and exact XPath `EvidenceAnchor` stay attached to each `Contributor`.

**Regression results:**
- `PMC11701459`: **24** authors, 0 editors (was 0 in P0).
- `PMC13885525`: **6** authors, **1** editor cleanly separated (was 0 in P0).
- `PMC11809628`: **12** authors, 0 editors.
- Full 20-doc corpus: **189** authors extracted (`7/20` >10 authors), **4** editors separated, **0** unclassified.
