"""Pictures of how firm a result is, risk-of-bias dots beside the forest plot, and the risk-of-bias summary bars."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from meta_engine.analysis.appraisal import RiskOfBias, render_risk_of_bias_summary_svg
from meta_engine.analysis.engine import run_meta_analysis
from meta_engine.analysis.further import Step, cumulative, influence
from meta_engine.analysis.models import CIMethod, EffectMeasure, Estimator, MetaAnalysisConfig, OutcomeType, StudyInput
from meta_engine.analysis.plots import render_forest_plot_svg
from meta_engine.analysis.robust_plots import (
    has_leave_one_out,
    render_cumulative_svg,
    render_influence_svg,
    render_leave_one_out_svg,
    render_sensitivity_svg,
    sensitivity_rows,
)


def _studies(rob: bool = True) -> list[StudyInput]:
    rows = [("A", 10, 100, 20, 100, "low"), ("B", 15, 120, 25, 120, "low"), ("C", 8, 80, 22, 80, "high"), ("D", 30, 150, 32, 150, "some concerns"), ("E", 12, 90, 28, 90, "low")]
    return [
        StudyInput(study_id=f"s{i}", human_verified=True, label=f"Trial {n} ({2019 + i})", events_treat=a, total_treat=b, events_ctrl=c, total_ctrl=d, risk_of_bias=r if rob else None)
        for i, (n, a, b, c, d, r) in enumerate(rows)
    ]


def _result(rob: bool = True):  # noqa: ANN202
    config = MetaAnalysisConfig(outcome_name="Stroke", outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RR, estimator=Estimator.REML, ci_method=CIMethod.HKSJ)
    return run_meta_analysis(_studies(rob), config)


def _parsed(svg: str) -> ET.Element:
    return ET.fromstring(svg)  # well-formed, or it raises


def test_leave_one_out_plot_has_a_row_for_each_study_and_the_pooled_result() -> None:
    result = _result()
    assert has_leave_one_out(result)
    svg = render_leave_one_out_svg(result)
    _parsed(svg)
    for n in "ABCDE":
        assert f"Without Trial {n}" in svg
    assert "All studies" in svg


def test_sensitivity_plot_compares_other_methods_without_repeating_the_main_one() -> None:
    result = _result()
    names = [r.name for r in sensitivity_rows(result)]
    assert "Random effects, REML" not in names  # that is the main result
    assert "Fixed effect" in names
    assert any(n.startswith("Without high risk of bias") for n in names)
    svg = render_sensitivity_svg(result)
    _parsed(svg)
    assert "Main result" in svg


def test_cumulative_and_influence_plots_are_well_formed() -> None:
    result = _result()
    steps = cumulative(result, {s.study_id: 2019 + i for i, s in enumerate(result.included_studies)})
    _parsed(render_cumulative_svg(result, steps))
    _parsed(render_influence_svg(result, influence(result)))
    with pytest.raises(ValueError):
        render_cumulative_svg(result, list[Step]())


def test_forest_plot_shows_risk_of_bias_dots_only_when_studies_were_judged() -> None:
    judged, plain = render_forest_plot_svg(_result()), render_forest_plot_svg(_result(rob=False))
    _parsed(judged)
    assert "Risk of bias: high" in judged and ">Bias<" in judged
    assert "Risk of bias" not in plain and 'width="960"' in plain


def test_risk_of_bias_summary_counts_each_judgement() -> None:
    rows = [
        ("A", RiskOfBias(tool="rob2", answers=["low"] * 5, overall="low")),
        ("B", RiskOfBias(tool="rob2", answers=["low", "some concerns", "low", "low", "high"], overall="high")),
    ]
    svg = render_risk_of_bias_summary_svg(rows, "rob2")
    _parsed(svg)
    assert "high: 1" in svg and "low: 2" in svg and "2 studies" in svg
