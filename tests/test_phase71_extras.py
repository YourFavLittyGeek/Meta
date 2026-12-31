"""Number needed to treat, fragility index, borrowed SDs, ratio of means and the permutation test of meta-regression. All data is made up."""

from __future__ import annotations

import itertools
import math

import pytest

from meta_engine.analysis import r_script
from meta_engine.analysis.absolute import Absolute, in_words, nnt
from meta_engine.analysis.engine import compute_study_effect, run_meta_analysis
from meta_engine.analysis.fragility import fragility, permutation_test
from meta_engine.analysis.further import regression
from meta_engine.analysis.models import EffectMeasure, Estimator, MetaAnalysisConfig, OutcomeType, StudyInput
from tests.test_phase16_appraisal import web  # noqa: F401


def _means(label, m1, s1, n1, m2, s2, n2):
    return StudyInput(study_id=label, label=label, human_verified=True, mean_treat=m1, sd_treat=s1, n_treat=n1, mean_ctrl=m2, sd_ctrl=s2, n_ctrl=n2)


def _events(label, e1, n1, e2, n2):
    return StudyInput(study_id=label, label=label, human_verified=True, events_treat=e1, total_treat=n1, events_ctrl=e2, total_ctrl=n2)


# --- Borrowed SDs ---


def test_a_missing_sd_is_borrowed_from_the_other_studies_by_hand():
    studies = [_means("Ada", 10, 2.0, 40, 12, 3.0, 40), _means("Bell", 9, 4.0, 21, 11, 2.0, 21), _means("Cole", 8, None, 30, 10, None, 30)]
    pooled = math.sqrt((39 * 4 + 39 * 9 + 20 * 16 + 20 * 4) / (39 + 39 + 20 + 20))
    made = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.MD, borrow_sd="pooled"))
    cole = next(e for e in made.included_studies if e.label == "Cole")
    assert cole.variance == pytest.approx(pooled**2 / 30 + pooled**2 / 30)
    assert any("borrowed from the other studies for Cole" in w and f"{pooled:.4g}" in w for w in made.warnings)
    largest = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.MD, borrow_sd="largest"))
    assert next(e for e in largest.included_studies if e.label == "Cole").variance == pytest.approx(16 / 30 * 2)
    without = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.MD))
    assert without.k_included == 2
    with pytest.raises(ValueError, match="Only the SDs of means"):
        MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RR, borrow_sd="pooled")
    with pytest.raises(ValueError, match="two studies"):
        run_meta_analysis(studies[1:], MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.MD, borrow_sd="pooled"))


def test_borrowing_in_the_app(web):  # noqa: F811
    client, base, *_ = web
    rows = [{"label": "Ada 2019", "mean_treat": "10", "sd_treat": "2", "n_treat": "40", "mean_ctrl": "12", "sd_ctrl": "3", "n_ctrl": "40"},
            {"label": "Bell 2020", "mean_treat": "9", "sd_treat": "4", "n_treat": "21", "mean_ctrl": "11", "sd_ctrl": "2", "n_ctrl": "21"},
            {"label": "Cole 2021", "mean_treat": "8", "n_treat": "30", "mean_ctrl": "10", "n_ctrl": "30"}]
    body = {"outcome": "Pain score", "type": "continuous", "measure": "MD", "rows": rows, "checked": True}
    assert client.post(f"{base}/analysis", json=body).status_code == 400  # no SD, and nothing said
    made = client.post(f"{base}/analysis", json=body | {"borrow_sd": "pooled"})
    assert made.status_code == 200, made.text
    view = client.get(f"{base}/analysis/{made.json()['id']}").json()
    assert view["studies"] == 3 and "borrowed" in str(view)


# --- Ratio of means ---


