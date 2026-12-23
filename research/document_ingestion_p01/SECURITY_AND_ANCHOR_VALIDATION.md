# P0.1 — Security and Evidence-Anchor Validation

## Security & Reliability Tests (`13 / 13` PASSED + `unittest`)
All checks run against the **actual** P0.1 functions (`build_p01_corpus._is_public_https`, `_fetch_html_pair`, `parse_jats_xml`, `parse_html_lossless`):
- **Redirect SSRF (`test_redirect_ssrf_blocked_in_real_fetcher`):** Verified `_fetch_html_pair()` blocks a `302` redirect to `http://127.0.0.1/admin`.
- **URL allowlist & schemes (`real_url_guard:*`, 5 cases):** Blocked `http://127.0.0.1`, `https://169.254.169.254`, `file:///etc/passwd`, `https://evil.example.com`; allowed `https://journals.plos.org/...`.
- **Late `<!ENTITY>` detection (`xml_late_entity_blocked`):** Scans full byte buffer (not just 64 KB) and blocks `<!ENTITY>`.
- **Streaming XML depth abort (`xml_streaming_depth_aborted`):** `_DepthLimitedTreeBuilder` aborts **during parse** at depth > 128.
- **Malformed XML/HTML, oversized >15 MB XML, empty/title-only non-complete checks:** All passed.

*Note:* This is bounded prototype validation, not a comprehensive security certification. Wall-clock parser timeouts remain unimplemented.

## Evidence-Anchor Verification (`6 / 6` VERIFIED on `PMC11701459.xml`)
`verify_anchor()` verifies SHA-256 against raw bytes, resolves exact 1-indexed absolute XPaths, and checks expected substring content:
- `article_title`: **VERIFIED**
- `author_1`: **VERIFIED**
- `section_paragraph`: **VERIFIED**
- `table_cell`: **VERIFIED**
- `figure_caption`: **VERIFIED**
- `reference_1`: **VERIFIED**
- Negative test (`test_anchor_resolution_and_failure_reporting`): mismatched document returns `verified=False`.
