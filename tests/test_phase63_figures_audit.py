"""Fixes of the Dec 30 check of the numbers read from figures."""

import math

import numpy as np
import pytest

from meta_engine.analysis.figures import _with_risk_times, cox, people_from_curve, tidy_curve


def _km(t: np.ndarray, e: np.ndarray) -> list[tuple[float, float]]:
    out, s = [], 1.0
    for u in np.unique(t[e]):
        s *= 1 - np.sum((t == u) & e) / np.sum(t >= u)
        out.append((float(u), s))
    return out


def _arm(rng, n: int, hr: float):
    times = 20 * (-np.log(rng.random(n)) / hr)
    stop = np.minimum(rng.uniform(10, 24, n), rng.exponential(50, n))
    return np.round(np.minimum(times, stop), 2), times <= stop


def _corners(t, e):
    pts, before = [], 1.0
    for u, s in _km(t, e):
        pts += [(u, before), (u, s)]
        before = s
    return pts + [(float(t.max()), before)]


def test_both_corners_of_a_big_drop_at_one_time_are_kept() -> None:
    # the lower corner first, and the upper one a hair to the right: one drop, not a rise
    curve = tidy_curve([(2, 0.8), (5, 0.4), (5.01, 0.8), (8, 0.3)])
    assert (5.0, 0.8) in curve and (5.0, 0.4) in curve and max(b - a for (_, a), (_, b) in zip(curve, curve[1:])) <= 0
    with pytest.raises(ValueError, match="cannot rise"):
        tidy_curve([(2, 0.5), (5, 0.9), (8, 0.3)])  # a real rise, far apart
    # two drops close together, the upper corner of the second a pixel right, across the edge of a group of times
    curve = tidy_curve([(1, 0.9), (10, 0.5), (10.04, 0.3), (10.06, 0.5), (10.06, 0.3)])
    assert curve[-1] == (10.06, 0.3) and all(b <= a for (_, a), (_, b) in zip(curve, curve[1:]))
    with pytest.raises(ValueError, match="not a number"):
        tidy_curve([(math.nan, 0.5), (2, 0.4), (3, 0.3)])


def test_each_number_at_risk_gets_a_point_of_its_own() -> None:
    curve = [(0.0, 1.0), (4.0, 1.0), (4.0, 0.8), (10.0, 0.8), (10.0, 0.5), (12.0, 0.5)]
    added = _with_risk_times(curve, [6.0, 11.0])
    assert (6.0, 0.8) in added and (11.0, 0.5) in added  # on the step, not between its corners


def test_corner_clicks_give_the_hazard_ratio_of_the_people() -> None:
    worst = 0.0
    for seed in range(12):
        rng = np.random.default_rng(seed)
        arms = [_arm(rng, int(rng.choice([80, 200, 400])), hr) for hr in (0.7, 1.0)]
        found = []
        for t, e in arms:
            end = float(t.max())
            risk = [(round(end * j / 6, 2), int(np.sum(t >= end * j / 6))) for j in range(6)]
            found.append(people_from_curve(_corners(t, e), risk))
        from meta_engine.analysis.figures import People
        truth = cox(*(People(tuple(map(float, t)), tuple(map(bool, e))) for t, e in arms))
        worst = max(worst, abs(cox(*found)[0] - truth[0]))
    assert worst < 0.08  # before the fixes: 0.26, or the curve was refused


def test_what_does_not_fit_is_said() -> None:
    good = people_from_curve([(1, 0.9), (2, 0.8), (3, 0.7)], [(0, 50)])
    assert good.check == "" and good.risk_used == 1
    bad = people_from_curve([(1, 0.9), (2, 0.8), (3, 0.7)], [(0, 50)], events=40)
    assert "events come out against 40 given" in bad.check


def test_the_web_reading_checks_what_is_typed() -> None:
    from meta_engine.web.figures import _curves, _one_group

    with pytest.raises(ValueError, match="logarithmic"):
        _one_group({"kind": "bars", "n": "30", "y": [0, 1, 100, 100], "log": True, "bar": "ci", "marks": [50, 60]})
    values, out = _one_group({"kind": "bars", "n": "20", "y": [0, 0, 100, 100], "bar": "ci", "marks": [50, 60]})
    assert "t(0.975, n − 1)" in out["method"] and float(values["SD"]) == pytest.approx(10 * math.sqrt(20) / 2.093024, rel=1e-3)
    arm = {"points": [[10, 90], [20, 80], [30, 70]], "risk": [["0", "50"], ["", "40"]], "events": ""}
    with pytest.raises(ValueError, match="time under the figure"):
        _curves({"y": [0, 0, 100, 100], "x": [0, 0, 100, 100], "arms": [arm, arm]})
    arm = {"points": [[10, 10], [20, 20], [30, 30]], "risk": [["0", "50"], ["90", "40"]], "events": ""}
    _, out = _curves({"y": [0, 0, 100, 100], "x": [0, 0, 100, 100], "arms": [arm, arm], "rises": True})
    assert "numbers at risk" in out["warning"] and "competing risks" in out["warning"]  # the one at time 90 lies past the curve
