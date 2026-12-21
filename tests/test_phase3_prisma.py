"""Phase 3 Adversarial Verification Tests: Event-based PRISMA 2020 accounting,
strict Record/Report/Study separation, retrieval status, dynamic SVG, and atomic exports.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from meta_engine.core.db import Database
from meta_engine.core.models import (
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
from meta_engine.export.prisma import (
    PRISMAFlowCounts,
    compute_prisma_counts,
    export_prisma_json,
    export_prisma_svg,
    render_prisma_svg,
)


def _setup_project(db: Database, title: str = "PRISMA Test"):
    p = db.create_project(Project(title=title))
    rev_ai = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="AI", role=ReviewerRole.AI_ASSISTANT, is_ai=True))
    rev_h = db.create_reviewer(Reviewer(project_id=p.project_id, display_name="Human", role=ReviewerRole.REVIEWER_A))
    sr = db.create_search_run(
        SearchRun(project_id=p.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API, status=SearchRunStatus.COMPLETE)
    )
    return p, rev_ai, rev_h, sr


def _add_record_report(db: Database, project_id: str, run_id: str, title: str, *, source_db: SourceDB = SourceDB.PUBMED, pdf_path: str | None = None, retrieval_status: RetrievalStatus = RetrievalStatus.NOT_SOUGHT, retrieval_reason: str | None = None):
    raw = RawRecord(run_id=run_id, project_id=project_id, source_db=source_db, title=title)
    db.insert_raw_records([raw])
    rep = db.create_report(Report(project_id=project_id, title=title, pdf_path=pdf_path, retrieval_status=retrieval_status, retrieval_reason=retrieval_reason))
    db.link_record_to_report(RecordReportLink(project_id=project_id, raw_id=raw.raw_id, report_id=rep.report_id, match_method="primary"))
    return raw, rep


class TestPrismaScreeningAndAIOnly:
    def test_all_pending_never_counted_as_screened_or_assessed(self, tmp_path: Path) -> None:
        with Database(tmp_path / "all_pending.db") as db:
            p, _, _, sr = _setup_project(db)
            _add_record_report(db, p.project_id, sr.run_id, "Paper 1")
            _add_record_report(db, p.project_id, sr.run_id, "Paper 2")

            c = compute_prisma_counts(db, p.project_id)
            assert c.entity_mode == "separated"
            assert c.reconciles is True
            assert c.is_complete is False
            assert c.flow_status == "incomplete_consistent"
            assert c.identified_total == 2
            assert c.screened == 0
            assert c.pending_abstract == 2
            assert c.fulltext_assessed == 0
            assert c.included_final == 0

    def test_ai_only_proposals_not_counted_as_completed_screening(self, tmp_path: Path) -> None:
        with Database(tmp_path / "ai_only.db") as db:
            p, rev_ai, rev_h, sr = _setup_project(db)
            _, rep1 = _add_record_report(db, p.project_id, sr.run_id, "AI Include")
            _, rep2 = _add_record_report(db, p.project_id, sr.run_id, "Human Exclude")

            db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=rep1.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.AI_PROPOSAL, reviewer_id=rev_ai.reviewer_id, decision=ScreeningVerdict.INCLUDE)
            )
            db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=rep2.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_h.reviewer_id, decision=ScreeningVerdict.EXCLUDE, rule_code="E1")
            )

            c = compute_prisma_counts(db, p.project_id)
            assert c.reconciles is True
            assert c.is_complete is False
            assert c.screened == 1
            assert c.excluded_abstract == 1
            assert c.pending_abstract == 1
            assert c.ai_only_abstract == 1
            assert c.selected_for_retrieval == 0
            assert c.reports_sought == 0


class TestPrismaRetrievalAndContradictions:
    def test_retrieval_not_inferred_from_pdf_path_and_unretrieved_assessed_is_contradictory(self, tmp_path: Path) -> None:
        with Database(tmp_path / "retrieval.db") as db:
            p, _, rev_h, sr = _setup_project(db)
            # Has pdf_path but retrieval_status NOT set to retrieved
            _, r_pdf_only = _add_record_report(db, p.project_id, sr.run_id, "PDF Only", pdf_path="data/pdfs/p.pdf", retrieval_status=RetrievalStatus.SOUGHT)
            # Not retrieved, missing reason
            _, r_not_ret = _add_record_report(db, p.project_id, sr.run_id, "Paywalled", retrieval_status=RetrievalStatus.NOT_RETRIEVED, retrieval_reason=None)
            # Properly retrieved
            _, r_ok = _add_record_report(db, p.project_id, sr.run_id, "Retrieved", retrieval_status=RetrievalStatus.RETRIEVED)

            for rep in (r_pdf_only, r_not_ret, r_ok):
                db.append_screening_event(
                    ScreeningEvent(project_id=p.project_id, report_id=rep.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_h.reviewer_id, decision=ScreeningVerdict.INCLUDE)
                )

            c = compute_prisma_counts(db, p.project_id)
            assert c.reconciles is True
            assert c.reports_sought == 3
            assert c.reports_retrieved == 1
            assert c.reports_not_retrieved == 1
            assert c.reports_pending_retrieval == 1
            assert c.not_retrieved_by_reason == {"UNSPECIFIED": 1}
            assert any("pdf_path" in w for w in c.warnings)
            assert any("without retrieval_reason" in w for w in c.warnings)
            assert c.fulltext_assessed == 0  # r_ok not yet assessed

            # Contradiction: unretrieved report gets a full-text decision
            db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=r_not_ret.report_id, stage=ScreeningStage.FULLTEXT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_h.reviewer_id, decision=ScreeningVerdict.EXCLUDE, rule_code="E1")
            )
            c2 = compute_prisma_counts(db, p.project_id)
            assert c2.reconciles is False
            assert c2.flow_status == "contradictory"
            assert any("unretrieved report" in e for e in c2.reconciliation_errors)


class TestPrismaMultiReportStudiesAndIncompleteSearch:
    def test_multiple_records_multiple_reports_one_study(self, tmp_path: Path) -> None:
        with Database(tmp_path / "multi.db") as db:
            p, _, rev_h, sr = _setup_project(db)
            # Duplicate records -> 1 primary report
            raw_pm, rep_main = _add_record_report(db, p.project_id, sr.run_id, "Main Trial", source_db=SourceDB.PUBMED, retrieval_status=RetrievalStatus.RETRIEVED)
            raw_oa = RawRecord(run_id=sr.run_id, project_id=p.project_id, source_db=SourceDB.OPENALEX, title="Main Trial (OA)")
            db.insert_raw_records([raw_oa])
            db.link_record_to_report(RecordReportLink(project_id=p.project_id, raw_id=raw_oa.raw_id, report_id=rep_main.report_id, match_method="doi"))

            # Secondary report of the SAME study
            _, rep_sec = _add_record_report(db, p.project_id, sr.run_id, "Sub-analysis", source_db=SourceDB.SCOPUS, retrieval_status=RetrievalStatus.RETRIEVED)
            # Excluded report of the same study
            _, rep_exc = _add_record_report(db, p.project_id, sr.run_id, "Protocol Paper", source_db=SourceDB.EMBASE, retrieval_status=RetrievalStatus.RETRIEVED)

            study = db.create_study(Study(project_id=p.project_id, label="DAPA-HF", registration_id="NCT03036124"))
            db.link_report_to_study(ReportStudyLink(project_id=p.project_id, report_id=rep_main.report_id, study_id=study.study_id, relationship=ReportStudyRelationship.PRIMARY))
            db.link_report_to_study(ReportStudyLink(project_id=p.project_id, report_id=rep_sec.report_id, study_id=study.study_id, relationship=ReportStudyRelationship.SUB_ANALYSIS))
            db.link_report_to_study(ReportStudyLink(project_id=p.project_id, report_id=rep_exc.report_id, study_id=study.study_id, relationship=ReportStudyRelationship.PROTOCOL))

            for rep in (rep_main, rep_sec, rep_exc):
                db.append_screening_event(
                    ScreeningEvent(project_id=p.project_id, report_id=rep.report_id, stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_h.reviewer_id, decision=ScreeningVerdict.INCLUDE)
                )
            for rep in (rep_main, rep_sec):
                db.append_screening_event(
                    ScreeningEvent(project_id=p.project_id, report_id=rep.report_id, stage=ScreeningStage.FULLTEXT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_h.reviewer_id, decision=ScreeningVerdict.INCLUDE)
                )
            db.append_screening_event(
                ScreeningEvent(project_id=p.project_id, report_id=rep_exc.report_id, stage=ScreeningStage.FULLTEXT, source_type=ScreeningEventSource.HUMAN_DECISION, reviewer_id=rev_h.reviewer_id, decision=ScreeningVerdict.EXCLUDE, rule_code="E_PROTOCOL")
            )

            c = compute_prisma_counts(db, p.project_id)
            assert c.flow_status == "complete_reconciled"
            assert c.reconciles is True
            assert c.is_complete is True
            assert c.identified_total == 4
            assert c.duplicates_removed == 1
            assert c.records_remaining_for_screening == 3
            assert c.screened == 3
            assert c.reports_sought == 3
            assert c.reports_retrieved == 3
            assert c.fulltext_assessed == 3
            assert c.excluded_fulltext == 1
            assert c.excluded_fulltext_by_reason == {"E_PROTOCOL": 1}
            assert c.reports_of_included_studies == 2
            assert c.included_final == 1  # UNIQUE study count!

    def test_incomplete_search_run_marks_flow_incomplete(self, tmp_path: Path) -> None:
        with Database(tmp_path / "inc_search.db") as db:
            p = db.create_project(Project(title="Partial Search"))
            db.create_search_run(
                SearchRun(project_id=p.project_id, source_db=SourceDB.OPENALEX, method=SearchMethod.API, status=SearchRunStatus.PARTIAL, is_partial=True)
            )
            c = compute_prisma_counts(db, p.project_id)
            assert c.incomplete_search_runs == 1
            assert c.is_complete is False
            assert c.flow_status == "incomplete_consistent"
            assert any("incomplete" in w for w in c.warnings)


class TestPrismaDynamicSVGAndAtomicExports:
    def test_svg_displays_all_dbs_and_reasons_without_truncation_and_themes(self, tmp_path: Path) -> None:
        dbs = {f"database_{i}_very_long_name_for_wrapping": i + 1 for i in range(8)}
        reasons = {f"REASON_{i}_LONG_DESCRIPTION_FOR_EXCLUSION_TESTING": i + 1 for i in range(8)}
        counts = PRISMAFlowCounts(
            project_id="p_svg",
            flow_status="complete_reconciled",
            identified_total=sum(dbs.values()),
            identified_per_db=dbs,
            duplicates_removed=4,
            records_remaining_for_screening=sum(dbs.values()) - 4,
            screened=sum(dbs.values()) - 4,
            excluded_abstract=10,
            selected_for_retrieval=sum(dbs.values()) - 14,
            reports_sought=sum(dbs.values()) - 14,
            reports_retrieved=sum(dbs.values()) - 16,
            reports_not_retrieved=2,
            not_retrieved_by_reason={"Paywall": 1, "Dead link": 1},
            fulltext_assessed=sum(dbs.values()) - 16,
            excluded_fulltext=sum(reasons.values()),
            excluded_fulltext_by_reason=reasons,
            reports_of_included_studies=5,
            included_final=3,
            reconciles=True,
            is_complete=True,
        )

        svg_light = render_prisma_svg(counts, title="Big Review", theme="light")
        svg_dark = render_prisma_svg(counts, title="Big Review", theme="dark")
        assert "#ffffff" in svg_light
        assert "#0f172a" in svg_dark
        for i in range(8):
            assert f"database_{i}_" in svg_light
            assert f"REASON_{i}_" in svg_light
        assert "Reports of included studies: n = 5" in svg_light
        assert "Studies included in review: n = 3" in svg_light

        json_path = export_prisma_json(counts, tmp_path / "prisma.json")
        svg_path = export_prisma_svg(counts, tmp_path / "prisma.svg")
        loaded = json.loads(json_path.read_text(encoding="utf-8"))
        assert loaded["included_final"] == 3
        assert loaded["reports_of_included_studies"] == 5
        assert svg_path.exists()

    def test_atomic_write_preserves_existing_file_on_failure(self, tmp_path: Path) -> None:
        target = tmp_path / "prisma.json"
        target.write_text('{"original": true}', encoding="utf-8")
        counts = PRISMAFlowCounts(project_id="p_atom", identified_total=1)

        with patch("meta_engine.export.prisma.os.replace", side_effect=OSError("disk full")):
            with pytest.raises(OSError, match="disk full"):
                export_prisma_json(counts, target)

        # Original target file MUST remain untouched and no .tmp files left behind
        assert target.read_text(encoding="utf-8") == '{"original": true}'
        assert list(tmp_path.glob("*.tmp")) == []
