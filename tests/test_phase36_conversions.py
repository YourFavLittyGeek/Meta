"""Mean and SD from a median, SE or interval: equal to R, tied to a quote, and always named."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from openpyxl import load_workbook
from starlette.testclient import TestClient

from meta_engine.analysis.convert import KINDS, to_mean_sd
from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase9_review_flow import _seed, _study_of

ROWS = [line.split(";") for line in (Path(__file__).parent / "reference" / "conversions.csv").read_text().splitlines()]


def test_medians_equal_metafor() -> None:
    assert len(ROWS) == 240 and {r[0] for r in ROWS} == {"iqr", "range", "five"} and {r[4] for r in ROWS} == {"0", "1"}
    for kind, n, given, expected, skewed in ROWS:
        found = to_mean_sd(kind, dict(zip(KINDS[kind][1], map(float, given.split(",")))), int(n))
        assert [found.mean, found.sd] == pytest.approx([float(x) for x in expected.split(",")], rel=1e-7), (kind, n, given)
        assert found.skewed == bool(int(skewed)), (kind, n, given)


def test_se_and_interval() -> None:
    assert to_mean_sd("se", {"mean": 5, "se": 0.4}, 25).sd == pytest.approx(2)
    # R: sqrt(20) * (12.3 - 8.1) / (2 * qt(.975, 19)) and sqrt(400) * 2 / (2 * qt(.975, 399))
    assert to_mean_sd("ci", {"low": 8.1, "mean": 10.2, "high": 12.3}, 20).sd == pytest.approx(4.487041, abs=1e-6)
    assert to_mean_sd("ci", {"low": 9, "mean": 10, "high": 11}, 400).sd == pytest.approx(10.17332, abs=1e-5)


@pytest.mark.parametrize(("kind", "x", "n"), [
    ("iqr", {"q1": 9, "median": 8, "q3": 12}, 30), ("iqr", {"q1": 8, "median": 9}, 30), ("iqr", {"q1": 8, "median": 9, "q3": 12}, 4), ("iqr", {"q1": 8, "median": 8, "q3": 8}, 30),
    ("five", {"min": 1, "q1": 8, "median": 8, "q3": 8, "max": 9}, 30), ("se", {"mean": 5, "se": 0}, 25), ("ci", {"low": 4, "mean": 3, "high": 5}, 25), ("x", {}, 25),
])
def test_impossible_numbers_are_refused(kind, x, n) -> None:
    with pytest.raises(ValueError):
        to_mean_sd(kind, x, n)


@pytest.fixture
def made(tmp_path):
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    client, b = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600"), f"/api/projects/{pid}"
    create_outcome_fields(db, pid, "Pain", OutcomeType.CONTINUOUS)
    study = _study_of(db, pid, raw["a"])
    client.post(f"{b}/decisions", json={"study_id": study, "stage": "abstract", "decision": "include", "reviewer_id": rev})
    text = [["Pain was 5 (IQR 3 to 8) in 40 treated people and 6 (3 to 8) in 42 controls."], ["Skewed: median 2, range 1 to 60."]]
    rid = client.post(f"{b}/pdfs?study_id={study}", content=_build_text_pdf_bytes(text), headers={"Content-Type": "application/pdf"}).json()
    client.post(f"{b}/decisions", json={"study_id": study, "stage": "fulltext", "decision": "include", "reviewer_id": rev})
    paper = client.get(f"{b}/fulltext").json()[0]["report"]
    assert rid
    yield client, f"{b}/papers/{paper}", b, db, pid, {f.name.partition(": ")[2]: f.field_id for f in db.list_extraction_fields(pid)}, rev
    db.close()


QUOTE = "Pain was 5 (IQR 3 to 8) in 40 treated people"


def _body(ids, rev, **more):
    return {"field_id": ids["SD, treatment"], "kind": "iqr", "numbers": {"q1": "3", "median": "5", "q3": "8"}, "n": "40", "quote": QUOTE, "page": 1, "reviewer_id": rev, "save": True} | more


def test_both_values_are_saved_with_what_they_came_from(made) -> None:
    client, p, b, db, pid, ids, rev = made
    shown = client.post(f"{p}/convert", json=_body(ids, rev, save=False)).json()
    assert shown["skewed"] is False and not db.map_effective_extraction_values(pid)
    fields = {f["label"]: f for f in client.post(f"{p}/convert", json=_body(ids, rev)).json()["fields"]}
    mean, sd = fields["Mean, treatment"], fields["SD, treatment"]
    assert (mean["value"], sd["value"], sd["status"]) == (shown["mean"], shown["sd"], "verified")
    assert "Lower quartile (Q1) 3" in sd["note"] and "Wan 2014" in sd["note"] and mean["checks"] == [] and mean["quote"] == QUOTE
    assert fields["N, treatment"]["value"] is None and fields["N, treatment"]["convertible"] is None and fields["Mean, control"]["convertible"] == {"n": ""}
    evidence = [[c.value for c in r] for r in load_workbook(io.BytesIO(client.get(f"{b}/extracted.xlsx").content))["Evidence"].iter_rows()]
    assert any(str(c).startswith("Confirmed. Calculated from") for r in evidence for c in r)

    # The number of people is corrected later
    client.post(f"{p}/verify", json={"field_id": ids["N, treatment"], "value": "42", "quote": "42 controls", "page": 1, "reviewer_id": rev})
    checks = next(f for f in client.get(p).json()["fields"] if f["label"] == "SD, treatment")["checks"]
    assert checks == ["This was calculated for 40 people, but N is 42 now. Calculate it again."]
    refused = client.post(f"{p}/convert", json=_body(ids, rev))
    assert refused.status_code == 400 and "The confirmed N of this group is 42" in refused.json()["error"]

    # A value typed over it is not a calculated one any more
    client.post(f"{p}/verify", json={"field_id": ids["SD, treatment"], "value": "3", "quote": QUOTE, "page": 1, "reviewer_id": rev})
    assert "Calculated" not in next(f for f in client.get(p).json()["fields"] if f["label"] == "SD, treatment")["note"]


def test_the_quote_has_to_show_the_numbers(made) -> None:
    client, p, b, db, pid, ids, rev = made
    for change in ({"quote": "in 42 controls"}, {"quote": "not in the paper"}, {"numbers": {"q1": "2", "median": "5", "q3": "8"}}, {"n": ""}, {"n": "4.5"}, {"field_id": ids["N, treatment"]}, {"reviewer_id": "x"}):
        assert client.post(f"{p}/convert", json=_body(ids, rev, **change)).status_code == 400, change
    skewed = _body(ids, rev, kind="range", numbers={"min": "1", "median": "2", "max": "60"}, quote="median 2, range 1 to 60", page=2)
    assert client.post(f"{p}/convert", json=skewed).status_code == 400
    assert not db.map_effective_extraction_values(pid)
    assert client.post(f"{p}/convert", json=skewed | {"despite_skew": True}).status_code == 200


def test_an_analysis_names_the_studies(made) -> None:
    client, p, b, db, pid, ids, rev = made
    client.post(f"{p}/convert", json=_body(ids, rev))
    client.post(f"{p}/convert", json=_body(ids, rev, field_id=ids["Mean, control"], numbers={"q1": "3", "median": "6", "q3": "8"}, n="42", quote="6 (3 to 8) in 42 controls"))
    for label, value in (("N, treatment", "40"), ("N, control", "42")):
        client.post(f"{p}/verify", json={"field_id": ids[label], "value": value, "quote": "in 40 treated people and 6 (3 to 8) in 42 controls", "page": 1, "reviewer_id": rev})
    made_ = client.post(f"{b}/analysis", json={"outcome": "Pain", "type": "continuous", "measure": "MD"}).json()
    warnings = client.get(f"{b}/analysis/{made_['id']}").json()["warnings"]
    assert any(w.startswith("Mean and SD calculated from median and quartiles") and "Smith 2020" in w for w in warnings)
