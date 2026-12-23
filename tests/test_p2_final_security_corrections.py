"""Targeted tests for P2 final security corrections:
- Correction A: Storage-root symlink / dangling symlink / non-directory / escape rejection.
- Correction B: Duplicate source registration integrity verification & safe missing-file restore.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from meta_engine.core.migrations import migrate_database
from meta_engine.documents import (
    DocumentFormat,
    PathConfinementError,
    SourceIntegrityError,
    get_canonical_document,
    ingest_jats_document,
    read_source_bytes,
    register_source_document,
    resolve_confined_path,
    validate_storage_root,
)
from meta_engine.documents.storage import storage_root_for, write_immutable_source

VALID_XML = (
    b'<?xml version="1.0"?><article article-type="research-article">'
    b"<front><article-meta><title-group><article-title>Integrity Paper</article-title></title-group>"
    b'<contrib-group content-type="author"><contrib><name><surname>Lee</surname><given-names>J</given-names></name></contrib></contrib-group>'
    b"</article-meta></front><body><sec><title>S1</title><p>P1</p></sec><sec><title>S2</title><p>P2</p></sec></body>"
    b'<back><ref-list><ref id="r1"><mixed-citation>Ref 1</mixed-citation></ref></ref-list></back></article>'
)


def _setup_db(tmp: str) -> tuple[Path, sqlite3.Connection]:
    db_path = Path(tmp) / "db" / "dalil.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON")
    migrate_database(conn)
    conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('p1', 'P', '{}', '{}', '2026-01-01T00:00:00Z')")
    conn.execute("INSERT INTO reports (report_id, project_id, title, created_at) VALUES ('r1', 'p1', 'R', '2026-01-01T00:00:00Z')")
    conn.commit()
    return db_path, conn


class TestStorageRootSymlinkRejection(unittest.TestCase):
    def test_normal_storage_root_works_and_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            src = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            self.assertEqual(read_source_bytes(db_path, src), VALID_XML)
            conn.close()

    def test_symlinked_storage_root_rejected_on_write_and_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            outside = Path(tmp) / "external_dir"
            outside.mkdir()
            root = storage_root_for(db_path)
            os.symlink(str(outside), str(root))

            with self.assertRaises(PathConfinementError):
                validate_storage_root(root, expected_parent=db_path.parent, create=True)
            with self.assertRaises(PathConfinementError):
                resolve_confined_path(root, "p1/file.xml", expected_parent=db_path.parent)
            with self.assertRaises(PathConfinementError):
                write_immutable_source(db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            with self.assertRaises(PathConfinementError):
                register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            self.assertEqual(list(outside.iterdir()), [])  # nothing written outside
            conn.close()

    def test_dangling_and_nondir_storage_root_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, _ = _setup_db(tmp)
            root = storage_root_for(db_path)
            os.symlink(str(Path(tmp) / "does_not_exist"), str(root))
            with self.assertRaises(PathConfinementError):
                validate_storage_root(root, expected_parent=db_path.parent, create=True)
            root.unlink()
            root.write_bytes(b"not a directory")
            with self.assertRaises(PathConfinementError):
                validate_storage_root(root, expected_parent=db_path.parent, create=True)

    def test_replacing_existing_root_with_symlink_blocks_read_and_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            src = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            outside = Path(tmp) / "outside_copy"
            root = storage_root_for(db_path)
            shutil.move(str(root), str(outside))
            os.symlink(str(outside), str(root))

            with self.assertRaises(PathConfinementError):
                read_source_bytes(db_path, src)
            with self.assertRaises(PathConfinementError):
                register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.close()


class TestDuplicateSourceIntegrity(unittest.TestCase):
    def test_duplicate_valid_file_returns_existing_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            s1, c1 = ingest_jats_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML)
            conn.commit()
            s2 = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            self.assertEqual(s2.source_document_id, s1.source_document_id)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_documents").fetchone()[0], 1)
            self.assertEqual(get_canonical_document(conn, c1.canonical_id).title, "Integrity Paper")
            conn.close()

    def test_duplicate_missing_file_safely_restores_and_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            s1 = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            full_path = db_path.parent / s1.relative_path
            full_path.unlink()
            self.assertFalse(full_path.exists())

            s2 = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            self.assertEqual(s2.source_document_id, s1.source_document_id)
            self.assertTrue(full_path.is_file())
            self.assertEqual(read_source_bytes(db_path, s2), VALID_XML)
            conn.close()

    def test_duplicate_corrupted_file_fails_explicitly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            s1 = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            full_path = db_path.parent / s1.relative_path
            full_path.write_bytes(b"X" * len(VALID_XML))  # same size, wrong SHA-256

            with self.assertRaises(SourceIntegrityError):
                register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            # Corrupted evidence on disk is NOT silently overwritten
            self.assertEqual(full_path.read_bytes(), b"X" * len(VALID_XML))

            full_path.write_bytes(b"short")  # wrong byte_size
            with self.assertRaises(SourceIntegrityError):
                register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.close()

    def test_duplicate_tampered_db_path_and_byte_size_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            s1 = register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            # Tamper byte_size in DB
            conn.execute("UPDATE source_documents SET byte_size = 1 WHERE source_document_id = ?", (s1.source_document_id,))
            with self.assertRaises(SourceIntegrityError):
                register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.execute("UPDATE source_documents SET byte_size = ? WHERE source_document_id = ?", (len(VALID_XML), s1.source_document_id))

            # Tamper relative_path to escape root
            conn.execute("UPDATE source_documents SET relative_path = 'sources/../outside.xml' WHERE source_document_id = ?", (s1.source_document_id,))
            with self.assertRaises(PathConfinementError):
                register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.close()

    def test_duplicate_recovery_preserves_caller_transaction_and_prior_versions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path, conn = _setup_db(tmp)
            s1, c1 = ingest_jats_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, source_version="v1")
            conn.commit()
            (db_path.parent / s1.relative_path).write_bytes(b"corrupted" * 10)
            conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('p_keep', 'Keep', '{}', '{}', '2026-01-01T00:00:00Z')")
            with self.assertRaises(SourceIntegrityError):
                register_source_document(conn, db_path, project_id="p1", report_id="r1", content=VALID_XML, fmt=DocumentFormat.JATS_XML)
            conn.commit()
            self.assertIsNotNone(conn.execute("SELECT 1 FROM projects WHERE project_id='p_keep'").fetchone())
            self.assertEqual(get_canonical_document(conn, c1.canonical_id).title, "Integrity Paper")
            conn.close()


if __name__ == "__main__":
    unittest.main()
