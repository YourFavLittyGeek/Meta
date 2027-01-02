"""Stage 0 Verification Gate: Config gating, SQLite schema, persistence, and human override precedence."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from meta_engine.core.config import ConnectorDisabledError, Settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    Criteria,
    Criterion,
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
)

EXPECTED_TABLES = {
    "projects",
    "search_runs",
    "raw_records",
    "canonical_studies",
    "dedup_log",
    "screening_decisions",
    "extraction_fields",
    "extracted_values",
}


class TestConnectorGating:
    def test_defaults_pubmed_openalex_on_and_institutional_off(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for name in Settings.model_fields:  # the defaults, whatever this computer or the CI has set
            monkeypatch.delenv(name.upper(), raising=False)
        settings = Settings(_env_file=None)
        active = settings.active_api_connectors()
        assert active == {
            "pubmed": True,
            "openalex": True,
            "clinicaltrials": True,
            "europepmc": True,
            "scopus": False,
            "wos": False,
            "embase": False,
            "semantic": False,
            "arxiv": False,
            "crossref_search": False,
            "datacite": False,
        }
        assert settings.llm_provider == "gemini"
        assert settings.gemini_screening_model == "gemini-3.5-flash-lite"
        assert settings.gemini_extraction_model == "gemini-4-hydrogen"

    @pytest.mark.parametrize("connector", ["scopus", "wos", "embase"])
    def test_gated_connector_blocked_when_enabled_without_key(self, connector: str) -> None:
        settings = Settings(_env_file=None, **{f"{connector}_enabled": True, f"{connector}_api_key": None})
        assert settings.is_connector_active(connector) is False
        with pytest.raises(ConnectorDisabledError, match=connector):
            settings.require_connector(connector)

    @pytest.mark.parametrize("connector", ["scopus", "wos", "embase"])
    def test_gated_connector_blocked_with_whitespace_key(self, connector: str) -> None:
        settings = Settings(_env_file=None, **{f"{connector}_enabled": True, f"{connector}_api_key": "   "})
        assert settings.is_connector_active(connector) is False
        with pytest.raises(ConnectorDisabledError):
            settings.require_connector(connector)

    @pytest.mark.parametrize("connector", ["scopus", "wos", "embase"])
    def test_gated_connector_blocked_when_key_present_but_disabled(self, connector: str) -> None:
        settings = Settings(_env_file=None, **{f"{connector}_enabled": False, f"{connector}_api_key": "secret-key"})
        assert settings.is_connector_active(connector) is False
        with pytest.raises(ConnectorDisabledError):
            settings.require_connector(connector)

    @pytest.mark.parametrize("connector", ["scopus", "wos", "embase"])
    def test_gated_connector_active_only_with_flag_and_key(self, connector: str) -> None:
        settings = Settings(_env_file=None, **{f"{connector}_enabled": True, f"{connector}_api_key": "valid-key"})
        assert settings.is_connector_active(connector) is True
        settings.require_connector(connector)  # must not raise

    def test_pubmed_rate_limit_pacing(self) -> None:
        keyless = Settings(_env_file=None, pubmed_api_key=None)
        keyed = Settings(_env_file=None, pubmed_api_key="ncbi-free-key")
        assert keyless.pubmed_rate_limit_rps == 3.0
        assert keyed.pubmed_rate_limit_rps == 10.0

    def test_unknown_connector_raises_value_error(self) -> None:
        settings = Settings(_env_file=None)
        with pytest.raises(ValueError, match="Unknown connector"):
            settings.is_connector_active("nonexistent")


class TestDatabaseAndPersistence:
    def test_schema_wal_and_foreign_keys(self, tmp_path: Path) -> None:
        db_file = tmp_path / "test_meta.db"
        with Database(db_file) as db:
            tables = set(db.list_tables())
            assert EXPECTED_TABLES.issubset(tables)

            journal_mode = db.conn.execute("PRAGMA journal_mode;").fetchone()[0]
            fk_on = db.conn.execute("PRAGMA foreign_keys;").fetchone()[0]
            assert journal_mode.lower() == "wal"
            assert fk_on == 1

            # Foreign key enforcement check
            with pytest.raises(sqlite3.IntegrityError):
                db.conn.execute(
                    "INSERT INTO search_runs (run_id, project_id, source_db, method, executed_at) "
                    "VALUES ('r1', 'missing-project', 'pubmed', 'api', '2026-01-01T00:00:00+00:00')"
                )

    def test_full_entity_round_trip(self, tmp_path: Path) -> None:
        db_file = tmp_path / "round_trip.db"
        with Database(db_file) as db:
            project = Project(
                title="SGLT2i Meta-Analysis",
                research_question="Do SGLT2 inhibitors reduce heart failure hospitalization?",
                pico=PICO(
                    population="Adults with heart failure",
                    intervention="SGLT2 inhibitors",
                    comparison="Placebo",
                    outcome="Heart failure hospitalization",
                    start_year=2015,
                    end_year=2025,
                ),
                criteria=Criteria(
                    inclusion=[Criterion(code="I1", kind="include", description="Randomized controlled trial")],
                    exclusion=[Criterion(code="E1", kind="exclude", description="Animal or in-vitro study")],
                ),
            )
            db.create_project(project)
            loaded_project = db.get_project(project.project_id)
            assert loaded_project is not None
            assert loaded_project.title == "SGLT2i Meta-Analysis"
            assert loaded_project.pico.intervention == "SGLT2 inhibitors"
            assert loaded_project.criteria.inclusion[0].code == "I1"

            run = SearchRun(
                project_id=project.project_id,
                source_db=SourceDB.PUBMED,
                method=SearchMethod.API,
                query_string="SGLT2[tiab] AND heart failure[tiab]",
                raw_hit_count=1,
            )
            db.create_search_run(run)
            assert len(db.list_search_runs(project.project_id)) == 1

            raw = RawRecord(
                run_id=run.run_id,
                project_id=project.project_id,
                source_db=SourceDB.PUBMED,
                external_id="12345678",
                doi="10.1000/test.doi",
                pmid="12345678",
                title="Trial of SGLT2i in Heart Failure",
                abstract="Randomized trial showing benefit.",
                authors=["Smith J", "Doe A"],
                year=2022,
                journal="NEJM",
                raw_payload={"source": "fixture"},
            )
            assert db.insert_raw_records([raw]) == 1
            raw_list = db.list_raw_records(project.project_id)
            assert len(raw_list) == 1
            assert raw_list[0].authors == ["Smith J", "Doe A"]

            study = CanonicalStudy(
                project_id=project.project_id,
                doi="10.1000/test.doi",
                pmid="12345678",
                title="Trial of SGLT2i in Heart Failure",
                abstract="Randomized trial showing benefit.",
                authors=["Smith J", "Doe A"],
                year=2022,
                journal="NEJM",
                sources=["pubmed"],
                status=StudyStatus.PENDING_SCREEN,
            )
            db.upsert_canonical_study(study)
            loaded_study = db.get_canonical_study(study.study_id)
            assert loaded_study is not None
            assert loaded_study.sources == ["pubmed"]

            log_entry = db.log_dedup(
                DedupLogEntry(
                    project_id=project.project_id,
                    raw_id=raw.raw_id,
                    canonical_study_id=study.study_id,
                    match_method="primary",
                    similarity_score=100.0,
                )
            )
            assert log_entry.id is not None
            assert len(db.list_dedup_log(project.project_id)) == 1

            field = db.create_extraction_field(
                ExtractionField(
                    project_id=project.project_id,
                    name="hazard_ratio",
                    data_type=FieldDataType.FLOAT,
                    description="Primary outcome hazard ratio",
                    unit="HR",
                )
            )
            assert len(db.list_extraction_fields(project.project_id)) == 1

            val = db.upsert_extracted_value(
                ExtractedValue(
                    study_id=study.study_id,
                    field_id=field.field_id,
                    raw_value="0.74",
                    source_quote="HR 0.74 (95% CI 0.65 to 0.85)",
                    page_number=5,
                    confidence=0.96,
                    verified_by_human=False,
                )
            )
            assert val.raw_value == "0.74"
            values = db.list_extracted_values(study.study_id)
            assert len(values) == 1
            assert values[0].page_number == 5
            assert values[0].verified_by_human is False


class TestHumanOverridePrecedence:
    def test_human_decision_overrides_ai_and_survives_ai_reupsert(self, tmp_path: Path) -> None:
        with Database(tmp_path / "override.db") as db:
            project = db.create_project(Project(title="Override Test"))
            study = db.upsert_canonical_study(
                CanonicalStudy(project_id=project.project_id, title="Borderline RCT")
            )

            # 1. AI proposes 'exclude'
            ai_only = db.upsert_screening_decision(
                ScreeningDecision(
                    study_id=study.study_id,
                    project_id=project.project_id,
                    stage=ScreeningStage.ABSTRACT,
                    ai_decision=ScreeningVerdict.EXCLUDE,
                    ai_rule_code="E1",
                    ai_evidence_quote="small pilot cohort",
                    ai_rationale="Appears small",
                )
            )
            assert ai_only.effective_decision == ScreeningVerdict.EXCLUDE
            assert ai_only.effective_rule_code == "E1"

            # 2. Human overrides to 'include'
            overridden = db.set_human_decision(
                study_id=study.study_id,
                project_id=project.project_id,
                stage=ScreeningStage.ABSTRACT,
                human_decision=ScreeningVerdict.INCLUDE,
                human_rule_code="I1",
                human_notes="Actually randomized; include for full-text check.",
            )
            assert overridden.ai_decision == ScreeningVerdict.EXCLUDE
            assert overridden.human_decision == ScreeningVerdict.INCLUDE
            assert overridden.effective_decision == ScreeningVerdict.INCLUDE
            assert overridden.effective_rule_code == "I1"

            # 3. Re-running AI must NOT erase the human override
            after_ai_rerun = db.upsert_screening_decision(
                ScreeningDecision(
                    study_id=study.study_id,
                    project_id=project.project_id,
                    stage=ScreeningStage.ABSTRACT,
                    ai_decision=ScreeningVerdict.UNCERTAIN,
                    ai_rule_code=None,
                    ai_rationale="Re-evaluated by newer prompt",
                )
            )
            assert after_ai_rerun.ai_decision == ScreeningVerdict.UNCERTAIN
            assert after_ai_rerun.human_decision == ScreeningVerdict.INCLUDE
            assert after_ai_rerun.effective_decision == ScreeningVerdict.INCLUDE
            assert after_ai_rerun.effective_rule_code == "I1"