def test_the_ratio_of_means_by_hand():
    s = _means("Ada", 5.0, 2.0, 40, 8.0, 3.0, 50)
    e, _ = compute_study_effect(s, EffectMeasure.ROM)
    assert e.estimate == pytest.approx(math.log(5 / 8)) and e.variance == pytest.approx(4 / (40 * 25) + 9 / (50 * 64)) and e.on_log_scale
    _, why = compute_study_effect(_means("Bad", -1.0, 2.0, 40, 8.0, 3.0, 50), EffectMeasure.ROM)
    assert "above 0" in why
    studies = [s, _means("Bell", 6.0, 2.5, 30, 7.5, 2.5, 30), _means("Cole", 4.0, 1.5, 25, 6.0, 2.0, 25)]
    made = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.ROM, estimator=Estimator.FE))
    y = [math.log(5 / 8), math.log(6 / 7.5), math.log(4 / 6)]
    v = [4 / 1000 + 9 / 3200, 6.25 / 1080 + 6.25 / 1687.5, 2.25 / 400 + 4 / 900]
    pooled = sum(a / b for a, b in zip(y, v)) / sum(1 / b for b in v)
    assert made.pooled_fixed.display_estimate == pytest.approx(math.exp(pooled))
    assert 'measure = "ROM"' in r_script.write(made)


# --- Number needed to treat ---


def test_the_number_needed_to_treat_by_hand():
    fewer = Absolute(0.20, 0.15, 0.12, 0.18, -0.05, -0.08, -0.02, False)
    assert nnt(fewer) == "20 (13 to 50) treated for one fewer event"  # 1/0.05, 1/0.08 rounded up, 1/0.02
    crossing = Absolute(0.20, 0.18, 0.15, 0.22, -0.02, -0.05, 0.02, False)
    assert nnt(crossing) == "50 treated for one fewer event; the 95% CI goes from 20 for one fewer through no difference to 50 for one more"
    more = Absolute(0.10, 0.13, 0.11, 0.16, 0.03, 0.01, 0.06, False)
    assert nnt(more) == "34 (17 to 100) treated for one more event"  # 1/0.03 = 33.3, rounded up
    assert in_words(fewer)["nnt"] == nnt(fewer) and nnt(Absolute(0.2, 0.2, 0.1, 0.3, 0, -0.1, 0.1, False)) is None


# --- Fragility index ---


def _p_of(studies, config):
    r = run_meta_analysis(studies, config)
    return (r.pooled_fixed if config.estimator == Estimator.FE else r.pooled_random).p_value


@pytest.mark.parametrize("config", [
    MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RR),
    MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.OR, estimator=Estimator.FE, fixed_method=Estimator.MH),
])
def test_the_fragility_index_undoes_significance_and_no_fewer_steps_would(config):
    studies = [_events("Ada", 10, 100, 22, 100), _events("Bell", 8, 80, 17, 82), _events("Cole", 15, 150, 25, 148)]
    first = _p_of(studies, config)
    assert first < 0.05
    f = fragility(run_meta_analysis(studies, config))
    assert f.significant and f.index == len(f.changes) and f.p_before == pytest.approx(first)
    changed = {s.label: [s.events_treat, s.events_ctrl] for s in studies}
    p_seen = []
    for c in f.changes:
        changed[c.study][0 if c.group == "treatment" else 1] = c.events
        p_seen.append(_p_of([_events(s.label, changed[s.label][0], s.total_treat, changed[s.label][1], s.total_ctrl) for s in studies], config))
    assert p_seen[-1] == pytest.approx(f.p_after) and p_seen[-1] >= 0.05 and all(p < 0.05 for p in p_seen[:-1])
    # one step fewer, wherever they go, is not enough: every way to spend index - 1 changes keeps the result significant
    if f.index <= 4:
        moves = [(s.label, g) for s in studies for g in (0, 1)]
        for combo in itertools.combinations_with_replacement(moves, f.index - 1):
            counts = {s.label: [s.events_treat, s.events_ctrl] for s in studies}
            for label, g in combo:
                counts[label][g] += 1 if g == 0 else -1
            assert _p_of([_events(s.label, counts[s.label][0], s.total_treat, counts[s.label][1], s.total_ctrl) for s in studies], config) < 0.05


def test_the_fragility_index_of_a_result_that_is_not_significant():
    studies = [_events("Ada", 18, 100, 22, 100), _events("Bell", 14, 80, 17, 82)]
    f = fragility(run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RR, estimator=Estimator.FE)))
    assert not f.significant and f.p_after < 0.05 and f.index == len(f.changes)
    with pytest.raises(ValueError, match="events in two groups"):
        fragility(run_meta_analysis([_means("Ada", 10, 2, 40, 12, 3, 40), _means("Bell", 9, 4, 21, 11, 2, 21)], MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.MD)))


