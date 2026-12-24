"""Further calculations on a saved analysis, against 200 random sets calculated in R."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import pytest

from meta_engine.analysis.engine import compute_study_effect
from meta_engine.analysis.further import cumulative, influence, odds_ratio_tests, regression
from meta_engine.analysis.models import CIMethod, EffectMeasure, Estimator, MetaAnalysisConfig, MetaAnalysisResult, OutcomeType, StudyInput, ZeroEventMethod

# "0/1" checks all 200 sets, which takes minutes. The usual run takes every tenth one
START, STEP = (int(n) for n in os.environ.get("DALIL_SETS", "0/10").split("/"))
SETS = json.loads((Path(__file__).parent / "reference" / "further_metafor.json").read_text())


def result_of(s) -> MetaAnalysisResult:
    """Only the parts that these methods read, without the many refits of a whole analysis."""
    studies = [
        StudyInput(study_id=f"s{i:02d}", label=f"S{i:02d}", human_verified=True, events_treat=a, total_treat=n1, events_ctrl=c, total_ctrl=n2)
        for i, (a, n1, c, n2) in enumerate(zip(s["a"], s["n1"], s["c"], s["n2"]))
    ]
    effects = [compute_study_effect(x, EffectMeasure.OR, zero_event_method=ZeroEventMethod.CONTINUITY_0_5)[0] for x in studies]
    config = MetaAnalysisConfig(
        outcome_type=OutcomeType.BINARY, effect_measure=EffectMeasure.OR, estimator=Estimator(s["method"]), ci_method=CIMethod.HKSJ if s["test"] == "knha" else CIMethod.NORMAL,
    )
    return MetaAnalysisResult.model_construct(config=config, k_included=len(effects), included_studies=effects)


@pytest.fixture(scope="module")
def pairs():
    assert len(SETS) == 200
    return [(s, result_of(s)) for s in SETS[START::STEP]]


def near(a, b, rel=1e-5, absolute=1e-5):
    assert a == pytest.approx(b, rel=rel, abs=absolute)


def test_harbord_and_peters_equal_meta(pairs) -> None:
    for s, r in pairs:
        for test, expected in zip(odds_ratio_tests(r), (s["harbord"], s["peters"])):
            near([test.t, test.p], expected, 1e-8, 1e-8)


def test_influence_equals_metafor(pairs) -> None:
    for s, r in pairs:
        rows, e = influence(r), s["influence"]
        for mine, theirs in (("residual", "rstudent"), ("dffits", "dffits"), ("cook", "cook.d"), ("covariance_ratio", "cov.r"), ("tau2_without", "tau2.del"), ("q_without", "QE.del"), ("weight", "weight")):
            near([getattr(x, mine) for x in rows], e[theirs])
        assert [x.marked for x in rows] == s["marked"]


def test_cumulative_equals_metafor(pairs) -> None:
    for s, r in pairs:
        steps, e = cumulative(r, {f"s{i:02d}": y for i, y in enumerate(s["year"])}), s["cumul"]
        near([math.log(x.estimate) for x in steps], e["b"])
        near([math.log(x.low) for x in steps][1:], e["lo"][1:])
        near([math.log(x.high) for x in steps][1:], e["hi"][1:])
        assert [x.year for x in steps] == sorted(s["year"])


def test_regression_equals_metafor(pairs) -> None:
    for s, r in pairs:
        offered = {k: {f"s{i:02d}": v for i, v in enumerate(s[k])} for k in ("year", "age", "g")}
        e = s["reg"]
        made = regression(r, {k: offered[k] for k in {1: ["year"], 2: ["age", "g"], 3: ["g"]}[e["which"]]})
        near([c.estimate for c in made.coefficients], e["b"], 1e-5, 2e-5)
        near([c.se for c in made.coefficients], e["se"], 1e-5, 2e-5)
        near([c.p for c in made.coefficients], e["p"], 1e-4, 1e-5)
        near([made.f, made.p, made.tau2, made.q, made.q_p], [e["f"], e["fp"], e["tau2"], e["q"], e["qp"]], 1e-4, 1e-5)
        if e["r2"] is not None and made.r2 is not None:
            near(made.r2, e["r2"], 1e-3, 0.02)


def test_a_published_example() -> None:
    """BCG vaccine trials (metafor's dat.bcg), regression on latitude: the values are from rma(yi, vi, mods = ~ ablat, test = "knha")."""
    a, n1 = [4, 6, 3, 62, 33, 180, 8, 505, 29, 17, 186, 5, 27], [123, 306, 231, 13598, 5069, 1541, 2545, 88391, 7499, 1716, 50634, 2498, 16913]
    c, n2 = [11, 29, 11, 248, 47, 372, 10, 499, 45, 65, 141, 3, 29], [139, 303, 220, 12867, 5808, 1451, 629, 88391, 7277, 1665, 27338, 2341, 17854]
    latitude = [44, 55, 42, 52, 13, 44, 19, 13, 27, 42, 18, 33, 33]
    r = result_of({"a": a, "n1": n1, "c": c, "n2": n2, "method": "REML", "test": "knha"})
    made = regression(r, {"Latitude": {f"s{i:02d}": x for i, x in enumerate(latitude)}})
    near([made.coefficients[0].estimate, made.coefficients[1].estimate, made.coefficients[1].se, made.coefficients[1].p, made.tau2, made.f], [0.30104511, -0.031533803, 0.0075170372, 0.0014982152, 0.050433074, 17.597838], 1e-4, 1e-6)
