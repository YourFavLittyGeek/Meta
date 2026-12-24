"""Accuracy of a test: the bivariate model against lme4 on 3 published examples and 200 random sets, and the app around it."""

from __future__ import annotations

import io
import json
import math
import os
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from meta_engine.analysis.accuracy import bivariate, per_thousand
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from tests.test_phase16_appraisal import web  # noqa: F401
from tests.test_phase39_web import on  # noqa: F401

REF = json.loads((Path(__file__).parent / "reference" / "accuracy_lme4.json").read_text())
# "0/1" checks all 200 sets, which takes about 2 minutes. The usual run takes every tenth one
START, STEP = (int(n) for n in os.environ.get("DALIL_SETS", "0/10").split("/"))


def fit(s):
    return bivariate([(f"S{i}", *c) for i, c in enumerate(zip(s["tp"], s["fp"], s["fn"], s["tn"]))])


def equal(s) -> bool:
    """False when lme4 stopped before the top, which it says itself."""
    r = fit(s)
    assert r.log_likelihood > s["ll"] - 1e-4
    if r.log_likelihood > s["ll"] + 1e-3:
        assert s["trouble"] and s["singular"]
        return False
    assert r.mean == pytest.approx(s["mean"], abs=2e-3) and r.sd == pytest.approx(s["sd"], abs=2e-3)
    if not s["singular"]:
        assert r.correlation == pytest.approx(s["rho"], abs=3e-3)
        mine = np.sqrt(np.diag(r.covariance))
        assert min(np.max(np.abs(mine / np.array(s[k]) - 1)) for k in ("se", "se_rough")) < 0.02
    return True


