"""Full-text retrieval and decisions, stored PDFs, prevalence questions, and analysis from verified values."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from meta_engine.analysis.dataset import build_study_inputs, create_outcome_fields, guess_field_map
from meta_engine.analysis.models import OutcomeType
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.cli import main
from meta_engine.connectors.query_builder import build_all_queries
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import PICO, RetrievalStatus, ScreeningStage, ScreeningVerdict
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.export.tabular import build_analysis_dataframe
from meta_engine.pipeline.deduplicator import confirm_duplicate_pair, find_duplicate_candidates
from meta_engine.pipeline.extractor import record_human_verification
from meta_engine.pipeline.fulltext import (
    add_standalone_pdf,
    add_study_pdf,
    decide,
    list_fulltext_items,
    record_retrieval,
    resolve_pdf_path,
)
from meta_engine.pipeline.pdf_parser import parse_pdf
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase9_review_flow import APP, _seed, _study_of

FULL, ABSTRACT = ScreeningStage.FULLTEXT, ScreeningStage.ABSTRACT
INC, EXC = ScreeningVerdict.INCLUDE, ScreeningVerdict.EXCLUDE


def _pdf(events: int = 12, total: int = 100) -> bytes:
    return _build_text_pdf_bytes([["Methods."], [f"Hypertension was present in {events} of {total} adults."]])


def _screened(path: Path):
    db, pid, raw, rev = _seed(path)
    studies = {k: _study_of(db, pid, r) for k, r in raw.items()}
    for sid in set(studies.values()):
        decide(db, pid, rev, ABSTRACT, INC, sid)
    return db, pid, studies, rev


def _verify(db, pid, rev, report, outcome, values):
    fields = {f.name: f.field_id for f in db.list_extraction_fields(pid)}
    doc = parse_pdf(resolve_pdf_path(db, report))
    for label, value in values.items():
        record_human_verification(
            db, pid, fields[f"{outcome}: {label}"], rev, report_id=report.report_id, raw_value=str(value),
            source_quote=doc.page_text(2).strip(), page_number=2, parsed_doc=doc,
        )


def test_retrieval_is_reported_in_prisma(tmp_path: Path) -> None:
    db, pid, s, rev = _screened(tmp_path / "t.db")
    counts = compute_prisma_counts(db, pid)
    assert (counts.reports_retrieved, counts.reports_not_retrieved) == (0, 0)
    assert not counts.is_complete

    with pytest.raises(ValueError, match="before deciding"):
        decide(db, pid, rev, FULL, INC, s["a"])
    with pytest.raises(ValueError, match="reason"):
        record_retrieval(db, pid, s["b"], RetrievalStatus.NOT_RETRIEVED)
    record_retrieval(db, pid, s["b"], RetrievalStatus.NOT_RETRIEVED, reason="No library access")
    record_retrieval(db, pid, s["c"], RetrievalStatus.RETRIEVED)
    add_study_pdf(db, pid, s["a"], _pdf())
    decide(db, pid, rev, FULL, INC, s["a"])
    decide(db, pid, rev, FULL, EXC, s["c"], rule_code="E1")

    counts = compute_prisma_counts(db, pid)
    assert (counts.reports_retrieved, counts.reports_not_retrieved) == (2, 1)
    assert (counts.fulltext_assessed, counts.included_final) == (2, 1)
    with pytest.raises(ValueError, match="already has a full-text decision"):
        record_retrieval(db, pid, s["a"], RetrievalStatus.NOT_RETRIEVED, reason="x")


def test_decision_can_be_corrected(tmp_path: Path) -> None:
    db, pid, s, rev = _screened(tmp_path / "t.db")
    add_study_pdf(db, pid, s["a"], _pdf())
    decide(db, pid, rev, FULL, EXC, s["a"], rule_code="E1")
    decide(db, pid, rev, FULL, INC, s["a"])
    counts = compute_prisma_counts(db, pid)
    assert (counts.fulltext_assessed, counts.included_final) == (1, 1)


def test_pdf_is_stored_beside_the_database(tmp_path: Path) -> None:
    db, pid, s, _ = _screened(tmp_path / "t.db")
    with pytest.raises(ValueError, match="could not be read"):
        add_study_pdf(db, pid, s["a"], b"not a pdf")
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and p.suffix == ".pdf"]
    report = add_study_pdf(db, pid, s["a"], _pdf())
    assert not Path(report.pdf_path).is_absolute()
    assert resolve_pdf_path(db, report).read_bytes() == _pdf()

    before = len(db.list_reports(pid))
    with pytest.raises(ValueError):
        add_standalone_pdf(db, pid, "Bad", b"nope")
    assert len(db.list_reports(pid)) == before


def test_merge_keeps_the_paper_that_has_the_pdf(tmp_path: Path) -> None:
    db, pid, s, _ = _screened(tmp_path / "t.db")
    add_study_pdf(db, pid, s["b"], _pdf())
    [pair] = find_duplicate_candidates(db, pid)
    confirm_duplicate_pair(db, pid, pair.record_a_id, pair.record_b_id)
    kept = [i for i in list_fulltext_items(db, pid) if i.report and i.report.pdf_path]
    assert len(kept) == 1
    assert compute_prisma_counts(db, pid).reports_retrieved == 1


def test_dataset_comes_from_verified_values(tmp_path: Path) -> None:
    db, pid, s, rev = _screened(tmp_path / "t.db")
    create_outcome_fields(db, pid, "HTN", OutcomeType.PROPORTION)
    assert create_outcome_fields(db, pid, "HTN", OutcomeType.PROPORTION) == []
    reports = {}
    for key, events in (("a", 12), ("b", 20), ("c", 30)):
        reports[key] = add_study_pdf(db, pid, s[key], _pdf(events))
        decide(db, pid, rev, FULL, INC, s[key])
    _verify(db, pid, rev, reports["a"], "HTN", {"Events": 12, "Total": 100})
    _verify(db, pid, rev, reports["b"], "HTN", {"Events": 20})
    loose = add_standalone_pdf(db, pid, "Loose paper", _pdf(5))
    _verify(db, pid, rev, loose, "HTN", {"Events": 5, "Total": 100})

    fmap = guess_field_map(db.list_extraction_fields(pid), "htn", OutcomeType.PROPORTION)
    build = build_study_inputs(db, pid, "HTN", OutcomeType.PROPORTION, fmap)
    rows = {r.study_id: r for r in build.studies}
    assert set(rows) == {s["a"], s["b"], s["c"]}
    assert (rows[s["a"]].events, rows[s["a"]].total, rows[s["a"]].human_verified) == (12, 100, True)
    assert len(rows[s["a"]].extraction_version_ids) == 2
    assert not rows[s["c"]].human_verified
    assert len({r.label for r in build.studies}) == 3
    assert any("no value for Total" in i for i in build.issues)
    both = build_study_inputs(db, pid, "HTN", OutcomeType.PROPORTION, fmap, include_standalone=True)
    assert len(both.studies) == 4
    with pytest.raises(ValueError, match="Total"):
        build_study_inputs(db, pid, "HTN", OutcomeType.PROPORTION, {"events": fmap["events"]})

    assert "12" in build_analysis_dataframe(db, pid).to_csv()


def test_prevalence_question_searches_condition_and_population_only() -> None:
    pico = PICO(framework="cocopop", condition="hypertension", context="Egypt", population="adults")
    text = str(build_all_queries(pico))
    assert "hypertension" in text and "adults" in text and "Egypt" not in text
    assert PICO.model_validate({"population": "x"}).framework == "pico"


def test_cli_runs_from_search_to_analysis(tmp_path: Path, monkeypatch, capsys) -> None:
    path = tmp_path / "t.db"
    db, pid, s, rev = _screened(path)
    create_outcome_fields(db, pid, "HTN", OutcomeType.PROPORTION)
    (tmp_path / "p.pdf").write_bytes(_pdf())
    monkeypatch.setenv("DB_PATH", str(path))
    get_settings.cache_clear()
    try:
        for key, events in (("a", 12), ("c", 30)):
            (tmp_path / "p.pdf").write_bytes(_pdf(events))
            assert main(["screen", "fulltext", "--project-id", pid, "--study-id", s[key], "--file", str(tmp_path / "p.pdf")]) == 0
            decide(db, pid, rev, FULL, INC, s[key])
            report = next(i.report for i in list_fulltext_items(db, pid) if i.study.study_id == s[key])
            _verify(db, pid, rev, report, "HTN", {"Events": events, "Total": 100})
        assert main(["screen", "fulltext", "--project-id", pid, "--study-id", s["b"], "--not-retrieved", "No access"]) == 0
        capsys.readouterr()
        code = main([
            "analyze", "run", "--project-id", pid, "--from-extraction", "--outcome-name", "HTN",
            "--outcome-type", "proportion", "--measure", "PLOGIT", "--out-dir", str(tmp_path / "out"),
        ])
        assert code == 0, capsys.readouterr()
        assert (tmp_path / "out").exists()
    finally:
        get_settings.cache_clear()


def test_gui_decides_verifies_and_analyses(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "ui.db"
    db, pid, s, rev = _screened(path)
    create_outcome_fields(db, pid, "Primary Outcome", OutcomeType.PROPORTION)
    for key, events in (("a", 12), ("c", 30)):
        report = add_study_pdf(db, pid, s[key], _pdf(events))
        decide(db, pid, rev, FULL, INC, s[key])
        _verify(db, pid, rev, report, "Primary Outcome", {"Events": events, "Total": 100})
    add_study_pdf(db, pid, s["b"], _pdf(20))
    monkeypatch.setenv("DB_PATH", str(path))
    get_settings.cache_clear()
    try:
        at = AppTest.from_file(str(APP), default_timeout=60).run()
        at.selectbox(key="proj_selector").select_index(1).run()
        assert not at.exception

        at.selectbox(key="ft_study").set_value(s["b"]).run()
        at.button(key="ft_decide").click().run()
        assert not at.exception
        assert compute_prisma_counts(db, pid).included_final == 3

        report_b = next(i.report for i in list_fulltext_items(db, pid) if i.study.study_id == s["b"])
        fields = {f.name: f.field_id for f in db.list_extraction_fields(pid)}
        at.selectbox(key="ext_paper").set_value(report_b.report_id).run()
        for name, value in (("Primary Outcome: Events", "20"), ("Primary Outcome: Total", "100")):
            fid = fields[name]
            at.selectbox(key="ext_field").set_value(fid).run()
            key = f"{report_b.report_id}_{fid}_new"
            at.text_input(key=f"v_{key}").set_value(value)
            at.text_area(key=f"q_{key}").set_value("present in 20 of 100 adults")
            at.number_input(key=f"p_{key}").set_value(2)
            at.button(key="ext_verify").click().run()
            assert not at.exception
            assert not at.error, [e.value for e in at.error]
            assert db.get_effective_extraction_value(pid, fid, report_id=report_b.report_id).is_human_verified

        at.selectbox(key="ma_type").set_value("proportion").run()
        assert not at.exception
        next(b for b in at.button if b.label == "Run Meta-Analysis").click().run()
        assert not at.exception
        assert not at.error, [e.value for e in at.error]
        [run] = list_analysis_history(db, pid)
        assert run.k_included == 3
    finally:
        get_settings.cache_clear()
