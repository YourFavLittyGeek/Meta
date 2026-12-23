"""Risk of bias and GRADE: recorded as the reviewer's judgements, and used by the analysis."""

from __future__ import annotations

import io

import openpyxl
import pytest
from starlette.testclient import TestClient

from meta_engine.analysis.appraisal import RiskOfBias, save_risk_of_bias, suggest_overall
from meta_engine.analysis.dataset import build_study_inputs, create_outcome_fields, guess_field_map
from meta_engine.analysis.models import OutcomeType
from meta_engine.core.db import Database
from meta_engine.core.models import CanonicalStudy, StudyStatus
from meta_engine.web.server import create_app

DOWN = ("risk_of_bias", "inconsistency", "indirectness", "imprecision", "publication_bias")


@pytest.fixture
def web(tmp_path):
    path = tmp_path / "a.db"
    client = TestClient(create_app(path), base_url="http://127.0.0.1")
    body = {"title": "T", "framework": "pico", "elements": {"population": "adults"}, "inclusion": [], "exclusion": []}
    pid = client.post("/api/projects", json=body).json()["id"]
    base = f"/api/projects/{pid}"
    with Database(path) as db:
        row = CanonicalStudy(project_id=pid, title="Trial <one>", status=StudyStatus.INCLUDED)
        db.upsert_canonical_study(row)
        study = row.study_id
    me = client.post(f"{base}/reviewers", json={"name": "Me"}).json()["id"]
    return client, base, pid, path, study, me


def test_risk_of_bias_is_saved_and_reaches_the_analysis(web) -> None:
    client, base, pid, path, study, me = web
    assert client.get(f"{base}/risk-of-bias").json()["default_tool"] == "rob2"
    body = {"id": study, "tool": "rob2", "answers": ["low", "low", "high", "low", "low"], "overall": "high", "note": "", "reviewer_id": me}
    for change in ({"reviewer_id": ""}, {"answers": ["low"]}, {"answers": ["bad"] * 5}, {"overall": ""}, {"tool": "x"}, {"overall": "low"}):
        assert client.post(f"{base}/risk-of-bias", json=body | change).status_code == 400
    assert client.post(f"{base}/risk-of-bias", json=body | {"id": "other"}).status_code == 404
    assert client.post(f"{base}/risk-of-bias", json=body).json()["papers"][0]["judgement"]["overall"] == "high"
    changed = client.post(f"{base}/risk-of-bias", json=body | {"overall": "some concerns", "note": "Little data missing"}).json()
    assert changed["papers"][0]["judgement"]["overall"] == "some concerns"
    assert next(s for s in client.get(base).json()["stages"] if s["name"] == "Risk of bias")["info"] == "1 of 1 papers"
    figure = client.get(f"{base}/risk-of-bias/rob2.svg")
    assert figure.status_code == 200 and "Trial &lt;one&gt;" in figure.text and "<one>" not in figure.text
    assert client.get(f"{base}/risk-of-bias/robins_i.svg").status_code == 404
    with Database(path) as db:
        assert sum(e.entity_type == "risk_of_bias" for e in db.list_audit_events(pid)) == 2  # both are kept
        fields = create_outcome_fields(db, pid, "Death", OutcomeType.BINARY)
        rows = build_study_inputs(db, pid, "Death", OutcomeType.BINARY, guess_field_map(fields, "Death", OutcomeType.BINARY)).studies
        assert rows[0].risk_of_bias == "some concerns"
        with pytest.raises(ValueError, match="name"):
            save_risk_of_bias(db, pid, study, RiskOfBias(tool="rob2", answers=["low"] * 5, overall="low", reviewer_id="nobody"))


@pytest.mark.parametrize(("tool", "answers", "overall"), [
    ("rob2", ["low"] * 5, "low"), ("rob2", ["low", "some concerns"], "some concerns"), ("rob2", ["some concerns", "high"], "high"),
    ("robins_i", ["low", "moderate"], "moderate"), ("robins_i", ["serious", "critical"], "critical"),
    ("robins_i", ["moderate", "no information"], "no information"), ("jbi_prevalence", ["no"], None),
])
def test_overall_follows_the_rule_of_the_tool(tool, answers, overall) -> None:
    assert suggest_overall(tool, answers) == overall


def _analyse(client, base, **extra) -> str:
    rows = [
        {"label": f"S{i}", "events_treat": str(a), "total_treat": "100", "events_ctrl": str(c), "total_ctrl": "100", "risk_of_bias": "high" if i == 0 else "low"}
        for i, (a, c) in enumerate([(10, 20), (12, 25), (8, 15), (20, 22)])
    ]
    body = {"outcome": "=Death", "type": "binary", "measure": "RR", "model": "random", "rows": rows, "checked": True} | extra
    return client.post(f"{base}/analysis", json=body).json()["id"]


def test_grade_and_summary_of_findings(web) -> None:
    client, base, *_, me = web
    aid = _analyse(client, base)
    result = client.get(f"{base}/analysis/{aid}").json()
    assert result["hartung_knapp"] and result["without_high_risk"][0]["studies"] == 3
    hints = {d["id"]: d["hint"] for d in result["grade"]["down"]}
    assert "800 people" in hints["imprecision"] and "4 of 4 studies judged" in hints["risk_of_bias"]
    assert client.get(f"{base}/summary").json() == [] and client.get(f"{base}/summary.xlsx").status_code == 404

    def rate(start="high", who=me, **ratings):
        full = {k: {"levels": 0, "reason": ""} for k in DOWN} | {k: {"levels": n, "reason": why} for k, (n, why) in ratings.items()}
        return client.post(f"{base}/analysis/{aid}/grade", json={"start": start, "ratings": full, "reviewer_id": who})

    assert rate(imprecision=(-1, "Few events")).json()["saved"]["certainty"] == "Moderate"
    assert rate(imprecision=(-2, "a"), inconsistency=(-2, "b")).json()["saved"]["certainty"] == "Very low"
    assert rate("low", large_effect=(2, "RR below 0.2")).json()["saved"]["certainty"] == "High"
    refused = [
        rate(imprecision=(-1, "")), rate(imprecision=(1, "x")), rate(large_effect=(1, "x")), rate("low", large_effect=(1, "x"), imprecision=(-1, "x")),
        rate("low", dose_response=(2, "x")), rate(imprecision=(-3, "x")), rate(imprecision=(None, "x")), rate(other=(0, "")), rate("?"), rate(who=""),
    ]
    assert [r.status_code for r in refused] == [400] * len(refused)
    rate(imprecision=(-1, "Few events"))
    row = client.get(f"{base}/summary").json()[0]
    assert (row["certainty"], row["people"], row["reasons"]) == ("Moderate", 800, ["Imprecision: lowered by 1. Few events"])
    sheet = openpyxl.load_workbook(io.BytesIO(client.get(f"{base}/summary.xlsx").content)).active
    assert sheet["A2"].value == "'=Death"  # never a formula


def test_interval_choice(web) -> None:
    client, base, *_ = web
    assert client.get(f"{base}/analysis/{_analyse(client, base, ci_method='normal')}").json()["hartung_knapp"] is False
    assert client.get(f"{base}/analysis/{_analyse(client, base, model='fixed')}").json()["hartung_knapp"] is False
    rows = [{"label": f"S{i}", "events": str(5 + i), "total": "50"} for i in range(4)]
    single = client.get(f"{base}/analysis/{_analyse(client, base, type='proportion', measure='PLOGIT', rows=rows)}").json()
    assert single["hartung_knapp"] is False and single["bias_valid"] is False and single["grade"]["up"] == []