def test_random_sets_equal_lme4() -> None:
    assert len(REF["sets"]) == 200
    sets = REF["sets"][START::STEP]
    assert sum(not equal(s) for s in sets) <= max(1, len(sets) // 25)


@pytest.mark.parametrize("name", ["AuditC", "Dementia", "SAQ"])
def test_published_examples_equal_lme4(name) -> None:
    assert equal(REF["published"][name])


def test_ratios_intervals_and_regions() -> None:
    r = fit(REF["published"]["AuditC"])
    se, sp = r.sensitivity.value, r.specificity.value
    for i, f in ((r.positive_ratio, lambda a, b: math.log(a / (1 - b))), (r.negative_ratio, lambda a, b: math.log((1 - a) / b)), (r.odds_ratio, lambda a, b: math.log(a * b / (1 - a) / (1 - b)))):
        assert math.log(i.value) == pytest.approx(f(se, sp))
        ex = lambda x: 1 / (1 + math.exp(-x))  # noqa: E731
        g = lambda m: f(ex(m[0]), ex(m[1]))  # noqa: E731
        d = np.array([(g([r.mean[0] + 1e-5, r.mean[1]]) - g(r.mean)) / 1e-5, (g([r.mean[0], r.mean[1] + 1e-5]) - g(r.mean)) / 1e-5])
        assert math.log(i.high / i.low) / 2 == pytest.approx(1.959964 * math.sqrt(d @ np.array(r.covariance) @ d), rel=1e-4)
    inside = lambda region: all(0 <= v <= 1 for p in region for v in p)  # noqa: E731
    assert inside(r.confidence_region) and inside(r.prediction_region) and inside(r.curve)
    # The curve goes through the pooled point, and stays within what the studies observed
    x, y = np.array(r.curve).T
    assert np.interp(1 - sp, x, y) == pytest.approx(se, abs=2e-3) and x.max() <= max(1 - s.specificity.value for s in r.studies) + 1e-9
    p = per_thousand(r, 0.1)
    assert p["true_positive"].value + p["false_negative"].value == pytest.approx(100) and p["false_positive"].value + p["true_negative"].value == pytest.approx(900)


@pytest.mark.parametrize(("rows", "why"), [
    ([("A", 5, 1, 2, 9)] * 3, "at least 4"),
    ([(n, 20, 3, 0, 50 + i) for i, n in enumerate("ABCDEF")], "sensitivity"),
    ([("A", 0, 1, 0, 9), *[("B", 5, 1, 2, 9)] * 4], "people with the disease"),
    ([("A", -1, 1, 5, 9), *[("B", 5, 1, 2, 9)] * 4], "below 0"),
])
def test_impossible_data_is_refused(rows, why) -> None:
    with pytest.raises(ValueError, match=why):
        bivariate(rows)


def test_extreme_data_gives_an_error_or_finite_numbers() -> None:
    rng = np.random.default_rng(7)
    failed = 0
    for _ in range(12):
        k = int(rng.integers(4, 7))
        ill, well = rng.integers(1, 12, k), rng.integers(1, 12, k)
        tp, tn = rng.binomial(ill, 0.97), rng.binomial(well, 0.95)
        try:
            r = bivariate([(f"S{i}", int(tp[i]), int(well[i] - tn[i]), int(ill[i] - tp[i]), int(tn[i])) for i in range(k)])
        except ValueError as exc:
            failed += "did not converge" in str(exc) or "same extreme" in str(exc)
            continue
        for i in (r.sensitivity, r.specificity, r.positive_ratio, r.negative_ratio, r.odds_ratio):
            assert 0 <= i.low <= i.value <= i.high < math.inf
    assert failed


ROWS = [{"label": f"=S{i}" if i == 0 else f"S{i}", **{k: str(v) for k, v in zip(("tp", "fp", "fn", "tn"), c)}} for i, c in enumerate(zip(*(REF["published"]["AuditC"][k] for k in ("tp", "fp", "fn", "tn"))))]
BODY = {"outcome": "Risky drinking", "type": "accuracy", "measure": "ACCURACY", "rows": ROWS, "checked": True}


def test_off_at_first(web) -> None:  # noqa: F811
    client, base, *_ = web
    r = client.post(f"{base}/analysis", json=BODY)
    assert r.status_code == 400 and "Accuracy of a test is turned off" in r.json()["error"]


def test_in_the_app(web, on) -> None:  # noqa: F811
    client, base, pid, path, *_ = web
    aid = client.post(f"{base}/analysis", json=BODY).json()["id"]
    history = client.get(f"{base}/analysis").json()["history"]
    assert history[0]["id"] == aid and history[0]["measure"] == "ACCURACY" and not history[0]["outdated"]
    view = client.get(f"{base}/accuracy/{aid}?prevalence=10").json()
    assert view["studies"] == 14 and view["sensitivity"].startswith(f"{100 / (1 + math.exp(-REF['published']['AuditC']['mean'][0])):.1f}%")
    assert view["per_thousand"]["true_positive"].split()[0] == f"{float(view['sensitivity'].split('%')[0]):.0f}"
    assert client.get(f"{base}/accuracy/{aid}?prevalence=0").status_code == 400 and client.get(f"{base}/accuracy/{aid}?prevalence=x").status_code == 400
    assert client.get(f"{base}/accuracy/{aid}/sroc.svg").text.count("<circle") == 15  # 14 studies and the legend
    assert client.get(f"{base}/accuracy/{aid}/forest.svg").status_code == 200 and client.get(f"{base}/accuracy/{aid}/other.svg").status_code == 404
    book = openpyxl.load_workbook(io.BytesIO(client.get(f"{base}/accuracy/{aid}/accuracy.xlsx").content))
    assert book.sheetnames == ["Pooled", "Studies", "Model"] and book["Studies"]["A2"].value == "'=S0"
    paths = [f["path"] for f in client.get(f"{base}/files").json()]
    assert sum(f"accuracy/{aid}" in p for p in paths) == 3
    draft = client.get(f"{base}/draft").text
    assert "bivariate random-effects model" in draft and view["sensitivity"] in draft and "no saved analysis" not in draft
    check = client.get(f"{base}/final-check")
    assert check.status_code == 200 and "a biostatistician should look at it" in check.text
    with Database(path) as db:
        assert not db.list_audit_events(pid, entity_type="meta_analysis_run")


def test_a_review_of_test_accuracy(web, monkeypatch) -> None:  # noqa: F811
    client, base, *_ = web
    now = client.get(f"{base}/protocol").json()
    assert client.post(f"{base}/protocol", json={**now, "framework": "pird", "note": "A test and how accurate it is"}).status_code == 200
    rob = client.get(f"{base}/risk-of-bias").json()
    assert rob["default_tool"] == "quadas2" and not rob["missing_tool"]
    assert "until you turn that on" in client.get(f"{base}/analysis").json()["stop"]["text"]
    monkeypatch.setenv("METHOD_ACCURACY_ENABLED", "true")
    get_settings.cache_clear()
    try:
        assert client.get(f"{base}/analysis").json()["stop"] is None
        assert client.post(f"{base}/analysis", json=BODY).status_code == 200
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_the_rule_of_quadas_2() -> None:
    from meta_engine.analysis.appraisal import suggest_overall

    assert suggest_overall("quadas2", ["low"] * 4 + ["high"] * 3) == "low"
    assert suggest_overall("quadas2", ["low", "unclear", "low", "low"] + ["low"] * 3) == "at risk"


def test_from_the_values_of_the_papers(tmp_path, on) -> None:  # noqa: F811
    import zipfile

    from starlette.testclient import TestClient

    from meta_engine.pipeline.fulltext import add_standalone_pdf
    from meta_engine.web.server import create_app
    from tests.test_phase11_fulltext_dataset import _build_text_pdf_bytes, _screened, _verify

    db, pid, _, rev = _screened(tmp_path / "t.db")
    client, base = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1"), f"/api/projects/{pid}"
    assert client.post(f"{base}/fields", json={"outcome": "Dementia", "outcome_type": "accuracy"}).status_code == 200
    names, reports = ("True positives", "False positives", "False negatives", "True negatives"), []
    for i, c in enumerate([(41, 13, 7, 92), (35, 9, 12, 81), (28, 22, 4, 63), (52, 15, 17, 118), (19, 6, 3, 57)]):
        text = f"Cohort {i}: {c[0]} true positives, {c[1]} false positives, {c[2]} false negatives and {c[3]} true negatives."
        reports.append(add_standalone_pdf(db, pid, f"Cohort {'ABCDE'[i]}", _build_text_pdf_bytes([[f"Methods of cohort {i}."], [text]])))
        _verify(db, pid, rev, reports[-1], "Dementia", dict(zip(names, c)))
    listed = client.get(f"{base}/analysis").json()
    assert {"name": "Dementia", "type": "accuracy"} in listed["outcomes"]
    made = client.post(f"{base}/analysis", json={"outcome": "Dementia", "type": "accuracy", "measure": "ACCURACY", "standalone": True})
    assert made.status_code == 200, made.text
    aid = made.json()["id"]
    view = client.get(f"{base}/accuracy/{aid}").json()
    assert view["studies"] == 5 and not view["outdated"] and view["people"] == [218, 476]
    with zipfile.ZipFile(io.BytesIO(client.get(f"{base}/files.zip").content)) as z:
        assert sum("ementia" in n for n in z.namelist()) == 3 and not any(n.startswith("Out of date") for n in z.namelist())

    fields = {f.name: f.field_id for f in db.list_extraction_fields(pid)}
    db.append_extraction_value_version(
        project_id=pid, field_id=fields["Dementia: True positives"], report_id=reports[0].report_id, raw_value="44", normalized_value="44",
        source_quote="x", page_number=2, is_human_verified=True, verified_by_reviewer_id=rev,
    )
    assert "numbers of 1 study changed" in " ".join(client.get(f"{base}/accuracy/{aid}").json()["outdated"])
    assert client.get(f"{base}/analysis").json()["history"][0]["outdated"]
    assert "out of date" in {s["name"]: s["again"] for s in client.get(base).json()["stages"]}["Analysis"]
    assert "The data changed" in client.get(f"{base}/today").text and "OUT OF DATE" in client.get(f"{base}/draft").text
    assert "out of date" in client.get(f"{base}/final-check").text
    db.close()
