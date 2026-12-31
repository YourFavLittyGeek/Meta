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
