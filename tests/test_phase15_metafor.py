"""Two-arm results, Hartung-Knapp intervals and trim-and-fill against stored R metafor output."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from meta_engine.analysis import MetaAnalysisConfig, StudyInput, run_meta_analysis
from meta_engine.analysis.models import MetaAnalysisResult

REF = json.loads((Path(__file__).parent / "reference" / "two_arm_metafor.json").read_text())
TOL = 1e-5  # the REML search and the one in R stop at slightly different points


def _studies(rows: list[dict]) -> list[StudyInput]:
    return [StudyInput(study_id=f"s{i}", label=f"Study {i}", human_verified=True, **row) for i, row in enumerate(rows)]


def _binary(d: dict) -> list[StudyInput]:
    return _studies([dict(events_treat=a, total_treat=n1, events_ctrl=c, total_ctrl=n2) for a, n1, c, n2 in zip(d["ai"], d["n1i"], d["ci"], d["n2i"])])


def _continuous() -> list[StudyInput]:
    d = REF["continuous"]
    keys = zip(d["m1i"], d["sd1i"], d["n1i"], d["m2i"], d["sd2i"], d["n2i"])
    return _studies([dict(mean_treat=a, sd_treat=b, n_treat=c, mean_ctrl=e, sd_ctrl=f, n_ctrl=g) for a, b, c, e, f, g in keys])


def _hazard(name: str) -> list[StudyInput]:
    d = REF["hazard"][name]
    return _studies([dict(log_hr=y, se_log_hr=math.sqrt(v)) for y, v in zip(d["yi"], d["vi"])])


CASES = [
    *[("binary", m, lambda: _binary(REF["binary"]), REF["binary"][m]) for m in ("OR", "RR", "RD")],
    ("binary", "OR", lambda: _binary(REF["zero_cells"]), REF["zero_cells"]["OR"]),
    *[("continuous", m, _continuous, REF["continuous"][m]) for m in ("MD", "SMD", "HEDGES_G")],
    *[("time_to_event", "HR", lambda n=n: _hazard(n), REF["hazard"][n]) for n in ("hackshaw", "skew", "mirror")],
]
IDS = ["OR", "RR", "RD", "OR-zero-cells", "MD", "SMD", "HEDGES_G", "HR-hackshaw", "HR-skew", "HR-mirror"]


def _run(kind: str, measure: str, studies: list[StudyInput], model: str) -> MetaAnalysisResult:
    estimator, _, hk = model.partition("_")
    return run_meta_analysis(studies, MetaAnalysisConfig(
        outcome_type=kind, effect_measure=measure, estimator=estimator, ci_method="hksj" if hk else "normal", zero_event_method="continuity_0.5",
    ))


@pytest.mark.parametrize("model", ["FE", "DL", "REML", "DL_HK", "REML_HK"])
@pytest.mark.parametrize(("kind", "measure", "build", "ref"), CASES, ids=IDS)
def test_pooled_results_match_metafor(kind, measure, build, ref, model) -> None:
    result = _run(kind, measure, build(), model)
    pooled, want = (result.pooled_fixed if model == "FE" else result.pooled_random), ref[model]
    show = math.exp if pooled.on_log_scale else float
    assert [pooled.estimate, pooled.se, pooled.ci_lower, pooled.ci_upper] == pytest.approx([want["est"], want["se"], *want["ci"]], abs=TOL)
    assert pooled.p_value == pytest.approx(want["p"], abs=TOL)
    spread = pooled.heterogeneity
    assert [spread.tau2, spread.q, spread.q_pvalue] == pytest.approx([want["tau2"], want["q"], want["q_p"]], rel=TOL, abs=TOL)
    if model != "FE":
        assert [pooled.display_pi_lower, pooled.display_pi_upper] == pytest.approx([show(v) for v in want["pi"]], rel=TOL)


@pytest.mark.parametrize("model", ["DL", "REML", "REML_HK"])
@pytest.mark.parametrize(("kind", "measure", "build", "ref"), [c for c in CASES if "bias" in c[3]], ids=[i for i, c in zip(IDS, CASES) if "bias" in c[3]])
def test_trim_and_fill_and_egger_match_metafor(kind, measure, build, ref, model) -> None:
    result = _run(kind, measure, build(), model)
    bias, want = result.publication_bias, ref["bias"][model]
    show = math.exp if result.pooled_random.on_log_scale else float
    assert (bias.trim_and_fill_k0, bias.trim_and_fill_side) == (want["k0"], want["side"])
    got = [bias.trim_and_fill_adjusted_display, bias.trim_and_fill_display_ci_lower, bias.trim_and_fill_display_ci_upper]
    assert got == pytest.approx([show(v) for v in (want["est"], *want["ci"])], rel=TOL, abs=1e-6)
    assert bias.egger_p == pytest.approx(want["egger_p"], abs=TOL)


def test_the_references_cover_filled_studies_on_both_sides() -> None:
    found = {(b["side"], b["k0"] > 0) for c in CASES if "bias" in c[3] for b in c[3]["bias"].values()}
    assert {("left", True), ("right", True)} <= found


def test_subgroup_test_matches_metafor_and_ignores_the_interval_method() -> None:
    d = REF["binary"]
    studies = [s.model_copy(update={"subgroup": g}) for s, g in zip(_binary(d), d["alloc"])]
    for model in ("REML", "REML_HK"):
        groups = _run("binary", "RR", studies, model).subgroups
        assert [groups.q_between, groups.p_between] == pytest.approx([d["RR_between"]["q"], d["RR_between"]["p"]], abs=TOL)


def test_hartung_knapp_limits() -> None:
    for estimator, kind, measure in (("GLMM", "proportion", "PLOGIT"), ("FE", "binary", "RR")):
        with pytest.raises(ValidationError, match="Hartung-Knapp"):
            MetaAnalysisConfig(outcome_type=kind, effect_measure=measure, estimator=estimator, ci_method="hksj")
    one = _run("time_to_event", "HR", _hazard("skew")[:1], "REML_HK").pooled_random
    assert one.ci_method.value == "normal"
    agree = _studies([dict(log_hr=0.2 + i / 1000, se_log_hr=0.3) for i in range(5)])
    assert any("narrower" in w for w in _run("time_to_event", "HR", agree, "REML_HK").warnings)


def test_serious_risk_counts_as_high() -> None:
    studies = _hazard("skew")
    studies[0] = studies[0].model_copy(update={"risk_of_bias": "Serious"})
    assert _run("time_to_event", "HR", studies, "REML").sensitivity_rob[0].k_studies == len(studies) - 1
