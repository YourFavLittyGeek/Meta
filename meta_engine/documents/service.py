"""Application integration service for DALIL's Scientific Document Intelligence Engine.

Transaction ownership contract:
- All service functions operate inside the CALLER'S transaction using uniquely named SQLite
  `SAVEPOINT`s and never commit. If no transaction is open they open one, which the caller must commit.
- Callers decide when to commit or roll back outer transactions, so unrelated pending writes
  are never prematurely committed or destroyed on failure.

Ingestion lifecycle (`extraction_runs.status`):
- `registered` -> `processing` -> (`complete` | `partial` | `failed`)
- Every attempt gets a distinct `extraction_run_id`.
- A failed parse or canonical insert marks the run `failed` without overwriting any prior
  successful `canonical_documents` row or duplicating `source_documents`.
- An unexpected exception is recorded as `failed` and then raised again. The record is part of the
  caller's transaction: catch the exception INSIDE `Database.transaction()` (or commit in the
  handler), because letting it leave that block rolls back the `failed` run as well.
- Error messages are truncated/sanitized so secrets or document text are not leaked.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from uuid import uuid4

from meta_engine.documents.anchors import resolve_anchor
from meta_engine.documents.jats import parse_jats_xml
from meta_engine.documents.models import (
    AnchorVerificationResult,
    CanonicalDocument,
    DocumentFormat,
    EvidenceAnchor,
    ExtractionCompleteness,
    HumanVerificationStatus,
    IngestionLifecycleState,
    ParseStatus,
    SourceDocument,
    new_id,
    utc_now_iso,
)
from meta_engine.documents.storage import begin_if_idle, read_source_bytes, register_source_document


def _safe_error_summary(exc: Exception) -> str:
    return f"{type(exc).__name__}: {str(exc)[:240]}"


def _lifecycle_for(canonical: CanonicalDocument) -> IngestionLifecycleState:
    if canonical.parse_status == ParseStatus.FAILED or canonical.extraction_completeness == ExtractionCompleteness.FAILED:
        return IngestionLifecycleState.FAILED
    if canonical.parse_status == ParseStatus.PARTIAL or canonical.extraction_completeness == ExtractionCompleteness.PARTIAL:
        return IngestionLifecycleState.PARTIAL
    return IngestionLifecycleState.COMPLETE


def ingest_jats_document(
    conn: sqlite3.Connection,
    db_path: Path,
    *,
    project_id: str,
    report_id: str | None,
    content: bytes,
    acquisition_method: str = "upload",
    source_url: str | None = None,
    source_version: str = "",
    parent_source_id: str | None = None,
) -> tuple[SourceDocument, CanonicalDocument]:
    """Register immutable JATS XML, execute a tracked lifecycle run, and store canonical output.

    Does NOT call `conn.commit()`. Uses savepoints so callers own the transaction boundary.
    """
    run_id = new_id()
    started = utc_now_iso()
    opened = begin_if_idle(conn)
    sp_reg = f"sp_ing_{uuid4().hex[:10]}"
    conn.execute(f"SAVEPOINT {sp_reg}")
    try:
        source = register_source_document(
            conn, db_path,
            project_id=project_id, report_id=report_id, content=content,
            fmt=DocumentFormat.JATS_XML, mime_type="application/xml",
            acquisition_method=acquisition_method, source_url=source_url,
            source_version=source_version, parent_source_id=parent_source_id,
        )
        conn.execute(
            """
            INSERT INTO extraction_runs (
                extraction_run_id, project_id, report_id, provider, model_name,
                parser_name, parser_version, status, started_at, source_document_id
            ) VALUES (?, ?, ?, 'deterministic', 'none', 'dalil_jats_xml', 'pending', ?, ?, ?)
            """,
            (run_id, project_id, report_id, IngestionLifecycleState.REGISTERED.value, started, source.source_document_id),
        )
        conn.execute(
            "UPDATE extraction_runs SET status = ? WHERE extraction_run_id = ?",
            (IngestionLifecycleState.PROCESSING.value, run_id),
        )
        conn.execute(f"RELEASE SAVEPOINT {sp_reg}")
    except Exception:
        conn.execute(f"ROLLBACK TO SAVEPOINT {sp_reg}")
        conn.execute(f"RELEASE SAVEPOINT {sp_reg}")
        if opened:
            conn.rollback()
        raise

    # Parse & persist canonical output inside its own savepoint so failure leaves run='failed'
    sp_can = f"sp_can_{uuid4().hex[:10]}"
    conn.execute(f"SAVEPOINT {sp_can}")
    try:
        canonical = parse_jats_xml(
            content,
            source_document_id=source.source_document_id,
            extraction_run_id=run_id,
            source_version=source_version,
        )
        completed = utc_now_iso()
        lifecycle = _lifecycle_for(canonical)
        conn.execute(
            """
            INSERT INTO canonical_documents (
                canonical_id, project_id, source_document_id, extraction_run_id, schema_version,
                parser_name, parser_version, parse_status, structural_completeness,
                publication_type, extraction_completeness, human_verification_status,
                document_status, canonical_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                canonical.canonical_id, project_id, source.source_document_id, run_id,
                canonical.schema_version, canonical.parser_name, canonical.parser_version,
                canonical.parse_status.value, canonical.structural_completeness.value,
                canonical.publication_type.value, canonical.extraction_completeness.value,
                canonical.human_verification_status.value, canonical.document_status.value,
                canonical.model_dump_json(), completed,
            ),
        )
        conn.execute(
            """
            UPDATE extraction_runs
            SET parser_name = ?, parser_version = ?, status = ?, completed_at = ?,
                parser_config_json = ?, warnings_json = ?, errors_json = ?, completeness_status = ?
            WHERE extraction_run_id = ?
            """,
            (
                canonical.parser_name, canonical.parser_version, lifecycle.value, completed,
                json.dumps(canonical.parser_config), json.dumps(canonical.warnings),
                json.dumps(canonical.errors), canonical.extraction_completeness.value, run_id,
            ),
        )
        conn.execute(f"RELEASE SAVEPOINT {sp_can}")
        return source, canonical
    except Exception as exc:
        conn.execute(f"ROLLBACK TO SAVEPOINT {sp_can}")
        conn.execute(f"RELEASE SAVEPOINT {sp_can}")
        conn.execute(
            """
            UPDATE extraction_runs
            SET status = ?, completed_at = ?, errors_json = ?, completeness_status = ?
            WHERE extraction_run_id = ?
            """,
            (
                IngestionLifecycleState.FAILED.value, utc_now_iso(),
                json.dumps([_safe_error_summary(exc)]),
                ExtractionCompleteness.FAILED.value, run_id,
            ),
        )
        raise


