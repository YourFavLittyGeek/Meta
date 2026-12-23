"""Application integration service for DALIL's Scientific Document Intelligence Engine."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from meta_engine.documents.anchors import resolve_anchor
from meta_engine.documents.jats import parse_jats_xml
from meta_engine.documents.models import (
    AnchorVerificationResult,
    CanonicalDocument,
    DocumentFormat,
    EvidenceAnchor,
    HumanVerificationStatus,
    SourceDocument,
    new_id,
    utc_now_iso,
)
from meta_engine.documents.storage import read_source_bytes, register_source_document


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
    """Register immutable JATS XML bytes, track extraction_run, parse, and store canonical doc."""
    run_id = new_id()
    started = utc_now_iso()
    source = register_source_document(
        conn, db_path,
        project_id=project_id, report_id=report_id, content=content,
        fmt=DocumentFormat.JATS_XML, mime_type="application/xml",
        acquisition_method=acquisition_method, source_url=source_url,
        source_version=source_version, parent_source_id=parent_source_id,
    )
    canonical = parse_jats_xml(
        content,
        source_document_id=source.source_document_id,
        extraction_run_id=run_id,
        source_version=source_version,
    )
    completed = utc_now_iso()
    conn.execute(
        """
        INSERT INTO extraction_runs (
            extraction_run_id, project_id, report_id, provider, model_name,
            parser_name, parser_version, status, started_at, completed_at,
            source_document_id, parser_config_json, warnings_json, errors_json, completeness_status
        ) VALUES (?, ?, ?, 'deterministic', 'none', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id, project_id, report_id,
            canonical.parser_name, canonical.parser_version,
            canonical.parse_status.value, started, completed,
            source.source_document_id,
            json.dumps(canonical.parser_config),
            json.dumps(canonical.warnings),
            json.dumps(canonical.errors),
            canonical.extraction_completeness.value,
        ),
    )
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
    conn.commit()
    return source, canonical


def get_canonical_document(conn: sqlite3.Connection, canonical_id: str) -> CanonicalDocument | None:
    row = conn.execute(
        "SELECT canonical_json, human_verification_status FROM canonical_documents WHERE canonical_id = ?",
        (canonical_id,),
    ).fetchone()
    if not row:
        return None
    doc = CanonicalDocument.model_validate_json(row[0])
    if row[1]:
        doc.human_verification_status = HumanVerificationStatus(row[1])
    return doc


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
    """Append human verification event to `audit_events` (rejects AI reviewers)."""
    row = conn.execute("SELECT is_ai FROM reviewers WHERE reviewer_id = ? AND project_id = ?", (reviewer_id, project_id)).fetchone()
    if row is None:
        raise ValueError("Reviewer not found in project.")
    if row[0] == 1:
        raise PermissionError("AI reviewer cannot verify a scientific document.")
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
    conn.commit()
