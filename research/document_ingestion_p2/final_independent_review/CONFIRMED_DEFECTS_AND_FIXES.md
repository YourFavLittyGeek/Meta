# Confirmed Defects and Fixes

All were reproduced on `df8069c` before anything was changed. Tests are in `tests/test_p2_independent_review.py`.
On the old code 30 of the 44 tests that could be run there failed; five more were left out because the old parser exhausts memory on them (D11).

Severity describes the effect once the engine is used. Today no user can reach it.

| ID | Severity | Defect and reproduction | Root cause | Correction | Test |
| --- | --- | --- | --- | --- | --- |
| D01 | P0 | `45<sup>1</sup>` read as `451`, `10<sup>-5</sup>` as `10-5`, `12<break/>34` as `1234`. 99 cells in PMC11701459 were affected, there as years: `2021<sup>31</sup>` became `202131` | All text nodes joined | `45^{1}`, `10^{-5}`; line and block breaks become spaces | `test_superscripts_and_line_breaks_never_merge_into_numbers` |
| D02 | P0 | "5" *verified* in "15.2", "0.5" in "-0.5", "105" in "10⁵" | Substring match after NFKC | Whole words and numbers only; otherwise `ambiguous`. Repeated text is `ambiguous` | `test_a_number_is_only_verified_as_a_whole`, `test_an_excerpt_that_occurs_twice_is_ambiguous` |
| D03 | P1 | Anchor without text *verified* | Missing check | `unverified` | `test_a_location_without_text_is_not_verified` |
| D04 | P1 | 116 of 117 sampled author anchors `invalid`; a PDF table anchor vouched for the page, not the table | Anchor stored "Alice Smith", source reads "SmithAlice"; page anchor reused | Anchor quotes the source; table anchor is `unverified` | `test_every_anchor_the_parser_creates_resolves`, `test_a_pdf_table_is_not_vouched_for_by_its_page` |
| D05 | P1 | Peer reviewers listed as authors (PMC11809628: 12 instead of 6; three of 12 unseen papers); a cited paper's title used when the title is missing; two articles in one file merged | Whole-file search | Metadata from the article's own `<front>`; nested articles reported; files without exactly one article refused | `test_reviewers_and_cited_papers_do_not_become_this_paper`, `test_a_file_with_several_articles_is_refused_and_a_wrapped_one_is_read` |
| D06 | P1 | A study group replaced by its first member, who was then listed twice | First `<name>` below the contributor | Group stays author, members are `collaborator` | `test_a_study_group_stays_the_author_and_its_members_are_collaborators` |
| D07 | P1 | Acknowledgements, back sections, appendices and body text beside sections dropped without a warning, status `complete`; unknown elements cut at 1000 characters while the warning said "without discarding content"; subsections missing from the Markdown view | Not traversed | `back_sections`; loose text kept; unknown elements in full and status `partial` | `test_text_outside_ordinary_sections_is_kept` |
| D08 | P1 | Headings "Ethics approval" and "Competing interests" not recognized | `\bethic\b` and `\bcompeting interest\b` cannot match the usual forms | Corrected patterns; run-in footnotes; awards without a statement; `not_located` | `test_usual_statement_headings_are_recognized`, `test_run_in_statement_footnotes_and_awards_are_recognized`, `test_not_finding_a_statement_is_reported_as_not_located` |
| D09 | P1 | Picture-only table reported without warning; second grid and plain table notes dropped; `<thead><td>` not a header | Only the first `<table>`, only `<th>` and `<fn>` | All kept; picture-only means `partial` and a warning | `test_tables_keep_head_rows_plain_notes_and_every_grid`, `test_a_table_that_is_only_a_picture_is_never_complete` |
| D10 | P1 | UTF-16 file with `<!ENTITY>` accepted and expanded | Byte search assumes UTF-8 | Refused by expat's own declaration handler as well | `test_entities_are_refused_in_every_encoding` |
| D11 | P0 | One cell with a huge `rowspan`/`colspan` used all memory and the process was killed; `rowspan="²"` raised `ValueError` | Unbounded grid, `isdigit()` | Spans limited to the table, 1000 columns and one million slots; reported | `test_hostile_or_invalid_spans_are_bounded_and_reported` |
| D12 | P1 | Called without an open transaction, records were committed; the caller's rollback did nothing | Releasing an outermost SQLite savepoint commits | A transaction is opened for the caller first | `test_nothing_is_committed_for_a_caller_without_a_transaction` |
| D13 | P1 | Source linked to another project's report or parent; verifying another project's or a non-existent document wrote an audit entry and changed nothing | No checks, unlike other DALIL tables | Triggers in migration 2; refused before the audit entry; optional `project_id` on retrieval | `test_documents_cannot_be_linked_across_projects`, `test_verification_needs_a_document_of_the_same_project` |
| D14 | P2 | A supplement shared by two papers stayed linked to the first | Duplicate search ignored parent and format | Both are part of the comparison | `test_one_supplement_can_belong_to_two_papers` |
| D15 | P2 | A `failed` run disappears if the exception leaves `Database.transaction()` | Caller owns the transaction | Contract documented and tested; behaviour unchanged by design | `test_failed_run_survives_when_caught_inside_the_transaction` |

Corrected without a separate test: the licence is read from `<permissions>` instead of from any Creative Commons link in the file, and
conflicting publication years produce a warning.

Added as extra coverage, not for a defect: parallel registration, and migration upgrade, repetition and rollback.

## Compatibility

Parser version 1.1.0, canonical schema 1.1. New fields have defaults, so stored 1.0 documents still load. No existing test was changed
and no dependency was added.

## Found and not changed

Backup without `sources/`, the open points in `security.py`, version numbering of supplements, no update trigger on `source_documents`,
sign loss in PDF extraction. Reasons are in `INDEPENDENT_AUDIT_REPORT.md`; those that matter are conditions in `FINAL_DECISION.md`.
