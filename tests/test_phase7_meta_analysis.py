"""Phase 7 tests: Statistical meta-analysis engine, textbook validation, plots, exports, provenance, and CLI.

NOTE: `Rscript` / R `metafor` is NOT installed in this VM environment, so numerical
validation checks against independent closed-form analytical / textbook calculations
(exact inverse-variance FE, DL, and REML profile likelihood maximization) with
tolerance <= 1e-5. We do NOT claim live R execution in this environment.
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from meta_engine import cli
from meta_engine.analysis import (
    EffectMeasure,
    Estimator,
    MetaAnalysisConfig,
    OutcomeType,
    StudyInput,
    ZeroEventMethod,
    compute_study_effect,
    export_analysis_bundle,
    list_analysis_history,
    render_forest_plot_svg,
    render_funnel_plot_svg,
    reproduce_analysis,
    run_meta_analysis,
    save_analysis_result,
)
from meta_engine.core.db import Database
from meta_engine.core.models import Project


def _binary_dataset_5() -> list[StudyInput]:
    """Deterministic 5-trial binary dataset with moderate heterogeneity."""
    return [
        StudyInput(study_id="s1", human_verified=True, label="Trial A (2020)", events_treat=10, total_treat=100, events_ctrl=20, total_ctrl=100, subgroup="HighDose", risk_of_bias="low"),
        StudyInput(study_id="s2", human_verified=True, label="Trial B (2021)", events_treat=15, total_treat=120, events_ctrl=25, total_ctrl=120, subgroup="HighDose", risk_of_bias="low"),
        StudyInput(study_id="s3", human_verified=True, label="Trial C (2022)", events_treat=8, total_treat=80, events_ctrl=22, total_ctrl=80, subgroup="LowDose", risk_of_bias="high"),
        StudyInput(study_id="s4", human_verified=True, label="Trial D (2023)", events_treat=30, total_treat=150, events_ctrl=32, total_ctrl=150, subgroup="LowDose", risk_of_bias="low"),
        StudyInput(study_id="s5", human_verified=True, label="Trial E (2024)", events_treat=12, total_treat=90, events_ctrl=28, total_ctrl=90, subgroup="HighDose", risk_of_bias="low"),
    ]


def _continuous_dataset_4() -> list[StudyInput]:
    return [
        StudyInput(study_id="c1", human_verified=True, label="Cont 1", mean_treat=10.2, sd_treat=2.1, n_treat=40, mean_ctrl=12.5, sd_ctrl=2.4, n_ctrl=40),
        StudyInput(study_id="c2", human_verified=True, label="Cont 2", mean_treat=9.8, sd_treat=1.9, n_treat=55, mean_ctrl=11.0, sd_ctrl=2.2, n_ctrl=50),
        StudyInput(study_id="c3", human_verified=True, label="Cont 3", mean_treat=11.0, sd_treat=2.5, n_treat=30, mean_ctrl=14.1, sd_ctrl=2.8, n_ctrl=30),
        StudyInput(study_id="c4", human_verified=True, label="Cont 4", mean_treat=10.5, sd_treat=2.0, n_treat=60, mean_ctrl=11.8, sd_ctrl=2.1, n_ctrl=60),
    ]


def test_input_validation_rejects_impossible_and_nonfinite_values() -> None:
    with pytest.raises(ValueError, match="exceeds total_treat"):
        StudyInput(study_id="bad1", label="Bad", events_treat=11, total_treat=10, events_ctrl=1, total_ctrl=10)
    with pytest.raises(ValueError):
        StudyInput(study_id="bad2", label="Bad", mean_treat=1.0, sd_treat=-0.5, n_treat=10, mean_ctrl=1.0, sd_ctrl=1.0, n_ctrl=10)
    with pytest.raises(ValueError, match="finite"):
        StudyInput(study_id="bad3", label="Bad", mean_treat=float("nan"), sd_treat=1.0, n_treat=10, mean_ctrl=1.0, sd_ctrl=1.0, n_ctrl=10)
    with pytest.raises(ValueError, match="strictly less"):
        StudyInput(study_id="bad4", label="Bad", hr=1.5, ci_lower_hr=2.0, ci_upper_hr=1.0)
    with pytest.raises(ValueError, match="incompatible"):
        run_meta_analysis(
            _binary_dataset_5(),
            MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.MD),
        )


def test_binary_or_rr_rd_and_independent_fe_dl_reml_validation() -> None:
    studies = _binary_dataset_5()
    res = run_meta_analysis(
        studies,
        MetaAnalysisConfig(
            outcome_name="Mortality",
            outcome_type=OutcomeType.BINARY,
            effect_measure=EffectMeasure.OR,
            estimator=Estimator.DL,
        ),
    )
    assert res.k_included == 5

    # Independent closed-form verification of log(OR), FE, Q, DL tau2, I2, H2
    yi = np.array([math.log((s.events_treat * (s.total_ctrl - s.events_ctrl)) / ((s.total_treat - s.events_treat) * s.events_ctrl)) for s in studies])  # type: ignore[operator]
    vi = np.array([1/s.events_treat + 1/(s.total_treat-s.events_treat) + 1/s.events_ctrl + 1/(s.total_ctrl-s.events_ctrl) for s in studies])  # type: ignore[operator]
    w_fe = 1.0 / vi
    mu_fe = float(np.sum(w_fe * yi) / np.sum(w_fe))
    se_fe = math.sqrt(1.0 / float(np.sum(w_fe)))
    q = float(np.sum(w_fe * (yi - mu_fe) ** 2))
    c_val = float(np.sum(w_fe) - np.sum(w_fe ** 2) / np.sum(w_fe))
    tau2_dl = max(0.0, (q - 4.0) / c_val)
    w_re = 1.0 / (vi + tau2_dl)
    mu_re = float(np.sum(w_re * yi) / np.sum(w_re))
    se_re = math.sqrt(1.0 / float(np.sum(w_re)))
    i2 = max(0.0, (q - 4.0) / q * 100.0)
    h2 = max(1.0, q / 4.0)

    assert abs(res.pooled_fixed.estimate - mu_fe) <= 1e-6
    assert abs(res.pooled_fixed.se - se_fe) <= 1e-6
    assert abs(res.pooled_fixed.display_estimate - math.exp(mu_fe)) <= 1e-6
    assert abs(res.pooled_random.heterogeneity.q - q) <= 1e-6
    assert abs(res.pooled_random.heterogeneity.tau2 - tau2_dl) <= 1e-6
    assert abs(res.pooled_random.heterogeneity.i2 - i2) <= 1e-5
    assert abs(res.pooled_random.heterogeneity.h2 - h2) <= 1e-6
    assert abs(res.pooled_random.estimate - mu_re) <= 1e-6
    assert abs(res.pooled_random.se - se_re) <= 1e-6

    # Verify REML optimality condition (first derivative of l_R at tau2_reml is ~0 if tau2 > 0)
    res_reml = run_meta_analysis(
        studies,
        MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.OR, estimator=Estimator.REML),
    )
    t_reml = res_reml.pooled_random.heterogeneity.tau2
    if t_reml > 1e-6:
        w = 1.0 / (vi + t_reml)
        mu = float(np.sum(w * yi) / np.sum(w))
        # Exact REML score equation: sum(w^2*(yi-mu)^2) - sum(w) + sum(w^2)/sum(w) == 0
        score = float(np.sum((w ** 2) * ((yi - mu) ** 2)) - np.sum(w) + np.sum(w ** 2) / np.sum(w))
        assert abs(score) <= 1e-4

    # RR and RD also compute cleanly
    res_rr = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RR))
    res_rd = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RD))
    assert res_rr.pooled_random.on_log_scale is True
    assert res_rd.pooled_random.on_log_scale is False
    assert res_rd.pooled_random.display_estimate < 0.0


def test_zero_event_handling_explicit_only() -> None:
    zero_study = StudyInput(study_id="z1", label="Zero Trial", events_treat=0, total_treat=50, events_ctrl=5, total_ctrl=50)
    dbl_zero = StudyInput(study_id="z2", label="Double Zero", events_treat=0, total_treat=50, events_ctrl=0, total_ctrl=50)

    eff_excl, err_excl = compute_study_effect(zero_study, EffectMeasure.OR, zero_event_method=ZeroEventMethod.EXCLUDE)
    assert eff_excl is None
    assert "no continuity correction invented" in (err_excl or "")

    eff_cc, err_cc = compute_study_effect(zero_study, EffectMeasure.OR, zero_event_method=ZeroEventMethod.CONTINUITY_0_5)
    assert err_cc is None
    assert eff_cc is not None
    assert eff_cc.continuity_correction_applied == 0.5

    eff_dz, err_dz = compute_study_effect(dbl_zero, EffectMeasure.OR, zero_event_method=ZeroEventMethod.CONTINUITY_0_5)
    assert eff_dz is None
    assert "Double-zero" in (err_dz or "")


def test_continuous_md_smd_hedges_g_and_tte_hr() -> None:
    c_studies = _continuous_dataset_4()
    res_md = run_meta_analysis(c_studies, MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.MD))
    res_smd = run_meta_analysis(c_studies, MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.SMD))
    res_g = run_meta_analysis(c_studies, MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.HEDGES_G))
    assert res_md.pooled_fixed.estimate < 0.0
    # Hedges' g shrinks magnitude slightly relative to Cohen's d
    assert abs(res_g.included_studies[0].estimate) < abs(res_smd.included_studies[0].estimate)

    tte = [
        StudyInput(study_id="t1", human_verified=True, label="OS 1", log_hr=-0.35, se_log_hr=0.12),
        StudyInput(study_id="t2", human_verified=True, label="OS 2", hr=0.72, ci_lower_hr=0.55, ci_upper_hr=0.94),
        StudyInput(study_id="t3", human_verified=True, label="OS 3", hr=0.80, se_log_hr=0.15),
    ]
    res_hr = run_meta_analysis(tte, MetaAnalysisConfig(outcome_type=OutcomeType.TIME_TO_EVENT, effect_measure=EffectMeasure.HR))
    assert res_hr.k_included == 3
    assert 0.5 < res_hr.pooled_random.display_estimate < 1.0


def test_subgroup_interaction_sensitivity_and_pub_bias_safeguards() -> None:
    studies = _binary_dataset_5()
    # Mark one study unverified to confirm default exclusion
    studies.append(
        StudyInput(
            study_id="u1", label="Unverified", events_treat=1, total_treat=20, events_ctrl=5, total_ctrl=20, human_verified=False
        )
    )
    res = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.OR, require_human_verified=True))
    assert res.k_eligible == 6
    assert res.k_included == 5
    assert len(res.excluded_studies) == 1
    assert res.subgroups is not None
    assert len(res.subgroups.subgroups) == 2
    assert res.subgroups.df_between == 1
    assert len(res.leave_one_out) == 5
    assert len(res.sensitivity_estimators) == 3
    assert len(res.sensitivity_rob) == 1
    # Publication bias NOT performed for k < 10
    assert res.publication_bias.performed is False
    assert "k=5 < 10" in res.publication_bias.note

    # With k = 10, Egger's regression & trim-and-fill run
    ten_studies = studies[:5] + [
        s.model_copy(update={"study_id": f"x{i}", "label": f"Extra {i}", "events_treat": s.events_treat + 1})  # type: ignore[operator]
        for i, s in enumerate(studies[:5])
    ]
    res10 = run_meta_analysis(ten_studies, MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.OR))
    assert res10.publication_bias.performed is True
    assert res10.publication_bias.egger_p is not None

    # Mirror symmetry test: two-sided trim-and-fill detects both right- and left-skewed asymmetry identically
    base_sym = [
        StudyInput(study_id=f"sym{i}", human_verified=True, label=f"Sym {i}", log_hr=0.0, se_log_hr=0.02)
        for i in range(8)
    ]
    pos_skew = base_sym + [
        StudyInput(study_id=f"p{i}", human_verified=True, label=f"Pos {i}", log_hr=val, se_log_hr=se)
        for i, (val, se) in enumerate([(0.5, 0.20), (0.7, 0.22), (0.9, 0.25), (1.1, 0.28)])
    ]
    neg_skew = base_sym + [
        StudyInput(study_id=f"n{i}", human_verified=True, label=f"Neg {i}", log_hr=-val, se_log_hr=se)
        for i, (val, se) in enumerate([(0.5, 0.20), (0.7, 0.22), (0.9, 0.25), (1.1, 0.28)])
    ]
    r_pos = run_meta_analysis(pos_skew, MetaAnalysisConfig(outcome_type=OutcomeType.TIME_TO_EVENT, effect_measure=EffectMeasure.HR))
    r_neg = run_meta_analysis(neg_skew, MetaAnalysisConfig(outcome_type=OutcomeType.TIME_TO_EVENT, effect_measure=EffectMeasure.HR))
    assert r_pos.publication_bias.trim_and_fill_k0 == r_neg.publication_bias.trim_and_fill_k0
    assert (r_pos.publication_bias.trim_and_fill_k0 or 0) > 0
    assert abs((r_pos.publication_bias.egger_p or 1.0) - (r_neg.publication_bias.egger_p or 0.0)) <= 1e-10


def test_plots_exports_provenance_reproducibility_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    studies = _binary_dataset_5()
    cfg = MetaAnalysisConfig(outcome_name="Mortality", outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.OR)
    res = run_meta_analysis(studies, cfg, project_id="proj-1")

    forest_svg = render_forest_plot_svg(res)
    funnel_svg = render_funnel_plot_svg(res)
    assert ET.fromstring(forest_svg).tag.endswith("svg")
    assert ET.fromstring(funnel_svg).tag.endswith("svg")
    assert "log scale" in forest_svg
    assert "Pooled" in forest_svg
    assert "Standard Error" in funnel_svg

    files = export_analysis_bundle(res, tmp_path / "bundle")
    for path_str in files.values():
        assert Path(path_str).exists()

    # Persistence + exact reproducibility
    db_path = tmp_path / "ma.db"
    with Database(db_path) as db:
        proj = db.create_project(Project(title="MA Test"))
        save_analysis_result(db, proj.project_id, res)
        hist = list_analysis_history(db, proj.project_id)
        assert len(hist) == 1
        repro = reproduce_analysis(hist[0])
        assert abs(repro.pooled_random.estimate - res.pooled_random.estimate) <= 1e-12

        # CLI analyze run / history / reproduce
        in_file = tmp_path / "inputs.json"
        in_file.write_text(json.dumps([s.model_dump() for s in studies]), encoding="utf-8")
        assert cli.main([
            "--db", str(db_path), "analyze", "run",
            "--project-id", proj.project_id,
            "--input", str(in_file),
            "--outcome-type", "binary",
            "--measure", "OR",
            "--estimator", "REML",
            "--out-dir", str(tmp_path / "cli_out"),
        ]) == 0
        out = json.loads(capsys.readouterr().out)
        aid = out["analysis_id"]
        assert Path(out["exported_files"]["forest_svg"]).exists()

        assert cli.main(["--db", str(db_path), "analyze", "history", "--project-id", proj.project_id]) == 0
        h_out = json.loads(capsys.readouterr().out)
        assert len(h_out) == 2

        assert cli.main(["--db", str(db_path), "analyze", "reproduce", "--project-id", proj.project_id, "--analysis-id", aid]) == 0
        r_out = json.loads(capsys.readouterr().out)
        assert abs(r_out["pooled_random"]["estimate"] - out["pooled_random"]["estimate"]) <= 1e-12
