"""Automated regression & acceptance tests for DALIL P0.1 (Python stdlib unittest)."""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(ROOT))

from prototypes.canonical_model import ExtractionCompleteness, ParseStatus, PublicationType  # noqa: E402
from prototypes.jats_parser import parse_jats_xml, verify_anchor  # noqa: E402
from scripts.build_p01_corpus import _fetch_html_pair  # noqa: E402


class TestP01Acceptance(unittest.TestCase):
    def test_corpus_manifest_matches_committed_files_and_hashes(self) -> None:
        eligible = json.loads((ROOT / "corpus/eligible_manifest.json").read_text("utf-8"))["entries"]
        excluded = json.loads((ROOT / "corpus/excluded_registry.json").read_text("utf-8"))["entries"]
        excluded_ids = {e["pmcid"] for e in excluded}
        self.assertEqual(len(eligible), 20)
        self.assertEqual(len(excluded), 6)
        for e in eligible:
            self.assertNotIn(e["pmcid"], excluded_ids)
            p = REPO_ROOT / e["repo_relative_path"]
            self.assertTrue(p.is_file(), f"Missing {p}")
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), e["sha256"])

    def test_author_extraction_affected_real_documents(self) -> None:
        expected = {
            "PMC11701459": (24, 0),
            "PMC13885525": (6, 1),   # 6 authors + 1 editor in <contrib-group content-type="editor">
            "PMC11809628": (12, 0),
        }
        for pmcid, (exp_authors, exp_editors) in expected.items():
            raw = (REPO_ROOT / f"research/document_ingestion_p0/corpus/jats/{pmcid}.xml").read_bytes()
            doc = parse_jats_xml(raw)
            self.assertEqual(len(doc.authors), exp_authors, f"{pmcid} authors mismatch")
            self.assertEqual(len(doc.editors), exp_editors, f"{pmcid} editors mismatch")

    def test_synthetic_contributor_edge_cases(self) -> None:
        xml = b"""<article article-type="research-article"><front><article-meta>
          <title-group><article-title>T</article-title></title-group>
          <contrib-group content-type="author">
            <contrib><name><surname>One</surname><given-names>A</given-names></name></contrib>
            <contrib><collab>Global Health Consortium</collab></contrib>
            <contrib contrib-type="editor"><name><surname>Ed</surname><given-names>E</given-names></name></contrib>
          </contrib-group>
          <contrib-group><contrib><name><surname>Amb</surname><given-names>X</given-names></name></contrib></contrib-group>
        </article-meta></front></article>"""
        doc = parse_jats_xml(xml)
        self.assertEqual(len(doc.authors), 2)
        self.assertTrue(any(a.is_corporate for a in doc.authors))
        self.assertEqual(len(doc.editors), 1)
        self.assertEqual(len(doc.unclassified_contributors), 1)
        self.assertTrue(any("Unclassified" in w for w in doc.warnings))

    def test_classification_and_completeness_separation(self) -> None:
        corr = parse_jats_xml((REPO_ROOT / "research/document_ingestion_p0/corpus/jats/PMC11620559.xml").read_bytes())
        self.assertEqual(corr.publication_type, PublicationType.CORRECTION)
        self.assertNotEqual(corr.parse_status, ParseStatus.FAILED)

        stub = parse_jats_xml(b"<article article-type='research-article'><front><article-meta><title-group><article-title>Only Title</article-title></title-group></article-meta></front></article>")
        self.assertEqual(stub.parse_status, ParseStatus.SUCCESS)
        self.assertNotEqual(stub.extraction_completeness, ExtractionCompleteness.COMPLETE)

    def test_redirect_ssrf_blocked_in_real_fetcher(self) -> None:
        import urllib.error, io
        redir = urllib.error.HTTPError(
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC1/", 302, "Found",
            {"Location": "http://127.0.0.1/admin"}, io.BytesIO(b""),
        )
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=redir):
            with self.assertRaises(ValueError):
                _fetch_html_pair("https://pmc.ncbi.nlm.nih.gov/articles/PMC1/")

    def test_anchor_resolution_and_failure_reporting(self) -> None:
        raw = (REPO_ROOT / "research/document_ingestion_p0/corpus/jats/PMC11701459.xml").read_bytes()
        doc = parse_jats_xml(raw)
        ok = verify_anchor(raw, doc.title_anchor, doc.title[:20])
        self.assertTrue(ok["verified"])
        bad = verify_anchor(b"<article></article>", doc.title_anchor)
        self.assertFalse(bad["verified"])


if __name__ == "__main__":
    unittest.main()