# --- Permutation test ---


def test_the_permutation_test_counts_every_order_by_hand():
    studies = [_events(f"S{i}", e, 100, 20, 100) for i, e in enumerate((8, 12, 15, 18, 25))]
    result = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RR))
    years = {s.study_id: 2000 + i for i, s in enumerate(result.included_studies)}
    made = regression(result, {"Year": years})
    shuffled = permutation_test(result, {"Year": years}, made)
    assert shuffled.exact and shuffled.shuffles == 120
    ids = [s.study_id for s in result.included_studies]
    count = 0
    for order in itertools.permutations(range(5)):
        again = regression(result, {"Year": {sid: years[ids[j]] for sid, j in zip(ids, order)}})
        count += again.f >= made.f - 1e-10
    assert shuffled.p == pytest.approx(count / 120) and shuffled.p >= 1 / 120
    assert shuffled.coefficients["Year"] == pytest.approx(shuffled.p)  # one covariate: the same test


def test_the_permutation_test_with_many_studies_is_the_same_every_time():
    studies = [_events(f"S{i}", 6 + i, 100, 20, 100) for i in range(10)]
    result = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.RR))
    years = {s.study_id: 2000 + i for i, s in enumerate(result.included_studies)}
    made = regression(result, {"Year": years})
    a, b = permutation_test(result, {"Year": years}, made, most=300), permutation_test(result, {"Year": years}, made, most=300)
    assert not a.exact and a.shuffles == 300 and a.p == b.p and a.p <= 0.05


# --- Fixes from the independent checks ---


def test_fixes_from_the_independent_checks():
    from meta_engine.analysis.small_study import _irwin_hall_cdf
    from meta_engine.web import bring_read as read
    from meta_engine.web.bring import _source

    assert _irwin_hall_cdf(29.95, 30) <= 1 and _irwin_hall_cdf(29.95, 30) == pytest.approx(1 - _irwin_hall_cdf(0.05, 30))
    assert nnt(Absolute(0.2, 0.1, 0.0, 0.2, -0.10, -0.20, 0.0, False)) == "10 (5 to ∞) treated for one fewer event"
    cols = ["Study", "Death events treatment", "Death total treatment", "Death events control", "Death total control", "Death adjusted OR", "Death lower", "Death upper"]
    guessed = read.guess({"name": "x", "columns": cols, "rows": [["A 2019", "1", "50", "2", "50", "0.5", "0.2", "1.1"]], "at": [1], "letters": []})
    assert [g.get("outcome") for g in guessed[1:]] == ["Death"] * 4 + ["Death (adjusted)"] * 3  # the counts are kept, the adjusted result is its own
    assert _source("cinahl_export.ris") == "cinahl" and _source("central nervous system.ris") == "library" and _source("cochrane central.ris") == "central"


def test_grade_sees_no_effect_at_1_for_a_ratio_of_means(web):  # noqa: F811
    client, base, *_ = web
    rows = [{"label": f"Made-up {2010 + i}", "mean_treat": m1, "sd_treat": "3", "n_treat": "30", "mean_ctrl": "10", "sd_ctrl": "3", "n_ctrl": "30"} for i, m1 in enumerate(("9.6", "10.3", "9.9"))]
    made = client.post(f"{base}/analysis", json={"outcome": "Score", "type": "continuous", "measure": "ROM", "rows": rows, "checked": True})
    assert made.status_code == 200, made.text
    view = client.get(f"{base}/analysis/{made.json()['id']}").json()
    assert "includes no effect" in str(view["grade"]).lower() or "includes no effect" in str(client.get(f"{base}/analysis/{made.json()['id']}/grade").text).lower()
    bad = client.post(f"{base}/analysis", json={"outcome": "Score", "type": "continuous", "measure": "MD", "rows": rows, "checked": True, "borrow_sd": "half"})
    assert bad.status_code == 400 and "validation error" not in bad.text
