"""Trial sequential analysis: Lan-DeMets O'Brien-Fleming boundaries, the required information size and the verdict."""

import math

import numpy as np
import pytest

from meta_engine.analysis import MetaAnalysisConfig, StudyInput, run_meta_analysis
from meta_engine.analysis.engine import norm_ppf
from meta_engine.analysis.tsa import _tail, boundaries, render_tsa_svg, r_code, required_information, sequential, spend, verdict
from tests.test_phase58_fixed_effect_audit import BCG


def test_five_equal_looks_give_the_published_obrien_fleming_boundaries() -> None:
    # gsDesign(k = 5, test.type = 2, sfu = sfLDOF) and ldbounds::ldBounds(seq(0.2, 1, 0.2), iuse = 1): 4.877 3.357 2.680 2.290 2.031
    found = boundaries([0.2, 0.4, 0.6, 0.8, 1.0])
    assert found == pytest.approx([4.877, 3.357, 2.680, 2.290, 2.031], abs=2e-3)


def test_one_look_at_the_end_is_the_usual_test() -> None:
    assert boundaries([1.0]) == pytest.approx([1.95996], abs=1e-4)
    assert boundaries([1.0], 0.01) == pytest.approx([norm_ppf(0.995)], abs=1e-4)


def test_spending_reaches_alpha_at_the_end_and_grows() -> None:
    assert spend(1.0, 0.05) == pytest.approx(0.05)
    assert spend(0.0, 0.05) == 0 and spend(2.0, 0.05) == pytest.approx(0.05)
    t = np.linspace(0.1, 1, 50)
    assert all(np.diff([spend(x, 0.05) for x in t]) > 0)


def test_the_chance_of_crossing_without_an_effect_is_alpha_by_simulation() -> None:
    looks = [0.07, 0.15, 0.33, 0.41, 0.62, 0.9, 1.0]
    edge = boundaries(looks)
    rng = np.random.default_rng(7)
    steps = rng.standard_normal((200_000, len(looks))) * np.sqrt(np.diff([0, *looks]))
    z = np.cumsum(steps, axis=1) / np.sqrt(looks)
    crossed = (np.abs(z) >= np.array(edge)).any(axis=1).mean()
    assert crossed == pytest.approx(0.05, abs=0.002)
    # and what is spent by each look matches the spending function
    first = (np.abs(z[:, :3]) >= np.array(edge[:3])).any(axis=1).mean()
    assert first == pytest.approx(spend(0.33, 0.05), abs=0.0008)


def test_the_information_has_to_grow() -> None:
    with pytest.raises(ValueError):
        boundaries([0.5, 0.5])


def _bcg(estimator: str = "DL"):
    studies = [StudyInput(study_id=f"s{i}", label=f"Trial {i + 1}", human_verified=True, events_treat=a, total_treat=n1, events_ctrl=c, total_ctrl=n2) for i, (a, n1, c, n2) in enumerate(zip(BCG["ai"], BCG["n1i"], BCG["ci"], BCG["n2i"]))]
    return run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="binary", effect_measure="RR", estimator=estimator, zero_event_method="continuity_0.5"))


def test_the_required_size_is_the_sample_size_of_one_trial_made_larger_for_diversity() -> None:
    result = _bcg()
    n, d2, said = required_information(result, alpha=0.05, power=0.8, relative=0.2)
    pc = sum(BCG["ci"]) / sum(BCG["n2i"])
    pe = pc * 0.8
    mean = (pc + pe) / 2
    one_trial = 4 * (1.959964 + 0.841621) ** 2 * mean * (1 - mean) / (pc - pe) ** 2
    # D² from the DerSimonian-Laird and fixed-effect variances (Wetterslev 2009)
    y = [math.log((a / n1) / (c / n2)) for a, n1, c, n2 in zip(BCG["ai"], BCG["n1i"], BCG["ci"], BCG["n2i"])]
    v = [1 / a - 1 / n1 + 1 / c - 1 / n2 for a, n1, c, n2 in zip(BCG["ai"], BCG["n1i"], BCG["ci"], BCG["n2i"])]
    w = [1 / x for x in v]
    mu = sum(a * b for a, b in zip(w, y)) / sum(w)
    q = sum(a * (b - mu) ** 2 for a, b in zip(w, y))
    tau2 = max(0.0, (q - (len(y) - 1)) / (sum(w) - sum(x * x for x in w) / sum(w)))
    vf, vr = 1 / sum(w), 1 / sum(1 / (x + tau2) for x in v)
    assert d2 == pytest.approx(1 - vf / vr, rel=1e-6) and d2 > 0.9
    assert n == math.ceil(one_trial / (1 - d2))
    assert "relative risk reduction of 20%" in said


def test_means_need_a_difference_and_an_sd() -> None:
    studies = [StudyInput(study_id=f"m{i}", label=f"M{i}", human_verified=True, mean_treat=10 + i, sd_treat=4, n_treat=40, mean_ctrl=11, sd_ctrl=4, n_ctrl=40) for i in range(4)]
    result = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="continuous", effect_measure="MD", estimator="FE"))
    with pytest.raises(ValueError, match="difference"):
        required_information(result, alpha=0.05, power=0.8)
    n, d2, _ = required_information(result, alpha=0.05, power=0.8, difference=2, sd=4)
    assert d2 == 0 or d2 < 1
    assert n == math.ceil(4 * (1.959964 + 0.841621) ** 2 * 16 / 4 / (1 - d2))


