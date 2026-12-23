"""Immutable, path-confined content-addressed source document storage.

Security & transaction contract:
- Validates the storage root itself BEFORE resolving or trusting it: rejects symlinked,
  dangling-symlink, non-directory, or escaping storage roots (fail closed).
- Centralized path confinement (`validate_storage_identifier`, `validate_storage_root`,
  `resolve_confined_path`).
- Rejects traversal (`..`), absolute Unix/Windows/UNC paths, null bytes, separators,
  URL-encoded separators/traversal, empty IDs, and symlink escapes on reads AND writes.
- Uses `O_NOFOLLOW` on leaf opens where supported by the OS (reduces leaf symlink TOCTOU
  races; does not claim full OS-level immunity against concurrent parent-directory swaps).
- Duplicate registration policy: verifies the existing stored file's confinement, existence,
  regular-file type, byte size, and SHA-256 against both the DB record and incoming bytes.
  * If missing (and incoming bytes match DB hash/size): safely restores atomically inside
    the confined storage root and re-verifies SHA-256 & byte size.
  * If corrupted (wrong hash/size or non-regular file): fails explicitly with
    `SourceIntegrityError` (never silently overwrites corrupted evidence or returns success).
- Caller-owned transactions: `register_source_document()` never commits. It uses a unique SQLite
  `SAVEPOINT` so caller-owned pending work is never prematurely committed or discarded on failure.
  Releasing an OUTERMOST savepoint commits in SQLite, so `begin_if_idle()` opens a transaction
  first when the caller has none. Only such a self-opened, still empty one is ever rolled back.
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
    """Raised when an identifier, storage root, or storage path violates containment rules."""


class SourceIntegrityError(ValueError):
    """Raised when a stored source document fails existence, size, type, or SHA-256 checks."""


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def begin_if_idle(conn: sqlite3.Connection) -> bool:
    """Open a write transaction for the caller to commit, unless one is already open.

    IMMEDIATE (as in `Database.transaction()`) so version numbers and files of two writers cannot interleave.
    """
    if conn.in_transaction:
        return False
    conn.execute("BEGIN IMMEDIATE")
    return True


def storage_root_for(db_path: Path) -> Path:
    return db_path.resolve().parent / "sources"


def validate_storage_root(
    storage_root: Path,
    *,
    expected_parent: Path | None = None,
    create: bool = False,
) -> Path:
    """Validate `storage_root` BEFORE resolving or trusting it.

    Rejects:
    - A symlink or dangling symlink storage root.
    - An existing non-directory path.
    - A path whose resolved location escapes `expected_parent` (or equals it).
    """
    if storage_root.is_symlink():
        raise PathConfinementError(f"Storage root must not be a symlink: {storage_root}")

    if os.path.lexists(str(storage_root)) and not storage_root.is_dir():
        raise PathConfinementError(f"Storage root exists but is not a directory: {storage_root}")

    if expected_parent is not None:
        if expected_parent.is_symlink():
            raise PathConfinementError(f"Expected storage parent must not be a symlink: {expected_parent}")
        parent_resolved = expected_parent.resolve()
        # Resolve without trusting a symlinked root (already checked above)
        root_resolved = storage_root.resolve()
        if not root_resolved.is_relative_to(parent_resolved) or root_resolved == parent_resolved:
            raise PathConfinementError(
                f"Storage root escapes expected parent directory: {storage_root}"
            )
    else:
        root_resolved = storage_root.resolve()

    if create and not os.path.lexists(str(storage_root)):
        storage_root.mkdir(parents=True, exist_ok=True)
        # Re-validate immediately after creation
        if storage_root.is_symlink() or not storage_root.is_dir():
            raise PathConfinementError(f"Storage root failed post-creation validation: {storage_root}")
        root_resolved = storage_root.resolve()
        if expected_parent is not None:
            parent_resolved = expected_parent.resolve()
            if not root_resolved.is_relative_to(parent_resolved) or root_resolved == parent_resolved:
                raise PathConfinementError(
                    f"Storage root escaped expected parent after creation: {storage_root}"
                )
    return root_resolved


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


def resolve_confined_path(
    storage_root: Path,
    relative_path: str | Path,
    *,
    expected_parent: Path | None = None,
) -> Path:
    """Validate `storage_root` first, then resolve `relative_path` strictly inside it."""
    root_resolved = validate_storage_root(storage_root, expected_parent=expected_parent, create=False)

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
    with os.fdopen(fd, "rb") as fh:
        return fh.read()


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
    """Atomically write bytes inside validated `sources/` root without overwriting existing files.

    Returns `(absolute_path, db_relative_path_under_db_dir, sha256, created_new)`.
    """
    sha = compute_sha256(content)
    db_parent = db_path.resolve().parent
    root = db_parent / "sources"
    inner_rel = _relative_storage_path(project_id, report_id, sha, fmt)
    # Validate root before creating or writing anything
    validate_storage_root(root, expected_parent=db_parent, create=True)
    target = resolve_confined_path(root, inner_rel, expected_parent=db_parent)
    db_rel = Path("sources") / inner_rel

    if os.path.lexists(str(target)):
        if target.is_symlink() or not target.is_file():
            raise PathConfinementError(f"Destination exists but is not a regular file: {inner_rel}")
        existing_data = _safe_read_file(target)
        existing_sha = compute_sha256(existing_data)
        if existing_sha != sha:
            raise SourceIntegrityError(f"Content hash collision/corruption detected at {inner_rel}")
        return target, db_rel, sha, False

    if target.parent.is_symlink():
        raise PathConfinementError("Symlink directory rejected inside storage root.")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Re-verify root and confinement after directory creation
    validate_storage_root(root, expected_parent=db_parent, create=False)
    target = resolve_confined_path(root, inner_rel, expected_parent=db_parent)
    _safe_write_atomic(target, content, sha)
    return target, db_rel, sha, True


def _verify_or_restore_existing(
    db_path: Path,
    doc: SourceDocument,
    incoming_content: bytes,
    incoming_sha: str,
) -> None:
    """Verify an existing duplicate DB record's underlying file; safely restore if missing."""
    if doc.sha256 != incoming_sha:
        raise SourceIntegrityError(
            f"Duplicate record SHA-256 mismatch for {doc.source_document_id}: "
            f"db={doc.sha256[:12]} incoming={incoming_sha[:12]}"
        )
    if doc.byte_size != len(incoming_content):
        raise SourceIntegrityError(
            f"Duplicate record byte_size mismatch for {doc.source_document_id}: "
            f"db={doc.byte_size} incoming={len(incoming_content)}"
        )

    rel = doc.relative_path
    if not rel or not rel.startswith("sources/"):
        raise PathConfinementError(f"Stored relative_path must start with 'sources/': {rel!r}")
    inner = rel[len("sources/"):]
    db_parent = db_path.resolve().parent
    root = db_parent / "sources"
    # Validate root and path BEFORE touching the filesystem
    validate_storage_root(root, expected_parent=db_parent, create=True)
    full = resolve_confined_path(root, inner, expected_parent=db_parent)

    if os.path.lexists(str(full)):
        if full.is_symlink() or not full.is_file():
            raise PathConfinementError(f"Stored source is not a regular file: {inner}")
        disk_bytes = _safe_read_file(full)
        if len(disk_bytes) != doc.byte_size:
            raise SourceIntegrityError(
                f"Stored source byte_size mismatch for {doc.source_document_id}: "
                f"expected={doc.byte_size} actual={len(disk_bytes)}"
            )
        disk_sha = compute_sha256(disk_bytes)
        if disk_sha != doc.sha256:
            raise SourceIntegrityError(
                f"Stored source SHA-256 mismatch for {doc.source_document_id}: "
                f"expected={doc.sha256[:12]} actual={disk_sha[:12]}"
            )
        return

    # File is missing on disk: safely restore atomically from verified incoming bytes
    if full.parent.is_symlink():
        raise PathConfinementError("Symlink directory rejected inside storage root.")
    full.parent.mkdir(parents=True, exist_ok=True)
    validate_storage_root(root, expected_parent=db_parent, create=False)
    full = resolve_confined_path(root, inner, expected_parent=db_parent)
    _safe_write_atomic(full, incoming_content, incoming_sha)
    restored = _safe_read_file(full)
    if len(restored) != doc.byte_size or compute_sha256(restored) != doc.sha256:
        raise SourceIntegrityError(f"Restored source failed verification for {doc.source_document_id}")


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

    Never commits: the caller does, even if no transaction was open before (see `begin_if_idle`).
    Verifies duplicate records' underlying files (restoring safely if missing, failing if corrupted).
    The same bytes are the same record only for the same project, report, format and parent.
    """
    validate_storage_identifier(project_id, "project_id")
    if report_id is not None:
        validate_storage_identifier(report_id, "report_id")

    opened = begin_if_idle(conn)
    try:
        return _register_in_transaction(
            conn, db_path, project_id=project_id, report_id=report_id, content=content, fmt=fmt, mime_type=mime_type,
            acquisition_method=acquisition_method, source_url=source_url, licence=licence, licence_version=licence_version,
            source_version=source_version, parent_source_id=parent_source_id,
        )
    except Exception:
        if opened and conn.in_transaction:
            conn.rollback()
        raise


def _register_in_transaction(
    conn: sqlite3.Connection,
    db_path: Path,
    *,
    project_id: str,
    report_id: str | None,
    content: bytes,
    fmt: DocumentFormat,
    mime_type: str,
    acquisition_method: str,
    source_url: str | None,
    licence: str | None,
    licence_version: str | None,
    source_version: str,
    parent_source_id: str | None,
) -> SourceDocument:
    sha = compute_sha256(content)
    existing = conn.execute(
        """
        SELECT source_document_id, project_id, report_id, parent_source_id, format, mime_type,
               acquisition_method, source_url, licence, licence_version, source_version,
               document_version, relative_path, sha256, byte_size, acquired_at
        FROM source_documents
        WHERE project_id = ? AND COALESCE(report_id, '') = COALESCE(?, '') AND sha256 = ? AND format = ?
          AND (? IS NULL OR parent_source_id = ?)
        ORDER BY document_version
        LIMIT 1
        """,
        (project_id, report_id, sha, fmt.value, parent_source_id, parent_source_id),
    ).fetchone()
    if existing:
        existing_doc = SourceDocument(
            source_document_id=existing[0], project_id=existing[1], report_id=existing[2],
            parent_source_id=existing[3], format=DocumentFormat(existing[4]), mime_type=existing[5] or "",
            acquisition_method=existing[6], source_url=existing[7], licence=existing[8],
            licence_version=existing[9], source_version=existing[10] or "", document_version=existing[11],
            relative_path=existing[12], sha256=existing[13], byte_size=existing[14], acquired_at=existing[15],
        )
        _verify_or_restore_existing(db_path, existing_doc, content, sha)
        return existing_doc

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
    """Read raw source bytes strictly confined inside validated `sources/` and verify SHA-256."""
    rel = source.relative_path
    if not rel or not rel.startswith("sources/"):
        raise PathConfinementError(f"Stored relative_path must start with 'sources/': {rel!r}")
    inner = rel[len("sources/"):]
    db_parent = db_path.resolve().parent
    root = db_parent / "sources"
    # Validate root explicitly before resolving or reading
    validate_storage_root(root, expected_parent=db_parent, create=False)
    full = resolve_confined_path(root, inner, expected_parent=db_parent)
    if not os.path.lexists(str(full)):
        raise FileNotFoundError(f"Source file missing: {inner}")
    if full.is_symlink() or not full.is_file():
        raise PathConfinementError(f"Stored source is not a regular file: {inner}")
    data = _safe_read_file(full)
    if len(data) != source.byte_size:
        raise SourceIntegrityError(
            f"Source integrity failure: byte_size mismatch for {source.source_document_id}"
        )
    if compute_sha256(data) != source.sha256:
        raise SourceIntegrityError(
            f"Source integrity failure: SHA-256 mismatch for {source.source_document_id}"
        )
    return data
