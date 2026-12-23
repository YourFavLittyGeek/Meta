# Merge-Value Assessment

| Dimension | Assessment |
| --- | --- |
| Strategic value | High. Exact, checkable origin of every number is what a systematic review platform should offer |
| Architectural fit | Good data model fit; no connection to any workflow |
| Technical correctness | Good after this review for JATS structure. It was not good before, despite two "GO" reports |
| Security | Adequate for local files. The download module needs work before use |
| Scientific value | Potentially high for XML; none reaches a user yet. Low for PDF |
| Maintainability | Reasonable: about 2,400 lines, no new dependency. The parser needs more real papers as fixtures in the repository |
| Integration cost | Merging is easy. Making it useful is the unfinished part of P1: download, wiring, display |
| Future extensibility | Good: versioned sources, runs, anchors and an unused `evidence_anchor_json` column |
| Operational readiness | None. No user can reach it |
| Opportunity cost | Finishing one connected workflow is worth more than merging a library or adding more parser features |

## A. Is the work worth keeping?

**Yes.** Storage, versioning, transactions and the canonical model are sound. XML gives cell-accurate values where the current PDF path
loses `±` and `<`. That is a concrete advantage DALIL could use.

## B. Is it worth integrating now?

**No.**

1. Users gain nothing: no code calls it.
2. Every user's database would move permanently to version 2 for two empty tables. The risk is low, but nothing is gained for it, and
   once released that schema is fixed before any workflow has tested whether it fits. This review still had to change migration 2.
3. The engine was declared ready twice while it corrupted numbers and verified wrong ones. The tests used small invented documents and a
   reference set with the parser's own error. The corrections made here are substantial and have had no second reviewer.
4. The benefit over the current PDF extraction is plausible but unmeasured.

There is no urgency that speaks against waiting: the branch sits directly on `main` and touches one existing file.

## C. Is it ready for production use?

**No.** It is an experimental backend for JATS/XML.

## Recommendation

**NO-GO — KEEP AS AN ISOLATED RESEARCH BRANCH**

Not a conditional GO, because what is missing is not a checklist before a merge but the connecting feature itself. And not a rejection:
the approach is right and should be continued when the owner chooses to fund that step.
