"""The fixes of the Dec 30 audit: a fixed-effect analysis stays fixed effect everywhere, zero cells as metafor, squares by weight.

BCG vaccine trials (metafor's dat.bcg), risk ratio, subgroups by allocation. The expected numbers are worked out here
from the textbook formulas, so the test does not depend on Murph's own code.
"""

import json
import math
import re
from pathlib import Path

import pytest

from meta_engine.analysis import MetaAnalysisConfig, StudyInput, run_meta_analysis
from meta_engine.analysis.forest_table import render_forest_table_svg

BCG = json.loads((Path(__file__).parent / "reference" / "two_arm_metafor.json").read_text())["binary"]


def _studies() -> list[StudyInput]:
    return [
        StudyInput(study_id=f"s{i}", label=f"Trial {i + 1}", human_verified=True, events_treat=a, total_treat=n1, events_ctrl=c, total_ctrl=n2, subgroup=g)
        for i, (a, n1, c, n2, g) in enumerate(zip(BCG["ai"], BCG["n1i"], BCG["ci"], BCG["n2i"], BCG["alloc"]))
    ]


def _run(estimator: str = "FE", **kw):
    return run_meta_analysis(_studies(), MetaAnalysisConfig(outcome_type="binary", effect_measure="RR", estimator=estimator, zero_event_method="continuity_0.5", **kw))


def _log_rr() -> tuple[list[float], list[float]]:
    y, v = [], []
    for a, n1, c, n2 in zip(BCG["ai"], BCG["n1i"], BCG["ci"], BCG["n2i"]):
        y.append(math.log((a / n1) / (c / n2)))
        v.append(1 / a - 1 / n1 + 1 / c - 1 / n2)
    return y, v


def _fixed(y: list[float], v: list[float]) -> tuple[float, float]:
    w = [1 / x for x in v]
    mu = sum(wi * yi for wi, yi in zip(w, y)) / sum(w)
    return mu, sum(wi * (yi - mu) ** 2 for wi, yi in zip(w, y))


def test_the_subgroup_test_of_a_fixed_effect_analysis_uses_the_fixed_subtotals() -> None:
    r = _run(subgroup_analysis=True)
    y, v = _log_rr()
    groups = BCG["alloc"]
    q_within = sum(_fixed([a for a, g in zip(y, groups) if g == name], [b for b, g in zip(v, groups) if g == name])[1] for name in set(groups))
    expected = _fixed(y, v)[1] - q_within  # Q between = Q total - the sum of Q within
    assert r.subgroups.q_between == pytest.approx(expected, rel=1e-6)
    assert r.subgroups.q_between == pytest.approx(19.87, abs=0.01) and r.subgroups.p_between < 0.001  # was 1.86, p = 0.39
    assert "Chi² = 19.87, df = 2 (P &lt; 0.001)" in render_forest_table_svg(r, "cochrane")


def test_random_effects_keeps_its_subgroup_test() -> None:
    r = _run("REML", subgroup_analysis=True)
    assert r.subgroups.q_between == pytest.approx(1.86, abs=0.01)


def test_leave_one_out_of_a_fixed_effect_analysis_is_fixed_effect() -> None:
    r = _run()
    y, v = _log_rr()
    for i, row in enumerate(r.leave_one_out):
        mu = _fixed(y[:i] + y[i + 1:], v[:i] + v[i + 1:])[0]
        assert row.display_estimate == pytest.approx(math.exp(mu), rel=1e-6)
    assert r.leave_one_out[0].display_estimate == pytest.approx(0.652, abs=0.001)  # was 0.493, a random-effects value


def test_trim_and_fill_of_a_fixed_effect_analysis_is_fixed_effect() -> None:
    bias = _run().publication_bias
    assert bias.trim_and_fill_k0 == 4 and bias.trim_and_fill_adjusted_display == pytest.approx(0.748, abs=0.001)  # was 1 and 0.518


def _one(measure: str, a: int, n1: int, c: int, n2: int):
    s = [StudyInput(study_id="a", label="A", human_verified=True, events_treat=a, total_treat=n1, events_ctrl=c, total_ctrl=n2),
         StudyInput(study_id="b", label="B", human_verified=True, events_treat=8, total_treat=40, events_ctrl=12, total_ctrl=41)]
    r = run_meta_analysis(s, MetaAnalysisConfig(outcome_type="binary", effect_measure=measure, estimator="FE", zero_event_method="continuity_0.5"))
    return next(e for e in r.included_studies if e.study_id == "a")


def test_a_risk_ratio_with_a_full_arm_gets_half_in_every_cell() -> None:
    e = _one("RR", 10, 10, 6, 12)  # nobody in the first group was without the event
    assert e.estimate == pytest.approx(math.log((10.5 / 11) / (6.5 / 13)), rel=1e-9)
    assert e.variance == pytest.approx(1 / 10.5 - 1 / 11 + 1 / 6.5 - 1 / 13, rel=1e-9)


def test_a_risk_difference_with_an_empty_arm_gets_half_in_every_cell() -> None:
    e = _one("RD", 0, 30, 3, 31)
    p1, p2 = 0.5 / 31, 3.5 / 32
    assert e.variance == pytest.approx(p1 * (1 - p1) / 31 + p2 * (1 - p2) / 32, rel=1e-9)  # 0.00356, was 0.00282


@pytest.mark.parametrize("style", ["cochrane", "jama"])
def test_the_area_of_a_square_follows_the_weight(style: str) -> None:
    r = _run()
    sides = [float(m) for m in re.findall(r'<rect x="[\d.]+" y="[\d.]+" width="([\d.]+)" height="[\d.]+" fill="#(?:2a5fa5|1f4e9c)"/>', render_forest_table_svg(r, style))]
    weights = [s.weight_fixed for s in r.included_studies]
    heaviest = max(weights)
    expected = sorted(max(2.5, 13 * math.sqrt(w / heaviest)) for w in weights)  # the smallest stay visible
    assert len(sides) == len(weights) and sorted(sides) == pytest.approx(expected, abs=0.06)


def test_the_trim_and_fill_funnel_of_a_fixed_effect_analysis_draws_the_studies_it_counts() -> None:
    from meta_engine.analysis.more_plots import render_filled_funnel_svg
    from meta_engine.analysis.r_script import figure

    r = _run()
    assert len(re.findall(r'<circle[^>]*fill="#ffffff" stroke="#b91c1c"', render_filled_funnel_svg(r))) == r.publication_bias.trim_and_fill_k0 == 4
    assert 'trimfill(rma(yi, vi, data = studies, method = "EE")' in figure(r, "funnel-filled")
    assert "trimfill(fit_random" in figure(_run("REML"), "funnel-filled")
