"""Single-arm meta-analysis against R metafor, plus explicit-verification rules."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from meta_engine.analysis import (
    MetaAnalysisConfig,
    MetaAnalysisResult,
    StudyInput,
    export_analysis_bundle,
    render_forest_plot_svg,
    reproduce_analysis,
    run_meta_analysis,
)
from meta_engine.cli import main as cli_main
from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField, FieldDataType, Project, Report, Reviewer, ReviewerRole
from meta_engine.pipeline.extractor import record_human_verification

REF = json.loads((Path(__file__).parent / "reference" / "single_arm_metafor.json").read_text())


def _props(xi: list[int], ni: list[int], **extra) -> list[StudyInput]:
    return [
        StudyInput(study_id=f"s{i}", label=f"Study {i}", events=x, total=n, human_verified=True, **extra)
        for i, (x, n) in enumerate(zip(xi, ni))
    ]


def _assert_matches(pooled, ref, tol: float) -> None:
    assert pooled.estimate == pytest.approx(ref["est"], abs=tol)
    assert pooled.se == pytest.approx(ref["se"], abs=tol)
    assert pooled.heterogeneity.tau2 == pytest.approx(ref["tau2"], abs=tol)
    assert pooled.display_estimate == pytest.approx(ref["pred"], abs=tol)
    assert [pooled.display_ci_lower, pooled.display_ci_upper] == pytest.approx(ref["ci"], abs=tol)
    assert [pooled.display_pi_lower, pooled.display_pi_upper] == pytest.approx(ref["pi"], abs=tol)
    assert pooled.p_value is None


@pytest.mark.parametrize("dataset", ["heterogeneous", "homogeneous"])
@pytest.mark.parametrize(("key", "measure", "estimator"), [("glmm", "PLOGIT", "GLMM"), ("logit", "PLOGIT", "REML"), ("ft", "PFT", "REML")])
def test_proportions_match_metafor(dataset: str, key: str, measure: str, estimator: str) -> None:
    d = REF["proportions"][dataset]
    cfg = MetaAnalysisConfig(outcome_type="proportion", effect_measure=measure, estimator=estimator, zero_event_method="continuity_0.5")
    _assert_matches(run_meta_analysis(_props(d["xi"], d["ni"]), cfg).pooled_random, d[key], 1e-5)


def test_single_mean_matches_metafor() -> None:
    m = REF["mean"]
    studies = [
        StudyInput(study_id=str(i), label=str(i), mean=a, sd=b, n=c, human_verified=True)
        for i, (a, b, c) in enumerate(zip(m["mi"], m["sdi"], m["ni"]))
    ]
    res = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="single_mean", effect_measure="MEAN"))
    _assert_matches(res.pooled_random, m["reml"], 1e-5)


def test_glmm_is_the_default_and_keeps_zero_event_studies() -> None:
    d = REF["proportions"]["heterogeneous"]
    studies = _props(d["xi"], d["ni"])
    res = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="proportion", effect_measure="PLOGIT"))
    assert res.pooled_random.estimator.value == "GLMM" and res.k_included == 8
    zero = res.included_studies[0]
    assert (zero.display_estimate, zero.display_ci_lower) == (0.0, 0.0)
    assert zero.display_ci_upper == pytest.approx(1 - 0.025 ** (1 / 25), abs=1e-9)  # exact 0/25 upper limit
    assert res.publication_bias.performed is False

    iv = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="proportion", effect_measure="PLOGIT", estimator="REML"))
    assert iv.k_included == 7 and any("biases the pooled proportion" in w for w in iv.warnings)


def test_glmm_edge_cases_fail_clearly() -> None:
    cfg = MetaAnalysisConfig(outcome_type="proportion", effect_measure="PLOGIT")
    with pytest.raises(ValueError, match="every study reports 0%"):
        run_meta_analysis(_props([0, 0, 0], [10, 20, 30]), cfg)
    # Removing the only study with events leaves nothing to estimate: skip that entry, keep the analysis
    res = run_meta_analysis(_props([0, 0, 5], [10, 20, 30]), cfg)
    assert len(res.leave_one_out) == 2 and any("Leave-one-out" in w for w in res.warnings)
    with pytest.raises(ValidationError, match="GLMM"):
        MetaAnalysisConfig(outcome_type="binary", effect_measure="OR", estimator="GLMM")
    with pytest.raises(ValidationError, match="exceeds total"):
        StudyInput(study_id="x", label="x", events=11, total=10)


def test_single_arm_plot_export_and_reproduction(tmp_path: Path) -> None:
    d = REF["proportions"]["heterogeneous"]
    res = run_meta_analysis(_props(d["xi"], d["ni"]), MetaAnalysisConfig(outcome_type="proportion", effect_measure="PLOGIT"))
    svg = render_forest_plot_svg(res)
    assert "13.3% [6.7%, 24.9%]" in svg and "95% prediction interval" in svg
    assert "overall effect" not in svg and "favor treatment" not in svg
    assert all(Path(p).exists() for p in export_analysis_bundle(res, tmp_path).values())
    reloaded = MetaAnalysisResult.model_validate_json(res.model_dump_json())
    assert reproduce_analysis(reloaded).pooled_random == res.pooled_random


def test_cli_runs_a_prevalence_analysis(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db_path = tmp_path / "t.db"
    with Database(db_path) as db:
        pid = db.create_project(Project(title="Prevalence")).project_id
    d = REF["proportions"]["heterogeneous"]
    src = tmp_path / "in.json"
    src.write_text(json.dumps([s.model_dump() for s in _props(d["xi"], d["ni"])]))
    args = ["--db", str(db_path), "analyze", "run", "--project-id", pid, "--input", str(src), "--outcome-type", "proportion", "--measure", "PLOGIT"]
    assert cli_main(args) == 0
    assert '"GLMM"' in capsys.readouterr().out


def test_rows_are_unverified_unless_stated() -> None:
    row = {"study_id": "a", "label": "A", "events": 1, "total": 10}
    assert StudyInput.model_validate(row).human_verified is False
    with pytest.raises(ValueError, match="unverified"):
        run_meta_analysis([StudyInput.model_validate(row)], MetaAnalysisConfig(outcome_type="proportion", effect_measure="PLOGIT"))


def test_verification_needs_quote_and_page_even_without_the_pdf(tmp_path: Path) -> None:
    with Database(tmp_path / "t.db") as db:
        pid = db.create_project(Project(title="V")).project_id
        rep = db.create_report(Report(project_id=pid, title="P")).report_id
        fid = db.create_extraction_field(ExtractionField(project_id=pid, name="n", data_type=FieldDataType.INTEGER)).field_id
        rev = db.create_reviewer(Reviewer(project_id=pid, display_name="Me", role=ReviewerRole.REVIEWER_A)).reviewer_id

        def verify(value: str, quote: str | None, page: int | None):
            return record_human_verification(db, pid, fid, rev, report_id=rep, raw_value=value, source_quote=quote, page_number=page)

        for quote, page in ((None, None), ("n = 120", None), (None, 3), ("  ", 3)):
            with pytest.raises(ValueError, match="source_quote and a page_number"):
                verify("120", quote, page)
        assert verify("120", "n = 120", 3)[0].is_human_verified
        assert verify("not reported", None, None)[0].is_human_verified
