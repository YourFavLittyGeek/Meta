"""Regression tests: GUI renders for a real project, and dedup decisions reach screening + PRISMA."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    Criteria,
    Criterion,
    PICO,
    RawRecord,
    Report,
    Reviewer,
    ReviewerRole,
    ScreeningStage,
    ScreeningVerdict,
    SearchMethod,
    SearchRun,
    SourceDB,
    StudyStatus,
)
from meta_engine.core.services import create_project_with_protocol
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.pipeline.deduplicator import (
    confirm_duplicate_pair,
    deduplicate_project,
    find_duplicate_candidates,
    split_record_from_report,
)
from meta_engine.pipeline.screener import submit_human_screening_decision

APP = Path(__file__).resolve().parents[1] / "meta_engine" / "ui" / "app.py"
TITLES = {
    "a": ("Effect of drug X on mortality in adults", "10.1/a"),
    "b": ("Effect of drug X on mortality in adult", None),
    "c": ("Beta blockers and stroke outcomes trial", "10.1/c"),
}


def _seed(path: Path, *, dedup: bool = True):
    db = Database(path)
    project, _ = create_project_with_protocol(
        db,
        title="Flow",
        pico=PICO(population="adults", intervention="drug X"),
        criteria=Criteria(exclusion=[Criterion(code="E1", kind="exclude", description="Animal")]),
    )
    pid = project.project_id
    run = db.create_search_run(
        SearchRun(project_id=pid, source_db=SourceDB.PUBMED, method=SearchMethod.API, raw_hit_count=3)
    )
    raws = {
        k: RawRecord(run_id=run.run_id, project_id=pid, source_db=SourceDB.PUBMED, title=t, doi=d, authors=["Smith J"], year=2020)
        for k, (t, d) in TITLES.items()
    }
    db.insert_raw_records(list(raws.values()))
    if dedup:
        deduplicate_project(db, pid, auto_merge_fuzzy=False)
    rev = db.create_reviewer(Reviewer(project_id=pid, display_name="Me", role=ReviewerRole.REVIEWER_A))
    return db, pid, {k: r.raw_id for k, r in raws.items()}, rev.reviewer_id


def _study_of(db: Database, pid: str, raw_id: str) -> str:
    return next(e.canonical_study_id for e in db.list_dedup_log(pid) if e.raw_id == raw_id)


def _decide(db, pid, rev, study_id, verdict):
    submit_human_screening_decision(
        db, pid, rev, ScreeningStage.ABSTRACT, verdict, study_id=study_id,
        rule_code="E1" if verdict == ScreeningVerdict.EXCLUDE else None,
    )


def test_gui_renders_every_tab_for_an_existing_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db, *_ = _seed(tmp_path / "ui.db")
    db.close()
    monkeypatch.setenv("DB_PATH", str(tmp_path / "ui.db"))
    get_settings.cache_clear()
    try:
        at = AppTest.from_file(str(APP), default_timeout=30).run()
        assert not at.exception
        at.selectbox(key="proj_selector").select_index(1).run()
        assert not at.exception
        headers = " ".join(h.value for h in at.header)
        for name in ("PRISMA", "Backup", "Statistical Meta-Analysis"):
            assert name in headers
    finally:
        get_settings.cache_clear()


def test_confirming_duplicate_keeps_screening_and_prisma_consistent(tmp_path: Path) -> None:
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    for s in db.list_canonical_studies(pid):
        _decide(db, pid, rev, s.study_id, ScreeningVerdict.INCLUDE)
    confirm_duplicate_pair(db, pid, raw["a"], raw["b"])

    assert len(db.list_canonical_studies(pid)) == 2
    assert _study_of(db, pid, raw["a"]) == _study_of(db, pid, raw["b"])
    c = compute_prisma_counts(db, pid)
    assert c.reconciles, c.reconciliation_errors
    assert (c.identified_total, c.duplicates_removed, c.records_remaining_for_screening, c.screened) == (3, 1, 2, 2)

    confirm_duplicate_pair(db, pid, raw["a"], raw["b"])  # a double click is harmless
    assert compute_prisma_counts(db, pid).duplicates_removed == 1
    db.close()


@pytest.mark.parametrize("included", ["a", "b"])
def test_merge_never_drops_an_include_decision(tmp_path: Path, included: str) -> None:
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    other = "b" if included == "a" else "a"
    _decide(db, pid, rev, _study_of(db, pid, raw[included]), ScreeningVerdict.INCLUDE)
    _decide(db, pid, rev, _study_of(db, pid, raw[other]), ScreeningVerdict.EXCLUDE)
    confirm_duplicate_pair(db, pid, raw["a"], raw["b"])
    c = compute_prisma_counts(db, pid)
    assert (c.screened, c.excluded_abstract, c.selected_for_retrieval) == (1, 0, 1)
    db.close()


@pytest.mark.parametrize("split", ["a", "b"])
def test_split_restores_both_studies_and_can_be_merged_again(tmp_path: Path, split: str) -> None:
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    confirm_duplicate_pair(db, pid, raw["a"], raw["b"])
    split_record_from_report(db, pid, raw[split])

    assert len(db.list_canonical_studies(pid)) == 3
    c = compute_prisma_counts(db, pid)
    assert c.reconciles and c.duplicates_removed == 0
    assert find_duplicate_candidates(db, pid)[0].status == "rejected"

    confirm_duplicate_pair(db, pid, raw["a"], raw["b"])
    c = compute_prisma_counts(db, pid)
    assert c.reconciles and c.duplicates_removed == 1
    db.close()


def test_split_restores_the_screening_decision_of_the_merged_study(tmp_path: Path) -> None:
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    _decide(db, pid, rev, _study_of(db, pid, raw["a"]), ScreeningVerdict.INCLUDE)
    _decide(db, pid, rev, _study_of(db, pid, raw["b"]), ScreeningVerdict.EXCLUDE)
    confirm_duplicate_pair(db, pid, raw["a"], raw["b"])
    split_record_from_report(db, pid, raw["b"])
    restored = db.get_canonical_study(_study_of(db, pid, raw["b"]))
    assert restored is not None and restored.status == StudyStatus.EXCLUDED_ABSTRACT
    assert compute_prisma_counts(db, pid).excluded_abstract == 1
    db.close()


def test_pair_confirmed_before_dedup_is_honoured(tmp_path: Path) -> None:
    db, pid, raw, _ = _seed(tmp_path / "t.db", dedup=False)
    confirm_duplicate_pair(db, pid, raw["a"], raw["b"])
    deduplicate_project(db, pid, auto_merge_fuzzy=False)
    assert len(db.list_canonical_studies(pid)) == 2
    c = compute_prisma_counts(db, pid)
    assert c.reconciles and c.duplicates_removed == 1
    db.close()


def test_extracting_from_a_pdf_does_not_reset_prisma(tmp_path: Path) -> None:
    db, pid, _, rev = _seed(tmp_path / "t.db")
    _decide(db, pid, rev, db.list_canonical_studies(pid)[0].study_id, ScreeningVerdict.INCLUDE)
    before = compute_prisma_counts(db, pid)
    db.create_report(Report(project_id=pid, title="paper.pdf"))
    assert compute_prisma_counts(db, pid) == before
    db.close()
