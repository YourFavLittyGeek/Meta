"""The other models in the app, and cluster and crossover trials."""

from __future__ import annotations

import io
from xml.etree import ElementTree

import openpyxl
import pytest

from meta_engine.analysis import r_script
from meta_engine.analysis.dataset import build_study_inputs, create_outcome_fields, guess_field_map
from meta_engine.analysis.engine import compute_study_effect, run_meta_analysis
from meta_engine.analysis.models import CIMethod, EffectMeasure, Estimator, MetaAnalysisConfig, OutcomeType, StudyInput
from meta_engine.core.db import Database
from meta_engine.web.appraisal import participants
from tests.test_phase16_appraisal import web  # noqa: F401
from tests.test_phase39_web import on  # noqa: F401

NET = [
    {"study": s, "treatment": t, "events": str(e), "total": str(n)} for s, t, e, n in (
        ("Ada 2001", "Placebo", 20, 100), ("Ada 2001", "Drug A", 12, 100), ("Bell 2003", "placebo ", 31, 150), ("Bell 2003", "Drug B", 18, 148), ("Cole 2005", "Drug A", 14, 120), ("Cole 2005", "Drug B", 15, 118),
        ("Dahl 2008", "Placebo", 9, 60), ("Dahl 2008", "Drug A", 4, 61), ("Dahl 2008", "Drug B", 0, 59), ("Ekman 2010", "Placebo", 40, 200), ("Ekman 2010", "Drug A", 29, 205), ("None 2011", "Placebo", 0, 20), ("None 2011", "Drug <B>", 0, 20),
    )
]
MANY = [
    {"study": s, "result": r, "ratio": str(v), "low": str(lo), "high": str(hi)} for s, r, v, lo, hi in (
        ("Ada", "3 months", 0.8, 0.6, 1.07), ("Ada", "12 months", 0.7, 0.5, 0.98), ("Bell", "3 months", 0.9, 0.7, 1.16), ("Cole", "6 months", 0.6, 0.4, 0.9), ("Cole", "", 0.65, 0.45, 0.94), ("Dahl", "6 months", 1.1, 0.8, 1.51))
]
DOSE = [
    {"study": s, "dose": str(d), "cases": str(c), "total": str(n), "ratio": r, "low": lo, "high": hi} for s, d, c, n, r, lo, hi in (
        ("Ada", 0, 40, 1000, "1", "", ""), ("Ada", 5, 50, 1000, "1.25", "0.83", "1.88"), ("Ada", 12, 70, 1000, "1.80", "1.23", "2.63"),
        ("Bell", 1, 60, 1500, "", "", ""), ("Bell", 6, 80, 1500, "1.30", "0.94", "1.80"), ("Bell", 15, 120, 1500, "2.05", "1.52", "2.77"), ("Cole", 0, 30, 900, "1", "", ""), ("Cole", 4, 33, 900, "1.12", "0.69", "1.82"), ("Cole", 10, 45, 900, "1.45", "0.92", "2.28"))
]
CASES = [("network", "OR", NET, {}), ("several", "RATIO", MANY, {"rho": "0.5"}), ("dose", "ci", DOSE, {"unit": "g per day", "step": "5"}), ("dose", "ci", DOSE, {"shape": "curve"})]


def go(client, base, kind, measure, rows, options, **more):
    return client.post(f"{base}/models", json={"kind": kind, "input": measure, "outcome": "Relapse & more", "rows": rows, "options": options, "checked": True} | more)


