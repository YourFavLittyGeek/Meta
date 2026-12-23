# Final Decision

## NO-GO — KEEP AS AN ISOLATED RESEARCH BRANCH

The engine is worth keeping. It is not worth integrating now and not ready for production. Reasons are in `MERGE_VALUE_ASSESSMENT.md`.

## What would change this decision

1. **One connected workflow**: for a report already in a project, obtain its Europe PMC XML, ingest it, and show status, failures and
   the source of a value in the existing interface.
2. **A measured benefit**: existing AI extraction with XML input against PDF input, on papers not used here, checked by a person with
   subject knowledge.
3. **Backup and restore include `sources/`.**
4. **`security.py` is finished or removed** in favour of the existing download code: total time limit, no headers to redirect targets.
5. **A second person reviews** the parser and anchor changes of this review.
6. **Real JATS papers become test fixtures**, with a corrected reference set (PMC11809628 has 6 authors, not 12).

## If the owner merges anyway

- Needed: `meta_engine/documents/`, `meta_engine/core/migrations.py`, `tests/test_p2_*.py`.
- Leave out: `research/document_ingestion_p2/`, or keep it as history. It is not packaged.
- Back up databases first; the upgrade is automatic and there is no downgrade.
- Recreate any test database already at schema 2, so that it gets the cross-project triggers.
- Announce no feature. Do not call it data extraction.

## Commit

Audited: `df8069c8e5a13bc474fe9e2704b55bd09ac5b64f`. Corrections and this package are its single direct child commit on
`implementation/document-intelligence-p2`. A commit cannot contain its own SHA; it is given in the review's final message and by
`git log -1 --format=%H -- research/document_ingestion_p2/final_independent_review/FINAL_DECISION.md`.

## Statement

No merge, rebase, force-push, pull request or deployment was performed. `main`, P0, P0.1 and P1 were not modified. Any of these steps
needs the repository owner's explicit authorization.
