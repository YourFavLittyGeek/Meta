"""Rates with person-years: equal to metafor on two published examples and 200 random sets, and offered only when turned on."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from meta_engine.analysis.engine import _pool_effects, compute_study_effect, run_meta_analysis
from meta_engine.analysis.models import (
    CIMethod,
    EffectMeasure,
    Estimator,
    MetaAnalysisConfig,
    ModelType,
    OutcomeType,
    StudyInput,
    ZeroEventMethod,
)
from meta_engine.analysis.plots import format_effect
from tests.test_phase16_appraisal import web  # noqa: F401
from tests.test_phase39_web import on  # noqa: F401

REF = json.loads((Path(__file__).parent / "reference" / "rates_metafor.json").read_text())


def pooled(s, measure):
    studies = [
        StudyInput(study_id=f"s{i}", label=f"S{i}", human_verified=True, events=a, time=t1, events_treat=a, time_treat=t1, events_ctrl=c, time_ctrl=t2)
        for i, (a, t1, c, t2) in enumerate(zip(s["a"], s["t1"], s["c"], s["t2"]))
    ]
    effects = [compute_study_effect(x, measure, zero_event_method=ZeroEventMethod.CONTINUITY_0_5)[0] for x in studies]
    p, _ = _pool_effects(
        effects, model=ModelType.FIXED if s["method"] == "FE" else ModelType.RANDOM, estimator=Estimator(s["method"]), alpha=0.05, ci_method=CIMethod.HKSJ if s["test"] == "knha" else CIMethod.NORMAL,
    )
    return p


@pytest.mark.parametrize("which", ["ratio", "rate"])
def test_equal_to_metafor(which) -> None:
    sets = [*REF["sets"], *REF["published"].values()]
    assert len(sets) == 202
    for s in sets:
        p = pooled(s, EffectMeasure.IRR if which == "ratio" else EffectMeasure.IR)
        assert [p.estimate, p.ci_lower, p.ci_upper, p.heterogeneity.tau2, p.heterogeneity.q] == pytest.approx(s[which], rel=1e-5, abs=1e-5)
        if which == "ratio":
            assert p.p_value == pytest.approx(s["p"], rel=1e-4, abs=1e-6)
        else:
            assert p.p_value is None  # a rate of 1 for 1,000 person-years is no hypothesis


def test_zero_events() -> None:
    rows = [("A", 0, 900.0, 4, 1000.0), ("B", 3, 800.0, 6, 700.0), ("C", 5, 500.0, 9, 520.0), ("D", 0, 90.0, 0, 95.0)]
    studies = [StudyInput(study_id=n, label=n, human_verified=True, events=a, time=t, events_treat=a, time_treat=t, events_ctrl=c, time_ctrl=u) for n, a, t, c, u in rows]
    for kind, measure, left in ((OutcomeType.RATE, EffectMeasure.IR, 2), (OutcomeType.RATE_RATIO, EffectMeasure.IRR, 2)):
        r = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=kind, effect_measure=measure))
        assert len(r.excluded_studies) == left and any(w.startswith("Left out because") for w in r.warnings)
    r = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type=OutcomeType.RATE, effect_measure=EffectMeasure.IR, zero_event_method=ZeroEventMethod.CONTINUITY_0_5))
    assert r.k_included == 4 and any("0.5 was added" in w and "Poisson" in w for w in r.warnings)


def test_small_rates_keep_two_digits() -> None:
    assert [format_effect(EffectMeasure.IR, v) for v in (0.00123, 0.0456, 0.5, 12.345)] == ["0.0012", "0.046", "0.50", "12.35"]
    assert format_effect(EffectMeasure.IRR, 0.05) == "0.05"


ROWS = {
    "rate": [{"label": f"S{i} {2001 + i}", "events": str(3 + i), "time": str(1000.5 + 90 * i)} for i in range(5)],
    "rate_ratio": [{"label": f"S{i} {2001 + i}", "events_treat": str(3 + i), "time_treat": "1000", "events_ctrl": str(6 + i % 3), "time_ctrl": "990.5"} for i in range(5)],
}


def test_off_at_first(web) -> None:  # noqa: F811
    client, base, *_ = web
    assert not [t for t in client.get(f"{base}/analysis").json()["types"] if t["id"].startswith("rate")]
    r = client.post(f"{base}/analysis", json={"outcome": "Falls", "type": "rate", "measure": "IR", "rows": ROWS["rate"], "checked": True})
    assert r.status_code == 400 and "Settings" in r.json()["error"]
    assert client.post(f"{base}/fields", json={"outcome": "Falls", "outcome_type": "rate"}).status_code == 400


def test_in_the_app(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    assert {"rate", "rate_ratio"} <= {t["id"] for t in client.get(f"{base}/analysis").json()["types"]}
    assert client.post("/api/settings", json={"forest_style": "dalil"}).status_code == 200  # the Murph look, whose heading this checks
    for kind, measure in (("rate", "IR"), ("rate_ratio", "IRR")):
        made = client.post(f"{base}/analysis", json={"outcome": f"Falls {kind}", "type": kind, "measure": measure, "rows": ROWS[kind], "checked": True, "zero_events": "continuity_0.5"})
        assert made.status_code == 200, made.text
        a = f"{base}/analysis/{made.json()['id']}"
        view = client.get(a).json()
        assert view["bias_valid"] == (kind == "rate_ratio") == view["grade"]["comparative"]
        assert client.get(f"{a}/forest.svg").text.count("Rate") >= 2
        assert ">Rate [95% CI]<" in client.get(f"{a}/forest.svg").text or kind == "rate_ratio"  # a longer heading runs into the next one
        assert client.get(f"{a}/analysis.xlsx").status_code == 200 and "metafor" in client.get(f"{a}/analysis.R").text and client.get(f"{a}/further.xlsx").status_code == 200
        assert len(client.get(f"{a}/further").json()["cumulative"]["rows"]) == 5
    assert client.post(f"{base}/fields", json={"outcome": "Falls", "outcome_type": "rate_ratio"}).status_code == 200
    draft = client.get(f"{base}/draft").text
    assert "ncidence rate for 1,000 person-years" in draft or "per 1,000 person-years" in draft
    bad = [dict(ROWS["rate"][0], time="0")]
    assert "Person-years" in client.post(f"{base}/analysis", json={"outcome": "F", "type": "rate", "measure": "IR", "rows": bad, "checked": True}).json()["error"]


def test_a_pooled_rate_is_plain_arithmetic_for_one_study() -> None:
    e, _ = compute_study_effect(StudyInput(study_id="a", label="A", human_verified=True, events=16, time=8000), EffectMeasure.IR)
    assert e.display_estimate == pytest.approx(2.0) and e.display_ci_lower == pytest.approx(2.0 * math.exp(-1.959964 / 4), rel=1e-6)
