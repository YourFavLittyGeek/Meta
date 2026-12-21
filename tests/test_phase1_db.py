"""Phase 1 Verification Tests: Migrations, Separated Entities, Versioning, Integrity & Provenance."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from meta_engine.core.db import Database
from meta_engine.core.migrations import (
    LATEST_SCHEMA_VERSION,
    MIGRATIONS,
    Migration,
    MigrationError,
    SCHEMA_V0_SQL,
    backup_database,
    get_schema_version,
    migrate_database,
    verify_database_integrity,
)
from meta_engine.core.models import (
    Criteria,
    Criterion,
    ExtractedValue,
    ExtractionField,
    ExtractionRun,
    FieldDataType,
    PICO,
    Project,
    RawRecord,
    RecordReportLink,
    Report,
    ReportStudyLink,
    ReportStudyRelationship,
    RetrievalStatus,
    Reviewer,
    ReviewerRole,
    ScreeningEvent,
    ScreeningEventSource,
    ScreeningStage,
    ScreeningVerdict,
    SearchMethod,
    SearchRun,
    SearchRunStatus,
    SourceDB,
    Study,
)
from meta_engine.core.normalize import (
    extract_first_author_surname,
    normalize_doi,
    normalize_openalex_id,
    normalize_pmid,
    normalize_title,
)


def _create_legacy_v0_db(path: Path) -> None:
    """Create a populated legacy v0 database matching pre-Phase-1 schema."""
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA_V0_SQL)
    conn.execute(
        "INSERT INTO projects VALUES ('p1', 'Legacy Review', 'Old RQ', '{}', '{}', '2026-01-01T00:00:00+00:00')"
    )
    conn.execute(
        "INSERT INTO search_runs VALUES ('r1', 'p1', 'pubmed', 'api', 'SGLT2', NULL, 42, '2026-01-01T01:00:00+00:00')"
    )
    conn.execute(
        "INSERT INTO raw_records VALUES ('raw1', 'r1', 'p1', 'pubmed', '123', '10.1000/abc', '123', 'Legacy Title', 'Abstract', '[\"Smith J\"]', 2022, 'NEJM', '{}')"
    )
    conn.execute(
        "INSERT INTO canonical_studies VALUES ('cs1', 'p1', '10.1000/abc', '123', NULL, 'Legacy Title', 'Abstract', '[\"Smith J\"]', 2022, 'NEJM', '[\"pubmed\"]', NULL, 'pending_screen')"
    )
    conn.execute(
        "INSERT INTO extraction_fields VALUES ('f1', 'p1', 'hazard_ratio', 'float', 'HR', 'HR', NULL)"
    )
    conn.execute(
        "INSERT INTO extracted_values VALUES ('v1', 'cs1', 'f1', '0.74', 'HR 0.74', 4, 0.98, 1)"
    )
    conn.commit()
    conn.close()


class TestMigrationsAndBackup:
    def test_empty_db_migrates_to_latest_and_is_idempotent(self, tmp_path: Path) -> None:
        db_path = tmp_path / "fresh.db"
        with Database(db_path) as db:
            assert db.schema_version() == LATEST_SCHEMA_VERSION
            assert db.integrity_check() == "ok"
            assert db.foreign_key_check() == []
            # Repeated migration invocation is a no-op
            assert db.init_schema() == []
            assert db.schema_version() == LATEST_SCHEMA_VERSION

    def test_legacy_v0_migration_preserves_data_and_backfills_protocol_v1(self, tmp_path: Path) -> None:
        db_path = tmp_path / "legacy.db"
        _create_legacy_v0_db(db_path)
        assert verify_database_integrity(db_path)["user_version"] == 0

        # Backup before migration
        bkp = backup_database(db_path, tmp_path / "backups" / "legacy.v0.db")
        assert bkp["integrity_check"] == "ok"
        assert len(bkp["sha256"]) == 64

        with Database(db_path) as db:
            assert db.schema_version() == LATEST_SCHEMA_VERSION
            assert db.integrity_check() == "ok"
            assert db.foreign_key_check() == []

            # Existing data preserved intact
            proj = db.get_project("p1")
            assert proj is not None and proj.title == "Legacy Review"
            assert len(db.list_raw_records("p1")) == 1
            assert len(db.list_canonical_studies("p1")) == 1
            assert db.list_extracted_values("cs1")[0].verified_by_human is True

            # Initial protocol version v1 backfilled
            pvs = db.list_protocol_versions("p1")
            assert len(pvs) == 1
            assert pvs[0].version_number == 1
            assert "legacy v0" in pvs[0].amendment_note.lower()

            # Legacy search_runs status MUST stay 'unknown' (never fabricated 'complete')
            runs = db.list_search_runs("p1")
            assert len(runs) == 1
            assert runs[0].status == SearchRunStatus.UNKNOWN
            assert runs[0].retrieved_count is None
            assert runs[0].imported_count is None

    def test_failed_migration_rolls_back_atomically(self, tmp_path: Path) -> None:
        db_path = tmp_path / "rollback.db"
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON;")

        def _failing_step(c: sqlite3.Connection) -> None:
            c.execute("CREATE TABLE temp_should_rollback (id INTEGER PRIMARY KEY)")
            raise RuntimeError("Injected migration crash")

        failing = (Migration(version=1, name="broken", apply=_failing_step),)
        with pytest.raises(MigrationError, match="rolled back"):
            migrate_database(conn, migrations=failing)

        assert get_schema_version(conn) == 0
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        assert "temp_should_rollback" not in tables
        conn.close()


class TestSeparatedEntitiesAndRelationalIntegrity:
    def test_records_reports_studies_many_to_many(self, tmp_path: Path) -> None:
        with Database(tmp_path / "entities.db") as db:
            p = db.create_project(Project(title="Multi-Report Review"))
            r1 = db.create_search_run(
                SearchRun(project_id=p.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API, status=SearchRunStatus.COMPLETE, raw_hit_count=2, retrieved_count=2, imported_count=2)
            )
            raw_pm = RawRecord(run_id=r1.run_id, project_id=p.project_id, source_db=SourceDB.PUBMED, doi="10.1000/r1", title="Main Paper")
            raw_oa = RawRecord(run_id=r1.run_id, project_id=p.project_id, source_db=SourceDB.OPENALEX, doi="10.1000/r1", title="Main Paper (OA)")
            db.insert_raw_records([raw_pm, raw_oa])

            # Two records -> one report
            rep_main = db.create_report(Report(project_id=p.project_id, doi="https://doi.org/10.1000/R1", title="Main Paper", pdf_path="data/pdfs/main.pdf"))
            assert rep_main.doi == "10.1000/r1"
            db.link_record_to_report(RecordReportLink(project_id=p.project_id, raw_id=raw_pm.raw_id, report_id=rep_main.report_id, match_method="primary"))
            db.link_record_to_report(RecordReportLink(project_id=p.project_id, raw_id=raw_oa.raw_id, report_id=rep_main.report_id, match_method="doi"))
            assert len(db.get_records_for_report(rep_main.report_id)) == 2

            # Multiple reports -> one study (main + erratum + secondary)
            study_a = db.create_study(Study(project_id=p.project_id, label="TRIAL-A", registration_id="NCT001", primary_year=2023))
            study_b = db.create_study(Study(project_id=p.project_id, label="TRIAL-B", registration_id="NCT002", primary_year=2023))
            rep_err = db.create_report(Report(project_id=p.project_id, title="Erratum to Main Paper", report_type="erratum"))
            rep_pooled = db.create_report(Report(project_id=p.project_id, title="Pooled Analysis of Trial A and Trial B", pdf_path="data/pdfs/pooled.pdf"))

            db.link_report_to_study(ReportStudyLink(project_id=p.project_id, report_id=rep_main.report_id, study_id=study_a.study_id, relationship=ReportStudyRelationship.PRIMARY))
            db.link_report_to_study(ReportStudyLink(project_id=p.project_id, report_id=rep_err.report_id, study_id=study_a.study_id, relationship=ReportStudyRelationship.ERRATUM))
            db.link_report_to_study(ReportStudyLink(project_id=p.project_id, report_id=rep_pooled.report_id, study_id=study_a.study_id, relationship=ReportStudyRelationship.SECONDARY))
            db.link_report_to_study(ReportStudyLink(project_id=p.project_id, report_id=rep_pooled.report_id, study_id=study_b.study_id, relationship=ReportStudyRelationship.SECONDARY))

            assert len(db.get_reports_for_study(study_a.study_id)) == 3
            assert len(db.get_studies_for_report(rep_pooled.report_id)) == 2

            # Retrieval status update recorded with audit event
            updated = db.update_report_retrieval_status(rep_err.report_id, RetrievalStatus.NOT_RETRIEVED, reason="Paywalled / no institutional access")
            assert updated.retrieval_status == RetrievalStatus.NOT_RETRIEVED
            assert updated.retrieval_reason == "Paywalled / no institutional access"

    def test_cross_project_ownership_violations_rejected(self, tmp_path: Path) -> None:
        with Database(tmp_path / "xproj.db") as db:
            p1 = db.create_project(Project(title="Project 1"))
            p2 = db.create_project(Project(title="Project 2"))
            r1 = db.create_search_run(SearchRun(project_id=p1.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API))
            raw1 = RawRecord(run_id=r1.run_id, project_id=p1.project_id, source_db=SourceDB.PUBMED, title="P1 Record")
            db.insert_raw_records([raw1])
            rep2 = db.create_report(Report(project_id=p2.project_id, title="P2 Report"))
            study2 = db.create_study(Study(project_id=p2.project_id, label="P2 Study"))
            rep1 = db.create_report(Report(project_id=p1.project_id, title="P1 Report"))

            with pytest.raises(sqlite3.IntegrityError, match="Cross-project violation"):
                db.link_record_to_report(RecordReportLink(project_id=p1.project_id, raw_id=raw1.raw_id, report_id=rep2.report_id))

            with pytest.raises(sqlite3.IntegrityError, match="Cross-project violation"):
                db.link_report_to_study(ReportStudyLink(project_id=p1.project_id, report_id=rep1.report_id, study_id=study2.study_id))


class TestProtocolReviewerExtractionAndAuditImmutability:
    def test_protocol_versioning_and_immutability(self, tmp_path: Path) -> None:
        with Database(tmp_path / "proto.db") as db:
            p = db.create_project(
                Project(
                    title="Protocol Test",
                    research_question="Original RQ",
                    pico=PICO(population="HF", intervention="SGLT2i"),
                    criteria=Criteria(inclusion=[Criterion(code="I1", kind="include", description="RCT")]),
                )
            )
            v1 = db.get_latest_protocol_version(p.project_id)
            assert v1 is not None and v1.version_number == 1

            sr = db.create_search_run(
                SearchRun(
                    project_id=p.project_id,
                    source_db=SourceDB.PUBMED,
                    method=SearchMethod.API,
                    protocol_version_id=v1.protocol_version_id,
                    status=SearchRunStatus.PARTIAL,
                    raw_hit_count=100,
                    retrieved_count=25,
                    imported_count=25,
                    is_partial=True,
                )
            )

            v2 = db.create_protocol_version(
                project_id=p.project_id,
                research_question="Amended RQ",
                pico=PICO(population="HFpEF", intervention="SGLT2i"),
                criteria=Criteria(inclusion=[Criterion(code="I1", kind="include", description="Phase 3 RCT")]),
                amendment_note="Narrowed population to HFpEF",
            )
            assert v2.version_number == 2
            versions = db.list_protocol_versions(p.project_id)
            assert len(versions) == 2
            assert versions[0].research_question == "Original RQ"
            assert versions[1].research_question == "Amended RQ"
            # Search run retains original v1 link
            assert db.list_search_runs(p.project_id)[0].protocol_version_id == v1.protocol_version_id

            # Direct UPDATE/DELETE on protocol_versions blocked by trigger
            with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                db.conn.execute("UPDATE protocol_versions SET amendment_note = 'tampered' WHERE protocol_version_id = ?", (v1.protocol_version_id,))
            with pytest.raises(sqlite3.IntegrityError, match="immutable"):
                db.conn.execute("DELETE FROM protocol_versions WHERE protocol_version_id = ?", (v1.protocol_version_id,))

    def test_multi_reviewer_screening_events_and_append_only_audit(self, tmp_path: Path) -> None:
        with Database(tmp_path / "screen_ev.db") as db:
            p = db.create_project(Project(title="Dual Review"))
            rep = db.create_report(Report(project_id=p.project_id, title="Trial X"))
            rev_ai = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="Gemini", role=ReviewerRole.AI_ASSISTANT, is_ai=True))
            rev_a = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="Alice", role=ReviewerRole.REVIEWER_A))
            rev_b = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="Bob", role=ReviewerRole.REVIEWER_B))
            adj = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="Dr. Adjudicator", role=ReviewerRole.ADJUDICATOR))

            e_ai = db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=rep.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.AI_PROPOSAL, reviewer_id=rev_ai.reviewer_id, decision=ScreeningVerdict.UNCERTAIN)
            )
            e_a = db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=rep.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_a.reviewer_id, decision=ScreeningVerdict.INCLUDE)
            )
            e_b = db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=rep.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_b.reviewer_id, decision=ScreeningVerdict.EXCLUDE, rule_code="E1")
            )
            e_adj = db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=rep.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.ADJUDICATION, reviewer_id=adj.reviewer_id, decision=ScreeningVerdict.INCLUDE, supersedes_event_id=e_b.event_id, rationale="Included for full-text review")
            )
            events = db.list_screening_events(p.project_id, report_id=rep.report_id)
            assert [e.event_id for e in events] == [e_ai.event_id, e_a.event_id, e_b.event_id, e_adj.event_id]

            # Append-only triggers block UPDATE/DELETE on screening_events & audit_events
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.conn.execute("UPDATE screening_events SET decision = 'exclude' WHERE event_id = ?", (e_a.event_id,))
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.conn.execute("DELETE FROM screening_events WHERE event_id = ?", (e_a.event_id,))
            audit_rows = db.list_audit_events(p.project_id)
            assert len(audit_rows) >= 6
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.conn.execute("UPDATE audit_events SET action = 'tampered' WHERE event_id = ?", (audit_rows[0].event_id,))
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.conn.execute("DELETE FROM audit_events WHERE event_id = ?", (audit_rows[0].event_id,))

    def test_versioned_extraction_preserves_human_verification_on_ai_rerun(self, tmp_path: Path) -> None:
        with Database(tmp_path / "ext_ver.db") as db:
            p = db.create_project(Project(title="Extraction Versioning"))
            rep = db.create_report(Report(project_id=p.project_id, title="Trial Y"))
            field = db.create_extraction_field(ExtractionField(project_id=p.project_id, name="hr", data_type=FieldDataType.FLOAT, unit="HR"))
            rev = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="Verifier", role=ReviewerRole.EXTRACTOR))

            run1 = db.create_extraction_run(ExtractionRun(project_id=p.project_id, report_id=rep.report_id, provider="gemini", model_name="gemini-4-hydrogen", parser_name="docling"))
            v1 = db.append_extraction_value_version(
                project_id=p.project_id, field_id=field.field_id, report_id=rep.report_id, extraction_run_id=run1.extraction_run_id,
                raw_value="0.78", normalized_value="0.78", source_quote="HR 0.78", page_number=3, confidence=0.80,
            )
            v2_human = db.append_extraction_value_version(
                project_id=p.project_id, field_id=field.field_id, report_id=rep.report_id,
                raw_value="0.74", normalized_value="0.74", source_quote="HR 0.74 (Table 2)", page_number=4,
                is_human_verified=True, verified_by_reviewer_id=rev.reviewer_id,
            )
            # Subsequent AI rerun MUST NOT overwrite or displace v2_human
            run2 = db.create_extraction_run(ExtractionRun(project_id=p.project_id, report_id=rep.report_id, provider="gemini", model_name="gemini-4-hydrogen", parser_name="docling"))
            v3_ai = db.append_extraction_value_version(
                project_id=p.project_id, field_id=field.field_id, report_id=rep.report_id, extraction_run_id=run2.extraction_run_id,
                raw_value="0.91", normalized_value="0.91", source_quote="HR 0.91", page_number=2, confidence=0.60,
            )
            assert [v.version_number for v in db.list_extraction_value_history(p.project_id, field.field_id, report_id=rep.report_id)] == [1, 2, 3]
            eff = db.get_effective_extraction_value(p.project_id, field.field_id, report_id=rep.report_id)
            assert eff is not None and eff.version_id == v2_human.version_id and eff.raw_value == "0.74" and eff.is_human_verified is True

            # Append-only trigger prevents tampering
            with pytest.raises(sqlite3.IntegrityError, match="append-only"):
                db.conn.execute("UPDATE extraction_value_versions SET raw_value = '9.99' WHERE version_id = ?", (v2_human.version_id,))

            # Legacy extracted_values table also protects human-verified rows from AI overwrite
            cs = db.upsert_canonical_study(
                __import__("meta_engine.core.models", fromlist=["CanonicalStudy"]).CanonicalStudy(project_id=p.project_id, title="Legacy CS")
            )
            db.upsert_extracted_value(ExtractedValue(study_id=cs.study_id, field_id=field.field_id, raw_value="0.74", source_quote="verified", page_number=4, verified_by_human=True))
            db.upsert_extracted_value(ExtractedValue(study_id=cs.study_id, field_id=field.field_id, raw_value="0.99", source_quote="ai overwrite attempt", page_number=1, verified_by_human=False))
            legacy_val = db.list_extracted_values(cs.study_id)[0]
            assert legacy_val.raw_value == "0.74"
            assert legacy_val.verified_by_human is True


class TestReliabilityAndNormalization:
    def test_wal_fk_busy_timeout_and_transaction_rollback(self, tmp_path: Path) -> None:
        with Database(tmp_path / "rel.db", busy_timeout_ms=7500) as db:
            assert db.conn.execute("PRAGMA journal_mode;").fetchone()[0].lower() == "wal"
            assert db.conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
            assert db.conn.execute("PRAGMA busy_timeout;").fetchone()[0] == 7500

            with pytest.raises(RuntimeError, match="abort tx"):
                with db.transaction():
                    db.conn.execute(
                        "INSERT INTO projects VALUES ('tx_p', 'Rolled Back', '', '{}', '{}', '2026-01-01T00:00:00+00:00')"
                    )
                    raise RuntimeError("abort tx")
            assert db.get_project("tx_p") is None

    def test_shared_normalization_utilities(self) -> None:
        assert normalize_doi("https://dx.doi.org/10.1056/NEJMoa1911303.") == "10.1056/nejmoa1911303"
        assert normalize_pmid("PMID: 31535829") == "31535829"
        assert normalize_openalex_id("https://openalex.org/W2974123456/") == "W2974123456"
        assert normalize_title("Effect of <i>SGLT2i</i>: Trial!") == "effect of sglt2i trial"
        assert extract_first_author_surname(["McMurray, John J. V."]) == "mcmurray"
        assert extract_first_author_surname(["McMurray JJV"]) == "mcmurray"


class TestIndependentVerificationHardening:
    def test_cross_project_triggers_on_insert_and_update(self, tmp_path: Path) -> None:
        with Database(tmp_path / "hard_xproj.db") as db:
            p1 = db.create_project(Project(title="P1"))
            p2 = db.create_project(Project(title="P2"))
            pv2 = db.get_latest_protocol_version(p2.project_id)
            assert pv2 is not None

            # search_runs.protocol_version_id cross-project + nonexistent
            with pytest.raises(sqlite3.IntegrityError, match="Cross-project violation"):
                db.create_search_run(
                    SearchRun(
                        project_id=p1.project_id,
                        source_db=SourceDB.PUBMED,
                        method=SearchMethod.API,
                        protocol_version_id=pv2.protocol_version_id,
                    )
                )
            with pytest.raises(sqlite3.IntegrityError, match="protocol_version_id does not exist"):
                db.create_search_run(
                    SearchRun(
                        project_id=p1.project_id,
                        source_db=SourceDB.PUBMED,
                        method=SearchMethod.API,
                        protocol_version_id="does-not-exist",
                    )
                )

            # UPDATE record_report_links to cross-project report rejected
            sr1 = db.create_search_run(SearchRun(project_id=p1.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API))
            raw1 = RawRecord(run_id=sr1.run_id, project_id=p1.project_id, source_db=SourceDB.PUBMED, title="R1")
            db.insert_raw_records([raw1])
            rep1 = db.create_report(Report(project_id=p1.project_id, title="Rep1"))
            rep2 = db.create_report(Report(project_id=p2.project_id, title="Rep2"))
            link = db.link_record_to_report(RecordReportLink(project_id=p1.project_id, raw_id=raw1.raw_id, report_id=rep1.report_id))
            with pytest.raises(sqlite3.IntegrityError, match="Cross-project violation"):
                db.conn.execute("UPDATE record_report_links SET report_id = ? WHERE link_id = ?", (rep2.report_id, link.link_id))

            # screening_events.supersedes_event_id cross-project rejected
            ev2 = db.append_screening_event(
                ScreeningEvent(project_id=p2.project_id, report_id=rep2.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.HUMAN_DECISION, decision=ScreeningVerdict.EXCLUDE)
            )
            with pytest.raises(sqlite3.IntegrityError, match="supersedes_event"):
                db.append_screening_event(
                    ScreeningEvent(
                        project_id=p1.project_id,
                        report_id=rep1.report_id,
                        stage=ScreeningStage.ABSTRACT,
                        source_type=ScreeningEventSource.ADJUDICATION,
                        decision=ScreeningVerdict.INCLUDE,
                        supersedes_event_id=ev2.event_id,
                    )
                )

            # raw_records cross-project run_id rejected
            sr2 = db.create_search_run(SearchRun(project_id=p2.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API))
            with pytest.raises(sqlite3.IntegrityError, match="search_run does not belong to project"):
                db.insert_raw_records([RawRecord(run_id=sr2.run_id, project_id=p1.project_id, source_db=SourceDB.PUBMED, title="Bad")])

            # extracted_values cross-project study vs field rejected
            f2 = db.create_extraction_field(ExtractionField(project_id=p2.project_id, name="f2", data_type=FieldDataType.STRING))
            cs1 = db.upsert_canonical_study(
                __import__("meta_engine.core.models", fromlist=["CanonicalStudy"]).CanonicalStudy(project_id=p1.project_id, title="CS1")
            )
            with pytest.raises(sqlite3.IntegrityError, match="different projects"):
                db.upsert_extracted_value(ExtractedValue(study_id=cs1.study_id, field_id=f2.field_id, raw_value="bad"))

    def test_transaction_rolls_back_repository_calls_atomically(self, tmp_path: Path) -> None:
        with Database(tmp_path / "tx_repo.db") as db:
            p = db.create_project(Project(title="Outer TX"))
            with pytest.raises(RuntimeError, match="boom"):
                with db.transaction():
                    db.create_report(Report(project_id=p.project_id, title="Should Roll Back"))
                    db.create_study(Study(project_id=p.project_id, label="Should Also Roll Back"))
                    raise RuntimeError("boom")
            assert db.list_reports(p.project_id) == []
            assert db.list_studies(p.project_id) == []

    def test_ai_cannot_set_is_human_verified_and_legacy_returns_stored_row(self, tmp_path: Path) -> None:
        with Database(tmp_path / "ai_guard.db") as db:
            p = db.create_project(Project(title="AI Guard"))
            rep = db.create_report(Report(project_id=p.project_id, title="Rep"))
            field = db.create_extraction_field(ExtractionField(project_id=p.project_id, name="hr", data_type=FieldDataType.FLOAT))
            ai_rev = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="Bot", role=ReviewerRole.AI_ASSISTANT, is_ai=True))

            with pytest.raises(sqlite3.IntegrityError, match="requires verified_by_reviewer_id"):
                db.append_extraction_value_version(
                    project_id=p.project_id, field_id=field.field_id, report_id=rep.report_id,
                    raw_value="0.5", is_human_verified=True, verified_by_reviewer_id=None,
                )
            with pytest.raises(sqlite3.IntegrityError, match="AI reviewer cannot set is_human_verified"):
                db.append_extraction_value_version(
                    project_id=p.project_id, field_id=field.field_id, report_id=rep.report_id,
                    raw_value="0.5", is_human_verified=True, verified_by_reviewer_id=ai_rev.reviewer_id,
                )

            # Legacy upsert_extracted_value must return the ACTUAL persisted verified row
            cs = db.upsert_canonical_study(
                __import__("meta_engine.core.models", fromlist=["CanonicalStudy"]).CanonicalStudy(project_id=p.project_id, title="CS")
            )
            db.upsert_extracted_value(ExtractedValue(study_id=cs.study_id, field_id=field.field_id, raw_value="0.74", verified_by_human=True))
            returned = db.upsert_extracted_value(ExtractedValue(study_id=cs.study_id, field_id=field.field_id, raw_value="0.99", verified_by_human=False))
            assert returned.raw_value == "0.74"
            assert returned.verified_by_human is True

    def test_update_search_run_status_validates_id_and_logs_audit(self, tmp_path: Path) -> None:
        with Database(tmp_path / "sr_upd.db") as db:
            p = db.create_project(Project(title="SR Update"))
            sr = db.create_search_run(SearchRun(project_id=p.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API, status=SearchRunStatus.RUNNING))
            with pytest.raises(ValueError, match="not found"):
                db.update_search_run_status("nonexistent", status=SearchRunStatus.COMPLETE)
            db.update_search_run_status(sr.run_id, status=SearchRunStatus.PARTIAL, retrieved_count=10, imported_count=10, is_partial=True)
            events = [e for e in db.list_audit_events(p.project_id) if e.entity_type == "search_run"]
            assert len(events) == 1
            assert events[0].payload["status"] == "partial"

    def test_backup_database_removes_corrupt_backup_on_fk_failure(self, tmp_path: Path) -> None:
        src = tmp_path / "broken_fk.db"
        bkp = tmp_path / "broken_fk.backup.db"
        conn = sqlite3.connect(src)
        conn.executescript(SCHEMA_V0_SQL)
        # Insert orphan search_run with foreign_keys OFF
        conn.execute("INSERT INTO search_runs VALUES ('r1', 'missing_proj', 'pubmed', 'api', '', NULL, 0, '2026-01-01')")
        conn.commit()
        conn.close()

        with pytest.raises(MigrationError, match="fk_errors"):
            backup_database(src, bkp)
        assert not bkp.exists()