def test_the_curve_and_the_verdict() -> None:
    result = _bcg()
    years = {s.study_id: 1940 + i for i, s in enumerate(result.included_studies)}
    s = sequential(result, years, relative=0.2)
    assert [k.people for k in s.looks] == list(np.cumsum([a + b for a, b in zip(BCG["n1i"], BCG["n2i"])]))
    # Few events and large differences between the trials (D² 95%): even 357,000 people are too few
    assert not s.reached and s.required > s.looks[-1].people and s.crossed is None
    assert verdict(s).startswith("Not firm yet: the usual test is significant")
    # Z of the last step is the Z of the whole random-effects analysis
    assert s.looks[-1].z == pytest.approx(result.pooled_random.estimate / result.pooled_random.se, rel=1e-6)
    svg, code = render_tsa_svg(result, s), r_code(result, s)
    assert svg.startswith("<svg") and "ldBounds" in code and "R beside Murph" in code


def test_a_small_set_is_not_enough_yet() -> None:
    studies = [StudyInput(study_id=f"s{i}", label=f"S{i}", human_verified=True, events_treat=8, total_treat=100, events_ctrl=12, total_ctrl=100) for i in range(3)]
    result = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="binary", effect_measure="RR", estimator="FE"))
    s = sequential(result, {f"s{i}": 2020 + i for i in range(3)}, relative=0.2)
    assert not s.reached and s.crossed is None and all(math.isfinite(k.boundary) for k in s.looks)
    assert verdict(s).startswith("Not enough evidence yet")
    assert s.final >= norm_ppf(0.975) - 1e-6  # almost nothing is spent this early, so the last boundary stays near 1.96


def test_a_missing_year_or_an_other_measure_is_said() -> None:
    result = _bcg()
    with pytest.raises(ValueError, match="year"):
        sequential(result, {}, relative=0.2)
    with pytest.raises(ValueError, match="between"):
        required_information(result, alpha=0.05, power=0.8, relative=1.5)


def test_a_very_early_boundary_is_a_real_number() -> None:
    first = boundaries([0.01, 1.0])[0]
    assert 8 < first < 40 and float(2 * _tail(first)) == pytest.approx(spend(0.01, 0.05), rel=1e-6)


def test_after_the_required_size_z_is_judged_against_the_last_boundary_not_196() -> None:
    # Z just above 1.96 past the required size, after earlier looks that spent alpha: not crossed
    studies = [StudyInput(study_id=f"s{i}", label=f"S{i}", human_verified=True, events_treat=e, total_treat=500, events_ctrl=c, total_ctrl=500) for i, (e, c) in enumerate([(33, 47), (43, 47), (42, 47)])]
    result = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="binary", effect_measure="RR", estimator="FE"))
    s = sequential(result, {f"s{i}": 2020 + i for i in range(3)}, relative=0.35)
    assert s.reached and s.looks[-1].boundary == s.final and s.final > norm_ppf(0.975)
    last = s.looks[-1]
    assert (s.crossed is not None) == any(abs(k.z) >= k.boundary for k in s.looks)
    if s.crossed is None:
        assert verdict(s).startswith("The required information size is reached")
    assert last.people >= s.required


def test_looks_very_close_together_count_once() -> None:
    studies = [StudyInput(study_id=f"s{i}", label=f"S{i}", human_verified=True, events_treat=e, total_treat=n, events_ctrl=c, total_ctrl=n) for i, (e, c, n) in enumerate([(8, 12, 100), (0, 1, 1), (8, 12, 100)])]
    result = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="binary", effect_measure="RR", estimator="FE", zero_event_method="continuity_0.5"))
    s = sequential(result, {f"s{i}": 2020 + i for i in range(3)}, relative=0.05)
    assert s.looks[1].people - s.looks[0].people == 2 and s.looks[1].boundary == s.looks[0].boundary
    assert not s.looks[0].tested and s.looks[1].tested  # only the later of the two is a look


def test_a_fixed_effect_size_is_not_made_larger_and_crossover_people_count_once() -> None:
    result = _bcg("FE")
    assert required_information(result, alpha=0.05, power=0.8, relative=0.2)[1] == 0
    # paired (crossover) means: the same 30 people are in both groups
    studies = [StudyInput(study_id=f"c{i}", label=f"C{i}", human_verified=True, mean_treat=10, sd_treat=4, n_treat=30, mean_ctrl=11 + i, sd_ctrl=4, n_ctrl=30, pair_r=0.5) for i in range(3)]
    crossover = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="continuous", effect_measure="MD", estimator="FE"))
    s = sequential(crossover, {f"c{i}": 2020 + i for i in range(3)}, difference=1, sd=4)
    assert [k.people for k in s.looks] == [30, 60, 90]


def test_alpha_and_power_are_checked() -> None:
    with pytest.raises(ValueError, match="Alpha"):
        required_information(_bcg(), alpha=0.7, power=0.8, relative=0.2)


def test_a_high_boundary_after_a_close_look_is_not_cut_off() -> None:
    # the recheck's own recursion: 0.01 then 0.0101 gives 22.27 for the second look
    assert boundaries([0.01, 0.0101])[1] == pytest.approx(22.27, abs=0.05)
    assert boundaries([0.01, 0.02])[1] == pytest.approx(15.81, abs=0.02)
