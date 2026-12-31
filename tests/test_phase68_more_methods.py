"""Gaps found against other tools on Dec 30, 2026, part 1: results given with their CI or SE (generic inverse variance). All data is made up."""

from __future__ import annotations

import math

import numpy as np
import pytest

from meta_engine.analysis.engine import compute_study_effect, run_meta_analysis
from meta_engine.analysis.models import EffectMeasure, Estimator, MetaAnalysisConfig, OutcomeType, StudyInput
from tests.test_phase16_appraisal import web  # noqa: F401

Z = 1.959963984540054
GIVEN = [(1.80, 1.10, 2.95), (2.40, 1.30, 4.43), (1.20, 0.80, 1.80), (3.10, 1.40, 6.86), (1.55, 0.98, 2.45)]


def _studies(rows=GIVEN, **extra):
    return [StudyInput(study_id=f"s{i}", label=f"Made-up {2010 + i}", human_verified=True, estimate=e, ci_lower=lo, ci_upper=hi, **extra) for i, (e, lo, hi) in enumerate(rows)]


def test_a_ratio_with_its_ci_is_pooled_on_the_log_scale_by_inverse_variance():
    y = np.log([e for e, _, _ in GIVEN])
    se = (np.log([h for *_, h in GIVEN]) - np.log([lo for _, lo, _ in GIVEN])) / (2 * Z)
    w = 1 / se**2
    fixed = float((w * y).sum() / w.sum())
    r = run_meta_analysis(_studies(), MetaAnalysisConfig(outcome_type=OutcomeType.ADJUSTED, effect_measure=EffectMeasure.OR, estimator=Estimator.FE))
    assert r.k_included == 5 and math.isclose(r.pooled_fixed.estimate, fixed, rel_tol=1e-9)
    assert math.isclose(r.pooled_fixed.se, math.sqrt(1 / w.sum()), rel_tol=1e-9)
    # DerSimonian-Laird by hand
    q = float((w * (y - fixed) ** 2).sum())
    tau2 = max(0.0, (q - 4) / (w.sum() - (w**2).sum() / w.sum()))
    wr = 1 / (se**2 + tau2)
    dl = run_meta_analysis(_studies(), MetaAnalysisConfig(outcome_type=OutcomeType.ADJUSTED, effect_measure=EffectMeasure.OR, estimator=Estimator.DL))
    assert math.isclose(dl.pooled_random.estimate, float((wr * y).sum() / wr.sum()), rel_tol=1e-9)


def test_an_se_is_taken_as_given_and_a_difference_stays_on_its_own_scale():
    effect, _ = compute_study_effect(StudyInput(study_id="a", label="A 2020", estimate=-4.0, se_estimate=1.5), EffectMeasure.MD)
    assert effect.estimate == -4.0 and effect.se == 1.5 and not effect.on_log_scale
    effect, _ = compute_study_effect(StudyInput(study_id="a", label="A 2020", estimate=-4.0, ci_lower=-7.0, ci_upper=-1.0), EffectMeasure.MD)
    assert math.isclose(effect.se, 6 / (2 * Z))
    ratio, _ = compute_study_effect(StudyInput(study_id="b", label="B 2021", estimate=1.5, se_estimate=0.2, n=300), EffectMeasure.HR)
    assert math.isclose(ratio.estimate, math.log(1.5)) and ratio.se == 0.2 and ratio.raw_inputs["people"] == 300


def test_impossible_results_are_left_out_with_the_reason():
    for given, why in ((dict(estimate=2.0, ci_lower=-0.5, ci_upper=3.0), "above 0"), (dict(estimate=2.0), "with its 95% CI, or with its SE"), (dict(estimate=2.0, ci_lower=3.0, ci_upper=1.0), "below the upper")):
        effect, reason = compute_study_effect(StudyInput(study_id="x", label="X 2020", **given), EffectMeasure.RR)
        assert effect is None and why in reason
    r = run_meta_analysis([*_studies(), StudyInput(study_id="z", label="Z 2022", human_verified=True, estimate=5.0, ci_lower=1.0, ci_upper=4.0)],
                          MetaAnalysisConfig(outcome_type=OutcomeType.ADJUSTED, effect_measure=EffectMeasure.OR))
    assert any("outside its interval" in e.reason for e in r.excluded_studies)