def test_everything_in_the_app(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    assert [f["id"] for f in client.get(f"{base}/models").json()] == ["network", "several", "dose"] == client.get(f"{base}/analysis").json()["models"]
    for kind, measure, rows, options in CASES:
        made = go(client, base, kind, measure, rows, options)
        assert made.status_code == 200, made.text
        a = f"{base}/models/{made.json()['id']}"
        view = client.get(a).json()
        assert "biostatistician" in view["warnings"][0] and view["rows"] == rows or kind == "network"
        for p in view["pictures"]:
            svg = client.get(f"{a}/{p['id']}.svg").text
            ElementTree.fromstring(svg)
            assert "nan" not in svg and "Relapse &amp; more" in svg
        book = openpyxl.load_workbook(io.BytesIO(client.get(f"{a}/model.xlsx").content))
        assert {"Result", "Numbers", "Table 1"} <= set(book.sheetnames)
        assert "R beside Murph" in client.get(f"{a}/model.R").text and client.get(f"{a}/other.svg").status_code == 404
    history = client.get(f"{base}/analysis").json()["history"]
    assert len(history) == 4 and all(h["id"].startswith("mod-") for h in history)
    listed = [f for f in client.get(f"{base}/files").json() if f["path"].startswith("models/")]
    assert len(listed) == 6 + 8 and all(client.get(f"{base}/{f['path']}").status_code == 200 for f in listed)
    assert client.get(f"{base}/files.zip").status_code == 200
    draft = client.get(f"{base}/draft").text
    assert "network meta-analysis with a random-effects model" in draft and "three-level" in draft and "Greenland and Longnecker" in draft
    assert "biostatistician should look at it" in client.get(f"{base}/final-check").text


def test_a_network_reads_names_and_zeros(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    view = client.get(f"{base}/models/{go(client, base, 'network', 'OR', NET, {}).json()['id']}").json()
    assert view["headline"] == "3 treatments in 5 studies" and view["options"]["reference"] == "Placebo"
    words = " ".join(view["warnings"])
    assert "0.5 was added" in words and "Dahl 2008" in words and "Left out" in words and "None 2011" in words
    first = view["tables"][0]
    assert first["title"] == "Compared with Placebo" and float(first["rows"][0][3]) >= float(first["rows"][1][3])
    lower = {r[0]: float(r[3]) for r in first["rows"]}
    higher = {r[0]: float(r[3]) for r in client.get(f"{base}/models/{go(client, base, 'network', 'OR', NET, {'better': 'higher'}).json()['id']}").json()["tables"][0]["rows"]}
    assert all(lower[t] == pytest.approx(1 - higher[t], abs=0.011) for t in lower)


@pytest.mark.parametrize(("kind", "measure", "rows", "options", "says"), [
    ("network", "OR", [dict(NET[0], events="200")], {}, "not more than the total"), ("network", "OR", [dict(NET[0], treatment="")], {}, "name the treatment"),
    ("network", "OR", NET, {"reference": "Drug Z"}, "not in the table"), ("several", "RATIO", [dict(MANY[0], low="-1")], {}, "above 0"), ("several", "RATIO", [dict(MANY[0], ratio="abc")], {}, "not a number"),
    ("several", "RATIO", MANY, {"rho": "1.5"}, "below 1"), ("dose", "ci", [dict(DOSE[1], low="", high="")], {}, "has no interval"), ("dose", "ci", DOSE, {"reference": "400"}, "which the studies cover"), ("dose", "xx", DOSE, {}, "no such analysis"),
])
def test_mistakes_are_named(web, on, kind, measure, rows, options, says) -> None:  # noqa: F811
    client, base, *_ = web
    r = go(client, base, kind, measure, rows, options)
    assert r.status_code == 400 and says in r.json()["error"], r.text


def test_off_at_first_and_never_unchecked(web, monkeypatch) -> None:  # noqa: F811
    client, base, *_ = web
    assert client.get(f"{base}/models").json() == [] and go(client, base, *CASES[0]).status_code == 400


def test_unchecked_numbers_are_refused(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    assert "Confirm" in go(client, base, *CASES[0], checked=False).json()["error"]


# ---- Cluster and crossover trials ----


def study(**k) -> StudyInput:
    return StudyInput(study_id=k.pop("i", "a"), label=k.pop("label", "A"), human_verified=True, **k)


def test_a_cluster_trial_counts_as_fewer_people() -> None:
    # The design effect is 1 + (29.5 - 1) x 0.02 = 1.57
    counts = dict(events_treat=63, total_treat=295, events_ctrl=84, total_ctrl=330)
    for m in (EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.RD):
        plain, adjusted = (compute_study_effect(study(**counts, **more), m)[0] for more in ({}, {"cluster_size": 29.5, "icc": 0.02}))
        assert adjusted.estimate == pytest.approx(plain.estimate) and adjusted.variance == pytest.approx(plain.variance * 1.57)
    assert adjusted.raw_inputs["total_treat"] == pytest.approx(295 / 1.57) and adjusted.raw_inputs["people"] == 625
    hr = dict(hr=0.8, ci_lower_hr=0.6, ci_upper_hr=1.07)
    plain, adjusted = (compute_study_effect(study(**hr, **more), EffectMeasure.HR)[0] for more in ({}, {"cluster_size": 21, "icc": 0.05}))
    assert adjusted.variance == pytest.approx(2 * plain.variance) and adjusted.estimate == pytest.approx(plain.estimate)
    values = dict(mean_treat=5, sd_treat=2, n_treat=100, mean_ctrl=6, sd_ctrl=2, n_ctrl=100)
    plain, adjusted = (compute_study_effect(study(**values, **more), EffectMeasure.MD)[0] for more in ({}, {"cluster_size": 11, "icc": 0.1}))
    assert adjusted.variance == pytest.approx(2 * plain.variance)
    assert "both the people" in compute_study_effect(study(**values, icc=0.1), EffectMeasure.MD)[1]


def test_a_crossover_trial_is_analysed_as_pairs() -> None:
    values = dict(mean_treat=5, sd_treat=2, n_treat=30, mean_ctrl=6, sd_ctrl=3, n_ctrl=30)
    e = compute_study_effect(study(**values, pair_r=0.5), EffectMeasure.MD)[0]
    assert e.variance == pytest.approx((4 + 9 - 6) / 30) and e.raw_inputs["people"] == 30
    # Cochrane Handbook 23.2.7.2
    e = compute_study_effect(study(**values, pair_r=0.5), EffectMeasure.SMD)[0]
    assert e.variance == pytest.approx((1 / 30 + e.estimate**2 / 60) * 2 * 0.5)
    assert "same number" in compute_study_effect(study(**values | {"n_ctrl": 29}, pair_r=0.5), EffectMeasure.MD)[1]
    assert "both a cluster" in compute_study_effect(study(**values, pair_r=0.5, cluster_size=5, icc=0.1), EffectMeasure.MD)[1]


def mixed() -> list[StudyInput]:
    values = dict(mean_treat=5.0, sd_treat=2.0, mean_ctrl=6.0, sd_ctrl=2.5)
    return [study(i=str(i), label=f"S{i}", **values | {"mean_treat": 4.6 + i / 4}, n_treat=30 + i, n_ctrl=30 + i, **({"cluster_size": 12.0, "icc": 0.05} if i == 1 else {"pair_r": 0.6} if i == 2 else {})) for i in range(6)]


def test_they_are_pooled_with_others_and_named() -> None:
    r = run_meta_analysis(mixed(), MetaAnalysisConfig(outcome_type=OutcomeType.CONTINUOUS, effect_measure=EffectMeasure.MD, estimator=Estimator.REML, ci_method=CIMethod.HKSJ))
    assert any("Cluster trials" in w and "S1" in w for w in r.warnings) and any("Crossover trials" in w and "S2" in w for w in r.warnings)
    assert participants(r) == sum(2 * (30 + i) for i in range(6)) - 32  # a person in a crossover trial counts once
    script = r_script.write(r)
    assert "pair = c(" in script and "ifelse(is.na(pair)" in script


def test_their_columns_come_with_the_switch(web, on, tmp_path) -> None:  # noqa: F811
    client, base, pid, path, *_ = web
    assert client.post(f"{base}/fields", json={"outcome": "Pain", "outcome_type": "continuous"}).json()["created"] == 9
    columns = next(t for t in client.get(f"{base}/analysis").json()["types"] if t["id"] == "continuous")["columns"]
    assert {"cluster_size", "icc", "pair_r"} <= {c["id"] for c in columns}
    with Database(path) as db:
        assert len(create_outcome_fields(db, pid, "Other", OutcomeType.CONTINUOUS)) == 6
        fields = db.list_extraction_fields(pid)
        assert "icc" in guess_field_map(fields, "Pain", OutcomeType.CONTINUOUS) and "icc" not in guess_field_map(fields, "Other", OutcomeType.CONTINUOUS)
        build_study_inputs(db, pid, "Pain", OutcomeType.CONTINUOUS, guess_field_map(fields, "Pain", OutcomeType.CONTINUOUS))


def test_scripts(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    for case in CASES:
        script = client.get(f"{base}/models/{go(client, base, *case).json()['id']}/model.R").text
        assert script.isascii() and "Relapse & more" in script
