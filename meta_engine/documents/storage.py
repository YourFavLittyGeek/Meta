"""Immutable, path-confined content-addressed source document storage.

Security & transaction contract:
- Centralized path confinement (`validate_storage_identifier`, `resolve_confined_path`).
- Rejects traversal (`..`), absolute Unix/Windows/UNC paths, null bytes, separators,
  URL-encoded separators/traversal, empty IDs, and symlink escapes (fail closed).
- Uses `O_NOFOLLOW` on leaf opens where supported by the OS (reduces leaf symlink TOCTOU
  races; does not claim full OS-level immunity against concurrent parent-directory swaps).
- Caller-owned transactions: `register_source_document()` NEVER calls `conn.commit()` or
  bare `conn.rollback()`. It uses a unique SQLite `SAVEPOINT` so caller-owned pending work
  is never prematurely committed or discarded on failure.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

from meta_engine.documents.models import DocumentFormat, SourceDocument

_FORMAT_EXT = {
    DocumentFormat.JATS_XML: ".xml",
    DocumentFormat.HTML: ".html",
    DocumentFormat.PDF: ".pdf",
    DocumentFormat.SCANNED_PDF: ".pdf",
    DocumentFormat.SUPPLEMENT: ".bin",
    DocumentFormat.UNKNOWN: ".bin",
}

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_ENCODED_TRAVERSAL_RE = re.compile(r"%(?:2e|2f|5c)", re.IGNORECASE)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)


class PathConfinementError(ValueError):
    """Raised when an identifier or storage path violates containment rules."""


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def storage_root_for(db_path: Path) -> Path:
    return db_path.resolve().parent / "sources"


def validate_storage_identifier(value: str | None, field_name: str) -> str:
    """Strictly validate a filesystem identifier without silently sanitizing it."""
    if value is None:
        raise PathConfinementError(f"{field_name} cannot be None.")
    if not isinstance(value, str) or not value or value.strip() != value:
        raise PathConfinementError(f"Invalid {field_name}: empty or surrounding whitespace.")
    if "\x00" in value:
        raise PathConfinementError(f"Invalid {field_name}: contains null byte.")
    if "/" in value or "\\" in value:
        raise PathConfinementError(f"Invalid {field_name}: contains path separator.")
    if ".." in value:
        raise PathConfinementError(f"Invalid {field_name}: contains traversal sequence '..'.")
    if _WIN_DRIVE_RE.match(value):
        raise PathConfinementError(f"Invalid {field_name}: Windows drive prefix forbidden.")
    if _ENCODED_TRAVERSAL_RE.search(value):
        raise PathConfinementError(f"Invalid {field_name}: contains URL-encoded path sequence.")
    if not _SAFE_ID_RE.fullmatch(value):
        raise PathConfinementError(f"Invalid {field_name}: contains disallowed characters.")
    return value


def resolve_confined_path(storage_root: Path, relative_path: str | Path) -> Path:
    """Resolve `relative_path` strictly inside `storage_root`, rejecting symlinks and escapes."""
    raw = str(relative_path)
    if not raw or "\x00" in raw:
        raise PathConfinementError("Storage path is empty or contains null byte.")
    if "\\" in raw or _WIN_DRIVE_RE.match(raw) or raw.startswith(("/", "//")):
        raise PathConfinementError(f"Absolute or platform-unsafe storage path rejected: {raw!r}")
    if _ENCODED_TRAVERSAL_RE.search(raw):
        raise PathConfinementError(f"Encoded traversal sequence rejected: {raw!r}")

    parts = raw.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise PathConfinementError(f"Disallowed path segment in storage path: {raw!r}")

    root_resolved = storage_root.resolve()
    # Walk each component checking for symlinks before resolving
    cur = root_resolved
    for part in parts:
        cur = cur / part
        if cur.is_symlink():
            raise PathConfinementError(f"Symlink component rejected inside storage path: {raw!r}")

    resolved = cur.resolve()
    if not resolved.is_relative_to(root_resolved) or resolved == root_resolved:
        raise PathConfinementError(f"Path escapes storage root: {raw!r}")
    return resolved


def _relative_storage_path(
    project_id: str,
    report_id: str | None,
    sha256: str,
    fmt: DocumentFormat,
) -> str:
    safe_proj = validate_storage_identifier(project_id, "project_id")
    owner = "standalone" if report_id is None else validate_storage_identifier(report_id, "report_id")[:12]
    ext = _FORMAT_EXT.get(fmt, ".bin")
    return f"{safe_proj}/{owner}-{sha256[:16]}{ext}"


def _safe_read_file(target: Path) -> bytes:
    flags = os.O_RDONLY | _O_NOFOLLOW | _O_BINARY
    fd = os.open(str(target), flags)
    try:
        with os.fdopen(fd, "rb") as fh:
            return fh.read()
    except Exception:
        raise


def _safe_write_atomic(target: Path, content: bytes, sha: str) -> None:
    tmp = target.with_name(f".{target.name}.{sha[:8]}.{uuid4().hex[:6]}.tmp")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | _O_NOFOLLOW | _O_BINARY
    fd = os.open(str(tmp), flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp), str(target))
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def write_immutable_source(
    db_path: Path,
    *,
    project_id: str,
    report_id: str | None,
    content: bytes,
    fmt: DocumentFormat,
) -> tuple[Path, Path, str, bool]:
    """Atomically write bytes inside `sources/` root without overwriting existing files.

    Returns `(absolute_path, db_relative_path_under_db_dir, sha256, created_new)`.
    """
    sha = compute_sha256(content)
    root = storage_root_for(db_path)
    inner_rel = _relative_storage_path(project_id, report_id, sha, fmt)
    target = resolve_confined_path(root, inner_rel)
    db_rel = Path("sources") / inner_rel

    if target.exists():
        existing_sha = compute_sha256(_safe_read_file(target))
        if existing_sha != sha:
            raise RuntimeError(f"Content hash collision/corruption detected at {inner_rel}")
        return target, db_rel, sha, False

    root.mkdir(parents=True, exist_ok=True)
    if target.parent.is_symlink():
        raise PathConfinementError("Symlink directory rejected inside storage root.")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Re-verify confinement after directory creation
    target = resolve_confined_path(root, inner_rel)
    _safe_write_atomic(target, content, sha)
    return target, db_rel, sha, True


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
    """Persist immutable raw bytes and register in `source_documents` using a caller-owned transaction.

    Uses a SQLite SAVEPOINT — NEVER calls `conn.commit()` or bare `conn.rollback()`.
    Cleans up newly written files if the savepoint rolls back due to DB error.
    """
    validate_storage_identifier(project_id, "project_id")
    if report_id is not None:
        validate_storage_identifier(report_id, "report_id")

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

    abs_path, db_rel_path, sha, created_new = write_immutable_source(
        db_path, project_id=project_id, report_id=report_id, content=content, fmt=fmt,
    )
    sp = f"sp_src_{uuid4().hex[:10]}"
    conn.execute(f"SAVEPOINT {sp}")
    try:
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
            relative_path=db_rel_path.as_posix(),
            sha256=sha,
            byte_size=len(content),
        )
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
        conn.execute(f"RELEASE SAVEPOINT {sp}")
        return doc
    except Exception:
        conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
        conn.execute(f"RELEASE SAVEPOINT {sp}")
        if created_new:
            abs_path.unlink(missing_ok=True)
        raise


def read_source_bytes(db_path: Path, source: SourceDocument) -> bytes:
    """Read raw source bytes strictly confined inside `sources/` and verify SHA-256."""
    rel = source.relative_path
    if not rel or not rel.startswith("sources/"):
        raise PathConfinementError(f"Stored relative_path must start with 'sources/': {rel!r}")
    inner = rel[len("sources/"):]
    root = storage_root_for(db_path)
    full = resolve_confined_path(root, inner)
    if not full.is_file():
        raise FileNotFoundError(f"Source file missing: {inner}")
    data = _safe_read_file(full)
    if compute_sha256(data) != source.sha256:
        raise ValueError(f"Source integrity failure: SHA-256 mismatch for {source.source_document_id}")
    return data