def test_mantel_haenszel_is_refused_for_results_given_with_their_ci():
    with pytest.raises(ValueError, match="need the counts of each group"):
        MetaAnalysisConfig(outcome_type=OutcomeType.ADJUSTED, effect_measure=EffectMeasure.OR, estimator=Estimator.FE, fixed_method=Estimator.MH)


def test_results_with_their_ci_in_the_app(web):  # noqa: F811
    client, base, *_ = web
    types = {t["id"]: t for t in client.get(f"{base}/analysis").json()["types"]}
    assert types["adjusted"]["measures"] == ["OR", "RR", "HR", "RD", "MD", "SMD"]
    assert {c["id"] for c in types["adjusted"]["columns"]} >= {"estimate", "ci_lower", "ci_upper", "se_estimate", "n"}
    rows = [{"label": f"Made-up {2010 + i}", "estimate": str(e), "ci_lower": str(lo), "ci_upper": str(hi), "n": "250"} for i, (e, lo, hi) in enumerate(GIVEN)]
    rows[0] = {"label": "Made-up 2010", "estimate": "1.8", "se_estimate": "0.25", "n": "250"}
    made = client.post(f"{base}/analysis", json={"outcome": "Stroke, adjusted", "type": "adjusted", "measure": "OR", "rows": rows, "checked": True})
    assert made.status_code == 200, made.text
    a = f"{base}/analysis/{made.json()['id']}"
    view = client.get(a).json()
    assert view["studies"] == 5 and "1,250 people" in str(view["grade"])
    svg = client.get(f"{a}/forest.svg").text
    assert "Made-up 2014" in svg and ">Events<" not in svg
    script = client.get(f"{a}/analysis.R").text
    assert "studies$yi <- log(studies$estimate)" in script and "metafor" in script
    further = client.get(f"{a}/further").json()
    assert "Harbord" not in str(further.get("small_study", ""))
    made = client.post(f"{base}/fields", json={"outcome": "Stroke, adjusted", "outcome_type": "adjusted"})
    assert made.status_code == 200 and made.json()["created"] == 5  # the estimate, its CI, its SE and the people


# ---- Part 2: databases searched on their own sites ----

from meta_engine.connectors.query_builder import build_query  # noqa: E402
from meta_engine.connectors.search_builder import suggest  # noqa: E402
from meta_engine.core.models import PICO, SOURCE_NAMES, SourceDB  # noqa: E402

QUESTION = PICO(population="cerebral amyloid angiopathy, lobar haemorrhage", intervention="blood pressure lowering", outcome="recurrent haemorrhage", start_year=2010, end_year=2025)


def test_each_new_database_gets_a_search_in_its_own_words():
    central = suggest(QUESTION, SourceDB.CENTRAL)["query"]
    assert ":ti,ab,kw" in central and "2010" not in central
    for source in (SourceDB.CINAHL, SourceDB.PSYCINFO):
        q = suggest(QUESTION, source)["query"]
        assert "TI " in q and " OR AB " in q and q.endswith("AND DT 2010-2025")
    lilacs = suggest(QUESTION, SourceDB.LILACS)["query"]
    assert lilacs.startswith("tw:(") and 'db:("LILACS")' in lilacs and "year_cluster:[2010 TO 2025]" in lilacs
    scholar = suggest(QUESTION, SourceDB.SCHOLAR)["query"]
    assert len(scholar) <= 256 and ":" not in scholar
    for source in (SourceDB.CENTRAL, SourceDB.CINAHL, SourceDB.PSYCINFO, SourceDB.LILACS, SourceDB.SCHOLAR):
        assert build_query(QUESTION, source) and SOURCE_NAMES[source]


