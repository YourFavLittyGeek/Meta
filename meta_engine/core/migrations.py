"""Sequential, transactional SQLite schema migrations (`PRAGMA user_version`).

Preserves all existing legacy v0 research data without dropping/recreating tables.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from uuid import uuid4

LATEST_SCHEMA_VERSION = 2


class MigrationError(RuntimeError):
    """Raised when a schema migration fails and is rolled back."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid4().hex


@dataclass(frozen=True)
class Migration:
    """Single versioned migration step."""

    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]


SCHEMA_V0_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    research_question TEXT NOT NULL DEFAULT '',
    pico_json TEXT NOT NULL,
    criteria_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS search_runs (
    run_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    source_db TEXT NOT NULL,
    method TEXT NOT NULL,
    query_string TEXT,
    source_filename TEXT,
    raw_hit_count INTEGER NOT NULL DEFAULT 0,
    executed_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS raw_records (
    raw_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    source_db TEXT NOT NULL,
    external_id TEXT,
    doi TEXT,
    pmid TEXT,
    title TEXT NOT NULL DEFAULT '',
    abstract TEXT,
    authors_json TEXT NOT NULL DEFAULT '[]',
    year INTEGER,
    journal TEXT,
    raw_payload_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (run_id) REFERENCES search_runs(run_id) ON DELETE CASCADE,
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS canonical_studies (
    study_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    doi TEXT,
    pmid TEXT,
    openalex_id TEXT,
    title TEXT NOT NULL DEFAULT '',
    abstract TEXT,
    authors_json TEXT NOT NULL DEFAULT '[]',
    year INTEGER,
    journal TEXT,
    sources_json TEXT NOT NULL DEFAULT '[]',
    pdf_path TEXT,
    status TEXT NOT NULL DEFAULT 'pending_screen',
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS dedup_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    raw_id TEXT NOT NULL,
    canonical_study_id TEXT NOT NULL,
    match_method TEXT NOT NULL,
    similarity_score REAL NOT NULL DEFAULT 1.0,
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
    FOREIGN KEY (raw_id) REFERENCES raw_records(raw_id) ON DELETE CASCADE,
    FOREIGN KEY (canonical_study_id) REFERENCES canonical_studies(study_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS screening_decisions (
    decision_id TEXT PRIMARY KEY,
    study_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    ai_decision TEXT,
    ai_rule_code TEXT,
    ai_evidence_quote TEXT,
    ai_rationale TEXT,
    human_decision TEXT,
    human_rule_code TEXT,
    human_notes TEXT,
    decided_at TEXT NOT NULL,
    UNIQUE(study_id, stage),
    FOREIGN KEY (study_id) REFERENCES canonical_studies(study_id) ON DELETE CASCADE,
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS extraction_fields (
    field_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    name TEXT NOT NULL,
    data_type TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    unit TEXT,
    allowed_values_json TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS extracted_values (
    value_id TEXT PRIMARY KEY,
    study_id TEXT NOT NULL,
    field_id TEXT NOT NULL,
    raw_value TEXT,
    source_quote TEXT,
    page_number INTEGER,
    confidence REAL,
    verified_by_human INTEGER NOT NULL DEFAULT 0,
    UNIQUE(study_id, field_id),
    FOREIGN KEY (study_id) REFERENCES canonical_studies(study_id) ON DELETE CASCADE,
    FOREIGN KEY (field_id) REFERENCES extraction_fields(field_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_search_runs_project ON search_runs(project_id);
CREATE INDEX IF NOT EXISTS idx_raw_records_project ON raw_records(project_id);
CREATE INDEX IF NOT EXISTS idx_raw_records_doi ON raw_records(doi);
CREATE INDEX IF NOT EXISTS idx_raw_records_pmid ON raw_records(pmid);
CREATE INDEX IF NOT EXISTS idx_canonical_project ON canonical_studies(project_id);
CREATE INDEX IF NOT EXISTS idx_dedup_project ON dedup_log(project_id);
CREATE INDEX IF NOT EXISTS idx_screening_project_stage ON screening_decisions(project_id, stage);
CREATE INDEX IF NOT EXISTS idx_extraction_fields_project ON extraction_fields(project_id);
CREATE INDEX IF NOT EXISTS idx_extracted_values_study ON extracted_values(study_id);
"""


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
    return {row[1] for row in rows}


def _add_column_if_missing(
    conn: sqlite3.Connection, table_name: str, column_name: str, definition: str
) -> None:
    if column_name not in _table_columns(conn, table_name):
        conn.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {definition}')


def _apply_v1_provenance_foundation(conn: sqlite3.Connection) -> None:
    """Non-destructive upgrade from legacy v0 -> v1 provenance foundation."""
    # Ensure legacy base tables exist on a fresh empty database.
    for stmt in SCHEMA_V0_SQL.split(";"):
        cleaned = stmt.strip()
        if cleaned:
            conn.execute(cleaned)

    # 1. Expand search_runs provenance (preserve legacy rows with status='unknown').
    _add_column_if_missing(conn, "search_runs", "status", "TEXT NOT NULL DEFAULT 'unknown'")
    _add_column_if_missing(conn, "search_runs", "retrieved_count", "INTEGER")
    _add_column_if_missing(conn, "search_runs", "imported_count", "INTEGER")
    _add_column_if_missing(conn, "search_runs", "pagination_state_json", "TEXT")
    _add_column_if_missing(conn, "search_runs", "error_details", "TEXT")
    _add_column_if_missing(conn, "search_runs", "is_partial", "INTEGER")
    _add_column_if_missing(conn, "search_runs", "protocol_version_id", "TEXT")
    _add_column_if_missing(conn, "search_runs", "started_at", "TEXT")
    _add_column_if_missing(conn, "search_runs", "completed_at", "TEXT")

    # 2. Migration log table.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migration_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            version INTEGER NOT NULL,
            name TEXT NOT NULL,
            status TEXT NOT NULL,
            error_message TEXT,
            applied_at TEXT NOT NULL
        )
        """
    )

    # 3. Reviewers identity table.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reviewers (
            reviewer_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL,
            email TEXT,
            is_ai INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
        )
        """
    )

    # 4. Immutable protocol versions.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS protocol_versions (
            protocol_version_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            version_number INTEGER NOT NULL CHECK(version_number >= 1),
            research_question TEXT NOT NULL DEFAULT '',
            pico_json TEXT NOT NULL,
            criteria_json TEXT NOT NULL,
            search_config_json TEXT NOT NULL DEFAULT '{}',
            author_reviewer_id TEXT,
            amendment_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(project_id, version_number),
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (author_reviewer_id) REFERENCES reviewers(reviewer_id) ON DELETE SET NULL
        )
        """
    )

    # 5. Separated research entities: studies, reports, and explicit M:N link tables.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS studies (
            study_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            registration_id TEXT,
            primary_year INTEGER,
            notes TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending_screen',
            created_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
        )
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reports (
            report_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            doi TEXT,
            pmid TEXT,
            openalex_id TEXT,
            title TEXT NOT NULL DEFAULT '',
            abstract TEXT,
            authors_json TEXT NOT NULL DEFAULT '[]',
            year INTEGER,
            journal TEXT,
            report_type TEXT NOT NULL DEFAULT 'journal_article',
            pdf_path TEXT,
            retrieval_status TEXT NOT NULL DEFAULT 'not_sought'
                CHECK(retrieval_status IN ('not_sought', 'sought', 'retrieved', 'not_retrieved')),
            retrieval_reason TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
        )
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS record_report_links (
            link_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            raw_id TEXT NOT NULL,
            report_id TEXT NOT NULL,
            match_method TEXT NOT NULL,
            similarity_score REAL NOT NULL DEFAULT 100.0
                CHECK(similarity_score >= 0.0 AND similarity_score <= 100.0),
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            UNIQUE(raw_id, report_id),
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (raw_id) REFERENCES raw_records(raw_id) ON DELETE CASCADE,
            FOREIGN KEY (report_id) REFERENCES reports(report_id) ON DELETE CASCADE
        )
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS report_study_links (
            link_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            report_id TEXT NOT NULL,
            study_id TEXT NOT NULL,
            relationship TEXT NOT NULL DEFAULT 'primary',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            UNIQUE(report_id, study_id),
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (report_id) REFERENCES reports(report_id) ON DELETE CASCADE,
            FOREIGN KEY (study_id) REFERENCES studies(study_id) ON DELETE CASCADE
        )
        """
    )

    # 6. Append-only multi-reviewer screening events + adjudication history.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS screening_events (
            event_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            report_id TEXT,
            study_id TEXT,
            research_study_id TEXT,
            stage TEXT NOT NULL CHECK(stage IN ('abstract', 'fulltext')),
            source_type TEXT NOT NULL CHECK(source_type IN ('ai_proposal', 'human_decision', 'adjudication')),
            reviewer_id TEXT,
            protocol_version_id TEXT,
            decision TEXT NOT NULL CHECK(decision IN ('include', 'exclude', 'uncertain')),
            rule_code TEXT,
            evidence_quote TEXT,
            rationale TEXT,
            supersedes_event_id TEXT,
            created_at TEXT NOT NULL,
            CHECK(report_id IS NOT NULL OR study_id IS NOT NULL OR research_study_id IS NOT NULL),
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (report_id) REFERENCES reports(report_id) ON DELETE CASCADE,
            FOREIGN KEY (study_id) REFERENCES canonical_studies(study_id) ON DELETE CASCADE,
            FOREIGN KEY (research_study_id) REFERENCES studies(study_id) ON DELETE CASCADE,
            FOREIGN KEY (reviewer_id) REFERENCES reviewers(reviewer_id) ON DELETE SET NULL,
            FOREIGN KEY (protocol_version_id) REFERENCES protocol_versions(protocol_version_id) ON DELETE SET NULL,
            FOREIGN KEY (supersedes_event_id) REFERENCES screening_events(event_id) ON DELETE RESTRICT
        )
        """
    )

    # 7. Versioned extraction runs & append-only extracted value versions.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS extraction_runs (
            extraction_run_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            report_id TEXT,
            research_study_id TEXT,
            provider TEXT NOT NULL,
            model_name TEXT NOT NULL,
            model_version TEXT,
            parser_name TEXT NOT NULL,
            parser_version TEXT,
            protocol_version_id TEXT,
            status TEXT NOT NULL DEFAULT 'completed',
            started_at TEXT NOT NULL,
            completed_at TEXT,
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (report_id) REFERENCES reports(report_id) ON DELETE CASCADE,
            FOREIGN KEY (research_study_id) REFERENCES studies(study_id) ON DELETE CASCADE,
            FOREIGN KEY (protocol_version_id) REFERENCES protocol_versions(protocol_version_id) ON DELETE SET NULL
        )
        """
    )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS extraction_value_versions (
            version_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            extraction_run_id TEXT,
            research_study_id TEXT,
            report_id TEXT,
            field_id TEXT NOT NULL,
            version_number INTEGER NOT NULL CHECK(version_number >= 1),
            raw_value TEXT,
            normalized_value TEXT,
            source_quote TEXT,
            page_number INTEGER CHECK(page_number IS NULL OR page_number >= 1),
            confidence REAL CHECK(confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)),
            is_human_verified INTEGER NOT NULL DEFAULT 0,
            verified_by_reviewer_id TEXT,
            verified_at TEXT,
            created_at TEXT NOT NULL,
            CHECK(report_id IS NOT NULL OR research_study_id IS NOT NULL),
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (extraction_run_id) REFERENCES extraction_runs(extraction_run_id) ON DELETE SET NULL,
            FOREIGN KEY (research_study_id) REFERENCES studies(study_id) ON DELETE CASCADE,
            FOREIGN KEY (report_id) REFERENCES reports(report_id) ON DELETE CASCADE,
            FOREIGN KEY (field_id) REFERENCES extraction_fields(field_id) ON DELETE CASCADE,
            FOREIGN KEY (verified_by_reviewer_id) REFERENCES reviewers(reviewer_id) ON DELETE SET NULL
        )
        """
    )

    # 8. Append-only audit_events table.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT,
            actor_reviewer_id TEXT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            action TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        )
        """
    )

    # Indexes
    index_sqls = [
        "CREATE INDEX IF NOT EXISTS idx_reviewers_project ON reviewers(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_protocol_versions_project ON protocol_versions(project_id, version_number)",
        "CREATE INDEX IF NOT EXISTS idx_studies_project ON studies(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_reports_project ON reports(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_reports_doi ON reports(doi)",
        "CREATE INDEX IF NOT EXISTS idx_reports_pmid ON reports(pmid)",
        "CREATE INDEX IF NOT EXISTS idx_record_report_raw ON record_report_links(raw_id)",
        "CREATE INDEX IF NOT EXISTS idx_record_report_rep ON record_report_links(report_id)",
        "CREATE INDEX IF NOT EXISTS idx_report_study_rep ON report_study_links(report_id)",
        "CREATE INDEX IF NOT EXISTS idx_report_study_stu ON report_study_links(study_id)",
        "CREATE INDEX IF NOT EXISTS idx_screening_events_proj_stage ON screening_events(project_id, stage)",
        "CREATE INDEX IF NOT EXISTS idx_extraction_runs_project ON extraction_runs(project_id)",
        "CREATE INDEX IF NOT EXISTS idx_ext_val_versions_field ON extraction_value_versions(project_id, field_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_ext_val_versions_unique ON extraction_value_versions(project_id, field_id, COALESCE(report_id, ''), COALESCE(research_study_id, ''), version_number)",
        "CREATE INDEX IF NOT EXISTS idx_audit_events_project ON audit_events(project_id, event_id)",
    ]
    for sql in index_sqls:
        conn.execute(sql)

    # Immutability & append-only triggers
    trigger_sqls = [
        """
        CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_update
        BEFORE UPDATE ON audit_events
        BEGIN
            SELECT RAISE(ABORT, 'audit_events is append-only');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_delete
        BEFORE DELETE ON audit_events
        BEGIN
            SELECT RAISE(ABORT, 'audit_events is append-only');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_protocol_versions_no_update
        BEFORE UPDATE ON protocol_versions
        BEGIN
            SELECT RAISE(ABORT, 'protocol_versions is immutable');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_protocol_versions_no_delete
        BEFORE DELETE ON protocol_versions
        BEGIN
            SELECT RAISE(ABORT, 'protocol_versions is immutable');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_screening_events_no_update
        BEFORE UPDATE ON screening_events
        BEGIN
            SELECT RAISE(ABORT, 'screening_events is append-only');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_screening_events_no_delete
        BEFORE DELETE ON screening_events
        BEGIN
            SELECT RAISE(ABORT, 'screening_events is append-only');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_extraction_value_versions_no_update
        BEFORE UPDATE ON extraction_value_versions
        BEGIN
            SELECT RAISE(ABORT, 'extraction_value_versions is append-only');
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_extraction_value_versions_no_delete
        BEFORE DELETE ON extraction_value_versions
        BEGIN
            SELECT RAISE(ABORT, 'extraction_value_versions is append-only');
        END
        """,
        # Cross-project ownership integrity triggers (INSERT + UPDATE where mutable)
        """
        CREATE TRIGGER IF NOT EXISTS trg_search_runs_project_check_ins
        BEFORE INSERT ON search_runs
        BEGIN
            SELECT CASE
                WHEN NEW.protocol_version_id IS NOT NULL AND NOT EXISTS (
                    SELECT 1 FROM protocol_versions WHERE protocol_version_id = NEW.protocol_version_id
                )
                THEN RAISE(ABORT, 'Foreign key violation: protocol_version_id does not exist')
                WHEN NEW.protocol_version_id IS NOT NULL AND (
                    SELECT project_id FROM protocol_versions WHERE protocol_version_id = NEW.protocol_version_id
                ) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: protocol_version does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_search_runs_project_check_upd
        BEFORE UPDATE ON search_runs
        BEGIN
            SELECT CASE
                WHEN NEW.protocol_version_id IS NOT NULL AND NOT EXISTS (
                    SELECT 1 FROM protocol_versions WHERE protocol_version_id = NEW.protocol_version_id
                )
                THEN RAISE(ABORT, 'Foreign key violation: protocol_version_id does not exist')
                WHEN NEW.protocol_version_id IS NOT NULL AND (
                    SELECT project_id FROM protocol_versions WHERE protocol_version_id = NEW.protocol_version_id
                ) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: protocol_version does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_raw_records_project_check_ins
        BEFORE INSERT ON raw_records
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM search_runs WHERE run_id = NEW.run_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: search_run does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_raw_records_project_check_upd
        BEFORE UPDATE ON raw_records
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM search_runs WHERE run_id = NEW.run_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: search_run does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_dedup_log_project_check_ins
        BEFORE INSERT ON dedup_log
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM raw_records WHERE raw_id = NEW.raw_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: raw_record does not belong to project')
                WHEN (SELECT project_id FROM canonical_studies WHERE study_id = NEW.canonical_study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: canonical_study does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_dedup_log_project_check_upd
        BEFORE UPDATE ON dedup_log
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM raw_records WHERE raw_id = NEW.raw_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: raw_record does not belong to project')
                WHEN (SELECT project_id FROM canonical_studies WHERE study_id = NEW.canonical_study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: canonical_study does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_extracted_values_project_check_ins
        BEFORE INSERT ON extracted_values
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM canonical_studies WHERE study_id = NEW.study_id) !=
                     (SELECT project_id FROM extraction_fields WHERE field_id = NEW.field_id)
                THEN RAISE(ABORT, 'Cross-project violation: extracted_value study and field belong to different projects')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_extracted_values_project_check_upd
        BEFORE UPDATE ON extracted_values
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM canonical_studies WHERE study_id = NEW.study_id) !=
                     (SELECT project_id FROM extraction_fields WHERE field_id = NEW.field_id)
                THEN RAISE(ABORT, 'Cross-project violation: extracted_value study and field belong to different projects')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_protocol_versions_project_check_ins
        BEFORE INSERT ON protocol_versions
        BEGIN
            SELECT CASE
                WHEN NEW.author_reviewer_id IS NOT NULL AND (
                    SELECT project_id FROM reviewers WHERE reviewer_id = NEW.author_reviewer_id
                ) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: author_reviewer does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_extraction_runs_project_check_ins
        BEFORE INSERT ON extraction_runs
        BEGIN
            SELECT CASE
                WHEN NEW.report_id IS NOT NULL AND (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
                WHEN NEW.research_study_id IS NOT NULL AND (SELECT project_id FROM studies WHERE study_id = NEW.research_study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: study does not belong to project')
                WHEN NEW.protocol_version_id IS NOT NULL AND (SELECT project_id FROM protocol_versions WHERE protocol_version_id = NEW.protocol_version_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: protocol_version does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_extraction_runs_project_check_upd
        BEFORE UPDATE ON extraction_runs
        BEGIN
            SELECT CASE
                WHEN NEW.report_id IS NOT NULL AND (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
                WHEN NEW.research_study_id IS NOT NULL AND (SELECT project_id FROM studies WHERE study_id = NEW.research_study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: study does not belong to project')
                WHEN NEW.protocol_version_id IS NOT NULL AND (SELECT project_id FROM protocol_versions WHERE protocol_version_id = NEW.protocol_version_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: protocol_version does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_record_report_links_project_check
        BEFORE INSERT ON record_report_links
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM raw_records WHERE raw_id = NEW.raw_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: raw_record does not belong to project')
                WHEN (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_record_report_links_project_check_upd
        BEFORE UPDATE ON record_report_links
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM raw_records WHERE raw_id = NEW.raw_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: raw_record does not belong to project')
                WHEN (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_report_study_links_project_check
        BEFORE INSERT ON report_study_links
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
                WHEN (SELECT project_id FROM studies WHERE study_id = NEW.study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: study does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_report_study_links_project_check_upd
        BEFORE UPDATE ON report_study_links
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
                WHEN (SELECT project_id FROM studies WHERE study_id = NEW.study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: study does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_screening_events_project_check
        BEFORE INSERT ON screening_events
        BEGIN
            SELECT CASE
                WHEN NEW.report_id IS NOT NULL AND (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
                WHEN NEW.study_id IS NOT NULL AND (SELECT project_id FROM canonical_studies WHERE study_id = NEW.study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: canonical_study does not belong to project')
                WHEN NEW.research_study_id IS NOT NULL AND (SELECT project_id FROM studies WHERE study_id = NEW.research_study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: study does not belong to project')
                WHEN NEW.reviewer_id IS NOT NULL AND (SELECT project_id FROM reviewers WHERE reviewer_id = NEW.reviewer_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: reviewer does not belong to project')
                WHEN NEW.protocol_version_id IS NOT NULL AND (SELECT project_id FROM protocol_versions WHERE protocol_version_id = NEW.protocol_version_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: protocol_version does not belong to project')
                WHEN NEW.supersedes_event_id IS NOT NULL AND (SELECT project_id FROM screening_events WHERE event_id = NEW.supersedes_event_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: supersedes_event does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_ext_val_versions_project_check
        BEFORE INSERT ON extraction_value_versions
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM extraction_fields WHERE field_id = NEW.field_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: extraction_field does not belong to project')
                WHEN NEW.report_id IS NOT NULL AND (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
                WHEN NEW.research_study_id IS NOT NULL AND (SELECT project_id FROM studies WHERE study_id = NEW.research_study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: study does not belong to project')
                WHEN NEW.extraction_run_id IS NOT NULL AND (SELECT project_id FROM extraction_runs WHERE extraction_run_id = NEW.extraction_run_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: extraction_run does not belong to project')
                WHEN NEW.verified_by_reviewer_id IS NOT NULL AND (SELECT project_id FROM reviewers WHERE reviewer_id = NEW.verified_by_reviewer_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: verifier reviewer does not belong to project')
                WHEN NEW.is_human_verified = 1 AND NEW.verified_by_reviewer_id IS NULL
                THEN RAISE(ABORT, 'Verification violation: is_human_verified requires verified_by_reviewer_id')
                WHEN NEW.is_human_verified = 1 AND (SELECT is_ai FROM reviewers WHERE reviewer_id = NEW.verified_by_reviewer_id) = 1
                THEN RAISE(ABORT, 'Verification violation: AI reviewer cannot set is_human_verified')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_screening_decisions_project_check
        BEFORE INSERT ON screening_decisions
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM canonical_studies WHERE study_id = NEW.study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: screening_decisions study does not belong to project')
            END;
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS trg_screening_decisions_project_check_upd
        BEFORE UPDATE ON screening_decisions
        BEGIN
            SELECT CASE
                WHEN (SELECT project_id FROM canonical_studies WHERE study_id = NEW.study_id) != NEW.project_id
                THEN RAISE(ABORT, 'Cross-project violation: screening_decisions study does not belong to project')
            END;
        END
        """,
    ]
    for sql in trigger_sqls:
        conn.execute(sql)

    # Non-destructive backfill: create initial protocol_versions row for any legacy v0 project.
    legacy_projects = conn.execute(
        "SELECT project_id, research_question, pico_json, criteria_json, created_at FROM projects"
    ).fetchall()
    for row in legacy_projects:
        pid = row[0]
        existing = conn.execute(
            "SELECT COUNT(*) FROM protocol_versions WHERE project_id = ?", (pid,)
        ).fetchone()[0]
        if existing == 0:
            pv_id = _new_id()
            conn.execute(
                """
                INSERT INTO protocol_versions (
                    protocol_version_id, project_id, version_number, research_question,
                    pico_json, criteria_json, search_config_json, author_reviewer_id,
                    amendment_note, created_at
                ) VALUES (?, ?, 1, ?, ?, ?, '{}', NULL, 'Migrated from legacy v0 project record', ?)
                """,
                (pv_id, pid, row[1], row[2], row[3], row[4]),
            )


def _apply_v2_document_intelligence(conn: sqlite3.Connection) -> None:
    """Additive v1 -> v2 migration for immutable source_documents, canonical documents, and anchors."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS source_documents (
            source_document_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            report_id TEXT,
            parent_source_id TEXT,
            format TEXT NOT NULL CHECK(format IN ('jats_xml', 'html', 'pdf', 'scanned_pdf', 'supplement', 'unknown')),
            mime_type TEXT NOT NULL DEFAULT '',
            acquisition_method TEXT NOT NULL DEFAULT 'upload',
            source_url TEXT,
            licence TEXT,
            licence_version TEXT,
            source_version TEXT NOT NULL DEFAULT '',
            document_version INTEGER NOT NULL DEFAULT 1 CHECK(document_version >= 1),
            relative_path TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            byte_size INTEGER NOT NULL CHECK(byte_size >= 0),
            acquired_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (report_id) REFERENCES reports(report_id) ON DELETE CASCADE,
            FOREIGN KEY (parent_source_id) REFERENCES source_documents(source_document_id) ON DELETE RESTRICT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS canonical_documents (
            canonical_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            source_document_id TEXT NOT NULL,
            extraction_run_id TEXT,
            schema_version TEXT NOT NULL DEFAULT '1.0',
            parser_name TEXT NOT NULL,
            parser_version TEXT NOT NULL,
            parse_status TEXT NOT NULL,
            structural_completeness TEXT NOT NULL,
            publication_type TEXT NOT NULL,
            extraction_completeness TEXT NOT NULL,
            human_verification_status TEXT NOT NULL DEFAULT 'unverified',
            document_status TEXT NOT NULL,
            canonical_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
            FOREIGN KEY (source_document_id) REFERENCES source_documents(source_document_id) ON DELETE CASCADE,
            FOREIGN KEY (extraction_run_id) REFERENCES extraction_runs(extraction_run_id) ON DELETE SET NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_source_docs_proj_rep ON source_documents(project_id, report_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_source_docs_sha ON source_documents(project_id, sha256)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_source_docs_unique_ver ON source_documents(project_id, COALESCE(report_id, ''), format, document_version)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_canonical_docs_source ON canonical_documents(source_document_id)")

    for event in ("INSERT", "UPDATE"):
        conn.execute(
            f"""
            CREATE TRIGGER IF NOT EXISTS trg_source_documents_project_check_{event[:3].lower()}
            BEFORE {event} ON source_documents
            BEGIN
                SELECT CASE
                    WHEN NEW.report_id IS NOT NULL AND (SELECT project_id FROM reports WHERE report_id = NEW.report_id) != NEW.project_id
                    THEN RAISE(ABORT, 'Cross-project violation: report does not belong to project')
                    WHEN NEW.parent_source_id IS NOT NULL AND (SELECT project_id FROM source_documents WHERE source_document_id = NEW.parent_source_id) != NEW.project_id
                    THEN RAISE(ABORT, 'Cross-project violation: parent source does not belong to project')
                END;
            END
            """
        )

    for event in ("INSERT", "UPDATE"):
        conn.execute(
            f"""
            CREATE TRIGGER IF NOT EXISTS trg_canonical_documents_project_check_{event[:3].lower()}
            BEFORE {event} ON canonical_documents
            BEGIN
                SELECT CASE
                    WHEN (SELECT project_id FROM source_documents WHERE source_document_id = NEW.source_document_id) != NEW.project_id
                    THEN RAISE(ABORT, 'Cross-project violation: source document does not belong to project')
                    WHEN NEW.extraction_run_id IS NOT NULL AND (SELECT project_id FROM extraction_runs WHERE extraction_run_id = NEW.extraction_run_id) != NEW.project_id
                    THEN RAISE(ABORT, 'Cross-project violation: extraction run does not belong to project')
                END;
            END
            """
        )

    _add_column_if_missing(conn, "extraction_runs", "source_document_id", "TEXT")
    _add_column_if_missing(conn, "extraction_runs", "parser_config_json", "TEXT")
    _add_column_if_missing(conn, "extraction_runs", "warnings_json", "TEXT")
    _add_column_if_missing(conn, "extraction_runs", "errors_json", "TEXT")
    _add_column_if_missing(conn, "extraction_runs", "completeness_status", "TEXT")
    _add_column_if_missing(conn, "extraction_value_versions", "evidence_anchor_json", "TEXT")


MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="phase1_provenance_foundation", apply=_apply_v1_provenance_foundation),
    Migration(version=2, name="p2_document_intelligence", apply=_apply_v2_document_intelligence),
)


def get_schema_version(conn: sqlite3.Connection) -> int:
    """Return current SQLite `PRAGMA user_version`."""
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def backup_database(source_path: str | Path, backup_path: str | Path) -> dict[str, str]:
    """Create a consistent backup using SQLite's Online Backup API and verify integrity."""
    src_path = Path(source_path)
    dst_path = Path(backup_path)
    if not src_path.exists():
        raise FileNotFoundError(f"Source database does not exist: {src_path}")
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    src_conn = sqlite3.connect(str(src_path))
    dst_conn = sqlite3.connect(str(dst_path))
    try:
        src_conn.backup(dst_conn)
    except Exception:
        dst_conn.close()
        src_conn.close()
        dst_path.unlink(missing_ok=True)
        raise
    else:
        dst_conn.close()
        src_conn.close()

    integrity = verify_database_integrity(dst_path)
    if integrity["integrity_check"] != "ok" or integrity["foreign_key_errors"]:
        dst_path.unlink(missing_ok=True)
        raise MigrationError(
            f"Backup integrity check failed for {dst_path}: "
            f"integrity={integrity['integrity_check']}, fk_errors={integrity['foreign_key_errors']}"
        )
    sha256 = hashlib.sha256(dst_path.read_bytes()).hexdigest()
    return {
        "backup_path": str(dst_path),
        "integrity_check": str(integrity["integrity_check"]),
        "sha256": sha256,
    }


def verify_database_integrity(db_path: str | Path) -> dict[str, object]:
    """Run SQLite `integrity_check` and `foreign_key_check` against a database file."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
        fk_errors = [list(r) for r in conn.execute("PRAGMA foreign_key_check;").fetchall()]
        version = get_schema_version(conn)
        return {
            "integrity_check": str(integrity),
            "foreign_key_errors": fk_errors,
            "user_version": version,
        }
    finally:
        conn.close()


def migrate_database(
    conn: sqlite3.Connection,
    *,
    migrations: tuple[Migration, ...] = MIGRATIONS,
) -> list[int]:
    """Apply pending sequential migrations transactionally using `PRAGMA user_version`.

    Returns the list of newly applied migration version numbers.
    """
    current_version = get_schema_version(conn)
    pending = sorted((m for m in migrations if m.version > current_version), key=lambda m: m.version)
    if not pending:
        return []

    prev_isolation = conn.isolation_level
    applied_versions: list[int] = []
    try:
        conn.isolation_level = None  # Explicit transaction control for DDL safety
        for migration in pending:
            now = _utc_now()
            conn.execute("BEGIN IMMEDIATE")
            try:
                migration.apply(conn)
                conn.execute(f"PRAGMA user_version = {int(migration.version)}")
                # Verify foreign keys before committing
                fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
                if fk_errors:
                    raise MigrationError(
                        f"Foreign key violations after migration v{migration.version}: {fk_errors}"
                    )
                conn.execute(
                    """
                    INSERT INTO schema_migration_log (version, name, status, error_message, applied_at)
                    VALUES (?, ?, 'success', NULL, ?)
                    """,
                    (migration.version, migration.name, now),
                )
                conn.execute(
                    """
                    INSERT INTO audit_events (project_id, actor_reviewer_id, entity_type, entity_id, action, payload_json, created_at)
                    VALUES (NULL, NULL, 'schema', ?, 'migrated', ?, ?)
                    """,
                    (
                        f"v{migration.version}",
                        json.dumps({"name": migration.name, "from_version": current_version, "to_version": migration.version}),
                        now,
                    ),
                )
                conn.execute("COMMIT")
                current_version = migration.version
                applied_versions.append(migration.version)
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                # Best-effort failure record if migration log exists
                try:
                    conn.execute(
                        """
                        INSERT INTO schema_migration_log (version, name, status, error_message, applied_at)
                        VALUES (?, ?, 'failed', ?, ?)
                        """,
                        (migration.version, migration.name, str(exc), now),
                    )
                except sqlite3.Error:
                    pass
                raise MigrationError(
                    f"Migration v{migration.version} ({migration.name}) failed and was rolled back: {exc}. "
                    "Restore from backup if needed."
                ) from exc
    finally:
        conn.isolation_level = prev_isolation

    return applied_versions