def get_canonical_document(conn: sqlite3.Connection, canonical_id: str, *, project_id: str | None = None) -> CanonicalDocument | None:
    """Load a canonical document. Callers acting for one project must pass `project_id`."""
    row = conn.execute(
        "SELECT canonical_json, human_verification_status FROM canonical_documents WHERE canonical_id = ? AND project_id = COALESCE(?, project_id)",
        (canonical_id, project_id),
    ).fetchone()
    if not row:
        return None
    doc = CanonicalDocument.model_validate_json(row[0])
    if row[1]:
        doc.human_verification_status = HumanVerificationStatus(row[1])
    return doc


def get_latest_run_status(conn: sqlite3.Connection, source_document_id: str) -> str | None:
    row = conn.execute(
        "SELECT status FROM extraction_runs WHERE source_document_id = ? ORDER BY rowid DESC LIMIT 1",
        (source_document_id,),
    ).fetchone()
    return str(row[0]) if row else None


def verify_stored_anchor(
    conn: sqlite3.Connection,
    db_path: Path,
    source: SourceDocument,
    anchor: EvidenceAnchor,
    *,
    expected_text: str | None = None,
) -> AnchorVerificationResult:
    raw = read_source_bytes(db_path, source)
    return resolve_anchor(raw, anchor, expected_text=expected_text)


def record_human_verification_status(
    conn: sqlite3.Connection,
    *,
    project_id: str,
    canonical_id: str,
    reviewer_id: str,
    status: HumanVerificationStatus,
    note: str = "",
) -> None:
    """Append human verification to `audit_events` inside caller-owned transaction."""
    row = conn.execute("SELECT is_ai FROM reviewers WHERE reviewer_id = ? AND project_id = ?", (reviewer_id, project_id)).fetchone()
    if row is None:
        raise ValueError("Reviewer not found in project.")
    if row[0] == 1:
        raise PermissionError("AI reviewer cannot verify a scientific document.")
    if conn.execute("SELECT 1 FROM canonical_documents WHERE canonical_id = ? AND project_id = ?", (canonical_id, project_id)).fetchone() is None:
        raise ValueError("Canonical document not found in project.")
    begin_if_idle(conn)
    sp = f"sp_ver_{uuid4().hex[:10]}"
    conn.execute(f"SAVEPOINT {sp}")
    try:
        conn.execute(
            """
            INSERT INTO audit_events (project_id, actor_reviewer_id, entity_type, entity_id, action, payload_json, created_at)
            VALUES (?, ?, 'canonical_document', ?, 'human_verification', ?, ?)
            """,
            (project_id, reviewer_id, canonical_id, json.dumps({"status": status.value, "note": note}), utc_now_iso()),
        )
        conn.execute(
            "UPDATE canonical_documents SET human_verification_status = ? WHERE canonical_id = ? AND project_id = ?",
            (status.value, canonical_id, project_id),
        )
        conn.execute(f"RELEASE SAVEPOINT {sp}")
    except Exception:
        conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
        conn.execute(f"RELEASE SAVEPOINT {sp}")
        raise
