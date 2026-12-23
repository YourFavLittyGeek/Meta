"""Thin shared application services used identically by both the GUI and CLI.

Keeps business logic, protocol versioning, backup/restore, and project overview
out of Streamlit callbacks and argparse handlers so both interfaces enforce the
same validation and provenance guarantees without direct SQL in UI code.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from meta_engine.core.db import Database
from meta_engine.core.migrations import backup_database
from meta_engine.core.models import Criteria, PICO, Project, ProtocolVersion, SearchRun, utc_now_iso


def create_project_with_protocol(
    db: Database,
    *,
    title: str,
    research_question: str = "",
    pico: PICO | None = None,
    criteria: Criteria | None = None,
    author_reviewer_id: str | None = None,
    amendment_note: str = "Initial protocol",
) -> tuple[Project, ProtocolVersion]:
    """Create a project and its initial immutable ProtocolVersion atomically."""
    p = pico or PICO()
    c = criteria or Criteria()
    with db.transaction():
        project = db.create_project(
            Project(
                title=title.strip(),
                research_question=research_question.strip(),
                pico=p,
                criteria=c,
            )
        )
        pv = db.get_latest_protocol_version(project.project_id)
        if pv is None:
            pv = db.create_protocol_version(
                project_id=project.project_id,
                research_question=project.research_question,
                pico=p,
                criteria=c,
                author_reviewer_id=author_reviewer_id,
                amendment_note=amendment_note,
            )
    return project, pv


def update_project_protocol(
    db: Database,
    project_id: str,
    *,
    research_question: str,
    pico: PICO,
    criteria: Criteria,
    author_reviewer_id: str | None = None,
    amendment_note: str = "Protocol updated",
) -> tuple[Project, ProtocolVersion]:
    """Amend a project protocol by recording a new immutable ProtocolVersion and updating the snapshot."""
    existing = db.get_project(project_id)
    if existing is None:
        raise ValueError(f"Project '{project_id}' not found.")

    with db.transaction():
        pv = db.create_protocol_version(
            project_id=project_id,
            research_question=research_question.strip(),
            pico=pico,
            criteria=criteria,
            author_reviewer_id=author_reviewer_id,
            amendment_note=amendment_note,
        )
        db.conn.execute(
            """
            UPDATE projects
            SET research_question = ?, pico_json = ?, criteria_json = ?
            WHERE project_id = ?
            """,
            (
                research_question.strip(),
                json.dumps(pico.model_dump()),
                json.dumps(criteria.model_dump()),
                project_id,
            ),
        )
        db.append_audit_event(
            project_id=project_id,
            entity_type="protocol_version",
            entity_id=pv.protocol_version_id,
            action="amended",
            actor_reviewer_id=author_reviewer_id,
            payload={"version_number": pv.version_number, "amendment_note": amendment_note},
            _commit=False,
        )
    updated = db.get_project(project_id)
    assert updated is not None
    return updated, pv


def get_project_overview(db: Database, project_id: str) -> dict[str, Any]:
    """Return live counts for a project directly from persisted database state."""
    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")
    runs = db.list_search_runs(project_id)
    raw_records = db.list_raw_records(project_id)
    canonical = db.list_canonical_studies(project_id)
    reports = db.list_reports(project_id)
    studies = db.list_studies(project_id)
    pvs = db.list_protocol_versions(project_id)
    reviewers = db.list_reviewers(project_id)
    fields = db.list_extraction_fields(project_id)
    return {
        "project_id": project.project_id,
        "title": project.title,
        "research_question": project.research_question,
        "protocol_versions": len(pvs),
        "latest_protocol_version": pvs[-1].version_number if pvs else 0,
        "reviewers": len(reviewers),
        "search_runs": len(runs),
        "incomplete_search_runs": sum(1 for r in runs if r.status.value in ("partial", "failed", "running") or r.is_partial is True),
        "raw_records": len(raw_records),
        "canonical_studies": len(canonical),
        "reports": len(reports),
        "studies": len(studies),
        "extraction_fields": len(fields),
    }


def get_search_history(db: Database, project_id: str) -> list[SearchRun]:
    """Return persisted search runs for a project (caller displays real status/completeness)."""
    return db.list_search_runs(project_id)


def verify_db_integrity(db_path: str | Path) -> dict[str, Any]:
    """Run SQLite PRAGMA integrity_check, foreign_key_check, and schema version check."""
    path = Path(db_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Database file not found: {path}")
    conn = sqlite3.connect(str(path))
    try:
        integrity = str(conn.execute("PRAGMA integrity_check;").fetchone()[0])
        fk_violations = [list(r) for r in conn.execute("PRAGMA foreign_key_check;").fetchall()]
        user_version = int(conn.execute("PRAGMA user_version;").fetchone()[0])
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        return {
            "db_path": str(path),
            "integrity": integrity,
            "ok": integrity == "ok" and len(fk_violations) == 0,
            "foreign_key_violations": fk_violations,
            "user_version": user_version,
            "sha256": sha256,
        }
    finally:
        conn.close()


def backup_project_db(source_path: str | Path, backup_path: str | Path) -> dict[str, str]:
    """Create a verified SQLite backup using Phase 1's safe backup routine."""
    return backup_database(source_path, backup_path)


def restore_project_db(
    backup_path: str | Path,
    target_path: str | Path,
    *,
    confirm_overwrite: bool = False,
) -> dict[str, Any]:
    """Safely restore a verified SQLite backup onto target_path.

    Refuses to overwrite an existing database unless `confirm_overwrite=True`.
    Creates a timestamped pre-restore safety backup before overwriting.
    """
    if not str(backup_path).strip():
        raise ValueError("Backup file path must not be empty.")
    src = Path(backup_path).expanduser().resolve()
    dst = Path(target_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Backup file not found: {src}")
    if not src.is_file():
        raise ValueError(f"Backup path is not a regular file: {src}")

    src_check = verify_db_integrity(src)
    if not src_check["ok"]:
        raise RuntimeError(f"Backup failed integrity check and will not be restored: {src_check}")

    safety_backup_path: str | None = None
    if dst.exists():
        if not confirm_overwrite:
            raise FileExistsError(
                f"Target database already exists: {dst}. "
                "Pass confirm_overwrite=True (--yes on CLI) to restore and create a pre-restore safety backup."
            )
        ts = utc_now_iso().replace(":", "").replace("-", "").replace(".", "")
        safety_dst = dst.parent / "backups" / f"{dst.stem}.pre_restore_{ts}.backup.db"
        backup_database(dst, safety_dst)
        safety_backup_path = str(safety_dst)

    import os
    import tempfile

    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(dst.parent), prefix=f".{dst.stem}.restore_", suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        src_conn = sqlite3.connect(str(src))
        tmp_conn = sqlite3.connect(str(tmp_path))
        try:
            src_conn.backup(tmp_conn)
        finally:
            tmp_conn.close()
            src_conn.close()

        tmp_check = verify_db_integrity(tmp_path)
        if not tmp_check["ok"]:
            raise RuntimeError(f"Restored temp copy failed integrity check: {tmp_check}")
        os.replace(tmp_path, dst)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    dst_check = verify_db_integrity(dst)
    return {
        "restored_from": str(src),
        "target_path": str(dst),
        "safety_backup": safety_backup_path,
        "target_integrity": dst_check,
    }
