"""SQLite database layer (WAL mode, foreign keys, busy timeout, v1 provenance repositories)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from meta_engine.core.migrations import (
    SCHEMA_V0_SQL,
    backup_database,
    get_schema_version,
    migrate_database,
)
from meta_engine.core.models import (
    AuditEvent,
    CanonicalStudy,
    Criteria,
    DedupLogEntry,
    ExtractedValue,
    ExtractionField,
    ExtractionRun,
    ExtractionValueVersion,
    FieldDataType,
    PICO,
    Project,
    ProtocolVersion,
    RawRecord,
    RecordReportLink,
    Report,
    ReportStudyLink,
    RetrievalStatus,
    Reviewer,
    ReviewerRole,
    ScreeningDecision,
    ScreeningEvent,
    ScreeningEventSource,
    ScreeningStage,
    ScreeningVerdict,
    SearchMethod,
    SearchRun,
    SearchRunStatus,
    SourceDB,
    Study,
    StudyStatus,
    new_id,
    utc_now_iso,
)
from meta_engine.core.normalize import normalize_doi, normalize_openalex_id, normalize_pmid

# Re-exported for backwards compatibility with any caller importing SCHEMA_SQL.
SCHEMA_SQL = SCHEMA_V0_SQL

DEFAULT_BUSY_TIMEOUT_MS = 5000


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class Database:
    """Local SQLite persistence manager with WAL mode, FK enforcement, and migrations."""

    def __init__(
        self,
        db_path: str | Path = "data/meta_engine.db",
        *,
        busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
        auto_migrate: bool = True,
    ) -> None:
        self.is_memory = str(db_path) == ":memory:"
        self.db_path = Path(db_path) if not self.is_memory else Path(":memory:")
        self.busy_timeout_ms = busy_timeout_ms
        if not self.is_memory:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(
            str(db_path),
            timeout=max(busy_timeout_ms / 1000.0, 1.0),
            check_same_thread=False,
        )
        self.conn.row_factory = sqlite3.Row
        self._tx_depth = 0
        self._configure()
        if auto_migrate:
            self.init_schema()

    def _maybe_commit(self) -> None:
        if self._tx_depth == 0:
            self.conn.commit()

    def _configure(self) -> None:
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout_ms)};")
        if not self.is_memory:
            self.conn.execute("PRAGMA journal_mode = WAL;")
        self.conn.execute("PRAGMA synchronous = NORMAL;")

    def init_schema(self) -> list[int]:
        """Run sequential versioned migrations to bring schema to LATEST_SCHEMA_VERSION."""
        return migrate_database(self.conn)

    def schema_version(self) -> int:
        return get_schema_version(self.conn)

    def integrity_check(self) -> str:
        return str(self.conn.execute("PRAGMA integrity_check;").fetchone()[0])

    def foreign_key_check(self) -> list[list[Any]]:
        return [list(r) for r in self.conn.execute("PRAGMA foreign_key_check;").fetchall()]

    def backup_to(self, backup_path: str | Path) -> dict[str, str]:
        if self.is_memory:
            raise ValueError("Cannot create file backup from an in-memory database.")
        self.conn.commit()
        return backup_database(self.db_path, backup_path)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute multiple operations atomically with rollback on error (nestable)."""
        is_outer = self._tx_depth == 0
        sp_name = f"sp_{self._tx_depth}"
        if is_outer:
            if not self.conn.in_transaction:
                self.conn.execute("BEGIN IMMEDIATE")
        else:
            self.conn.execute(f"SAVEPOINT {sp_name}")
        self._tx_depth += 1
        try:
            yield self.conn
        except Exception:
            self._tx_depth -= 1
            if is_outer:
                if self.conn.in_transaction:
                    self.conn.rollback()
            else:
                self.conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                self.conn.execute(f"RELEASE SAVEPOINT {sp_name}")
            raise
        else:
            self._tx_depth -= 1
            if is_outer:
                if self.conn.in_transaction:
                    self.conn.commit()
            else:
                self.conn.execute(f"RELEASE SAVEPOINT {sp_name}")

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def list_tables(self) -> list[str]:
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
        ).fetchall()
        return [r["name"] for r in rows]

    # ------------------------------------------------------------------
    # Append-Only Audit Events (NO update/delete methods exposed)
    # ------------------------------------------------------------------
    def append_audit_event(
        self,
        *,
        entity_type: str,
        entity_id: str,
        action: str,
        project_id: str | None = None,
        actor_reviewer_id: str | None = None,
        payload: dict[str, Any] | None = None,
        _commit: bool = True,
    ) -> AuditEvent:
        now = utc_now_iso()
        cur = self.conn.execute(
            """
            INSERT INTO audit_events (
                project_id, actor_reviewer_id, entity_type, entity_id,
                action, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                actor_reviewer_id,
                entity_type,
                entity_id,
                action,
                _dumps(payload or {}),
                now,
            ),
        )
        if _commit:
            self._maybe_commit()
        return AuditEvent(
            event_id=cur.lastrowid,
            project_id=project_id,
            actor_reviewer_id=actor_reviewer_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            payload=payload or {},
            created_at=now,
        )

    def last_audit_time(self, project_id: str) -> str | None:
        """When something was last saved in the project."""
        row = self.conn.execute("SELECT created_at FROM audit_events WHERE project_id = ? ORDER BY event_id DESC LIMIT 1", (project_id,)).fetchone()
        return row["created_at"] if row else None

    def _hide_waiting(self, events: list[AuditEvent]) -> list[AuditEvent]:
        """What one of two independent people judged or entered stays empty until the other one has done it too."""
        parts = {"risk_of_bias": "bias", "trust": "bias", "own_value": "values"}  # the kind of event, and its name in the setting
        doubles = {p: self.double_screening(p) for p in {e.project_id for e in events if e.entity_type in parts and e.project_id}}
        key = lambda e: (e.project_id, e.entity_type, e.entity_id, e.payload.get("outcome", ""))  # noqa: E731
        seen: dict[tuple[Any, ...], tuple[set[str | None], bool]] = {}
        for e in events:
            if e.entity_type in parts and (double := doubles.get(e.project_id or "")) and double[parts[e.entity_type]]:
                who, open_ = seen.get(key(e), (set(), False))
                seen[key(e)] = (who | {e.actor_reviewer_id}, open_ or e.action == "settled" or e.created_at < double["since"])
        waiting = {k for k, (who, open_) in seen.items() if len(who) == 1 and not open_}
        return [
            e.model_copy(update={"payload": {"waiting": True, "outcome": e.payload.get("outcome", "")}}) if e.entity_type in parts and key(e) in waiting else e
            for e in events
        ]

    def who_entered_values(self, project_id: str, since: str) -> dict[tuple[str, str], set[str]]:
        """With two people who read values independently: who has entered one, by owner and field. Not what, that stays hidden."""
        found: dict[tuple[str, str], set[str]] = {}
        for r in self.conn.execute("SELECT entity_id, actor_reviewer_id FROM audit_events WHERE project_id = ? AND entity_type = 'own_value' AND created_at >= ?", (project_id, since)):
            owner, _, field = r["entity_id"].partition("|")
            found.setdefault((owner, field), set()).add(r["actor_reviewer_id"])
        return found

    def list_audit_events(self, project_id: str | None = None, *, entity_type: str | None = None) -> list[AuditEvent]:
        if project_id is not None and entity_type is not None:
            rows = self.conn.execute(
                "SELECT * FROM audit_events WHERE project_id = ? AND entity_type = ? ORDER BY event_id ASC",
                (project_id, entity_type),
            ).fetchall()
        elif project_id is None:
            rows = self.conn.execute(
                "SELECT * FROM audit_events ORDER BY event_id ASC"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM audit_events WHERE project_id = ? ORDER BY event_id ASC",
                (project_id,),
            ).fetchall()
        return self._hide_waiting([
            AuditEvent(
                event_id=r["event_id"],
                project_id=r["project_id"],
                actor_reviewer_id=r["actor_reviewer_id"],
                entity_type=r["entity_type"],
                entity_id=r["entity_id"],
                action=r["action"],
                payload=json.loads(r["payload_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ])

    # ------------------------------------------------------------------
    # Projects & Immutable Protocol Versions
    # ------------------------------------------------------------------
    def create_project(self, project: Project, *, author_reviewer_id: str | None = None) -> Project:
        """Create a project and its initial immutable protocol version (v1)."""
        self.conn.execute(
            """
            INSERT INTO projects (project_id, title, research_question, pico_json, criteria_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                project.project_id,
                project.title,
                project.research_question,
                project.pico.model_dump_json(),
                project.criteria.model_dump_json(),
                project.created_at,
            ),
        )
        pv = ProtocolVersion(
            project_id=project.project_id,
            version_number=1,
            research_question=project.research_question,
            pico=project.pico,
            criteria=project.criteria,
            author_reviewer_id=author_reviewer_id,
            amendment_note="Initial protocol version",
            created_at=project.created_at,
        )
        self.conn.execute(
            """
            INSERT INTO protocol_versions (
                protocol_version_id, project_id, version_number, research_question,
                pico_json, criteria_json, search_config_json, author_reviewer_id,
                amendment_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pv.protocol_version_id,
                pv.project_id,
                pv.version_number,
                pv.research_question,
                pv.pico.model_dump_json(),
                pv.criteria.model_dump_json(),
                _dumps(pv.search_config),
                pv.author_reviewer_id,
                pv.amendment_note,
                pv.created_at,
            ),
        )
        self.append_audit_event(
            project_id=project.project_id,
            actor_reviewer_id=author_reviewer_id,
            entity_type="project",
            entity_id=project.project_id,
            action="created",
            payload={"title": project.title, "initial_protocol_version_id": pv.protocol_version_id},
            _commit=False,
        )
        self._maybe_commit()
        return project

    def get_project(self, project_id: str) -> Project | None:
        row = self.conn.execute(
            "SELECT * FROM projects WHERE project_id = ?", (project_id,)
        ).fetchone()
        return self._row_to_project(row) if row else None

    def rename_project(self, project_id: str, title: str) -> None:
        self.conn.execute("UPDATE projects SET title = ? WHERE project_id = ?", (title, project_id))
        self._maybe_commit()

    def delete_project(self, project_id: str, *, then: Callable[[], None] | None = None) -> None:
        """Remove a project and everything that belongs to it, for good.

        History cannot be deleted by accident: the database refuses it. Only here is that guard lifted, inside one transaction
        that puts the same guard back. If anything fails, all of it is as before. `then` runs in the same transaction, to put a backup in its place.
        """
        if self._tx_depth:
            raise RuntimeError("A project is deleted by itself, not inside other changes.")
        self.conn.commit()
        self.conn.execute("PRAGMA foreign_keys = OFF")  # the rows go table by table, and the check below finds anything left behind
        try:
            with self.transaction():
                guards = self.conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND sql LIKE '%BEFORE DELETE%'").fetchall()
                for g in guards:
                    self.conn.execute(f'DROP TRIGGER "{g["name"]}"')
                before = {tuple(r) for r in self.conn.execute("PRAGMA foreign_key_check")}
                self.conn.execute("DELETE FROM extracted_values WHERE field_id IN (SELECT field_id FROM extraction_fields WHERE project_id = ?)", (project_id,))
                for table in self.list_tables():
                    if any(c["name"] == "project_id" for c in self.conn.execute(f'PRAGMA table_info("{table}")')):
                        self.conn.execute(f'DELETE FROM "{table}" WHERE project_id = ?', (project_id,))
                if then:
                    then()
                if {tuple(r) for r in self.conn.execute("PRAGMA foreign_key_check")} - before:
                    raise RuntimeError("Something still belongs to this project, so nothing was deleted.")
                for g in guards:
                    self.conn.execute(g["sql"])
        finally:
            self.conn.execute("PRAGMA foreign_keys = ON")

    def list_projects(self) -> list[Project]:
        rows = self.conn.execute(
            "SELECT * FROM projects ORDER BY created_at DESC"
        ).fetchall()
        return [self._row_to_project(r) for r in rows]

    @staticmethod
    def _row_to_project(row: sqlite3.Row) -> Project:
        return Project(
            project_id=row["project_id"],
            title=row["title"],
            research_question=row["research_question"],
            pico=PICO.model_validate_json(row["pico_json"]),
            criteria=Criteria.model_validate_json(row["criteria_json"]),
            created_at=row["created_at"],
        )

    def create_protocol_version(
        self,
        *,
        project_id: str,
        research_question: str,
        pico: PICO,
        criteria: Criteria,
        search_config: dict[str, Any] | None = None,
        author_reviewer_id: str | None = None,
        amendment_note: str = "",
    ) -> ProtocolVersion:
        """Append a new immutable protocol version and update project's current snapshot."""
        with self.transaction():
            max_ver = self.conn.execute(
                "SELECT COALESCE(MAX(version_number), 0) FROM protocol_versions WHERE project_id = ?",
                (project_id,),
            ).fetchone()[0]
            next_ver = int(max_ver) + 1
            pv = ProtocolVersion(
                project_id=project_id,
                version_number=next_ver,
                research_question=research_question,
                pico=pico,
                criteria=criteria,
                search_config=search_config or {},
                author_reviewer_id=author_reviewer_id,
                amendment_note=amendment_note,
            )
            self.conn.execute(
                """
                INSERT INTO protocol_versions (
                    protocol_version_id, project_id, version_number, research_question,
                    pico_json, criteria_json, search_config_json, author_reviewer_id,
                    amendment_note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pv.protocol_version_id,
                    pv.project_id,
                    pv.version_number,
                    pv.research_question,
                    pv.pico.model_dump_json(),
                    pv.criteria.model_dump_json(),
                    _dumps(pv.search_config),
                    pv.author_reviewer_id,
                    pv.amendment_note,
                    pv.created_at,
                ),
            )
            self.conn.execute(
                "UPDATE projects SET research_question = ?, pico_json = ?, criteria_json = ? WHERE project_id = ?",
                (research_question, pico.model_dump_json(), criteria.model_dump_json(), project_id),
            )
            self.append_audit_event(
                project_id=project_id,
                actor_reviewer_id=author_reviewer_id,
                entity_type="protocol_version",
                entity_id=pv.protocol_version_id,
                action="amended",
                payload={"version_number": pv.version_number, "amendment_note": amendment_note},
                _commit=False,
            )
        return pv

    def get_latest_protocol_version(self, project_id: str) -> ProtocolVersion | None:
        row = self.conn.execute(
            "SELECT * FROM protocol_versions WHERE project_id = ? ORDER BY version_number DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        return self._row_to_protocol_version(row) if row else None

    def list_protocol_versions(self, project_id: str) -> list[ProtocolVersion]:
        rows = self.conn.execute(
            "SELECT * FROM protocol_versions WHERE project_id = ? ORDER BY version_number ASC",
            (project_id,),
        ).fetchall()
        return [self._row_to_protocol_version(r) for r in rows]

    @staticmethod
    def _row_to_protocol_version(row: sqlite3.Row) -> ProtocolVersion:
        return ProtocolVersion(
            protocol_version_id=row["protocol_version_id"],
            project_id=row["project_id"],
            version_number=row["version_number"],
            research_question=row["research_question"],
            pico=PICO.model_validate_json(row["pico_json"]),
            criteria=Criteria.model_validate_json(row["criteria_json"]),
            search_config=json.loads(row["search_config_json"]),
            author_reviewer_id=row["author_reviewer_id"],
            amendment_note=row["amendment_note"],
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Reviewers
    # ------------------------------------------------------------------
    def create_reviewer(self, reviewer: Reviewer) -> Reviewer:
        self.conn.execute(
            """
            INSERT INTO reviewers (reviewer_id, project_id, display_name, role, email, is_ai, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reviewer.reviewer_id,
                reviewer.project_id,
                reviewer.display_name,
                reviewer.role.value,
                reviewer.email,
                1 if reviewer.is_ai else 0,
                reviewer.created_at,
            ),
        )
        self.append_audit_event(
            project_id=reviewer.project_id,
            actor_reviewer_id=reviewer.reviewer_id,
            entity_type="reviewer",
            entity_id=reviewer.reviewer_id,
            action="created",
            payload={"display_name": reviewer.display_name, "role": reviewer.role.value, "is_ai": reviewer.is_ai},
            _commit=False,
        )
        self._maybe_commit()
        return reviewer

    def get_reviewer(self, reviewer_id: str) -> Reviewer | None:
        row = self.conn.execute(
            "SELECT * FROM reviewers WHERE reviewer_id = ?", (reviewer_id,)
        ).fetchone()
        return self._row_to_reviewer(row) if row else None

    def list_reviewers(self, project_id: str) -> list[Reviewer]:
        rows = self.conn.execute(
            "SELECT * FROM reviewers WHERE project_id = ? ORDER BY created_at ASC",
            (project_id,),
        ).fetchall()
        return [self._row_to_reviewer(r) for r in rows]

    @staticmethod
    def _row_to_reviewer(row: sqlite3.Row) -> Reviewer:
        return Reviewer(
            reviewer_id=row["reviewer_id"],
            project_id=row["project_id"],
            display_name=row["display_name"],
            role=ReviewerRole(row["role"]),
            email=row["email"],
            is_ai=bool(row["is_ai"]),
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Search Runs (expanded provenance)
    # ------------------------------------------------------------------
    def create_search_run(self, run: SearchRun) -> SearchRun:
        if run.protocol_version_id is None:
            latest = self.get_latest_protocol_version(run.project_id)
            run = run.model_copy(update={"protocol_version_id": latest.protocol_version_id if latest else None})
        self.conn.execute(
            """
            INSERT INTO search_runs (
                run_id, project_id, source_db, method, query_string,
                source_filename, raw_hit_count, executed_at,
                status, retrieved_count, imported_count, pagination_state_json,
                error_details, is_partial, protocol_version_id, started_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run.run_id,
                run.project_id,
                run.source_db.value,
                run.method.value,
                run.query_string,
                run.source_filename,
                run.raw_hit_count,
                run.executed_at,
                run.status.value,
                run.retrieved_count,
                run.imported_count,
                _dumps(run.pagination_state) if run.pagination_state is not None else None,
                run.error_details,
                None if run.is_partial is None else (1 if run.is_partial else 0),
                run.protocol_version_id,
                run.started_at,
                run.completed_at,
            ),
        )
        self._maybe_commit()
        return run

    def update_search_run_text(self, run_id: str, *, query_string: str | None, searched_on: str | None) -> None:
        """The search that was typed on a database's own site, and the day it was run there, for an imported file."""
        self.conn.execute("UPDATE search_runs SET query_string = ?, started_at = ? WHERE run_id = ?", (query_string, searched_on, run_id))

    def update_search_run_status(
        self,
        run_id: str,
        *,
        status: SearchRunStatus,
        retrieved_count: int | None = None,
        imported_count: int | None = None,
        pagination_state: dict[str, Any] | None = None,
        error_details: str | None = None,
        is_partial: bool | None = None,
        completed_at: str | None = None,
    ) -> None:
        row = self.conn.execute("SELECT project_id FROM search_runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            raise ValueError(f"SearchRun '{run_id}' not found.")
        self.conn.execute(
            """
            UPDATE search_runs SET
                status = ?,
                retrieved_count = COALESCE(?, retrieved_count),
                imported_count = COALESCE(?, imported_count),
                pagination_state_json = COALESCE(?, pagination_state_json),
                error_details = COALESCE(?, error_details),
                is_partial = COALESCE(?, is_partial),
                completed_at = COALESCE(?, completed_at)
            WHERE run_id = ?
            """,
            (
                status.value,
                retrieved_count,
                imported_count,
                _dumps(pagination_state) if pagination_state is not None else None,
                error_details,
                None if is_partial is None else (1 if is_partial else 0),
                completed_at,
                run_id,
            ),
        )
        self.append_audit_event(
            project_id=row["project_id"],
            entity_type="search_run",
            entity_id=run_id,
            action="status_updated",
            payload={"status": status.value, "retrieved_count": retrieved_count, "imported_count": imported_count},
            _commit=False,
        )
        self._maybe_commit()

    def list_search_runs(self, project_id: str) -> list[SearchRun]:
        rows = self.conn.execute(
            "SELECT * FROM search_runs WHERE project_id = ? ORDER BY executed_at ASC",
            (project_id,),
        ).fetchall()
        return [
            SearchRun(
                run_id=r["run_id"],
                project_id=r["project_id"],
                source_db=SourceDB(r["source_db"]),
                method=SearchMethod(r["method"]),
                query_string=r["query_string"],
                source_filename=r["source_filename"],
                raw_hit_count=r["raw_hit_count"],
                executed_at=r["executed_at"],
                status=SearchRunStatus(r["status"]),
                retrieved_count=r["retrieved_count"],
                imported_count=r["imported_count"],
                pagination_state=(
                    json.loads(r["pagination_state_json"])
                    if r["pagination_state_json"] is not None
                    else None
                ),
                error_details=r["error_details"],
                is_partial=(None if r["is_partial"] is None else bool(r["is_partial"])),
                protocol_version_id=r["protocol_version_id"],
                started_at=r["started_at"],
                completed_at=r["completed_at"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Raw Records
    # ------------------------------------------------------------------
    def insert_raw_records(self, records: list[RawRecord]) -> int:
        if not records:
            return 0
        self.conn.executemany(
            """
            INSERT INTO raw_records (
                raw_id, run_id, project_id, source_db, external_id, doi, pmid,
                title, abstract, authors_json, year, journal, raw_payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    rec.raw_id,
                    rec.run_id,
                    rec.project_id,
                    rec.source_db.value,
                    rec.external_id,
                    rec.doi,
                    rec.pmid,
                    rec.title,
                    rec.abstract,
                    _dumps(rec.authors),
                    rec.year,
                    rec.journal,
                    _dumps(rec.raw_payload),
                )
                for rec in records
            ],
        )
        self._maybe_commit()
        return len(records)

    def list_raw_records(self, project_id: str) -> list[RawRecord]:
        rows = self.conn.execute(
            "SELECT * FROM raw_records WHERE project_id = ? ORDER BY raw_id ASC",
            (project_id,),
        ).fetchall()
        return [
            RawRecord(
                raw_id=r["raw_id"],
                run_id=r["run_id"],
                project_id=r["project_id"],
                source_db=SourceDB(r["source_db"]),
                external_id=r["external_id"],
                doi=r["doi"],
                pmid=r["pmid"],
                title=r["title"],
                abstract=r["abstract"],
                authors=json.loads(r["authors_json"]),
                year=r["year"],
                journal=r["journal"],
                raw_payload=json.loads(r["raw_payload_json"]),
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Phase 1 Separated Entities: Studies, Reports & Explicit Links
    # ------------------------------------------------------------------
    def create_study(self, study: Study, *, actor_reviewer_id: str | None = None) -> Study:
        self.conn.execute(
            """
            INSERT INTO studies (
                study_id, project_id, label, registration_id, primary_year, notes, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                study.study_id,
                study.project_id,
                study.label,
                study.registration_id,
                study.primary_year,
                study.notes,
                study.status.value,
                study.created_at,
            ),
        )
        self.append_audit_event(
            project_id=study.project_id,
            actor_reviewer_id=actor_reviewer_id,
            entity_type="study",
            entity_id=study.study_id,
            action="created",
            payload={"label": study.label, "registration_id": study.registration_id},
            _commit=False,
        )
        self._maybe_commit()
        return study

    def get_study(self, study_id: str) -> Study | None:
        row = self.conn.execute("SELECT * FROM studies WHERE study_id = ?", (study_id,)).fetchone()
        return self._row_to_study(row) if row else None

    def list_studies(self, project_id: str) -> list[Study]:
        rows = self.conn.execute(
            "SELECT * FROM studies WHERE project_id = ? ORDER BY created_at ASC",
            (project_id,),
        ).fetchall()
        return [self._row_to_study(r) for r in rows]

    @staticmethod
    def _row_to_study(row: sqlite3.Row) -> Study:
        return Study(
            study_id=row["study_id"],
            project_id=row["project_id"],
            label=row["label"],
            registration_id=row["registration_id"],
            primary_year=row["primary_year"],
            notes=row["notes"],
            status=StudyStatus(row["status"]),
            created_at=row["created_at"],
        )

    def create_report(self, report: Report, *, actor_reviewer_id: str | None = None) -> Report:
        normalized = report.model_copy(
            update={
                "doi": normalize_doi(report.doi),
                "pmid": normalize_pmid(report.pmid),
                "openalex_id": normalize_openalex_id(report.openalex_id) or report.openalex_id,
            }
        )
        self.conn.execute(
            """
            INSERT INTO reports (
                report_id, project_id, doi, pmid, openalex_id, title, abstract,
                authors_json, year, journal, report_type, pdf_path,
                retrieval_status, retrieval_reason, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalized.report_id,
                normalized.project_id,
                normalized.doi,
                normalized.pmid,
                normalized.openalex_id,
                normalized.title,
                normalized.abstract,
                _dumps(normalized.authors),
                normalized.year,
                normalized.journal,
                normalized.report_type,
                normalized.pdf_path,
                normalized.retrieval_status.value,
                normalized.retrieval_reason,
                normalized.created_at,
            ),
        )
        self.append_audit_event(
            project_id=normalized.project_id,
            actor_reviewer_id=actor_reviewer_id,
            entity_type="report",
            entity_id=normalized.report_id,
            action="created",
            payload={"title": normalized.title, "doi": normalized.doi},
            _commit=False,
        )
        self._maybe_commit()
        return normalized

    def get_report(self, report_id: str) -> Report | None:
        row = self.conn.execute("SELECT * FROM reports WHERE report_id = ?", (report_id,)).fetchone()
        return self._row_to_report(row) if row else None

    def list_reports(self, project_id: str) -> list[Report]:
        rows = self.conn.execute(
            "SELECT * FROM reports WHERE project_id = ? ORDER BY created_at ASC",
            (project_id,),
        ).fetchall()
        return [self._row_to_report(r) for r in rows]

    def update_report_retrieval_status(
        self,
        report_id: str,
        status: RetrievalStatus,
        *,
        reason: str | None = None,
        pdf_path: str | None = None,
        actor_reviewer_id: str | None = None,
    ) -> Report:
        report = self.get_report(report_id)
        if report is None:
            raise ValueError(f"Report '{report_id}' not found.")
        self.conn.execute(
            """
            UPDATE reports SET
                retrieval_status = ?,
                retrieval_reason = COALESCE(?, retrieval_reason),
                pdf_path = COALESCE(?, pdf_path)
            WHERE report_id = ?
            """,
            (status.value, reason, pdf_path, report_id),
        )
        self.append_audit_event(
            project_id=report.project_id,
            actor_reviewer_id=actor_reviewer_id,
            entity_type="report",
            entity_id=report_id,
            action="retrieval_status_updated",
            payload={"from": report.retrieval_status.value, "to": status.value, "reason": reason},
            _commit=False,
        )
        self._maybe_commit()
        updated = self.get_report(report_id)
        assert updated is not None
        return updated

    @staticmethod
    def _row_to_report(row: sqlite3.Row) -> Report:
        return Report(
            report_id=row["report_id"],
            project_id=row["project_id"],
            doi=row["doi"],
            pmid=row["pmid"],
            openalex_id=row["openalex_id"],
            title=row["title"],
            abstract=row["abstract"],
            authors=json.loads(row["authors_json"]),
            year=row["year"],
            journal=row["journal"],
            report_type=row["report_type"],
            pdf_path=row["pdf_path"],
            retrieval_status=RetrievalStatus(row["retrieval_status"]),
            retrieval_reason=row["retrieval_reason"],
            created_at=row["created_at"],
        )

    def map_study_reports(self, project_id: str) -> dict[str, Report]:
        """The report behind each screened study, preferring one whose retrieval has been recorded."""
        rows = self.conn.execute(
            """
            SELECT d.canonical_study_id AS screened_study_id, r.* FROM dedup_log d
            JOIN record_report_links l ON l.raw_id = d.raw_id AND l.is_active = 1
            JOIN reports r ON r.report_id = l.report_id
            WHERE d.project_id = ?
            ORDER BY CASE r.retrieval_status
                WHEN 'retrieved' THEN 0 WHEN 'not_retrieved' THEN 1 WHEN 'sought' THEN 2 ELSE 3 END,
                r.created_at, r.report_id
            """,
            (project_id,),
        ).fetchall()
        out: dict[str, Report] = {}
        for row in rows:
            out.setdefault(row["screened_study_id"], self._row_to_report(row))
        return out

    def link_record_to_report(
        self, link: RecordReportLink, *, actor_reviewer_id: str | None = None
    ) -> RecordReportLink:
        self.conn.execute(
            """
            INSERT INTO record_report_links (
                link_id, project_id, raw_id, report_id, match_method,
                similarity_score, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                link.link_id,
                link.project_id,
                link.raw_id,
                link.report_id,
                link.match_method,
                link.similarity_score,
                1 if link.is_active else 0,
                link.created_at,
            ),
        )
        self.append_audit_event(
            project_id=link.project_id,
            actor_reviewer_id=actor_reviewer_id,
            entity_type="record_report_link",
            entity_id=link.link_id,
            action="linked",
            payload={"raw_id": link.raw_id, "report_id": link.report_id, "match_method": link.match_method},
            _commit=False,
        )
        self._maybe_commit()
        return link

    def get_records_for_report(self, report_id: str, *, active_only: bool = True) -> list[RawRecord]:
        clause = "AND l.is_active = 1" if active_only else ""
        rows = self.conn.execute(
            f"""
            SELECT r.* FROM raw_records r
            JOIN record_report_links l ON l.raw_id = r.raw_id
            WHERE l.report_id = ? {clause}
            ORDER BY r.raw_id ASC
            """,
            (report_id,),
        ).fetchall()
        return [
            RawRecord(
                raw_id=r["raw_id"],
                run_id=r["run_id"],
                project_id=r["project_id"],
                source_db=SourceDB(r["source_db"]),
                external_id=r["external_id"],
                doi=r["doi"],
                pmid=r["pmid"],
                title=r["title"],
                abstract=r["abstract"],
                authors=json.loads(r["authors_json"]),
                year=r["year"],
                journal=r["journal"],
                raw_payload=json.loads(r["raw_payload_json"]),
            )
            for r in rows
        ]

    def link_report_to_study(
        self, link: ReportStudyLink, *, actor_reviewer_id: str | None = None
    ) -> ReportStudyLink:
        self.conn.execute(
            """
            INSERT INTO report_study_links (
                link_id, project_id, report_id, study_id, relationship, is_active, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                link.link_id,
                link.project_id,
                link.report_id,
                link.study_id,
                link.relationship.value,
                1 if link.is_active else 0,
                link.created_at,
            ),
        )
        self.append_audit_event(
            project_id=link.project_id,
            actor_reviewer_id=actor_reviewer_id,
            entity_type="report_study_link",
            entity_id=link.link_id,
            action="linked",
            payload={"report_id": link.report_id, "study_id": link.study_id, "relationship": link.relationship.value},
            _commit=False,
        )
        self._maybe_commit()
        return link

    def get_reports_for_study(self, study_id: str, *, active_only: bool = True) -> list[Report]:
        clause = "AND l.is_active = 1" if active_only else ""
        rows = self.conn.execute(
            f"""
            SELECT rp.* FROM reports rp
            JOIN report_study_links l ON l.report_id = rp.report_id
            WHERE l.study_id = ? {clause}
            ORDER BY rp.created_at ASC
            """,
            (study_id,),
        ).fetchall()
        return [self._row_to_report(r) for r in rows]

    def get_studies_for_report(self, report_id: str, *, active_only: bool = True) -> list[Study]:
        clause = "AND l.is_active = 1" if active_only else ""
        rows = self.conn.execute(
            f"""
            SELECT s.* FROM studies s
            JOIN report_study_links l ON l.study_id = s.study_id
            WHERE l.report_id = ? {clause}
            ORDER BY s.created_at ASC
            """,
            (report_id,),
        ).fetchall()
        return [self._row_to_study(r) for r in rows]

    # ------------------------------------------------------------------
    # Append-Only Multi-Reviewer Screening Events
    # ------------------------------------------------------------------
    def double_screening(self, project_id: str) -> dict[str, Any] | None:
        """The two reviewers who screen independently, and since when. None when one person decides."""
        row = self.conn.execute(
            "SELECT payload_json, created_at FROM audit_events WHERE project_id = ? AND entity_type = 'double_screening' ORDER BY event_id DESC LIMIT 1", (project_id,)
        ).fetchone()
        setting = json.loads(row["payload_json"]) if row else {}
        return {"reviewers": list(setting["reviewers"]), "since": setting.get("since") or row["created_at"], "bias": bool(setting.get("bias")), "values": bool(setting.get("values"))} if setting.get("reviewers") else None

    def append_screening_event(self, event: ScreeningEvent) -> ScreeningEvent:
        self.conn.execute(
            """
            INSERT INTO screening_events (
                event_id, project_id, report_id, study_id, research_study_id,
                stage, source_type, reviewer_id, protocol_version_id,
                decision, rule_code, evidence_quote, rationale, supersedes_event_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.event_id,
                event.project_id,
                event.report_id,
                event.study_id,
                event.research_study_id,
                event.stage.value,
                event.source_type.value,
                event.reviewer_id,
                event.protocol_version_id,
                event.decision.value,
                event.rule_code,
                event.evidence_quote,
                event.rationale,
                event.supersedes_event_id,
                event.created_at,
            ),
        )
        self.append_audit_event(
            project_id=event.project_id,
            actor_reviewer_id=event.reviewer_id,
            entity_type="screening_event",
            entity_id=event.event_id,
            action=event.source_type.value,
            # What one of two independent reviewers decided is kept in the event only, where it stays hidden until both are done
            payload={"stage": event.stage.value} if event.source_type == ScreeningEventSource.HUMAN_DECISION and self.double_screening(event.project_id)
            else {"stage": event.stage.value, "decision": event.decision.value, "rule_code": event.rule_code},
            _commit=False,
        )
        self._maybe_commit()
        return event

    def list_screening_events(
        self,
        project_id: str,
        *,
        stage: ScreeningStage | None = None,
        report_id: str | None = None,
        study_id: str | None = None,
        include_waiting: bool = False,
    ) -> list[ScreeningEvent]:
        """With two independent reviewers, a decision is left out until both have decided.

        It happens here so that no page, table, count or prompt can show it by mistake. `include_waiting` is only for recording
        decisions and for counting how many somebody made.
        """
        clauses = ["project_id = ?"]
        params: list[Any] = [project_id]
        if stage is not None:
            clauses.append("stage = ?")
            params.append(stage.value)
        if report_id is not None:
            clauses.append("report_id = ?")
            params.append(report_id)
        if study_id is not None:
            clauses.append("study_id = ?")
            params.append(study_id)
        sql = f"SELECT * FROM screening_events WHERE {' AND '.join(clauses)} ORDER BY created_at ASC, rowid ASC"
        rows = self.conn.execute(sql, params).fetchall()
        events = [
            ScreeningEvent(
                event_id=r["event_id"],
                project_id=r["project_id"],
                report_id=r["report_id"],
                study_id=r["study_id"],
                research_study_id=r["research_study_id"],
                stage=ScreeningStage(r["stage"]),
                source_type=ScreeningEventSource(r["source_type"]),
                reviewer_id=r["reviewer_id"],
                protocol_version_id=r["protocol_version_id"],
                decision=ScreeningVerdict(r["decision"]),
                rule_code=r["rule_code"],
                evidence_quote=r["evidence_quote"],
                rationale=r["rationale"],
                supersedes_event_id=r["supersedes_event_id"],
                created_at=r["created_at"],
            )
            for r in rows
        ]
        double = None if include_waiting else self.double_screening(project_id)
        if not double:
            return events
        seen: dict[tuple[Any, ...], tuple[set[str | None], bool]] = {}
        for e in events:
            key = (e.stage, e.study_id or e.report_id)
            who, open_ = seen.get(key, (set(), False))
            if e.source_type == ScreeningEventSource.HUMAN_DECISION:
                # What one person decided before there were two reviewers stays as it is
                who, open_ = who | {e.reviewer_id}, open_ or e.created_at < double["since"]
            elif e.source_type == ScreeningEventSource.ADJUDICATION:
                open_ = True
            seen[key] = (who, open_)
        waiting = {k for k, (who, open_) in seen.items() if len(who) == 1 and not open_}
        return [e for e in events if e.source_type != ScreeningEventSource.HUMAN_DECISION or (e.stage, e.study_id or e.report_id) not in waiting]

    # ------------------------------------------------------------------
    # Versioned Extraction Runs & Append-Only Extracted Values
    # ------------------------------------------------------------------
    def create_extraction_run(self, run: ExtractionRun) -> ExtractionRun:
        self.conn.execute(
            """
            INSERT INTO extraction_runs (
                extraction_run_id, project_id, report_id, research_study_id,
                provider, model_name, model_version, parser_name, parser_version,
                protocol_version_id, status, started_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run.extraction_run_id,
                run.project_id,
                run.report_id,
                run.research_study_id,
                run.provider,
                run.model_name,
                run.model_version,
                run.parser_name,
                run.parser_version,
                run.protocol_version_id,
                run.status,
                run.started_at,
                run.completed_at,
            ),
        )
        self._maybe_commit()
        return run

    def list_extraction_runs(self, project_id: str) -> list[ExtractionRun]:
        rows = self.conn.execute(
            "SELECT * FROM extraction_runs WHERE project_id = ? ORDER BY started_at ASC",
            (project_id,),
        ).fetchall()
        return [
            ExtractionRun(
                extraction_run_id=r["extraction_run_id"],
                project_id=r["project_id"],
                report_id=r["report_id"],
                research_study_id=r["research_study_id"],
                provider=r["provider"],
                model_name=r["model_name"],
                model_version=r["model_version"],
                parser_name=r["parser_name"],
                parser_version=r["parser_version"],
                protocol_version_id=r["protocol_version_id"],
                status=r["status"],
                started_at=r["started_at"],
                completed_at=r["completed_at"],
            )
            for r in rows
        ]

    def append_extraction_value_version(
        self,
        *,
        project_id: str,
        field_id: str,
        report_id: str | None = None,
        research_study_id: str | None = None,
        extraction_run_id: str | None = None,
        raw_value: str | None = None,
        normalized_value: str | None = None,
        source_quote: str | None = None,
        page_number: int | None = None,
        confidence: float | None = None,
        is_human_verified: bool = False,
        verified_by_reviewer_id: str | None = None,
        verified_at: str | None = None,
    ) -> ExtractionValueVersion:
        """Append a new versioned extracted value without mutating or deleting history."""
        if report_id is None and research_study_id is None:
            raise ValueError("Either report_id or research_study_id must be provided.")
        with self.transaction():
            max_ver = self.conn.execute(
                """
                SELECT COALESCE(MAX(version_number), 0) FROM extraction_value_versions
                WHERE project_id = ? AND field_id = ?
                  AND ((report_id IS NULL AND ? IS NULL) OR report_id = ?)
                  AND ((research_study_id IS NULL AND ? IS NULL) OR research_study_id = ?)
                """,
                (project_id, field_id, report_id, report_id, research_study_id, research_study_id),
            ).fetchone()[0]
            ver = ExtractionValueVersion(
                project_id=project_id,
                extraction_run_id=extraction_run_id,
                research_study_id=research_study_id,
                report_id=report_id,
                field_id=field_id,
                version_number=int(max_ver) + 1,
                raw_value=raw_value,
                normalized_value=normalized_value,
                source_quote=source_quote,
                page_number=page_number,
                confidence=confidence,
                is_human_verified=is_human_verified,
                verified_by_reviewer_id=verified_by_reviewer_id,
                verified_at=verified_at or (utc_now_iso() if is_human_verified else None),
            )
            self.conn.execute(
                """
                INSERT INTO extraction_value_versions (
                    version_id, project_id, extraction_run_id, research_study_id, report_id,
                    field_id, version_number, raw_value, normalized_value, source_quote,
                    page_number, confidence, is_human_verified, verified_by_reviewer_id,
                    verified_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ver.version_id,
                    ver.project_id,
                    ver.extraction_run_id,
                    ver.research_study_id,
                    ver.report_id,
                    ver.field_id,
                    ver.version_number,
                    ver.raw_value,
                    ver.normalized_value,
                    ver.source_quote,
                    ver.page_number,
                    ver.confidence,
                    1 if ver.is_human_verified else 0,
                    ver.verified_by_reviewer_id,
                    ver.verified_at,
                    ver.created_at,
                ),
            )
            self.append_audit_event(
                project_id=project_id,
                actor_reviewer_id=verified_by_reviewer_id,
                entity_type="extraction_value_version",
                entity_id=ver.version_id,
                action="verified" if is_human_verified else "extracted",
                payload={"field_id": field_id, "version_number": ver.version_number},
                _commit=False,
            )
        return ver

    def list_extraction_value_history(
        self,
        project_id: str,
        field_id: str,
        *,
        report_id: str | None = None,
        research_study_id: str | None = None,
    ) -> list[ExtractionValueVersion]:
        rows = self.conn.execute(
            """
            SELECT * FROM extraction_value_versions
            WHERE project_id = ? AND field_id = ?
              AND ((report_id IS NULL AND ? IS NULL) OR report_id = ?)
              AND ((research_study_id IS NULL AND ? IS NULL) OR research_study_id = ?)
            ORDER BY version_number ASC
            """,
            (project_id, field_id, report_id, report_id, research_study_id, research_study_id),
        ).fetchall()
        return [self._row_to_extraction_value_version(r) for r in rows]

    def map_effective_extraction_values(self, project_id: str) -> dict[tuple[str, str], ExtractionValueVersion]:
        """Effective values of every report in one query, keyed by (report_id, field_id)."""
        rows = self.conn.execute(
            """
            SELECT * FROM extraction_value_versions
            WHERE project_id = ? AND report_id IS NOT NULL AND research_study_id IS NULL
            ORDER BY is_human_verified ASC, version_number ASC
            """,
            (project_id,),
        ).fetchall()
        # Verified rows sort last, so they win, as in get_effective_extraction_value
        gone = self._removed_fields(project_id)
        return {(r["report_id"], r["field_id"]): self._row_to_extraction_value_version(r) for r in rows if r["field_id"] not in gone}

    def map_result_values(self, project_id: str) -> dict[tuple[str, str], ExtractionValueVersion]:
        """Effective values of the further results of papers, keyed by (result id, field_id)."""
        rows = self.conn.execute(
            """
            SELECT * FROM extraction_value_versions
            WHERE project_id = ? AND report_id IS NOT NULL AND research_study_id IS NOT NULL
            ORDER BY is_human_verified ASC, version_number ASC
            """,
            (project_id,),
        ).fetchall()
        gone = self._removed_fields(project_id)
        return {(r["research_study_id"], r["field_id"]): self._row_to_extraction_value_version(r) for r in rows if r["field_id"] not in gone}

    def get_effective_extraction_value(
        self,
        project_id: str,
        field_id: str,
        *,
        report_id: str | None = None,
        research_study_id: str | None = None,
    ) -> ExtractionValueVersion | None:
        """Return latest human-verified version if one exists; otherwise latest version.

        Guarantees an AI extraction rerun can never displace a human-verified value.
        """
        history = self.list_extraction_value_history(
            project_id, field_id, report_id=report_id, research_study_id=research_study_id
        )
        if not history:
            return None
        verified = [v for v in history if v.is_human_verified]
        return verified[-1] if verified else history[-1]

    @staticmethod
    def _row_to_extraction_value_version(row: sqlite3.Row) -> ExtractionValueVersion:
        return ExtractionValueVersion(
            version_id=row["version_id"],
            project_id=row["project_id"],
            extraction_run_id=row["extraction_run_id"],
            research_study_id=row["research_study_id"],
            report_id=row["report_id"],
            field_id=row["field_id"],
            version_number=row["version_number"],
            raw_value=row["raw_value"],
            normalized_value=row["normalized_value"],
            source_quote=row["source_quote"],
            page_number=row["page_number"],
            confidence=row["confidence"],
            is_human_verified=bool(row["is_human_verified"]),
            verified_by_reviewer_id=row["verified_by_reviewer_id"],
            verified_at=row["verified_at"],
            created_at=row["created_at"],
        )

    # ------------------------------------------------------------------
    # Legacy Canonical Studies (preserved for backwards compatibility)
    # ------------------------------------------------------------------
    def upsert_canonical_study(self, study: CanonicalStudy) -> CanonicalStudy:
        self.conn.execute(
            """
            INSERT INTO canonical_studies (
                study_id, project_id, doi, pmid, openalex_id, title, abstract,
                authors_json, year, journal, sources_json, pdf_path, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(study_id) DO UPDATE SET
                doi = excluded.doi,
                pmid = excluded.pmid,
                openalex_id = excluded.openalex_id,
                title = excluded.title,
                abstract = excluded.abstract,
                authors_json = excluded.authors_json,
                year = excluded.year,
                journal = excluded.journal,
                sources_json = excluded.sources_json,
                pdf_path = excluded.pdf_path,
                status = excluded.status
            """,
            (
                study.study_id,
                study.project_id,
                study.doi,
                study.pmid,
                study.openalex_id,
                study.title,
                study.abstract,
                _dumps(study.authors),
                study.year,
                study.journal,
                _dumps(study.sources),
                study.pdf_path,
                study.status.value,
            ),
        )
        self._maybe_commit()
        return study

    def get_canonical_study(self, study_id: str) -> CanonicalStudy | None:
        row = self.conn.execute(
            "SELECT * FROM canonical_studies WHERE study_id = ?", (study_id,)
        ).fetchone()
        return self._row_to_canonical(row) if row else None

    def list_canonical_studies(
        self, project_id: str, status: StudyStatus | None = None
    ) -> list[CanonicalStudy]:
        """List studies, hiding ones merged away as duplicates unless that status is requested."""
        if status is None:
            rows = self.conn.execute(
                "SELECT * FROM canonical_studies WHERE project_id = ? AND status != ? ORDER BY study_id ASC",
                (project_id, StudyStatus.MERGED_DUPLICATE.value),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM canonical_studies WHERE project_id = ? AND status = ? ORDER BY study_id ASC",
                (project_id, status.value),
            ).fetchall()
        return [self._row_to_canonical(r) for r in rows]

    def update_study_status(self, study_id: str, status: StudyStatus) -> None:
        self.conn.execute(
            "UPDATE canonical_studies SET status = ? WHERE study_id = ?",
            (status.value, study_id),
        )
        self._maybe_commit()

    def update_study_pdf_path(self, study_id: str, pdf_path: str) -> None:
        self.conn.execute(
            "UPDATE canonical_studies SET pdf_path = ? WHERE study_id = ?",
            (pdf_path, study_id),
        )
        self._maybe_commit()

    @staticmethod
    def _row_to_canonical(row: sqlite3.Row) -> CanonicalStudy:
        return CanonicalStudy(
            study_id=row["study_id"],
            project_id=row["project_id"],
            doi=row["doi"],
            pmid=row["pmid"],
            openalex_id=row["openalex_id"],
            title=row["title"],
            abstract=row["abstract"],
            authors=json.loads(row["authors_json"]),
            year=row["year"],
            journal=row["journal"],
            sources=json.loads(row["sources_json"]),
            pdf_path=row["pdf_path"],
            status=StudyStatus(row["status"]),
        )

    # ------------------------------------------------------------------
    # Deduplication Log (legacy)
    # ------------------------------------------------------------------
    def log_dedup(self, entry: DedupLogEntry) -> DedupLogEntry:
        cur = self.conn.execute(
            """
            INSERT INTO dedup_log (
                project_id, raw_id, canonical_study_id, match_method, similarity_score
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                entry.project_id,
                entry.raw_id,
                entry.canonical_study_id,
                entry.match_method,
                entry.similarity_score,
            ),
        )
        self._maybe_commit()
        return entry.model_copy(update={"id": cur.lastrowid})

    def list_dedup_log(self, project_id: str) -> list[DedupLogEntry]:
        rows = self.conn.execute(
            "SELECT * FROM dedup_log WHERE project_id = ? ORDER BY id ASC",
            (project_id,),
        ).fetchall()
        return [
            DedupLogEntry(
                id=r["id"],
                project_id=r["project_id"],
                raw_id=r["raw_id"],
                canonical_study_id=r["canonical_study_id"],
                match_method=r["match_method"],
                similarity_score=r["similarity_score"],
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Legacy Screening Decisions (preserved for backwards compatibility)
    # ------------------------------------------------------------------
    def upsert_screening_decision(self, decision: ScreeningDecision) -> ScreeningDecision:
        self.conn.execute(
            """
            INSERT INTO screening_decisions (
                decision_id, study_id, project_id, stage,
                ai_decision, ai_rule_code, ai_evidence_quote, ai_rationale,
                human_decision, human_rule_code, human_notes, decided_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(study_id, stage) DO UPDATE SET
                ai_decision = COALESCE(excluded.ai_decision, screening_decisions.ai_decision),
                ai_rule_code = COALESCE(excluded.ai_rule_code, screening_decisions.ai_rule_code),
                ai_evidence_quote = COALESCE(excluded.ai_evidence_quote, screening_decisions.ai_evidence_quote),
                ai_rationale = COALESCE(excluded.ai_rationale, screening_decisions.ai_rationale),
                human_decision = COALESCE(excluded.human_decision, screening_decisions.human_decision),
                human_rule_code = COALESCE(excluded.human_rule_code, screening_decisions.human_rule_code),
                human_notes = COALESCE(excluded.human_notes, screening_decisions.human_notes),
                decided_at = excluded.decided_at
            """,
            (
                decision.decision_id,
                decision.study_id,
                decision.project_id,
                decision.stage.value,
                decision.ai_decision.value if decision.ai_decision else None,
                decision.ai_rule_code,
                decision.ai_evidence_quote,
                decision.ai_rationale,
                decision.human_decision.value if decision.human_decision else None,
                decision.human_rule_code,
                decision.human_notes,
                decision.decided_at,
            ),
        )
        self._maybe_commit()
        stored = self.get_screening_decision(decision.study_id, decision.stage)
        assert stored is not None
        return stored

    def set_human_decision(
        self,
        study_id: str,
        project_id: str,
        stage: ScreeningStage,
        human_decision: ScreeningVerdict,
        human_rule_code: str | None = None,
        human_notes: str | None = None,
    ) -> ScreeningDecision:
        decision = ScreeningDecision(
            decision_id=new_id(),
            study_id=study_id,
            project_id=project_id,
            stage=stage,
            human_decision=human_decision,
            human_rule_code=human_rule_code,
            human_notes=human_notes,
            decided_at=utc_now_iso(),
        )
        return self.upsert_screening_decision(decision)

    def get_screening_decision(
        self, study_id: str, stage: ScreeningStage
    ) -> ScreeningDecision | None:
        row = self.conn.execute(
            "SELECT * FROM screening_decisions WHERE study_id = ? AND stage = ?",
            (study_id, stage.value),
        ).fetchone()
        return self._row_to_screening(row) if row else None

    def list_screening_decisions(
        self, project_id: str, stage: ScreeningStage | None = None
    ) -> list[ScreeningDecision]:
        if stage is None:
            rows = self.conn.execute(
                "SELECT * FROM screening_decisions WHERE project_id = ? ORDER BY decided_at ASC",
                (project_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM screening_decisions WHERE project_id = ? AND stage = ? ORDER BY decided_at ASC",
                (project_id, stage.value),
            ).fetchall()
        return [self._row_to_screening(r) for r in rows]

    @staticmethod
    def _row_to_screening(row: sqlite3.Row) -> ScreeningDecision:
        return ScreeningDecision(
            decision_id=row["decision_id"],
            study_id=row["study_id"],
            project_id=row["project_id"],
            stage=ScreeningStage(row["stage"]),
            ai_decision=ScreeningVerdict(row["ai_decision"]) if row["ai_decision"] else None,
            ai_rule_code=row["ai_rule_code"],
            ai_evidence_quote=row["ai_evidence_quote"],
            ai_rationale=row["ai_rationale"],
            human_decision=ScreeningVerdict(row["human_decision"]) if row["human_decision"] else None,
            human_rule_code=row["human_rule_code"],
            human_notes=row["human_notes"],
            decided_at=row["decided_at"],
        )

    # ------------------------------------------------------------------
    # Extraction Schema & Values (legacy table protected from AI overwrite)
    # ------------------------------------------------------------------
    def create_extraction_field(self, field: ExtractionField) -> ExtractionField:
        self.conn.execute(
            """
            INSERT INTO extraction_fields (
                field_id, project_id, name, data_type, description, unit, allowed_values_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                field.field_id,
                field.project_id,
                field.name,
                field.data_type.value,
                field.description,
                field.unit,
                _dumps(field.allowed_values) if field.allowed_values is not None else None,
            ),
        )
        self._maybe_commit()
        return field

    def update_extraction_field_description(self, project_id: str, field_id: str, description: str) -> None:
        """Clarify what a field means. The old wording stays in the audit log."""
        with self.transaction():
            row = self.conn.execute(
                "SELECT description FROM extraction_fields WHERE project_id = ? AND field_id = ?", (project_id, field_id)
            ).fetchone()
            if row is None:
                raise ValueError("This variable is not in the project.")
            self.conn.execute("UPDATE extraction_fields SET description = ? WHERE field_id = ?", (description, field_id))
            self.append_audit_event(
                project_id=project_id, entity_type="extraction_field", entity_id=field_id, action="described",
                payload={"before": row["description"], "after": description}, _commit=False,
            )

    def _removed_fields(self, project_id: str) -> set[str]:
        """Variables that somebody took out. They and their values stay in the file, so that they can come back."""
        rows = self.conn.execute(
            "SELECT entity_id, action FROM audit_events WHERE project_id = ? AND entity_type = 'extraction_field' AND action IN ('removed', 'put_back') ORDER BY created_at, rowid", (project_id,)
        ).fetchall()
        return {i for i, action in {r["entity_id"]: r["action"] for r in rows}.items() if action == "removed"}

    def show_extraction_fields(self, project_id: str, field_ids: list[str], shown: bool) -> None:
        """Take variables out of the project, or put them back. Nothing is deleted."""
        with self.transaction():
            names = {r["field_id"]: r["name"] for r in self.conn.execute("SELECT field_id, name FROM extraction_fields WHERE project_id = ?", (project_id,))}
            for fid in field_ids:
                if fid not in names:
                    raise ValueError("This variable is not in the project.")
                self.append_audit_event(
                    project_id=project_id, entity_type="extraction_field", entity_id=fid, action="put_back" if shown else "removed", payload={"name": names[fid]}, _commit=False,
                )

    def rename_extraction_field(self, project_id: str, field_id: str, name: str) -> None:
        with self.transaction():
            row = self.conn.execute("SELECT name FROM extraction_fields WHERE project_id = ? AND field_id = ?", (project_id, field_id)).fetchone()
            if row is None:
                raise ValueError("This variable is not in the project.")
            self.conn.execute("UPDATE extraction_fields SET name = ? WHERE field_id = ?", (name, field_id))
            self.append_audit_event(
                project_id=project_id, entity_type="extraction_field", entity_id=field_id, action="renamed", payload={"before": row["name"], "after": name}, _commit=False,
            )

    def list_extraction_fields(self, project_id: str, removed: bool = False) -> list[ExtractionField]:
        """The variables of a project, or with `removed` only those that were taken out."""
        gone = self._removed_fields(project_id)
        rows = self.conn.execute(
            "SELECT * FROM extraction_fields WHERE project_id = ? ORDER BY rowid ASC",
            (project_id,),
        ).fetchall()
        return [
            ExtractionField(
                field_id=r["field_id"],
                project_id=r["project_id"],
                name=r["name"],
                data_type=FieldDataType(r["data_type"]),
                description=r["description"],
                unit=r["unit"],
                allowed_values=(
                    json.loads(r["allowed_values_json"])
                    if r["allowed_values_json"] is not None
                    else None
                ),
            )
            for r in rows if (r["field_id"] in gone) == removed
        ]

    def upsert_extracted_value(self, value: ExtractedValue) -> ExtractedValue:
        """Insert or update an extracted value while protecting human-verified rows.

        If an existing row has `verified_by_human=1` and the incoming write has
        `verified_by_human=False`, the existing verified value is preserved.
        """
        self.conn.execute(
            """
            INSERT INTO extracted_values (
                value_id, study_id, field_id, raw_value, source_quote,
                page_number, confidence, verified_by_human
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(study_id, field_id) DO UPDATE SET
                raw_value = CASE
                    WHEN extracted_values.verified_by_human = 1 AND excluded.verified_by_human = 0
                    THEN extracted_values.raw_value
                    ELSE excluded.raw_value
                END,
                source_quote = CASE
                    WHEN extracted_values.verified_by_human = 1 AND excluded.verified_by_human = 0
                    THEN extracted_values.source_quote
                    ELSE excluded.source_quote
                END,
                page_number = CASE
                    WHEN extracted_values.verified_by_human = 1 AND excluded.verified_by_human = 0
                    THEN extracted_values.page_number
                    ELSE excluded.page_number
                END,
                confidence = CASE
                    WHEN extracted_values.verified_by_human = 1 AND excluded.verified_by_human = 0
                    THEN extracted_values.confidence
                    ELSE excluded.confidence
                END,
                verified_by_human = MAX(extracted_values.verified_by_human, excluded.verified_by_human)
            """,
            (
                value.value_id,
                value.study_id,
                value.field_id,
                value.raw_value,
                value.source_quote,
                value.page_number,
                value.confidence,
                1 if value.verified_by_human else 0,
            ),
        )
        self._maybe_commit()
        row = self.conn.execute(
            "SELECT * FROM extracted_values WHERE study_id = ? AND field_id = ?",
            (value.study_id, value.field_id),
        ).fetchone()
        assert row is not None
        return ExtractedValue(
            value_id=row["value_id"],
            study_id=row["study_id"],
            field_id=row["field_id"],
            raw_value=row["raw_value"],
            source_quote=row["source_quote"],
            page_number=row["page_number"],
            confidence=row["confidence"],
            verified_by_human=bool(row["verified_by_human"]),
        )

    def list_extracted_values(self, study_id: str) -> list[ExtractedValue]:
        rows = self.conn.execute(
            "SELECT * FROM extracted_values WHERE study_id = ? ORDER BY field_id ASC",
            (study_id,),
        ).fetchall()
        return [
            ExtractedValue(
                value_id=r["value_id"],
                study_id=r["study_id"],
                field_id=r["field_id"],
                raw_value=r["raw_value"],
                source_quote=r["source_quote"],
                page_number=r["page_number"],
                confidence=r["confidence"],
                verified_by_human=bool(r["verified_by_human"]),
            )
            for r in rows
        ]
