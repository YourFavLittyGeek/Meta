# DALIL P2 — JATS/XML Ingestion Report

Implementation: `meta_engine/documents/jats.py` (`dalil_jats_xml` `v1.0.0`).

- **Security:** Full-buffer `<!ENTITY>` rejection (XXE / billion-laughs), `<!DOCTYPE>` warning without external DTD resolution, byte limit (`15 MB`), and streaming depth abort (`_DepthLimitedTreeBuilder`, `MAX_DEPTH = 128`).
- **Contributors:** Deliberate classification (`explicit contrib-type` → `parent contrib-group content-type` → `unclassified` + warning); corporate `<collab>` preserved; editors/translators separated; affiliations, ORCID, and anchors preserved.
- **Structure:** Namespace-agnostic traversal, nested sections, paragraphs & lists, tables with true `grid_col_start`/`grid_col_end` honoring `rowspan`/`colspan` + footnotes, figures/captions, equations/MathML, references, funding/COI/ethics, `related-article` relationships, supplements, and `RetainedUnknownElement` retention.
- **Real 20-doc CC BY corpus verification (read-only from P0/P0.1, zero NC/ND copied):** `20/20 parse_ok`, `189` authors extracted, `4` editors cleanly separated, `20/20` title XPath anchors verified, `15` unknown XML elements retained.
