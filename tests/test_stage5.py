"""Stage 5 Verification Gate: End-to-end PRISMA 2020 reconciliation, SVG/JSON, CSV/Excel & Provenance Workbook."""

from __future__ import annotations

import json
import py_compile
from pathlib import Path

import openpyxl
import pandas as pd

from meta_engine.core.db import Database
from meta_engine.core.models import (
    Criteria,
    Criterion,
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
)
from meta_engine.export.prisma import (
    compute_prisma_counts,
    export_prisma_json,
    export_prisma_svg,
)
from meta_engine.export.tabular import (
    export_analysis_csv,
    export_analysis_excel,
    export_provenance_workbook,
)
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.extractor import (
    extract_study_data,
    record_fulltext_decision,
    verify_extracted_value,
)
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.pipeline.screener import apply_human_override


class _StaticExtractBackend:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def generate_json(self, prompt: str, schema) -> str:
        return json.dumps(self.payload)


def test_end_to_end_prisma_reconciliation_and_exports(tmp_path: Path) -> None:
    """Full pipeline dry run:
      - 7 raw records across PubMed (3), OpenAlex (2), Scopus (2)
      - 2 DOI duplicates removed -> 5 canonical studies screened
      - 2 excluded at abstract (including 1 overridden back to include? Keep simple: 2 final excluded at abstract)
      - 3 assessed at full-text -> 1 excluded (E_OUTCOME), 2 included final
    """
    with Database(tmp_path / "e2e.db") as db:
        project = db.create_project(
            Project(
                title="SGLT2i End-to-End Review",
                research_question="Effect of SGLT2i on CV outcomes",
                pico=PICO(population="Heart failure", intervention="SGLT2i", comparison="Placebo", outcome="Hospitalization"),
                criteria=Criteria(
                    inclusion=[Criterion(code="I1", kind="include", description="RCT")],
                    exclusion=[
                        Criterion(code="E_ANIMAL", kind="exclude", description="Animal study"),
                        Criterion(code="E_OUTCOME", kind="exclude", description="Missing CV outcome"),
                    ],
                ),
            )
        )

        # Search Runs
        pm_run = db.create_search_run(
            SearchRun(project_id=project.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API, query_string="SGLT2i[tiab]", raw_hit_count=3)
        )
        oa_run = db.create_search_run(
            SearchRun(project_id=project.project_id, source_db=SourceDB.OPENALEX, method=SearchMethod.API, query_string="SGLT2i", raw_hit_count=2)
        )
        sc_run = db.create_search_run(
            SearchRun(project_id=project.project_id, source_db=SourceDB.SCOPUS, method=SearchMethod.RIS, source_filename="scopus.ris", raw_hit_count=2)
        )

        db.insert_raw_records(
            [
                RawRecord(run_id=pm_run.run_id, project_id=project.project_id, source_db=SourceDB.PUBMED, doi="10.1000/s1", title="Trial 1", authors=["Smith J"], year=2021, journal="NEJM"),
                RawRecord(run_id=oa_run.run_id, project_id=project.project_id, source_db=SourceDB.OPENALEX, doi="10.1000/s1", title="Trial 1 dup", authors=["Smith J"], year=2021),
                RawRecord(run_id=pm_run.run_id, project_id=project.project_id, source_db=SourceDB.PUBMED, doi="10.1000/s2", title="Trial 2", authors=["Doe A"], year=2022, journal="Lancet"),
                RawRecord(run_id=sc_run.run_id, project_id=project.project_id, source_db=SourceDB.SCOPUS, doi="10.1000/s2", title="Trial 2 dup", authors=["Doe A"], year=2022),
                RawRecord(run_id=pm_run.run_id, project_id=project.project_id, source_db=SourceDB.PUBMED, doi="10.1000/s3", title="Trial 3", authors=["Lee K"], year=2023),
                RawRecord(run_id=oa_run.run_id, project_id=project.project_id, source_db=SourceDB.OPENALEX, doi="10.1000/s4", title="Animal Study", authors=["Park M"], year=2020),
                RawRecord(run_id=sc_run.run_id, project_id=project.project_id, source_db=SourceDB.SCOPUS, doi="10.1000/s5", title="Review Paper", authors=["Chen L"], year=2024),
            ]
        )

        # Deduplicate
        dedup = deduplicate_project(db, project.project_id)
        assert (dedup.raw_processed, dedup.duplicates_removed, dedup.canonical_count) == (7, 2, 5)

        by_doi = {s.doi: s for s in db.list_canonical_studies(project.project_id)}

        # Abstract Screening (AI + Human override)
        for doi, ai_verdict, rule in [
            ("10.1000/s1", ScreeningVerdict.INCLUDE, "I1"),
            ("10.1000/s2", ScreeningVerdict.INCLUDE, "I1"),
            ("10.1000/s3", ScreeningVerdict.UNCERTAIN, None),
            ("10.1000/s4", ScreeningVerdict.EXCLUDE, "E_ANIMAL"),
            ("10.1000/s5", ScreeningVerdict.EXCLUDE, "E_ANIMAL"),
        ]:
            study = by_doi[doi]
            db.upsert_screening_decision(
                ScreeningDecision(
                    study_id=study.study_id,
                    project_id=project.project_id,
                    stage=ScreeningStage.ABSTRACT,
                    ai_decision=ai_verdict,
                    ai_rule_code=rule,
                    ai_evidence_quote=f"quote for {doi}",
                    ai_rationale=f"rationale for {doi}",
                )
            )
            apply_human_override(db, study.study_id, project.project_id, ScreeningStage.ABSTRACT, ai_verdict, human_rule_code=rule)

        # Full-text screening (3 assessed: s1 & s2 included, s3 excluded with reason)
        record_fulltext_decision(db, by_doi["10.1000/s1"].study_id, project.project_id, ScreeningVerdict.INCLUDE)
        record_fulltext_decision(db, by_doi["10.1000/s2"].study_id, project.project_id, ScreeningVerdict.INCLUDE)
        record_fulltext_decision(db, by_doi["10.1000/s3"].study_id, project.project_id, ScreeningVerdict.EXCLUDE, rule_code="E_OUTCOME")

        # Extraction Schema + Grounded Values for included studies
        hr_field = db.create_extraction_field(
            ExtractionField(project_id=project.project_id, name="hazard_ratio", data_type=FieldDataType.FLOAT, unit="HR")
        )
        n_field = db.create_extraction_field(
            ExtractionField(project_id=project.project_id, name="sample_size", data_type=FieldDataType.INTEGER)
        )
        doc = ParsedDocument(
            source_path="trial.pdf",
            parser_name="mock",
            pages=[ParsedPage(page_number=3, markdown="HR 0.74 in 4744 patients.")],
        )
        extract_study_data(
            db,
            project.project_id,
            by_doi["10.1000/s1"].study_id,
            doc,
            backend=_StaticExtractBackend(
                {
                    "hazard_ratio": {"raw_value": "0.74", "source_quote": "HR 0.74", "page_number": 3, "confidence": 0.98},
                    "sample_size": {"raw_value": "4744", "source_quote": "4744 patients", "page_number": 3, "confidence": 0.97},
                }
            ),
        )
        verify_extracted_value(db, by_doi["10.1000/s1"].study_id, hr_field.field_id, verified_by_human=True)
        extract_study_data(
            db,
            project.project_id,
            by_doi["10.1000/s2"].study_id,
            doc,
            backend=_StaticExtractBackend(
                {
                    "hazard_ratio": {"raw_value": "0.79", "source_quote": "HR 0.79", "page_number": 3, "confidence": 0.95},
                    "sample_size": {"raw_value": "5988", "source_quote": "5988 patients", "page_number": 3, "confidence": 0.94},
                }
            ),
        )

        # --- PRISMA 2020 Counts & Mathematical Reconciliation ---
        counts = compute_prisma_counts(db, project.project_id)
        assert counts.reconciles is True, counts.reconciliation_errors
        assert counts.identified_total == 7
        assert counts.identified_per_db == {"openalex": 2, "pubmed": 3, "scopus": 2}
        assert counts.duplicates_removed == 2
        assert counts.screened == 5
        assert counts.excluded_abstract == 2
        assert counts.fulltext_assessed == 3
        assert counts.excluded_fulltext == 1
        assert counts.excluded_fulltext_by_reason == {"E_OUTCOME": 1}
        assert counts.included_final == 2
        assert counts.pending_abstract == 0
        assert counts.pending_fulltext == 0

        # Exact identities
        assert counts.identified_total - counts.duplicates_removed == counts.screened
        assert counts.screened - counts.excluded_abstract == counts.fulltext_assessed
        assert counts.fulltext_assessed - counts.excluded_fulltext == counts.included_final

        # --- Export JSON & SVG ---
        json_path = export_prisma_json(counts, tmp_path / "prisma_counts.json")
        svg_path = export_prisma_svg(counts, tmp_path / "prisma_flow.svg")
        assert json.loads(json_path.read_text(encoding="utf-8"))["included_final"] == 2
        svg_text = svg_path.read_text(encoding="utf-8")
        assert "<svg" in svg_text and "Missing CV outcome: n = 1" in svg_text

        # --- Export Analysis CSV & Excel ---
        csv_path = export_analysis_csv(db, project.project_id, tmp_path / "analysis.csv")
        xlsx_path = export_analysis_excel(db, project.project_id, tmp_path / "analysis.xlsx")
        df_csv = pd.read_csv(csv_path)
        assert len(df_csv) == 2
        assert "hazard_ratio" in df_csv.columns and "sample_size" in df_csv.columns
        assert sorted(df_csv["hazard_ratio"].tolist()) == [0.74, 0.79]
        df_xlsx = pd.read_excel(xlsx_path)
        assert len(df_xlsx) == 2

        # --- Export 6-Sheet Provenance Audit Workbook ---
        wb_path = export_provenance_workbook(db, project.project_id, tmp_path / "provenance.xlsx")
        wb = openpyxl.load_workbook(wb_path)
        assert wb.sheetnames == [
            "PRISMA_Summary",
            "Search_Log",
            "Dedup_Log",
            "Screening_Audit",
            "Extraction_Audit",
            "Analysis_Dataset",
        ]
        assert pd.read_excel(wb_path, sheet_name="Search_Log").shape[0] == 3
        assert pd.read_excel(wb_path, sheet_name="Dedup_Log").shape[0] == 7
        assert pd.read_excel(wb_path, sheet_name="Screening_Audit").shape[0] == 8  # 5 abstract + 3 fulltext
        assert pd.read_excel(wb_path, sheet_name="Extraction_Audit").shape[0] == 4  # 2 included * 2 fields
        assert pd.read_excel(wb_path, sheet_name="Analysis_Dataset").shape[0] == 2


def test_streamlit_ui_compiles_cleanly() -> None:
    ui_path = Path(__file__).resolve().parent.parent / "meta_engine" / "ui" / "app.py"
    py_compile.compile(str(ui_path), doraise=True)
