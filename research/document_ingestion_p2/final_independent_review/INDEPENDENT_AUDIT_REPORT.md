# Independent Audit Report

Date: 2026-12-23. Earlier P2 reports were treated as claims to be tested, not as evidence.

## Inspected state

| Branch | Commit at start | As expected |
| --- | --- | --- |
| `implementation/document-intelligence-p2` (audited) | `df8069c8e5a13bc474fe9e2704b55bd09ac5b64f` | yes |
| `main` | `6345ec2c53c6c64687c92e6601799bf35df2e5a6` | yes |
| `testing/document-ingestion-p0` | `f07baee2aafd128c4a8ab2f658a4c7b4406bd76e` | yes |
| `testing/document-ingestion-p01` | `9e0074cba98c13c8897b2cdb8386eb4137c57ddf` | yes |
| `research/dalil-p1-architecture` | `cc53f8f245c10fb1020d8f9e1ec3729c13e28e69` | yes |

P2 sits three commits on top of `main`. Against `main` it changed 32 files: `meta_engine/core/migrations.py`, eight files in
`meta_engine/documents/`, three test files and 20 reports.

**P0, P0.1 and P1 are not ancestors of P2, and none of their files are on it.** P2 re-implements their ideas; their
corpus, ground truth and architecture documents exist only on their own branches. If those branches are deleted, that foundation is lost.

## A. Architecture and integration

- **Nothing in DALIL calls the engine.** Outside `meta_engine/documents/` there is no import of it in the web server, CLI,
  Streamlit UI, autopilot, extractor or frontend. Its only effect on a running DALIL is schema version 2 with two empty tables.
- P1's roadmap put acquisition (Europe PMC XML) and workflow wiring (`fulltext.py`, `extractor.py`, `checks.py`, `autopilot.py`)
  in the first release. P2 did neither, and its "GO" reports do not say so.
- `pdf_to_canonical()` has no service function: a PDF cannot be registered, parsed and stored through the engine.
- `security.py` (SSRF-safe download) has no caller and overlaps `_public()` in `connectors/open_access.py`. One of them should go when acquisition is wired.
- `ingest_jats_document()` is the one complete path: register, parse, store, retrieve, verify anchor, record human verification.
  It uses existing projects, reports, reviewers, `extraction_runs` and `audit_events` correctly.
- IDs are random UUIDs, stable and unambiguous. Several versions of a paper, parser versions, configuration and retries all coexist without overwriting.
- Runs end as `complete`/`partial`/`failed`, while existing code filters on `completed`. This keeps parser runs out of AI-extraction
  counts today, but only by a spelling difference. Wiring should filter on `provider` or `parser_name`.
- `document_version` counts every source of the same format under a report, so two supplements get versions 1 and 2.
- `source_documents` is immutable by convention only; there is no update trigger like the one on `extraction_value_versions`.

## B. Storage and integrity

Re-tested with an independent script, not only the existing tests. All refused: `..`, absolute, Windows, percent-encoded, null-byte
and empty-segment paths; symlinked root, parent and leaf. Same-size corruption is detected on read and on re-registration and is not
overwritten. A missing file is restored from matching bytes. A failure inside the atomic write leaves no temporary file. Six parallel
writers produced one shared record, gap-free versions and no leftovers. **The earlier symlink-root and duplicate-integrity corrections hold.**

Remaining limits:

- A parent directory swapped between check and open is followed (reproduced). The SHA-256 check still protects the content that is
  returned, but not a write. This needs local write access to the data folder.
- Files and SQLite are not one transaction. If the caller rolls back later, an unreferenced file can remain; it is reused on the next registration.
- **`db backup` copies only the database, not `sources/`.** Existing PDFs have the same gap, but this engine's evidence depends on the original bytes.

## C. JATS parser

Before this review it handled well-formed simple articles, but damaged or dropped content in ordinary ones (findings D01, D05 to D09).
Results after correction are in `FINAL_TEST_RESULTS.md`.

The model now separates:

| Situation | Where it shows |
| --- | --- |
| Not found (absent *or* unrecognized) | `not_located` |
| Present but not recognized | `unknown_elements` (full text and markup), status `partial` |
| Present but unreadable (picture-only table) | warning, status `partial` |
| Uncertain | warnings, `unclassified_contributors` |
| Failed | `parse_status = failed`, `errors` |
| Needs a person | `human_verification_status = unverified` |

The parser cannot prove that something is *absent*; `not_located` says only that it was not found. `complete` means the structure was
read. It never means that scientific data was extracted.

Remaining limits: titles starting "RETRACTED:" do not change the publication type; figures and tables are listed separately, not at
their position in the text; publication type partly relies on title words.

## D. PDF adapter

It wraps the text DALIL already extracts, page by page. Tried on two real papers (PLOS ONE, 5 pages; BMC Medicine, 12 pages):

- Works: page text, page numbers, page anchors, reading order usable in both two-column papers.
- Not provided: title, DOI, authors, sections, references, figures, footnotes. All are empty, although the text contains them.
- Tables are text strings without cells or cell anchors.
- **Signs are lost by the underlying extraction**: `52.8 ± 7.1` becomes `52.8 7.1`, `<0.001` becomes `,0.001`, `≥25` becomes `.=25`.
- A verified PDF anchor compares text with the *extracted* page text, not with what a reader sees on the page.
- Scanned pages are flagged. OCR is existing DALIL code and was not validated here.

Keep it as an explicitly limited adapter. It adds nothing over the current PDF pipeline until it is called.

## E. Anchors and provenance

This was the weakest area relative to its claims. "5" was *verified* against a cell reading "15.2", "0.5" against "-0.5", an anchor
with no text was *verified*, and 116 of 117 sampled author anchors on unseen papers were *invalid*. All corrected (D02 to D04).

`verified` now means that this text is at this place in these exact bytes, as a whole word or number. It does not mean the value was
understood correctly. Anchors are tied to the source hash and parser version; those made by parser 1.0.0 still resolve, or become
`ambiguous` where they were unsafe. A comparator is not checked: "0.05" verifies against "p < 0.05".

## F. Database and migration

A database created by `main`'s code upgrades 1 to 2 with data intact; a repeated run does nothing; a failure mid-migration rolls back
completely; integrity and foreign-key checks are clean; the web server starts on the upgraded file. `main`'s code also still opens a
version 2 database. There is no downgrade, and the upgrade runs automatically at start without a backup, as version 1 did.

This review added cross-project triggers *inside* migration 2, which is safe only because version 2 was never released. A test
database already at version 2 must be recreated to get them.

## G. API and UI

| Question | Answer |
| --- | --- |
| Can a user submit a document to the engine? | No |
| Does DALIL register or process one? | No |
| Is status, failure, canonical document or provenance visible? | No, only through Python calls |
| Is human verification represented? | Backend only; AI reviewers are refused |
| Is project isolation enforced? | In the database, after D13. DALIL has no user accounts, so there are no permissions to enforce |

This is a tested backend library, not a DALIL feature.

## Security

Fixed: entity protection bypassed with UTF-16 (D10), memory exhaustion from one table cell (D11), cross-project links (D13).
Private, loopback, metadata, NAT64 and 6to4 addresses are all refused.

Open in the uncalled `security.py`, to be settled before it is used: the timeout applies per read, so a slow server can hold a
connection; caller-supplied headers are re-sent to redirect targets, which would leak an API key; the `Host` header omits a non-default
port. There is no overall parse timeout (4.8 MB takes about 3 s; the limit is 15 MB).

Scientific functionality is assessed in `SCIENTIFIC_CAPABILITY_MATRIX.md`.
