"""Targeted tests for P2 corrective pass: path confinement, transaction ownership, and ingestion recovery."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from meta_engine.core.migrations import migrate_database
from meta_engine.documents import (
    DocumentFormat,
    IngestionLifecycleState,
    PathConfinementError,
    SourceDocument,
    get_canonical_document,
    get_latest_run_status,
    ingest_jats_document,
    read_source_bytes,
    register_source_document,
    resolve_confined_path,
    validate_storage_identifier,
)
from meta_engine.documents.storage import storage_root_for, write_immutable_source

VALID_XML = b"""<?xml version="1.0"?><article article-type="research-article"><front><article-meta><title-group><article-title>Valid Title</article-title></title-group><contrib-group content-type="author"><contrib><name><surname>A</surname><given-names>B</given-names></name></contrib></contrib-group></article-meta></front><body><sec><title>S1</title><p>P1</p></sec><sec><title>S2</title><p>P2</p></sec></body><back><ref-list><ref id="r1"><mixed-citation>Ref</mixed-citation></ref></ref-list></back></article>"""


def _setup_db(tmp: str) -> tuple[Path, sqlite3.Connection]:
    db_path = Path(tmp) / "p2.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON")
    migrate_database(conn)
    conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('proj_1', 'P', '{}', '{}', '2026-01-01T00:00:00Z')")
    conn.execute("INSERT INTO reports (report_id, project_id, title, created_at) VALUES ('rep_1', 'proj_1', 'R', '2026-01-01T00:00:00Z')")
    conn.commit()
    return db_path, conn


class TestFilesystemConfinement(unittest.TestCase):
    def test_malicious_identifiers_rejected_explicitly(self) -> None:
        bad_ids = [
            "", "   ", " proj_1", "proj_1 ", None,
            "../etc", "..", "a/b", "a\\b", "/etc/passwd",
            "C:\\Windows", "C:evil", "\\\\server\\share\\file",
            "proj%2e%2e", "proj%2f1", "proj%5c1", "proj\x00evil",
            ".hidden", "-flag", "bad id",
        ]
        for bad in bad_ids:
            with self.assertRaises(PathConfinementError, msg=f"Expected rejection for {bad!r}"):
                validate_storage_identifier(bad, "project_id")
        self.assertEqual(validate_storage_identifier("proj_1.v2-ok", "project_id"), "proj_1.v2-ok")

    def test_resolve_confined_path_rejects_traversal_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sources"
            outside = Path(tmp) / "secret.txt"
            outside.write_bytes(b"TOP_SECRET")
            root.mkdir()

            for bad in ("", "../secret.txt", "a/../../secret.txt", "/etc/passwd", "//server/share", "C:/win", "a\\b", "a/%2e%2e/b", "a\x00b", "a//b", "./a"):
                with self.assertRaises(PathConfinementError, msg=f"Expected rejection for {bad!r}"):
                    resolve_confined_path(root, bad)

            # Symlink pointing outside root must be rejected
            link = root / "escape.xml"
            os.symlink(str(outside), str(link))
            with self.assertRaises(PathConfinementError):
                resolve_confined_path(root, "escape.xml")

    def test_tampered_db_path_and_write_escape_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            outside = Path(tmp) / "outside.txt"
            outside.write_bytes(b"SENSITIVE")
            fake_src = SourceDocument(
                project_id="proj_1", report_id="rep_1", format=DocumentFormat.JATS_XML,
                relative_path="../outside.txt", sha256=hashlib.sha256(b"SENSITIVE").hexdigest(), byte_size=9,
            )
            with self.assertRaises(PathConfinementError):
                read_source_bytes(db_path, fake_src)
            with self.assertRaises(PathConfinementError):
                write_immutable_source(db_path, project_id="../evil", report_id="rep_1", content=b"x", fmt=DocumentFormat.JATS_XML)
            # Outside symlink under sources/proj_1/ must be rejected on read
            proj_dir = storage_root_for(db_path) / "proj_1"
            proj_dir.mkdir(parents=True, exist_ok=True)
            os.symlink(str(outside), str(proj_dir / "sym.xml"))
            sym_src = fake_src.model_copy(update={"relative_path": "sources/proj_1/sym.xml"})
            with self.assertRaises(PathConfinementError):
                read_source_bytes(db_path, sym_src)
            conn.close()


class TestTransactionOwnership(unittest.TestCase):
    def test_caller_owned_commit_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            # Unrelated caller pending write
            conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('caller_p', 'Caller', '{}', '{}', '2026-01-01T00:00:00Z')")
            # Successful service call must NOT commit caller's pending work
            src, can = ingest_jats_document(conn, db_path, project_id="proj_1", report_id="rep_1", content=VALID_XML)
            # Roll back outer transaction -> BOTH caller write and ingested records disappear
            conn.rollback()
            self.assertIsNone(conn.execute("SELECT 1 FROM projects WHERE project_id='caller_p'").fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM source_documents WHERE source_document_id=?", (src.source_document_id,)).fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM canonical_documents WHERE canonical_id=?", (can.canonical_id,)).fetchone())

            # Now test failed service call preserves unrelated caller pending work
            conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('caller_keep', 'Keep', '{}', '{}', '2026-01-01T00:00:00Z')")
            with self.assertRaises(PathConfinementError):
                register_source_document(conn, db_path, project_id="../bad", report_id="rep_1", content=b"x", fmt=DocumentFormat.JATS_XML)
            conn.commit()
            self.assertIsNotNone(conn.execute("SELECT 1 FROM projects WHERE project_id='caller_keep'").fetchone())
            conn.close()


class TestPartialIngestionRecovery(unittest.TestCase):
    def test_failure_boundaries_retry_and_version_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            # 1. File written, DB insert fails (missing project FK) -> orphan cleaned up
            orphan = b"<article>orphan</article>"
            sha = hashlib.sha256(orphan).hexdigest()
            with self.assertRaises(sqlite3.IntegrityError):
                register_source_document(conn, db_path, project_id="nonexistent", report_id="rep_1", content=orphan, fmt=DocumentFormat.JATS_XML)
            self.assertFalse((storage_root_for(db_path) / "nonexistent" / f"rep_1-{sha[:16]}.xml").exists())

            # 2. Successful v1 ingestion committed by caller
            s1, c1 = ingest_jats_document(conn, db_path, project_id="proj_1", report_id="rep_1", content=VALID_XML, source_version="v1")
            conn.commit()
            self.assertEqual(get_latest_run_status(conn, s1.source_document_id), IngestionLifecycleState.COMPLETE.value)

            # 3. Duplicate ingestion does not duplicate source_documents
            s_dup, _ = ingest_jats_document(conn, db_path, project_id="proj_1", report_id="rep_1", content=VALID_XML, source_version="v1")
            conn.commit()
            self.assertEqual(s_dup.source_document_id, s1.source_document_id)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_documents").fetchone()[0], 1)

            # 4. New v2 fails during parse/canonical insert -> run marked 'failed', v1 canonical doc untouched!
            v2_bad = VALID_XML.replace(b"Valid Title", b"V2 Title")
            with mock.patch("meta_engine.documents.service.parse_jats_xml", side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    ingest_jats_document(conn, db_path, project_id="proj_1", report_id="rep_1", content=v2_bad, source_version="v2")
            conn.commit()
            self.assertEqual(get_canonical_document(conn, c1.canonical_id).title, "Valid Title")
            bad_src_id = conn.execute("SELECT source_document_id FROM source_documents WHERE document_version=2").fetchone()[0]
            self.assertEqual(get_latest_run_status(conn, bad_src_id), IngestionLifecycleState.FAILED.value)

            # 5. Retry v2 succeeds cleanly without duplicating source_documents
            s2, c2 = ingest_jats_document(conn, db_path, project_id="proj_1", report_id="rep_1", content=v2_bad, source_version="v2")
            conn.commit()
            self.assertEqual(s2.source_document_id, bad_src_id)
            self.assertEqual(get_latest_run_status(conn, s2.source_document_id), IngestionLifecycleState.COMPLETE.value)
            self.assertEqual(get_canonical_document(conn, c2.canonical_id).title, "V2 Title")
            self.assertEqual(get_canonical_document(conn, c1.canonical_id).title, "Valid Title")
            conn.close()


if __name__ == "__main__":
    unittest.main()
