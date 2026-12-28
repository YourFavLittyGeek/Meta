"""The advanced methods in the app: off by default, saved with their values, and refused where they do not fit."""

from __future__ import annotations

import io

import openpyxl
import pytest

from meta_engine.analysis.engine import list_analysis_history
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.web.methods import METHODS, setting
from tests.test_phase16_appraisal import web  # noqa: F401


@pytest.fixture
def on(monkeypatch):
    for m in METHODS:
        monkeypatch.setenv(setting(m).upper(), "true")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def rows(k=12):
    return [
        {"label": f"Trial{i} {2001 + i}", "events_treat": str(8 + i), "total_treat": str(90 + 7 * i), "events_ctrl": str(14 + (i * 5) % 9), "total_ctrl": str(95 + 6 * i),
         "subgroup": "Asia" if i % 2 else "Europe", "risk_of_bias": "low"} for i in range(k)
    ]


def analyse(client, base, **extra) -> str:
    body = {"outcome": "=Death", "type": "binary", "measure": "OR", "model": "random", "rows": rows(), "checked": True} | extra
    return f"{base}/analysis/{client.post(f'{base}/analysis', json=body).json()['id']}"


def test_everything_is_off_at_first(web) -> None:  # noqa: F811
    client, base, *_ = web
    a = analyse(client, base)
    assert set(client.get(f"{a}/further").json().values()) == {None}
    assert client.post(f"{a}/regression", json={"covariates": ["year"]}).status_code == 400
    assert client.get(f"{a}/contour.svg").status_code == 400 and client.get(f"{a}/further.xlsx").status_code == 404
    listed = client.get("/api/settings").json()["methods"]
    assert {m["id"] for m in listed} == set(METHODS) and not any(m["on"] for m in listed)


def test_all_methods_on_one_analysis(web, on) -> None:  # noqa: F811
    client, base, pid, path, *_ = web
    a = analyse(client, base)
    d = client.get(f"{a}/further").json()
    assert [t["name"] for t in d["small_study"]["rows"]] == ["Harbord", "Peters"] and len(d["influence"]["rows"]) == 12
    steps = d["cumulative"]["rows"]
    assert [s["year"] for s in steps] == list(range(2001, 2013))
    result = client.get(a).json()
    assert result["main"].replace("95% CI ", "") == steps[-1]["result"]  # the last step is the whole analysis
    assert [o["id"] for o in d["regression"]["offered"]] == ["year", "subgroup"]  # risk of bias is the same everywhere

    made = client.post(f"{a}/regression", json={"covariates": ["year"]}).json()["regression"]["saved"]
    assert made[0]["bubble"] and made[0]["scale"] == "The odds ratio is multiplied by (95% CI)" and not made[0]["outdated"]
    picture = client.get(f"{a}/regression/{made[0]['id']}/bubble.svg")
    assert picture.status_code == 200 and picture.text.count("<circle") == 12
    made = client.post(f"{a}/regression", json={"covariates": ["subgroup", "year"]}).json()["regression"]["saved"]
    assert len(made) == 2 and made[0]["rows"][0]["name"] == "Subgroup in the analysis: Europe instead of Asia" and "fewer than 10" in made[0]["warnings"][0]
    assert client.get(f"{a}/regression/{made[0]['id']}/bubble.svg").status_code == 404
    assert client.get(f"{a}/contour.svg").text.count("<circle") == 12
    book = openpyxl.load_workbook(io.BytesIO(client.get(f"{a}/further.xlsx").content))
    assert book.sheetnames == ["Small-study tests", "Influence", "Cumulative", "Meta-regression"]
    with Database(path) as db:
        assert len(list_analysis_history(db, pid)) == 1  # the analysis itself is untouched


def test_refusals_say_why(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    a = analyse(client, base, rows=rows(4), measure="RR")
    d = client.get(f"{a}/further").json()
    assert "odds ratios" in d["small_study"]["problem"]
    for wanted in ([], ["other"], ["year", "year"], "year", ["year", "subgroup", "a", "b"]):
        assert client.post(f"{a}/regression", json={"covariates": wanted}).status_code == 400, wanted
    assert "at least 5 studies" in client.post(f"{a}/regression", json={"covariates": ["year", "subgroup"]}).json()["error"]
    small = analyse(client, base, rows=rows(4))
    assert "at least 10" in client.get(f"{small}/further").json()["small_study"]["problem"]
    nameless = [r | {"label": f"T{i}"} for i, r in enumerate(rows(4))]
    assert "year of publication is missing" in client.get(f"{analyse(client, base, rows=nameless)}/further").json()["cumulative"]["problem"]
    mh = analyse(client, base, model="fixed", fixed_method="MH")
    assert "inverse-variance" in client.get(f"{mh}/further").json()["influence"]["problem"]


def test_one_group_results(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    share = [{"label": f"S{i} {2001 + i}", "events": str(5 + 3 * i % 11), "total": "50"} for i in range(6)]
    a = analyse(client, base, type="proportion", measure="PLOGIT", rows=share)
    d = client.get(f"{a}/further").json()
    assert d["small_study"] is None and client.get(f"{a}/contour.svg").status_code == 404 and len(d["cumulative"]["rows"]) == 6
    made = client.post(f"{a}/regression", json={"covariates": ["year"]}).json()["regression"]["saved"][0]
    assert made["scale"].startswith("The odds are multiplied") and any("logit" in w for w in made["warnings"])
