"""Immutable content-addressed source document storage (SQLite + filesystem)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from meta_engine.documents.models import DocumentFormat, SourceDocument

_FORMAT_EXT = {
    DocumentFormat.JATS_XML: ".xml",
    DocumentFormat.HTML: ".html",
    DocumentFormat.PDF: ".pdf",
    DocumentFormat.SCANNED_PDF: ".pdf",
    DocumentFormat.SUPPLEMENT: ".bin",
    DocumentFormat.UNKNOWN: ".bin",
}


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _resolve_root(db_path: Path) -> Path:
    return db_path.resolve().parent


def _relative_storage_path(
    project_id: str,
    report_id: str | None,
    sha256: str,
    fmt: DocumentFormat,
) -> Path:
    owner = (report_id or "standalone")[:12]
    ext = _FORMAT_EXT.get(fmt, ".bin")
    return Path("sources") / project_id / f"{owner}-{sha256[:16]}{ext}"


def write_immutable_source(
    db_path: Path,
    *,
    project_id: str,
    report_id: str | None,
    content: bytes,
    fmt: DocumentFormat,
) -> tuple[Path, Path, str, bool]:
    """Atomically write bytes to a content-addressed path without overwriting existing files.

    Returns `(absolute_path, relative_path, sha256, created_new)`.
    """
    sha = compute_sha256(content)
    rel = _relative_storage_path(project_id, report_id, sha, fmt)
    target = _resolve_root(db_path) / rel
    if target.exists():
        existing_sha = compute_sha256(target.read_bytes())
        if existing_sha != sha:
            raise RuntimeError(f"Content hash collision/corruption detected at {target}")
        return target, rel, sha, False

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{sha[:8]}.tmp")
    try:
        tmp.write_bytes(content)
        tmp.replace(target)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return target, rel, sha, True


def register_source_document(
    conn: sqlite3.Connection,
    db_path: Path,
    *,
    project_id: str,
    report_id: str | None,
    content: bytes,
    fmt: DocumentFormat,
    mime_type: str = "",
    acquisition_method: str = "upload",
    source_url: str | None = None,
    licence: str | None = None,
    licence_version: str | None = None,
    source_version: str = "",
    parent_source_id: str | None = None,
) -> SourceDocument:
    """Persist immutable raw bytes AND register in `source_documents` with crash-safe cleanup.

    - Deduplicates identical `(project_id, report_id, sha256)` without destroying provenance.
    - Increments `document_version` when a new hash arrives for the same `report_id` and `format`.
    - Cleans up newly written files if the DB insert fails.
    """
    sha = compute_sha256(content)
    existing = conn.execute(
        """
        SELECT source_document_id, project_id, report_id, parent_source_id, format, mime_type,
               acquisition_method, source_url, licence, licence_version, source_version,
               document_version, relative_path, sha256, byte_size, acquired_at
        FROM source_documents
        WHERE project_id = ? AND COALESCE(report_id, '') = COALESCE(?, '') AND sha256 = ?
        LIMIT 1
        """,
        (project_id, report_id, sha),
    ).fetchone()
    if existing:
        return SourceDocument(
            source_document_id=existing[0], project_id=existing[1], report_id=existing[2],
            parent_source_id=existing[3], format=DocumentFormat(existing[4]), mime_type=existing[5] or "",
            acquisition_method=existing[6], source_url=existing[7], licence=existing[8],
            licence_version=existing[9], source_version=existing[10] or "", document_version=existing[11],
            relative_path=existing[12], sha256=existing[13], byte_size=existing[14], acquired_at=existing[15],
        )

    abs_path, rel_path, sha, created_new = write_immutable_source(
        db_path, project_id=project_id, report_id=report_id, content=content, fmt=fmt,
    )
    max_ver = conn.execute(
        """
        SELECT COALESCE(MAX(document_version), 0)
        FROM source_documents
        WHERE project_id = ? AND COALESCE(report_id, '') = COALESCE(?, '') AND format = ?
        """,
        (project_id, report_id, fmt.value),
    ).fetchone()[0]
    doc = SourceDocument(
        project_id=project_id,
        report_id=report_id,
        parent_source_id=parent_source_id,
        format=fmt,
        mime_type=mime_type,
        acquisition_method=acquisition_method,
        source_url=source_url,
        licence=licence,
        licence_version=licence_version,
        source_version=source_version,
        document_version=int(max_ver) + 1,
        relative_path=rel_path.as_posix(),
        sha256=sha,
        byte_size=len(content),
    )
    try:
        conn.execute(
            """
            INSERT INTO source_documents (
                source_document_id, project_id, report_id, parent_source_id, format, mime_type,
                acquisition_method, source_url, licence, licence_version, source_version,
                document_version, relative_path, sha256, byte_size, acquired_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                doc.source_document_id, doc.project_id, doc.report_id, doc.parent_source_id,
                doc.format.value, doc.mime_type, doc.acquisition_method, doc.source_url,
                doc.licence, doc.licence_version, doc.source_version, doc.document_version,
                doc.relative_path, doc.sha256, doc.byte_size, doc.acquired_at,
            ),
        )
        conn.execute(
            """
            INSERT INTO audit_events (project_id, entity_type, entity_id, action, payload_json, created_at)
            VALUES (?, 'source_document', ?, 'registered', ?, ?)
            """,
            (
                doc.project_id,
                doc.source_document_id,
                json.dumps({"sha256": doc.sha256, "format": doc.format.value, "document_version": doc.document_version}),
                doc.acquired_at,
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        if created_new:
            abs_path.unlink(missing_ok=True)
        raise
    return doc


def read_source_bytes(db_path: Path, source: SourceDocument) -> bytes:
    """Read raw source bytes and verify SHA-256 integrity."""
    full = _resolve_root(db_path) / source.relative_path
    if not full.is_file():
        raise FileNotFoundError(f"Source file missing: {full}")
    data = full.read_bytes()
    if compute_sha256(data) != source.sha256:
        raise ValueError(f"Source integrity failure: SHA-256 mismatch for {source.source_document_id}")
    return data
