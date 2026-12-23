# P0.1 — Document Classification and Completeness

Five independent dimensions on `CanonicalDocument` (`prototypes/canonical_model.py`):

1. **`parse_status`:** `success | partial | failed`
2. **`structural_completeness`:** `full_text | abstract_only | notice | minimal | empty | unknown`
3. **`publication_type`:** `research_article | review | study_protocol | correction | erratum | retraction | comment_or_letter | editorial | abstract | other_or_unknown` (preserves `raw_article_type` + `classification_evidence`)
4. **`extraction_completeness`:** `complete | partial | not_applicable | failed`
5. **`human_verification_status`:** `unverified | verified | disputed`

**Key rule:** A title alone is **never** classified as `complete` (verified by `xml_title_only_not_complete` and `test_classification_and_completeness_separation`). Corrections/errata/retractions are classified as `notice` rather than failed research articles.

**Observed distribution (`n=20` eligible):** `abstract`: 6, `review`: 5, `correction`: 4, `study_protocol`: 2, `research_article`: 1, `erratum`: 1, `retraction`: 1.
