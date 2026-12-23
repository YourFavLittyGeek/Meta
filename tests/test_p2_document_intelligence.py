"""DALIL P2 Scientific Document Intelligence Engine — Acceptance Test Suite.

Covers all 6 required test categories using stdlib unittest (pytest-compatible):
A. Regression & migration safety (v1 -> v2, PDF adapter, imports)
B. JATS/XML extraction & unknown-element preservation
C. Provenance & anchor resolution states (verified/unverified/ambiguous/invalid/unavailable)
D. SSRF & DNS-rebinding security (real socket-pinning acquisition path)
E. Reliability & failure recovery (DB fail cleanup, dedup, versioning, corruption check)
F. Scientific integrity (missing != zero, AI verify blocked, supplement/notice separation)
"""

from __future__ import annotations

import hashlib
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from meta_engine.core.migrations import (
    LATEST_SCHEMA_VERSION,
    get_schema_version,
    migrate_database,
    verify_database_integrity,
)
from meta_engine.documents import (
    AcquisitionError,
    AnchorKind,
    AnchorResolutionState,
    DocumentFormat,
    DocumentStatus,
    EvidenceAnchor,
    ExtractionCompleteness,
    HumanVerificationStatus,
    ParseStatus,
    PublicationType,
    StructuralCompleteness,
    UnsafeURLError,
    get_canonical_document,
    ingest_jats_document,
    is_public_ip,
    parse_jats_xml,
    pdf_to_canonical,
    read_source_bytes,
    record_human_verification_status,
    register_source_document,
    resolve_and_validate_host,
    resolve_anchor,
    safe_fetch_bytes,
    verify_stored_anchor,
)

SAMPLE_JATS = b"""<?xml version="1.0" encoding="UTF-8"?>
<article xmlns:xlink="http://www.w3.org/1999/xlink" article-type="research-article">
  <front>
    <journal-meta><journal-title-group><journal-title>DALIL Test Journal</journal-title></journal-title-group></journal-meta>
    <article-meta>
      <article-id pub-id-type="doi">10.1000/DALIL.P2.001</article-id>
      <article-id pub-id-type="pmid">12345678</article-id>
      <title-group><article-title>Sample RCT for P2 Validation</article-title></title-group>
      <contrib-group content-type="author">
        <contrib><name><surname>Smith</surname><given-names>Alice</given-names></name>
          <contrib-id contrib-id-type="orcid">0000-0001-2345-6789</contrib-id>
          <xref ref-type="aff" rid="aff1">1</xref></contrib>
        <contrib><collab>Global Trial Consortium</collab></contrib>
      </contrib-group>
      <contrib-group content-type="editor">
        <contrib><name><surname>Jones</surname><given-names>Bob</given-names></name></contrib>
      </contrib-group>
      <contrib-group>
        <contrib><name><surname>Ambig</surname><given-names>Pat</given-names></name></contrib>
      </contrib-group>
      <aff id="aff1">University Hospital</aff>
      <pub-date><year>2026</year></pub-date>
      <abstract><p>Double-blind trial enrolling 200 patients.</p></abstract>
      <funding-group><funding-statement>Grant NH-2026-01.</funding-statement></funding-group>
      <related-article related-article-type="corrected-article" xlink:href="10.1000/orig">Original</related-article>
      <permissions><license><license-p>https://creativecommons.org/licenses/by/4.0/</license-p></license></permissions>
    </article-meta>
  </front>
  <body>
    <sec id="s1"><title>Methods</title>
      <p>Inclusion criteria listed below.</p>
      <list><list-item>Adults 18+</list-item><list-item>Confirmed diagnosis</list-item></list>
      <sec id="s1a"><title>Ethics</title><p>IRB approved #2026-01.</p></sec>
      <custom-widget foo="bar">Preserved unknown content</custom-widget>
    </sec>
    <sec id="s2"><title>Results</title>
      <table-wrap id="tbl1"><label>Table 1</label><caption><p>Outcomes</p></caption>
        <table>
          <tr><th rowspan="2">Outcome</th><th colspan="2">Arms</th></tr>
          <tr><th>Treatment</th><th>Placebo</th></tr>
          <tr><td>Events</td><td>0/100</td><td>4/100</td></tr>
        </table>
        <table-wrap-foot><fn id="tfn1"><p>Zero events in treatment arm.</p></fn></table-wrap-foot>
      </table-wrap>
      <fig id="fig1"><label>Figure 1</label><caption><p>CONSORT diagram</p></caption><graphic xlink:href="fig1.png"/></fig>
      <disp-formula id="eq1"><tex-math>HR = exp(beta)</tex-math></disp-formula>
      <supplementary-material id="supp1" xlink:href="s1.xlsx"><label>Table S1</label><caption><p>Subgroups</p></caption></supplementary-material>
    </sec>
  </body>
  <back>
    <fn-group><fn fn-type="COI-statement" id="coi1"><p>None declared.</p></fn></fn-group>
    <ref-list><ref id="r1"><mixed-citation>Doe J. 2025. Sample reference.</mixed-citation></ref></ref-list>
  </back>
</article>"""


