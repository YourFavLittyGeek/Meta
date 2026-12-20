"""Stage 4 Verification Gate: PDF parser adapters, 6-column quote-grounded extraction, full-text screening."""

from __future__ import annotations

import json
import py_compile
from pathlib import Path

import pytest

from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    ExtractionField,
    FieldDataType,
    Project,
    ScreeningStage,
    ScreeningVerdict,
    StudyStatus,
)
from meta_engine.pipeline.extractor import (
    compile_extraction_model,
    extract_study_data,
    record_fulltext_decision,
    verify_extracted_value,
)
from meta_engine.pipeline.pdf_parser import (
    DoclingPDFParser,
    GROBIDPDFParser,
    ParsedDocument,
    ParsedPage,
)


class FakeExtractionBackend:
    """Deterministic mock backend returning grounded values for a 6-column schema."""

    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.last_prompt = ""

    def generate_json(self, prompt: str, schema) -> str:
        self.last_prompt = prompt
        # Validate against compiled runtime Pydantic schema
        schema.model_validate(self.payload)
        return json.dumps(self.payload)


def _sample_parsed_doc() -> ParsedDocument:
    return ParsedDocument(
        source_path="sample_rct.pdf",
        parser_name="mock_docling",
        pages=[
            ParsedPage(
                page_number=1,
                markdown=(
                    "Methods: We conducted a double-blind randomized controlled trial "
                    "across 20 centers comparing dapagliflozin 10 mg daily against placebo."
                ),
            ),
            ParsedPage(
                page_number=4,
                markdown="Results: Primary composite outcome occurred in fewer patients receiving dapagliflozin.",
                tables=[
                    "| Metric | Dapagliflozin (n=2373) | Placebo (n=2371) | Effect |\n"
                    "| --- | --- | --- | --- |\n"
                    "| Primary Outcome | 386 | 502 | HR 0.74 (95% CI 0.65-0.85) |\n"
                    "| Median Follow-up (months) | 18.2 | 18.2 | — |"
                ],
            ),
        ],
    )


class TestStage4Extraction:
    def test_six_column_schema_compile_extract_ground_and_verify(self, tmp_path: Path) -> None:
        with Database(tmp_path / "extract.db") as db:
            project = db.create_project(Project(title="DAPA-HF Extraction"))
            study = db.upsert_canonical_study(
                CanonicalStudy(
                    project_id=project.project_id,
                    title="Dapagliflozin in HFrEF",
                    status=StudyStatus.NEEDS_FULLTEXT,
                )
            )

            fields = [
                db.create_extraction_field(
                    ExtractionField(project_id=project.project_id, name="Study Design", data_type=FieldDataType.CATEGORICAL, allowed_values=["RCT", "Cohort", "Case-Control"])
                ),
                db.create_extraction_field(
                    ExtractionField(project_id=project.project_id, name="Sample Size", data_type=FieldDataType.INTEGER, description="Total randomized participants")
                ),
                db.create_extraction_field(
                    ExtractionField(project_id=project.project_id, name="Hazard Ratio", data_type=FieldDataType.FLOAT, unit="HR")
                ),
                db.create_extraction_field(
                    ExtractionField(project_id=project.project_id, name="Double Blind", data_type=FieldDataType.BOOLEAN)
                ),
                db.create_extraction_field(
                    ExtractionField(project_id=project.project_id, name="Intervention Drug", data_type=FieldDataType.STRING)
                ),
                db.create_extraction_field(
                    ExtractionField(project_id=project.project_id, name="Follow-up Months", data_type=FieldDataType.FLOAT, unit="months")
                ),
            ]
            model_cls, key_map = compile_extraction_model(fields)
            assert len(key_map) == 6
            assert set(key_map.keys()) == {
                "study_design",
                "sample_size",
                "hazard_ratio",
                "double_blind",
                "intervention_drug",
                "follow_up_months",
            }
            assert model_cls.__name__ == "DynamicExtractionResult"

            mock_payload = {
                "study_design": {"raw_value": "RCT", "source_quote": "randomized controlled trial", "page_number": 1, "confidence": 0.99},
                "sample_size": {"raw_value": "4744", "source_quote": "Dapagliflozin (n=2373) | Placebo (n=2371)", "page_number": 4, "confidence": 0.97},
                "hazard_ratio": {"raw_value": "0.74", "source_quote": "HR 0.74 (95% CI 0.65-0.85)", "page_number": 4, "confidence": 0.98},
                "double_blind": {"raw_value": "true", "source_quote": "double-blind randomized controlled trial", "page_number": 1, "confidence": 0.99},
                "intervention_drug": {"raw_value": "dapagliflozin 10 mg daily", "source_quote": "comparing dapagliflozin 10 mg daily against placebo", "page_number": 1, "confidence": 0.95},
                "follow_up_months": {"raw_value": "18.2", "source_quote": "Median Follow-up (months) | 18.2", "page_number": 4, "confidence": 0.96},
            }
            backend = FakeExtractionBackend(mock_payload)
            doc = _sample_parsed_doc()

            saved = extract_study_data(db, project.project_id, study.study_id, doc, backend=backend)
            assert len(saved) == 6
            assert "[[PAGE 1]]" in backend.last_prompt
            assert "[[PAGE 4]]" in backend.last_prompt
            assert "HR 0.74 (95% CI 0.65-0.85)" in backend.last_prompt

            stored = db.list_extracted_values(study.study_id)
            assert len(stored) == 6
            hr_field = next(f for f in fields if f.name == "Hazard Ratio")
            hr_val = next(v for v in stored if v.field_id == hr_field.field_id)
            assert hr_val.raw_value == "0.74"
            assert hr_val.page_number == 4
            assert hr_val.verified_by_human is False

            # Human verification check
            verified = verify_extracted_value(db, study.study_id, hr_field.field_id, verified_by_human=True)
            assert verified.verified_by_human is True
            assert verified.raw_value == "0.74"

    def test_fulltext_screening_requires_exclusion_reason(self, tmp_path: Path) -> None:
        with Database(tmp_path / "ft.db") as db:
            project = db.create_project(Project(title="Full-Text Rules"))
            study = db.upsert_canonical_study(
                CanonicalStudy(project_id=project.project_id, title="Wrong Outcome Paper", status=StudyStatus.NEEDS_FULLTEXT)
            )

            with pytest.raises(ValueError, match="mandatory exclusion reason"):
                record_fulltext_decision(db, study.study_id, project.project_id, ScreeningVerdict.EXCLUDE)

            dec = record_fulltext_decision(
                db,
                study.study_id,
                project.project_id,
                ScreeningVerdict.EXCLUDE,
                rule_code="E_OUTCOME",
                notes="No mortality or hospitalization outcome reported.",
            )
            assert dec.stage == ScreeningStage.FULLTEXT
            assert dec.effective_decision == ScreeningVerdict.EXCLUDE
            assert dec.effective_rule_code == "E_OUTCOME"
            assert db.get_canonical_study(study.study_id).status == StudyStatus.EXCLUDED_FULLTEXT  # type: ignore[union-attr]

    def test_pdf_parser_adapters(self, tmp_path: Path) -> None:
        missing = tmp_path / "nope.pdf"
        with pytest.raises(FileNotFoundError):
            DoclingPDFParser().parse(missing)

        with pytest.raises(NotImplementedError, match="GROBID"):
            GROBIDPDFParser().parse(missing)

    def test_streamlit_ui_compiles_cleanly(self) -> None:
        ui_path = Path(__file__).resolve().parent.parent / "meta_engine" / "ui" / "app.py"
        py_compile.compile(str(ui_path), doraise=True)
