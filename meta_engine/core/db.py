"""SQLite database layer (WAL mode, foreign keys, full provenance schema)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from meta_engine.core.models import (
    CanonicalStudy,
    Criteria,
    DedupLogEntry,
    ExtractedValue,
    ExtractionField,
    FieldDataType,
    PICO,
    Project,
    RawRecord,
    ScreeningDecision,
    ScreeningStage,
    ScreeningVerdict,
    SearchMethod,
    SearchRun,
    SourceDB,
    StudyStatus,
    new_id,
    utc_now_iso,
)

SCHEMA_SQL = """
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


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class Database:
    """Local SQLite persistence manager with WAL mode and foreign key enforcement."""

    def __init__(self, db_path: str | Path = "data/meta_engine.db") -> None:
        self.is_memory = str(db_path) == ":memory:"
        self.db_path = Path(db_path) if not self.is_memory else Path(":memory:")
        if not self.is_memory:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._configure()
        self.init_schema()

    def _configure(self) -> None:
        self.conn.execute("PRAGMA foreign_keys = ON;")
        if not self.is_memory:
            self.conn.execute("PRAGMA journal_mode = WAL;")
        self.conn.execute("PRAGMA synchronous = NORMAL;")

    def init_schema(self) -> None:
        """Create all 8 core provenance tables and indexes if absent."""
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def list_tables(self) -> list[str]:
        """Return user table names present in the database."""
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
        ).fetchall()
        return [r["name"] for r in rows]

    # ------------------------------------------------------------------
    # Projects
    # ------------------------------------------------------------------
    def create_project(self, project: Project) -> Project:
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
        self.conn.commit()
        return project

    def get_project(self, project_id: str) -> Project | None:
        row = self.conn.execute(
            "SELECT * FROM projects WHERE project_id = ?", (project_id,)
        ).fetchone()
        return self._row_to_project(row) if row else None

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

    # ------------------------------------------------------------------
    # Search Runs
    # ------------------------------------------------------------------
    def create_search_run(self, run: SearchRun) -> SearchRun:
        self.conn.execute(
            """
            INSERT INTO search_runs (
                run_id, project_id, source_db, method, query_string,
                source_filename, raw_hit_count, executed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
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
            ),
        )
        self.conn.commit()
        return run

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
        self.conn.commit()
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
    # Canonical Studies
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
        self.conn.commit()
        return study

    def get_canonical_study(self, study_id: str) -> CanonicalStudy | None:
        row = self.conn.execute(
            "SELECT * FROM canonical_studies WHERE study_id = ?", (study_id,)
        ).fetchone()
        return self._row_to_canonical(row) if row else None

    def list_canonical_studies(
        self, project_id: str, status: StudyStatus | None = None
    ) -> list[CanonicalStudy]:
        if status is None:
            rows = self.conn.execute(
                "SELECT * FROM canonical_studies WHERE project_id = ? ORDER BY study_id ASC",
                (project_id,),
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
        self.conn.commit()

    def update_study_pdf_path(self, study_id: str, pdf_path: str) -> None:
        self.conn.execute(
            "UPDATE canonical_studies SET pdf_path = ? WHERE study_id = ?",
            (pdf_path, study_id),
        )
        self.conn.commit()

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
    # Deduplication Log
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
        self.conn.commit()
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
    # Screening Decisions (AI proposals + human override precedence)
    # ------------------------------------------------------------------
    def upsert_screening_decision(self, decision: ScreeningDecision) -> ScreeningDecision:
        """Insert or update a screening decision.

        Preserves existing human_decision/rule_code/notes if the incoming update
        only provides an AI proposal (i.e. incoming human_decision is None).
        """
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
        self.conn.commit()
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
        """Record or update a human reviewer's override for a study and stage."""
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
    # Extraction Schema & Values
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
        self.conn.commit()
        return field

    def list_extraction_fields(self, project_id: str) -> list[ExtractionField]:
        rows = self.conn.execute(
            "SELECT * FROM extraction_fields WHERE project_id = ? ORDER BY field_id ASC",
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
            for r in rows
        ]

    def upsert_extracted_value(self, value: ExtractedValue) -> ExtractedValue:
        self.conn.execute(
            """
            INSERT INTO extracted_values (
                value_id, study_id, field_id, raw_value, source_quote,
                page_number, confidence, verified_by_human
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(study_id, field_id) DO UPDATE SET
                raw_value = excluded.raw_value,
                source_quote = excluded.source_quote,
                page_number = excluded.page_number,
                confidence = excluded.confidence,
                verified_by_human = excluded.verified_by_human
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
        self.conn.commit()
        return value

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