def _make_db(tmp: str) -> tuple[Path, sqlite3.Connection]:
    db_path = Path(tmp) / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON")
    migrate_database(conn)
    conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('p1', 'Test', '{}', '{}', '2026-01-01T00:00:00Z')")
    conn.execute("INSERT INTO reports (report_id, project_id, title, created_at) VALUES ('r1', 'p1', 'Report 1', '2026-01-01T00:00:00Z')")
    conn.execute("INSERT INTO reviewers (reviewer_id, project_id, display_name, role, is_ai, created_at) VALUES ('rev_h', 'p1', 'Human', 'reviewer_a', 0, '2026-01-01T00:00:00Z')")
    conn.execute("INSERT INTO reviewers (reviewer_id, project_id, display_name, role, is_ai, created_at) VALUES ('rev_ai', 'p1', 'AI', 'ai_assistant', 1, '2026-01-01T00:00:00Z')")
    conn.commit()
    return db_path, conn


class _FakeResp:
    def __init__(self, status: int, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
        self.status = status
        self._buf = io.BytesIO(body)
        self._headers = {k.lower(): v for k, v in (headers or {}).items()}

    def getheader(self, name: str, default=None):
        return self._headers.get(name.lower(), default)

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)


class _FakeConn:
    def __init__(self, resp: _FakeResp) -> None:
        self._resp = resp
        self.closed = False

    def request(self, method: str, target: str, headers=None) -> None:
        pass

    def getresponse(self) -> _FakeResp:
        return self._resp

    def close(self) -> None:
        self.closed = True