def test_a_cochrane_central_file_is_named_in_the_search_report_and_prisma(web):  # noqa: F811
    client, base, *_ = web
    sources = {s["id"] for s in client.get(f"{base}/search").json()["sources"]}
    assert {"central", "cinahl", "psycinfo", "lilacs", "scholar"} <= sources
    ris = "".join(f"TY  - JOUR\nTI  - Made-up trial {i} of blood pressure after a brain bleed\nAU  - Author{i}, A\nPY  - {2015 + i}\nER  - \n" for i in range(3)).encode()
    r = client.post(f"{base}/import", params={"name": "cochrane-central.ris", "source": "central"}, content=ris, headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 200, r.text
    import io
    import zipfile

    text = zipfile.ZipFile(io.BytesIO(client.get(f"{base}/search-report.docx").content)).read("word/document.xml").decode()
    assert "Cochrane Central Register of Controlled Trials (CENTRAL)" in text and "the Cochrane Library" in text


def test_bring_knows_the_new_databases_by_the_name_of_the_file():
    from meta_engine.web.bring import _source

    assert [_source(n) for n in ("cochrane library export", "cinahl results", "psycinfo", "lilacs bvs", "publish or perish")] == ["central", "cinahl", "psycinfo", "lilacs", "scholar"]


# ---- Part 3: more risk of bias tools ----

from meta_engine.analysis.appraisal import TOOLS, suggest_overall  # noqa: E402
from meta_engine.web import bring_read as read  # noqa: E402


def test_the_overall_rules_of_the_new_tools():
    assert suggest_overall("quips", ["low"] * 5 + ["moderate"]) == "low"
    assert suggest_overall("quips", ["low"] * 4 + ["moderate"] * 2) == "moderate"
    assert suggest_overall("quips", ["low"] * 3 + ["moderate"] * 3) == "high" and suggest_overall("quips", ["high"] + ["low"] * 5) == "high"
    assert suggest_overall("probast", ["low"] * 4 + ["high"] * 3) == "low"  # applicability does not count as bias
    assert suggest_overall("probast", ["low", "unclear", "low", "low"] + ["low"] * 3) == "unclear" and suggest_overall("probast", ["high"] + ["low"] * 6) == "high"
    assert suggest_overall("rob2_cluster", ["low", "some concerns"] + ["low"] * 4) == "some concerns" and suggest_overall("rob2_crossover", ["high"] + ["low"] * 5) == "high"
    assert suggest_overall("jbi_case_series", ["yes"] * 10) is None  # JBI gives no rule
    assert [len(TOOLS[t].items) for t in ("rob2_cluster", "rob2_crossover", "quips", "probast", "jbi_case_series", "jbi_cross_sectional")] == [6, 6, 6, 7, 10, 8]


def test_each_new_tool_can_be_used_on_a_paper(web):  # noqa: F811
    client, base, pid, path, study, me = web
    tools = {t["id"] for t in client.get(f"{base}/risk-of-bias").json()["tools"]}
    assert {"rob2_cluster", "rob2_crossover", "quips", "probast", "jbi_case_series", "jbi_cross_sectional"} <= tools
    for tool, answers, overall in (("quips", ["low"] * 4 + ["moderate", "high"], "high"), ("probast", ["low"] * 7, "low"), ("rob2_cluster", ["low"] * 6, "low"),
                                   ("jbi_cross_sectional", ["yes"] * 7 + ["unclear"], "moderate")):
        made = client.post(f"{base}/risk-of-bias", json={"id": study, "tool": tool, "answers": answers, "overall": overall, "note": "", "reviewer_id": me})
        assert made.status_code == 200, made.text
        assert made.json()["papers"][0]["judgement"]["tool"] == tool
        assert client.get(f"{base}/risk-of-bias/{tool}.svg").status_code == 200
    wrong = client.post(f"{base}/risk-of-bias", json={"id": study, "tool": "quips", "answers": ["low"] * 6, "overall": "high", "note": "", "reviewer_id": me})
    assert wrong.status_code == 400 and "QUIPS" in wrong.json()["error"]


def test_tables_of_the_new_tools_are_known_by_the_names_of_their_parts():
    quips = ["study participation", "study attrition", "prognostic factor measurement", "outcome measurement", "study confounding", "statistical analysis and reporting"]
    assert read.bias_tool(6, {"low", "moderate"}, quips) == "quips"
    assert read.bias_tool(7, {"low", "high"}, ["participants", "predictors", "outcome", "analysis", "applicability participants", "applicability predictors", "applicability outcome"]) == "probast"
    assert read.bias_tool(6, {"low"}, ["d1 randomisation", "d1b timing of identification or recruitment", "d2", "d3", "d4", "d5"]) == "rob2_cluster"
    assert read.bias_tool(6, {"low"}, ["d1", "ds period and carryover effects", "d2", "d3", "d4", "d5"]) == "rob2_crossover"


# ---- Part 4: more checks for missing studies ----

from meta_engine.analysis.accuracy import StudyAccuracy, deeks_test  # noqa: E402
from meta_engine.analysis.small_study import _irwin_hall_cdf, copas, p_curve, p_uniform  # noqa: E402


def _biased(seed=3):
    rng = np.random.default_rng(seed)
    se = rng.uniform(0.05, 0.6, 80)
    y = rng.normal(0.1, np.sqrt(se**2 + 0.01))
    keep = (y / se > 1.96) | (se < 0.2)
    return y[keep], se[keep] ** 2


def test_p_curve_by_hand():
    y, v = np.array([0.5, 0.8, 0.3, -0.2]), np.array([0.04, 0.04, 0.04, 0.04])  # z = 2.5, 4, 1.5, -1
    c = p_curve(y, v, 0.4)
    from meta_engine.analysis.engine import norm_cdf, norm_ppf

    pp = [2 * (1 - norm_cdf(z)) / 0.05 for z in (2.5, 4.0)]
    assert c.k == 2 and math.isclose(c.z_skew, sum(norm_ppf(p) for p in pp) / math.sqrt(2), rel_tol=1e-9)
    with pytest.raises(ValueError, match="at least 2 significant"):
        p_curve(np.array([0.1, 0.2]), np.array([0.04, 0.04]), 0.15)


def test_irwin_hall_and_p_uniform():
    assert math.isclose(_irwin_hall_cdf(1.0, 2), 0.5) and math.isclose(_irwin_hall_cdf(0.5, 1), 0.5) and math.isclose(_irwin_hall_cdf(1.5, 3), 0.5)
    y, v = _biased()
    u = p_uniform(y, v, 0.3)
    assert u.ci_lower < u.estimate < u.ci_upper and 0 <= u.p_effect <= 1
    flipped = p_uniform(-y, v, -0.3)
    assert math.isclose(flipped.estimate, -u.estimate, rel_tol=1e-6) and math.isclose(flipped.ci_lower, -u.ci_upper, rel_tol=1e-6)


def test_copas_pulls_the_effect_down_as_fewer_small_studies_are_published():
    y, v = _biased()
    rows = copas(y, v)
    assert len(rows) >= 4 and rows[0].published > rows[-1].published
    assert rows[-1].estimate < rows[0].estimate and rows[-1].missing > rows[0].missing
    with pytest.raises(ValueError, match="at least 5 studies"):
        copas(y[:3], v[:3])


def test_deeks_test_by_hand():
    rows = [(20, 5, 4, 60), (35, 10, 6, 90), (12, 3, 5, 40), (50, 20, 8, 150), (8, 2, 2, 25), (25, 0, 3, 70)]
    studies = [StudyAccuracy(f"S{i}", *r, None, None) for i, r in enumerate(rows)]  # type: ignore[arg-type]
    d = deeks_test(studies)
    tp, fp, fn, tn = (np.array([r[j] + (0.5 if 0 in r else 0) for r in rows], dtype=float) for j in range(4))
    ess = 4 * (tp + fn) * (fp + tn) / (tp + fn + fp + tn)
    x, y = 1 / np.sqrt(ess), np.log(tp * tn / (fp * fn))
    w = ess
    xm, ym = np.sum(w * x) / np.sum(w), np.sum(w * y) / np.sum(w)
    slope = np.sum(w * (x - xm) * (y - ym)) / np.sum(w * (x - xm) ** 2)
    assert math.isclose(d.slope, slope, rel_tol=1e-9) and 0 < d.p < 1 and d.k == 6


def test_the_new_checks_reach_the_result(web):  # noqa: F811
    client, base, *_ = web
    y, v = _biased()
    rows = [{"label": f"Made-up {i}", "estimate": f"{math.exp(a):.4f}", "se_estimate": f"{math.sqrt(b):.4f}"} for i, (a, b) in enumerate(zip(y, v))]
    made = client.post(f"{base}/analysis", json={"outcome": "Made-up bias", "type": "adjusted", "measure": "OR", "rows": rows, "checked": True})
    assert made.status_code == 200, made.text
    b = client.get(f"{base}/analysis/{made.json()['id']}").json()["more_bias"]
    assert b["p_curve"]["k"] >= 2 and "estimate" in b["p_uniform"] and len(b["copas"]["rows"]) >= 4
