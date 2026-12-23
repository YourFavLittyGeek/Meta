# DALIL P0 — Security and Reliability Test Results

**Executed Suite:** `research/document_ingestion_p0/scripts/run_p0_benchmarks.py`
**Overall Result:** **`11 / 11` PASSED** (all tests run 100% offline against local prototype code).

| Test | Category | Result | Observed Evidence |
| --- | --- | --- | --- |
| `xml_entity_expansion_blocked` | `xml_security` | **PASS** | Rejected `<!ENTITY>` declaration (XXE / billion-laughs protection) |
| `xml_excessive_nesting_blocked` | `xml_security` | **PASS** | Rejected XML nesting depth > 128 |
| `xml_oversized_rejected` | `dos_limits` | **PASS** | Rejected 15 MB+ XML (`15728669 > 15728640`) |
| `xml_malformed_handled` | `robustness` | **PASS** | `completeness="failed"`, clean error message (`mismatched tag`) |
| `xml_empty_flagged_partial` | `robustness` | **PASS** | `completeness="partial"`, explicit warning emitted |
| `html_malformed_no_crash` | `robustness` | **PASS** | Parsed unclosed tags safely (`paragraphs=2`) |
| `html_dangerous_tags_stripped_with_warning` | `html_security` | **PASS** | Stripped `<script>` & `<iframe>`, retained safe text, logged warning |
| `html_hidden_content_retained` | `scientific_integrity` | **PASS** | Retained `hidden` COI & `display:none` Funding nodes with warning |
| `html_oversized_rejected` | `dos_limits` | **PASS** | Rejected 15 MB+ HTML (`15728676 > 15728640`) |
| `ssrf_url_guard` | `network_security` | **PASS** | Blocked `127.0.0.1`, `localhost`, `169.254.169.254`, `10.0.0.5`, `[::1]`, `file://`; allowed `https://www.ebi.ac.uk/...` |
| `corrupt_pdf_magic_rejected` | `robustness` | **PASS** | Rejected HTML response lacking `%PDF-` header |

## Remaining Untested Security Vectors (Required in Next Phase)

- **Redirect-based SSRF** inside an active HTTP client (DALIL's `OpenAccessClient._download()` in `open_access.py:65-84` already re-checks `_public(url)` on each redirect; any new XML/HTML fetcher must reuse it).
- **Parser wall-clock timeout enforcement** (not yet tested with adversarial ReDoS / pathological multi-MB markup).
- **Memory exhaustion / streaming XML parsing** (`iterparse`) for huge multi-table XML supplements.
- **OCR failure modes** (not executable in base container without `rapidocr`/`onnxruntime`).