class TestP2Acceptance(unittest.TestCase):
    # --- A. Regression & Migration ---
    def test_v2_migration_and_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _make_db(tmp)
            self.assertEqual(LATEST_SCHEMA_VERSION, 2)
            self.assertEqual(get_schema_version(conn), 2)
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("source_documents", tables)
            self.assertIn("canonical_documents", tables)
            # Immutability trigger from v1 still active
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO audit_events (project_id, entity_type, entity_id, action, created_at) VALUES ('p1', 't', '1', 'a', '2026')")
                conn.execute("UPDATE audit_events SET action = 'mutated'")
            conn.close()
            check = verify_database_integrity(db_path)
            self.assertEqual(check["integrity_check"], "ok")
            self.assertEqual(check["foreign_key_errors"], [])

    def test_pdf_adapter_native_and_scanned(self) -> None:
        native = SimpleNamespace(
            document_kind=SimpleNamespace(value="text_based"),
            parser_name="pypdf", parser_version="5.0",
            ocr_needed_pages=[], ocr_status=SimpleNamespace(value="not_needed"),
            processing_errors=[], is_partial=False,
            pages=[SimpleNamespace(page_number=1, markdown="Results: 12/100", tables=[])],
        )
        c_native = pdf_to_canonical(native, source_sha256="a" * 64, byte_size=100)
        self.assertEqual(c_native.source_format, DocumentFormat.PDF)
        self.assertEqual(c_native.extraction_completeness, ExtractionCompleteness.PARTIAL)

        scanned = SimpleNamespace(
            document_kind=SimpleNamespace(value="scanned"),
            parser_name="pypdf", parser_version="5.0",
            ocr_needed_pages=[1], ocr_status=SimpleNamespace(value="needed_not_run"),
            processing_errors=[], is_partial=False,
            pages=[SimpleNamespace(page_number=1, markdown="", tables=[])],
        )
        c_scan = pdf_to_canonical(scanned, source_sha256="b" * 64, byte_size=200)
        self.assertEqual(c_scan.source_format, DocumentFormat.SCANNED_PDF)
        self.assertEqual(c_scan.ocr_needed_pages, [1])
        self.assertTrue(any("scanned" in w.lower() for w in c_scan.warnings))

    # --- B. JATS Extraction ---
    def test_jats_full_extraction_and_unknown_retention(self) -> None:
        doc = parse_jats_xml(SAMPLE_JATS)
        self.assertEqual(doc.parse_status, ParseStatus.SUCCESS)
        self.assertEqual(doc.publication_type, PublicationType.RESEARCH_ARTICLE)
        self.assertEqual(doc.licence, "CC BY")
        self.assertEqual(doc.licence_version, "4.0")
        self.assertEqual(len(doc.authors), 2)
        self.assertTrue(any(a.is_corporate and "Global Trial Consortium" in a.name for a in doc.authors))
        self.assertEqual(doc.authors[0].orcid, "0000-0001-2345-6789")
        self.assertEqual(len(doc.editors), 1)
        self.assertEqual(len(doc.unclassified_contributors), 1)
        self.assertEqual(len(doc.sections[0].subsections), 1)
        self.assertTrue(any(b.block_type == "list" for b in doc.sections[0].blocks))
        self.assertTrue(any(u.tag == "custom-widget" for u in doc.unknown_elements))
        # Table merged-cell grid coordinates
        tbl = doc.tables[0]
        self.assertTrue(tbl.has_merged_cells)
        self.assertEqual(tbl.col_count, 3)
        placebo_hdr = [c for c in tbl.cells if c.text == "Placebo"][0]
        self.assertEqual(placebo_hdr.grid_col_start, 3)  # shifted past rowspan=2 Outcome!
        self.assertEqual(tbl.footnotes, ["Zero events in treatment arm."])
        self.assertEqual(len(doc.figures), 1)
        self.assertEqual(len(doc.equations), 1)
        self.assertEqual(len(doc.references), 1)
        self.assertEqual(len(doc.funding_statements), 1)
        self.assertEqual(len(doc.coi_statements), 1)
        self.assertEqual(len(doc.supplements), 1)
        self.assertEqual(len(doc.relationships), 1)

    def test_jats_malformed_deep_and_entity_blocked(self) -> None:
        self.assertEqual(parse_jats_xml(b"<article><broken").parse_status, ParseStatus.FAILED)
        self.assertEqual(parse_jats_xml(b"<article>" + b" " * 70000 + b"<!ENTITY x 'y'></article>").parse_status, ParseStatus.FAILED)
        deep = b"<article>" + b"<sec>" * 150 + b"<p>x</p>" + b"</sec>" * 150 + b"</article>"
        r = parse_jats_xml(deep)
        self.assertEqual(r.parse_status, ParseStatus.FAILED)
        self.assertIn("during parse", " ".join(r.errors))
        title_only = parse_jats_xml(b"<article article-type='research-article'><front><article-meta><title-group><article-title>Only</article-title></title-group></article-meta></front></article>")
        self.assertNotEqual(title_only.extraction_completeness, ExtractionCompleteness.COMPLETE)

    # --- C. Provenance & Anchor Resolution ---
    def test_anchor_resolution_states(self) -> None:
        doc = parse_jats_xml(SAMPLE_JATS)
        self.assertEqual(resolve_anchor(SAMPLE_JATS, doc.title_anchor).state, AnchorResolutionState.VERIFIED)
        self.assertEqual(resolve_anchor(SAMPLE_JATS, doc.tables[0].cells[0].anchor).state, AnchorResolutionState.VERIFIED)
        self.assertEqual(resolve_anchor(SAMPLE_JATS, None).state, AnchorResolutionState.UNAVAILABLE)
        self.assertEqual(resolve_anchor(None, doc.title_anchor).state, AnchorResolutionState.UNAVAILABLE)
        self.assertEqual(resolve_anchor(b"<article/>", doc.title_anchor).state, AnchorResolutionState.INVALID)
        bad_text = doc.title_anchor.model_copy(update={"source_text": "NONEXISTENT"})
        self.assertEqual(resolve_anchor(SAMPLE_JATS, bad_text).state, AnchorResolutionState.INVALID)
        # Ambiguous duplicate text on PDF page
        sha = hashlib.sha256(b"pdf").hexdigest()
        pdf_anc = EvidenceAnchor(source_sha256=sha, anchor_kind=AnchorKind.PDF_PAGE, page_number=1, source_text="rate 5%")
        self.assertEqual(resolve_anchor(b"pdf", pdf_anc, page_texts={1: "rate 5% and rate 5%"}).state, AnchorResolutionState.AMBIGUOUS)
        # Unverified HTML without byte offsets
        html_anc = EvidenceAnchor(source_sha256=sha, anchor_kind=AnchorKind.HTML_DOM, dom_path="html/body/p")
        self.assertEqual(resolve_anchor(b"pdf", html_anc).state, AnchorResolutionState.UNVERIFIED)

    # --- D. Security (SSRF & DNS Rebinding) ---
    def test_ip_and_url_security_matrix(self) -> None:
        for bad_ip in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "100.100.100.200", "::1", "::ffff:127.0.0.1", "224.0.0.1", "0.0.0.0"):
            self.assertFalse(is_public_ip(bad_ip), f"Should reject {bad_ip}")
        self.assertTrue(is_public_ip("93.184.216.34"))

        for bad_url in ("file:///etc/passwd", "ftp://example.com/a", "http://user:pass@93.184.216.34/", "http://localhost/api", "http://[::ffff:127.0.0.1]/"):
            with self.assertRaises(UnsafeURLError):
                resolve_and_validate_host(bad_url)

        # Mixed public + private DNS answer MUST be rejected
        mixed = lambda h, p, type=None: [(0, 0, 0, "", ("93.184.216.34", p)), (0, 0, 0, "", ("10.0.0.1", p))]
        with self.assertRaises(UnsafeURLError):
            resolve_and_validate_host("https://mixed.example.org/doc.xml", resolver=mixed)

    def test_dns_rebinding_pinning_and_redirect_guards(self) -> None:
        seen_ips: list[str] = []
        calls = {"dns": 0}
        def rebinding_resolver(h, p, type=None):
            calls["dns"] += 1
            ip = "93.184.216.34" if calls["dns"] == 1 else "127.0.0.1"
            return [(0, 0, 0, "", (ip, p))]
        def fake_conn(scheme, port, host, pinned_ip, timeout):
            seen_ips.append(pinned_ip)
            return _FakeConn(_FakeResp(200, b"<article/>", {"Content-Type": "application/xml"}))

        body, final_url, ctype = safe_fetch_bytes("https://safe.example.org/paper.xml", resolver=rebinding_resolver, connector=fake_conn)
        self.assertEqual(body, b"<article/>")
        self.assertEqual(seen_ips, ["93.184.216.34"])
        self.assertEqual(calls["dns"], 1)  # single lookup, pinned directly!

        # Redirect to internal IP blocked
        def redir_conn(scheme, port, host, pinned_ip, timeout):
            return _FakeConn(_FakeResp(302, b"", {"Location": "http://127.0.0.1/secret"}))
        with self.assertRaises(UnsafeURLError):
            safe_fetch_bytes("https://safe.example.org/redir", resolver=lambda h, p, type=None: [(0, 0, 0, "", ("93.184.216.34", p))], connector=redir_conn)

        # Redirect loop blocked
        def loop_conn(scheme, port, host, pinned_ip, timeout):
            return _FakeConn(_FakeResp(302, b"", {"Location": "https://safe.example.org/loop"}))
        with self.assertRaises(AcquisitionError):
            safe_fetch_bytes("https://safe.example.org/loop", max_redirects=2, resolver=lambda h, p, type=None: [(0, 0, 0, "", ("93.184.216.34", p))], connector=loop_conn)

        # Oversized & invalid Content-Type rejected
        with self.assertRaises(AcquisitionError):
            safe_fetch_bytes("https://safe.example.org/big", max_bytes=10, resolver=lambda h, p, type=None: [(0, 0, 0, "", ("93.184.216.34", p))], connector=lambda *a: _FakeConn(_FakeResp(200, b"01234567890", {"Content-Type": "application/xml"})))
        with self.assertRaises(AcquisitionError):
            safe_fetch_bytes("https://safe.example.org/bad", resolver=lambda h, p, type=None: [(0, 0, 0, "", ("93.184.216.34", p))], connector=lambda *a: _FakeConn(_FakeResp(200, b"hi", {"Content-Type": "application/javascript"})))

    # --- E. Reliability & F. Scientific Integrity ---
    def test_storage_dedup_versioning_cleanup_and_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _make_db(tmp)
            # Ingest v1
            s1, c1 = ingest_jats_document(conn, db_path, project_id="p1", report_id="r1", content=SAMPLE_JATS, source_version="v1")
            self.assertEqual(s1.document_version, 1)
            self.assertEqual(get_canonical_document(conn, c1.canonical_id).title, c1.title)
            self.assertEqual(verify_stored_anchor(conn, db_path, s1, c1.title_anchor).state, AnchorResolutionState.VERIFIED)

            # Duplicate bytes deduplicate without overwriting
            s_dup = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=SAMPLE_JATS, fmt=DocumentFormat.JATS_XML)
            self.assertEqual(s_dup.source_document_id, s1.source_document_id)

            # New version increments document_version and keeps v1 intact
            v2_bytes = SAMPLE_JATS.replace(b"Sample RCT", b"Sample RCT v2")
            s2 = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=v2_bytes, fmt=DocumentFormat.JATS_XML, source_version="v2")
            self.assertEqual(s2.document_version, 2)
            self.assertEqual(read_source_bytes(db_path, s1), SAMPLE_JATS)

            # Supplement stored separately with parent_source_id
            supp = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=b"col1,col2\n1,2\n", fmt=DocumentFormat.SUPPLEMENT, parent_source_id=s1.source_document_id)
            self.assertEqual(supp.parent_source_id, s1.source_document_id)

            # DB failure after file write cleans up orphan file
            orphan_bytes = b"<article>fail-db</article>"
            sha = hashlib.sha256(orphan_bytes).hexdigest()
            with mock.patch("meta_engine.documents.storage.sqlite3", sqlite3):
                with self.assertRaises(sqlite3.IntegrityError):
                    register_source_document(conn, db_path, project_id="MISSING_PROJ", report_id="r1", content=orphan_bytes, fmt=DocumentFormat.JATS_XML)
            orphan_path = db_path.parent / "sources" / "MISSING_PROJ" / f"r1-{sha[:16]}.xml"
            self.assertFalse(orphan_path.exists())

            # AI reviewer cannot verify; human reviewer can
            with self.assertRaises(PermissionError):
                record_human_verification_status(conn, project_id="p1", canonical_id=c1.canonical_id, reviewer_id="rev_ai", status=HumanVerificationStatus.VERIFIED)
            record_human_verification_status(conn, project_id="p1", canonical_id=c1.canonical_id, reviewer_id="rev_h", status=HumanVerificationStatus.VERIFIED, note="Checked")
            self.assertEqual(get_canonical_document(conn, c1.canonical_id).human_verification_status, HumanVerificationStatus.VERIFIED)

            # Tampered bytes detected
            (db_path.parent / s1.relative_path).write_bytes(b"corrupted")
            with self.assertRaises(ValueError):
                read_source_bytes(db_path, s1)
            conn.close()


if __name__ == "__main__":
    unittest.main()
