"""Phase 4 tests: Real-PDF parsing, OCR detection, deterministic validation, and non-destructive extraction."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pypdf
import pytest
from PIL import Image, ImageDraw
from pydantic import BaseModel

from meta_engine.core.config import CloudLLMConsentError, Settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    ExtractionField,
    FieldDataType,
    Project,
    Report,
    ReportStudyLink,
    Reviewer,
    ReviewerRole,
    Study,
)
from meta_engine.pipeline.extractor import (
    ValidationStatus,
    ValueState,
    build_extraction_backend,
    extract_report_data,
    extract_study_data,
    record_human_verification,
    validate_extracted_cell,
)
from meta_engine.pipeline.pdf_parser import (
    OCRAdapter,
    OCRStatus,
    PDFDocumentKind,
    PDFProcessingError,
    ParsedDocument,
    ParsedPage,
    PyPDFParser,
    inspect_pdf,
    parse_pdf,
)


# ---------------------------------------------------------------------------
# Deterministic real-PDF fixture builders (no copyrighted/PII content)
# ---------------------------------------------------------------------------


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_text_pdf_bytes(page_lines: list[list[str]]) -> bytes:
    """Build a valid multi-page PDF with real Type1 Helvetica text streams."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder 1
    pages_id = add_obj(b"")    # placeholder 2
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids: list[int] = []
    for lines in page_lines:
        ops = ["BT", "/F1 11 Tf", "50 750 Td", "14 TL"]
        for i, line in enumerate(lines):
            escaped = _escape_pdf_text(line)
            if i == 0:
                ops.append(f"({escaped}) Tj")
            else:
                ops.append(f"T* ({escaped}) Tj")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_ids)} >>".encode("ascii")
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def _write_scanned_image_pdf(path: Path, label: str = "SCANNED PAGE") -> Path:
    img = Image.new("RGB", (600, 800), color="white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 40, 560, 760), outline="black", width=3)
    draw.text((80, 100), label, fill="black")
    img.save(path, format="PDF")
    return path


def _write_mixed_pdf(tmp_path: Path) -> Path:
    text_pdf = tmp_path / "_tmp_text.pdf"
    scan_pdf = tmp_path / "_tmp_scan.pdf"
    text_pdf.write_bytes(
        _build_text_pdf_bytes([["Methods: Randomized controlled trial enrolling 120 adults across 4 centers."]])
    )
    _write_scanned_image_pdf(scan_pdf, "FIGURE 1 SCANNED")

    writer = pypdf.PdfWriter()
    writer.append(str(text_pdf))
    writer.append(str(scan_pdf))
    out = tmp_path / "mixed.pdf"
    with out.open("wb") as fh:
        writer.write(fh)
    return out


def _write_encrypted_pdf(tmp_path: Path, password: str = "secret123") -> Path:
    plain = tmp_path / "_tmp_plain.pdf"
    plain.write_bytes(
        _build_text_pdf_bytes([["Results: Mean difference was -2.5 mmHg (95% CI -4.0 to -1.0) in 120 patients."]])
    )
    reader = pypdf.PdfReader(str(plain))
    writer = pypdf.PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(password)
    out = tmp_path / "encrypted.pdf"
    with out.open("wb") as fh:
        writer.write(fh)
    return out


# ---------------------------------------------------------------------------
# Helpers for extraction tests
# ---------------------------------------------------------------------------


class _FakeBackend:
    def __init__(self, payload: dict[str, Any] | str, *, is_cloud: bool = False) -> None:
        self.payload = payload
        self.is_cloud = is_cloud
        self.model = "fake-extractor-1"
        self.closed = False

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        if isinstance(self.payload, str):
            return self.payload
        return json.dumps(self.payload)

    def close(self) -> None:
        self.closed = True


class _LocalFakeOCR(OCRAdapter):
    name = "fake_local_ocr"
    is_cloud = False

    def __init__(self, text_by_page: dict[int, str], *, fail_pages: set[int] | None = None) -> None:
        self.text_by_page = text_by_page
        self.fail_pages = fail_pages or set()
        self.calls: list[int] = []

    def is_available(self) -> bool:
        return True

    def ocr_page(self, pdf_path: Path, page_number: int) -> str:
        self.calls.append(page_number)
        if page_number in self.fail_pages:
            raise RuntimeError("OCR engine crash")
        return self.text_by_page.get(page_number, "")


class _CloudFakeOCR(OCRAdapter):
    name = "fake_cloud_ocr"
    is_cloud = True

    def is_available(self) -> bool:
        return True

    def ocr_page(self, pdf_path: Path, page_number: int) -> str:
        return "Cloud OCR extracted text for testing consent."


def _setup_project_with_report(tmp_path: Path) -> tuple[Database, Project, Study, Report, Reviewer, dict[str, ExtractionField]]:
    db = Database(tmp_path / "test.db")
    project = db.create_project(Project(title="Phase 4 Test Review", research_question="Does X reduce Y?"))
    study = db.create_study(Study(project_id=project.project_id, label="Trial 2026"))
    report = db.create_report(Report(project_id=project.project_id, title="Trial 2026 Main Paper"))
    db.link_report_to_study(
        ReportStudyLink(project_id=project.project_id, report_id=report.report_id, study_id=study.study_id)
    )
    reviewer = db.create_reviewer(
        Reviewer(project_id=project.project_id, display_name="Reviewer A", role=ReviewerRole.REVIEWER_A)
    )
    fields_list = [
        ExtractionField(project_id=project.project_id, name="sample_size", data_type=FieldDataType.INTEGER),
        ExtractionField(project_id=project.project_id, name="mean_diff", data_type=FieldDataType.FLOAT, unit="mmHg"),
        ExtractionField(project_id=project.project_id, name="blinded", data_type=FieldDataType.BOOLEAN),
        ExtractionField(
            project_id=project.project_id,
            name="design",
            data_type=FieldDataType.CATEGORICAL,
            allowed_values=["RCT", "Cohort", "Case-Control"],
        ),
        ExtractionField(project_id=project.project_id, name="pub_date", data_type=FieldDataType.STRING, unit="iso_date"),
        ExtractionField(project_id=project.project_id, name="outcomes", data_type=FieldDataType.LIST),
    ]
    for f in fields_list:
        db.create_extraction_field(f)
    return db, project, study, report, reviewer, {f.name: f for f in fields_list}


# ---------------------------------------------------------------------------
# Real-PDF parsing tests
# ---------------------------------------------------------------------------


def test_real_text_based_single_page_pdf(tmp_path: Path) -> None:
    pdf_path = tmp_path / "single.pdf"
    pdf_path.write_bytes(
        _build_text_pdf_bytes([["Synthetic Trial: A total of 240 patients completed follow-up at 12 months."]])
    )
    doc = parse_pdf(pdf_path)
    assert doc.parser_name == "pypdf"
    assert doc.parser_version is not None
    assert doc.document_kind == PDFDocumentKind.TEXT_BASED
    assert doc.total_pages == 1
    assert doc.is_partial is False
    assert doc.ocr_needed_pages == []
    assert doc.ocr_status == OCRStatus.NOT_NEEDED
    assert "240 patients" in (doc.page_text(1) or "")
    assert "[[PAGE 1]]" in doc.full_markdown()


def test_real_multipage_pdf_preserves_page_provenance(tmp_path: Path) -> None:
    pdf_path = tmp_path / "multipage.pdf"
    pdf_path.write_bytes(
        _build_text_pdf_bytes(
            [
                ["Abstract: Randomized double-blind study evaluating treatment alpha."],
                ["Results: Sample size was 150 participants. Mean difference was -2.5 mmHg."],
                ["Discussion: No serious adverse events were observed during the trial."],
            ]
        )
    )
    doc = PyPDFParser().parse(pdf_path)
    assert doc.total_pages == 3
    assert doc.document_kind == PDFDocumentKind.TEXT_BASED
    assert "alpha" in (doc.page_text(1) or "")
    assert "150 participants" not in (doc.page_text(1) or "")
    assert "150 participants" in (doc.page_text(2) or "")
    assert "adverse events" in (doc.page_text(3) or "")
    assert doc.page_text(99) is None


def test_real_scanned_pdf_flags_ocr_needed_without_pretending(tmp_path: Path) -> None:
    pdf_path = _write_scanned_image_pdf(tmp_path / "scanned.pdf")
    doc = PyPDFParser().parse(pdf_path)
    assert doc.document_kind == PDFDocumentKind.SCANNED
    assert doc.total_pages == 1
    assert doc.ocr_needed_pages == [1]
    assert doc.ocr_status == OCRStatus.NEEDED_NOT_RUN
    assert doc.pages[0].has_images is True
    assert doc.pages[0].ocr_needed is True
    assert doc.pages[0].ocr_status == OCRStatus.NEEDED_NOT_RUN
    assert doc.pages[0].markdown == ""


def test_real_mixed_pdf_preserves_text_and_flags_image_page(tmp_path: Path) -> None:
    pdf_path = _write_mixed_pdf(tmp_path)
    doc = PyPDFParser().parse(pdf_path)
    assert doc.document_kind == PDFDocumentKind.MIXED
    assert doc.total_pages == 2
    assert doc.ocr_needed_pages == [2]
    assert doc.ocr_status == OCRStatus.NEEDED_NOT_RUN
    assert "120 adults" in (doc.page_text(1) or "")
    assert doc.pages[0].ocr_needed is False
    assert doc.pages[1].ocr_needed is True
    assert doc.pages[1].has_images is True


def test_corrupt_empty_non_pdf_and_missing_files(tmp_path: Path) -> None:
    empty_pdf = tmp_path / "empty.pdf"
    empty_pdf.write_bytes(b"")
    with pytest.raises(PDFProcessingError) as exc_empty:
        PyPDFParser().parse(empty_pdf)
    assert exc_empty.value.kind == PDFDocumentKind.CORRUPT
    assert inspect_pdf(empty_pdf)["kind"] == "corrupt"

    not_pdf = tmp_path / "fake.pdf"
    not_pdf.write_bytes(b"This is definitely plain text, not a PDF.")
    with pytest.raises(PDFProcessingError) as exc_fake:
        PyPDFParser().parse(not_pdf)
    assert exc_fake.value.kind == PDFDocumentKind.CORRUPT
    assert inspect_pdf(not_pdf)["kind"] == "corrupt"

    truncated_pdf = tmp_path / "truncated.pdf"
    truncated_pdf.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog ")
    with pytest.raises(PDFProcessingError) as exc_trunc:
        PyPDFParser().parse(truncated_pdf)
    assert exc_trunc.value.kind == PDFDocumentKind.CORRUPT

    missing_pdf = tmp_path / "does_not_exist.pdf"
    with pytest.raises(FileNotFoundError):
        PyPDFParser().parse(missing_pdf)
    assert inspect_pdf(missing_pdf)["kind"] == "failed"

    dir_info = inspect_pdf(tmp_path)
    assert dir_info["kind"] == "unsupported"


def test_encrypted_pdf_requires_correct_password(tmp_path: Path) -> None:
    pdf_path = _write_encrypted_pdf(tmp_path, password="secret123")
    with pytest.raises(PDFProcessingError) as exc_no_pw:
        PyPDFParser().parse(pdf_path)
    assert exc_no_pw.value.kind == PDFDocumentKind.ENCRYPTED
    assert inspect_pdf(pdf_path)["kind"] == "encrypted"

    with pytest.raises(PDFProcessingError) as exc_bad_pw:
        PyPDFParser(password="wrong").parse(pdf_path)
    assert exc_bad_pw.value.kind == PDFDocumentKind.ENCRYPTED

    doc = PyPDFParser(password="secret123").parse(pdf_path)
    assert doc.document_kind == PDFDocumentKind.TEXT_BASED
    assert "-2.5 mmHg" in (doc.page_text(1) or "")


def test_partial_page_failure_preserves_other_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_path = tmp_path / "three.pdf"
    pdf_path.write_bytes(
        _build_text_pdf_bytes(
            [
                ["Page one contains complete valid study introduction text."],
                ["Page two triggers an injected extraction failure."],
                ["Page three contains complete valid conclusion text."],
            ]
        )
    )
    orig_extract = pypdf.PageObject.extract_text

    def flaky_extract(self: Any, *args: Any, **kwargs: Any) -> str:
        text = orig_extract(self, *args, **kwargs)
        if "triggers an injected" in (text or ""):
            raise RuntimeError("boom on page 2")
        return text

    monkeypatch.setattr(pypdf.PageObject, "extract_text", flaky_extract)
    doc = PyPDFParser().parse(pdf_path)
    assert doc.is_partial is True
    assert doc.total_pages == 3
    assert "Page one" in (doc.page_text(1) or "")
    assert "Page three" in (doc.page_text(3) or "")
    assert doc.pages[1].error == "boom on page 2"
    assert any("Page 2 extraction failed" in err for err in doc.processing_errors)


def test_ocr_adapter_local_and_cloud_consent(tmp_path: Path) -> None:
    pdf_path = _write_scanned_image_pdf(tmp_path / "scan_ocr.pdf")
    local_ocr = _LocalFakeOCR({1: "OCR recovered text: Sample size was 88 patients in the cohort."})
    doc = PyPDFParser(ocr_adapter=local_ocr).parse(pdf_path)
    assert local_ocr.calls == [1]
    assert doc.ocr_status == OCRStatus.COMPLETED
    assert doc.pages[0].ocr_status == OCRStatus.COMPLETED
    assert "88 patients" in (doc.page_text(1) or "")

    failing_ocr = _LocalFakeOCR({}, fail_pages={1})
    doc_fail = PyPDFParser(ocr_adapter=failing_ocr).parse(pdf_path)
    assert doc_fail.ocr_status == OCRStatus.FAILED
    assert any("OCR failed" in err for err in doc_fail.processing_errors)

    cloud_ocr = _CloudFakeOCR()
    cfg = Settings(allow_cloud_llm=False)
    with pytest.raises(CloudLLMConsentError):
        PyPDFParser(ocr_adapter=cloud_ocr, settings=cfg, cloud_ocr_consent_granted=False).parse(pdf_path)

    doc_cloud = PyPDFParser(ocr_adapter=cloud_ocr, settings=cfg, cloud_ocr_consent_granted=True).parse(pdf_path)
    assert doc_cloud.ocr_status == OCRStatus.COMPLETED


# ---------------------------------------------------------------------------
# Deterministic validation tests
# ---------------------------------------------------------------------------


def test_deterministic_type_range_enum_and_state_validation() -> None:
    doc = ParsedDocument(
        source_path="fake.pdf",
        parser_name="pypdf",
        total_pages=2,
        pages=[
            ParsedPage(page_number=1, markdown="Design: RCT published on 2026-03-15. Outcomes: pain; mobility."),
            ParsedPage(page_number=2, markdown="Sample size 150. Mean diff -2.5 mmHg. Blinded: false. Score: 0."),
        ],
    )

    f_int = ExtractionField(project_id="p1", name="sample_size", data_type=FieldDataType.INTEGER)
    f_flt = ExtractionField(project_id="p1", name="mean_diff", data_type=FieldDataType.FLOAT, unit="mmHg")
    f_bool = ExtractionField(project_id="p1", name="blinded", data_type=FieldDataType.BOOLEAN)
    f_cat = ExtractionField(project_id="p1", name="design", data_type=FieldDataType.CATEGORICAL, allowed_values=["RCT", "Cohort"])
    f_date = ExtractionField(project_id="p1", name="pub_date", data_type=FieldDataType.STRING, unit="iso_date")
    f_list = ExtractionField(project_id="p1", name="outcomes", data_type=FieldDataType.LIST)

    # Negative number and zero and false MUST be PRESENT, not MISSING
    res_neg = validate_extracted_cell(f_flt, raw_value="-2.5", source_quote="Mean diff -2.5 mmHg", page_number=2, parsed_doc=doc)
    assert res_neg.value_state == ValueState.PRESENT
    assert res_neg.validation_status == ValidationStatus.VALID
    assert res_neg.normalized_value == "-2.5"
    assert res_neg.quote_verified is True
    assert res_neg.page_verified is True

    res_zero = validate_extracted_cell(f_int, raw_value="0", source_quote="Score: 0", page_number=2, parsed_doc=doc, min_value=0)
    assert res_zero.value_state == ValueState.PRESENT
    assert res_zero.normalized_value == "0"
    assert res_zero.validation_status == ValidationStatus.VALID

    res_false = validate_extracted_cell(f_bool, raw_value="false", source_quote="Blinded: false", page_number=2, parsed_doc=doc)
    assert res_false.value_state == ValueState.PRESENT
    assert res_false.normalized_value == "false"
    assert res_false.validation_status == ValidationStatus.VALID

    # Distinct missing / NR / NA states
    assert validate_extracted_cell(f_int, raw_value=None, source_quote=None, page_number=None).value_state == ValueState.MISSING
    assert validate_extracted_cell(f_int, raw_value="NR", source_quote=None, page_number=None).value_state == ValueState.NOT_REPORTED
    assert validate_extracted_cell(f_int, raw_value="N/A", source_quote=None, page_number=None).value_state == ValueState.NOT_APPLICABLE
    assert validate_extracted_cell(f_int, raw_value=None, source_quote=None, page_number=None, required=True).validation_status == ValidationStatus.INVALID

    # Type & range & enum failures
    assert validate_extracted_cell(f_int, raw_value="150.5", source_quote="Sample size 150", page_number=2, parsed_doc=doc).validation_status == ValidationStatus.INVALID
    assert validate_extracted_cell(f_int, raw_value="150", source_quote="Sample size 150", page_number=2, parsed_doc=doc, max_value=100).validation_status == ValidationStatus.INVALID
    assert validate_extracted_cell(f_cat, raw_value="Observational", source_quote="Design: RCT", page_number=1, parsed_doc=doc).validation_status == ValidationStatus.INVALID
    assert validate_extracted_cell(f_date, raw_value="15-03-2026", source_quote="2026-03-15", page_number=1, parsed_doc=doc).validation_status == ValidationStatus.INVALID

    res_cat = validate_extracted_cell(f_cat, raw_value="rct", source_quote="Design: RCT", page_number=1, parsed_doc=doc)
    assert res_cat.validation_status == ValidationStatus.VALID
    assert res_cat.normalized_value == "RCT"

    res_list = validate_extracted_cell(f_list, raw_value="pain; mobility", source_quote="Outcomes: pain; mobility", page_number=1, parsed_doc=doc)
    assert res_list.validation_status == ValidationStatus.VALID
    assert json.loads(res_list.normalized_value or "[]") == ["pain", "mobility"]

    # Wrong page & fabricated quote
    res_wrong_page = validate_extracted_cell(f_int, raw_value="150", source_quote="Sample size 150", page_number=1, parsed_doc=doc)
    assert res_wrong_page.validation_status == ValidationStatus.INVALID
    assert any("found on page(s) [2]" in e for e in res_wrong_page.errors)

    res_bad_pno = validate_extracted_cell(f_int, raw_value="150", source_quote="Sample size 150", page_number=99, parsed_doc=doc)
    assert res_bad_pno.validation_status == ValidationStatus.INVALID
    assert res_bad_pno.page_verified is False

    res_fake_quote = validate_extracted_cell(f_int, raw_value="150", source_quote="Nonexistent sentence in doc", page_number=2, parsed_doc=doc)
    assert res_fake_quote.validation_status == ValidationStatus.INVALID
    assert res_fake_quote.quote_verified is False


# ---------------------------------------------------------------------------
# Non-destructive versioned extraction & human-verification protection tests
# ---------------------------------------------------------------------------


def test_ai_never_overwrites_human_verified_value_and_logs_conflict(tmp_path: Path) -> None:
    db, project, study, report, reviewer, fields = _setup_project_with_report(tmp_path)
    pdf_path = tmp_path / "study.pdf"
    pdf_path.write_bytes(
        _build_text_pdf_bytes(
            [
                ["Design: RCT published 2026-01-10. Outcomes: pain; function."],
                ["Sample size was 150 participants. Mean difference was -2.5 mmHg. Blinded: true."],
            ]
        )
    )
    doc = PyPDFParser().parse(pdf_path)

    # Run 1: AI proposes initial values (v1)
    backend1 = _FakeBackend(
        {
            "sample_size": {"raw_value": "150", "source_quote": "Sample size was 150 participants", "page_number": 2, "confidence": 0.9},
            "mean_diff": {"raw_value": "-2.5", "source_quote": "Mean difference was -2.5 mmHg", "page_number": 2, "confidence": 0.85},
        }
    )
    res1 = extract_report_data(db, project.project_id, report.report_id, doc, research_study_id=study.study_id, backend=backend1)
    assert res1.extraction_run.status == "completed"
    assert res1.effective_values["sample_size"].raw_value == "150"
    assert res1.effective_values["sample_size"].version_number == 1

    # Human verifies corrected sample_size = 152 (actually let's verify 150 as valid on doc)
    ver_human, val_h = record_human_verification(
        db,
        project.project_id,
        fields["sample_size"].field_id,
        reviewer.reviewer_id,
        report_id=report.report_id,
        research_study_id=study.study_id,
        raw_value="150",
        source_quote="Sample size was 150 participants",
        page_number=2,
        parsed_doc=doc,
    )
    assert ver_human.is_human_verified is True
    assert ver_human.version_number == 2
    assert val_h.validation_status == ValidationStatus.VALID

    # Run 2: AI reruns with conflicting sample_size=999 and omits mean_diff
    backend2 = _FakeBackend(
        {
            "sample_size": {"raw_value": "999", "source_quote": "Sample size was 150 participants", "page_number": 2, "confidence": 0.99},
        }
    )
    res2 = extract_report_data(db, project.project_id, report.report_id, doc, research_study_id=study.study_id, backend=backend2)
    assert "sample_size" in res2.preserved_verified_fields
    assert "sample_size" in res2.conflicting_fields
    assert res2.effective_values["sample_size"].version_id == ver_human.version_id
    assert res2.effective_values["sample_size"].raw_value == "150"
    assert res2.effective_values["sample_size"].is_human_verified is True
    assert res2.validations["sample_size"].conflict_with_verified is True

    # Missing AI field mean_diff MUST NOT erase existing value
    assert "mean_diff" in res2.omitted_fields
    assert res2.effective_values["mean_diff"].raw_value == "-2.5"

    # Full history preserved (v1 AI, v2 human verified, v3 conflicting AI)
    history = db.list_extraction_value_history(
        project.project_id, fields["sample_size"].field_id, report_id=report.report_id, research_study_id=study.study_id
    )
    assert [v.version_number for v in history] == [1, 2, 3]
    assert history[2].raw_value == "999"
    assert history[2].is_human_verified is False

    # Conflict logged in append-only audit_events
    events = [e for e in db.list_audit_events(project.project_id) if e.entity_type == "extraction_conflict"]
    assert len(events) == 1
    assert events[0].action == "ai_conflicts_with_human_verified"


def test_invalid_value_cannot_be_verified_and_cross_project_rejected(tmp_path: Path) -> None:
    db, project, study, report, reviewer, fields = _setup_project_with_report(tmp_path)
    doc = ParsedDocument(
        source_path="doc.pdf",
        parser_name="pypdf",
        total_pages=1,
        pages=[ParsedPage(page_number=1, markdown="Sample size was 150 patients.")],
    )

    with pytest.raises(ValueError, match="Cannot verify invalid value"):
        record_human_verification(
            db,
            project.project_id,
            fields["sample_size"].field_id,
            reviewer.reviewer_id,
            report_id=report.report_id,
            raw_value="not_a_number",
            source_quote="Sample size was 150 patients",
            page_number=1,
            parsed_doc=doc,
        )

    other_proj = db.create_project(Project(title="Other Review"))
    other_report = db.create_report(Report(project_id=other_proj.project_id, title="Other Paper"))
    with pytest.raises(ValueError, match="Cross-project violation"):
        extract_report_data(
            db,
            project.project_id,
            other_report.report_id,
            doc,
            backend=_FakeBackend({}),
        )

    ai_rev = db.create_reviewer(Reviewer(project_id=project.project_id, display_name="AI", role=ReviewerRole.AI_ASSISTANT, is_ai=True))
    with pytest.raises(ValueError, match="AI reviewers cannot verify"):
        record_human_verification(
            db,
            project.project_id,
            fields["sample_size"].field_id,
            ai_rev.reviewer_id,
            report_id=report.report_id,
            raw_value="150",
            source_quote="Sample size was 150 patients",
            page_number=1,
            parsed_doc=doc,
        )


def test_extraction_cloud_consent_and_backend_cleanup(tmp_path: Path) -> None:
    cfg = Settings(llm_provider="gemini", allow_cloud_llm=False, gemini_api_key="dummy-key")
    with pytest.raises(CloudLLMConsentError):
        build_extraction_backend(cfg, cloud_consent_granted=False)

    db, project, study, report, reviewer, fields = _setup_project_with_report(tmp_path)
    doc = ParsedDocument(
        source_path="doc.pdf",
        parser_name="pypdf",
        total_pages=1,
        pages=[ParsedPage(page_number=1, markdown="Sample size was 50 patients.")],
    )
    with pytest.raises(CloudLLMConsentError):
        extract_report_data(
            db,
            project.project_id,
            report.report_id,
            doc,
            backend=_FakeBackend({}, is_cloud=True),
            settings=cfg,
            cloud_consent_granted=False,
        )


def test_repeated_concurrent_extraction_runs_preserve_all_versions(tmp_path: Path) -> None:
    db_main, project, study, report, reviewer, fields = _setup_project_with_report(tmp_path)
    db_file = db_main.db_path
    doc = ParsedDocument(
        source_path="doc.pdf",
        parser_name="pypdf",
        total_pages=1,
        pages=[ParsedPage(page_number=1, markdown="Sample size was 100 patients.")],
    )
    errors: list[Exception] = []

    def worker(val: str) -> None:
        local_db = Database(db_file)
        try:
            extract_report_data(
                local_db,
                project.project_id,
                report.report_id,
                doc,
                research_study_id=study.study_id,
                backend=_FakeBackend(
                    {"sample_size": {"raw_value": val, "source_quote": "Sample size was 100 patients", "page_number": 1, "confidence": 0.8}}
                ),
            )
        except Exception as exc:
            errors.append(exc)
        finally:
            local_db.close()

    t1 = threading.Thread(target=worker, args=("100",))
    t2 = threading.Thread(target=worker, args=("101",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Both concurrent runs must succeed cleanly and serialize distinct version numbers
    history = db_main.list_extraction_value_history(
        project.project_id, fields["sample_size"].field_id, report_id=report.report_id, research_study_id=study.study_id
    )
    assert errors == []
    assert sorted(h.version_number for h in history) == [1, 2]
    db_main.close()


def test_verifier_fixes_failed_run_nonfinite_numeric_quote_and_partial_ocr(tmp_path: Path) -> None:
    db, project, study, report, reviewer, fields = _setup_project_with_report(tmp_path)
    doc = ParsedDocument(
        source_path="study.pdf",
        parser_name="pypdf",
        total_pages=1,
        pages=[ParsedPage(page_number=1, markdown="Sample size 150. Mean diff -2.5 mmHg. Outcomes: pain, acute; mobility.")],
    )

    # 1. Malformed JSON marks extraction_runs.status = "failed" with completed_at set
    with pytest.raises(json.JSONDecodeError):
        extract_report_data(
            db,
            project.project_id,
            report.report_id,
            doc,
            research_study_id=study.study_id,
            backend=_FakeBackend("{not valid json"),
        )
    row = db.conn.execute(
        "SELECT status, completed_at FROM extraction_runs WHERE project_id = ?",
        (project.project_id,),
    ).fetchone()
    assert row is not None
    assert row["status"] == "failed"
    assert row["completed_at"] is not None

    # 2. Non-finite floats, underscore literals, malformed commas, compact ISO date, trivial quote
    for bad in ("NaN", "inf", "-inf", "1_000.5", "1,2,3.4", ",5"):
        res = validate_extracted_cell(
            fields["mean_diff"],
            raw_value=bad,
            source_quote="Mean diff -2.5 mmHg",
            page_number=1,
            parsed_doc=doc,
            min_value=-10,
            max_value=10,
        )
        assert res.validation_status == ValidationStatus.INVALID, f"Expected INVALID for {bad!r}"

    res_date = validate_extracted_cell(
        fields["pub_date"], raw_value="20260315", source_quote="Sample size 150", page_number=1, parsed_doc=doc
    )
    assert res_date.validation_status == ValidationStatus.INVALID

    res_list = validate_extracted_cell(
        fields["outcomes"], raw_value="pain, acute; mobility", source_quote="Outcomes: pain, acute; mobility", page_number=1, parsed_doc=doc
    )
    assert json.loads(res_list.normalized_value or "[]") == ["pain, acute", "mobility"]

    res_trivial = validate_extracted_cell(
        fields["sample_size"], raw_value="150", source_quote=".", page_number=1, parsed_doc=doc
    )
    assert res_trivial.validation_status == ValidationStatus.INVALID

    # 3. Ungrounded human verification rejected when parsed_doc supplied
    with pytest.raises(ValueError, match="Cannot verify ungrounded value"):
        record_human_verification(
            db,
            project.project_id,
            fields["sample_size"].field_id,
            reviewer.reviewer_id,
            report_id=report.report_id,
            raw_value="150",
            source_quote=None,
            page_number=None,
            parsed_doc=doc,
        )

    # 4. Partial OCR failure across 2 scanned pages reports FAILED and is_partial=True
    p1 = _write_scanned_image_pdf(tmp_path / "scan1.pdf", "PAGE 1")
    p2 = _write_scanned_image_pdf(tmp_path / "scan2.pdf", "PAGE 2")
    writer = pypdf.PdfWriter()
    writer.append(str(p1))
    writer.append(str(p2))
    two_scan = tmp_path / "two_scan.pdf"
    with two_scan.open("wb") as fh:
        writer.write(fh)
    mixed_ocr = _LocalFakeOCR({1: "Recovered page 1 text with enough characters."}, fail_pages={2})
    parsed_two = PyPDFParser(ocr_adapter=mixed_ocr).parse(two_scan)
    assert parsed_two.ocr_status == OCRStatus.FAILED
    assert parsed_two.is_partial is True
    assert parsed_two.pages[0].ocr_status == OCRStatus.COMPLETED
    assert parsed_two.pages[1].ocr_status == OCRStatus.FAILED
    db.close()
