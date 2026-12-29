"""Two people who read the values of a paper independently: neither sees a value of the other before both are in."""

from __future__ import annotations

import io
import json

import pytest
from openpyxl import load_workbook
from starlette.testclient import TestClient

from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase9_review_flow import _seed, _study_of

QUOTE = "Pain was 5 (IQR 3 to 8) in 40 treated people"


@pytest.fixture
def made(tmp_path):
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    client, b = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600"), f"/api/projects/{pid}"
    create_outcome_fields(db, pid, "Pain", OutcomeType.CONTINUOUS)
    study = _study_of(db, pid, raw["a"])
    for stage in ("abstract", "fulltext"):
        if stage == "fulltext":
            client.post(f"{b}/pdfs?study_id={study}", content=_build_text_pdf_bytes([[f"{QUOTE} and 6 (3 to 8) in 42 controls."]]), headers={"Content-Type": "application/pdf"})
        client.post(f"{b}/decisions", json={"study_id": study, "stage": stage, "decision": "include", "reviewer_id": rev})
    paper = client.get(f"{b}/fulltext").json()[0]["report"]
    now = client.post(f"{b}/double", json={"on": True, "names": ["Ana", "Kim"], "values": True}).json()
    ids = {f.name.partition(": ")[2]: f.field_id for f in db.list_extraction_fields(pid)}
    yield client, b, f"{b}/papers/{paper}", ids, [r["id"] for r in now["reviewers"]], db, pid, rev
    db.close()


def _enter(client, p, ids, who, value, label="N, treatment", quote=QUOTE):
    return client.post(f"{p}/verify?reviewer={who}", json={"field_id": ids[label], "value": value, "quote": "" if value == "not reported" else quote, "page": 1, "reviewer_id": who})


def _field(client, p, who, label="N, treatment"):
    return next(f for f in client.get(f"{p}?reviewer={who}").json()["fields"] if f["label"] == label)


def test_nothing_shows_a_value_before_both_are_in(made) -> None:
    client, b, p, ids, (ana, kim), db, pid, rev = made
    # A suggestion of an AI would lead both to the same answer
    db.append_extraction_value_version(project_id=pid, field_id=ids["N, treatment"], report_id=p.rpartition("/")[2], raw_value="41", normalized_value="41", source_quote=QUOTE, page_number=1)
    assert _field(client, p, ana)["value"] is None

    assert _enter(client, p, ids, ana, "40").status_code == 200
    assert _field(client, p, ana)["status"] == "waiting"
    other = _field(client, p, kim)
    assert (other["status"], other["value"], other["opinions"]) == ("empty", None, [])
    seen = [e.payload for e in db.list_audit_events(pid, entity_type="own_value")]
    assert seen == [{"waiting": True, "outcome": ""}] and "40" not in json.dumps([e.payload for e in db.list_audit_events(pid) if e.entity_type == "own_value"])
    assert not any(v.is_human_verified for v in db.map_effective_extraction_values(pid).values())
    paper = client.get(b).json()["papers"][0]
    assert paper["verified"] == 0 and paper["entered"] == {ana: 1}

    # Written in another way, but the same number
    assert _enter(client, p, ids, kim, "40.0").status_code == 400, "a number of people is whole"
    assert _enter(client, p, ids, kim, "40").status_code == 200
    assert (_field(client, p, ana)["status"], _field(client, p, ana)["value"]) == ("verified", "40")


def test_a_difference_is_settled_together(made) -> None:
    client, b, p, ids, (ana, kim), db, pid, rev = made
    _enter(client, p, ids, ana, "3")
    _enter(client, p, ids, ana, "40")  # corrected before the other one is in
    _enter(client, p, ids, kim, "not reported")
    field = _field(client, p, kim)
    assert field["status"] == "differ" and [(o["reviewer"], o["value"]) for o in field["opinions"]] == [("Ana", "40"), ("Kim", "not reported")]
    stage = next(s for s in client.get(f"{b}/double").json()["stages"] if s["stage"] == "values")
    assert (stage["done"], stage["both"], stage["same"], stage["total"]) == ([1, 1], 1, 0, 6)
    book = load_workbook(io.BytesIO(client.get(f"{b}/reviewers.xlsx").content))
    assert [c.value for c in book["Values"][2]][3:9] == ["40", 1, "not reported", None, "No", "Not settled yet"]

    assert _enter(client, p, ids, kim, "40").status_code == 200
    assert _field(client, p, ana)["status"] == "verified"
    book = load_workbook(io.BytesIO(client.get(f"{b}/reviewers.xlsx").content))
    assert [c.value for c in book["Values"][2]][7:] == ["No", "40", "Kim"]
    stage = next(s for s in client.get(f"{b}/double").json()["stages"] if s["stage"] == "values")
    assert (stage["both"], stage["same"]) == (1, 0), "what they settled later does not make them agree"
    assert "0 of 1" in json.dumps(client.get(f"{b}/draft").json())


def test_only_the_two_can_enter_values_and_going_back_brings_them_out(made) -> None:
    client, b, p, ids, (ana, kim), db, pid, rev = made
    assert "Ana and Kim read the values independently" in _enter(client, p, ids, rev, "40").json()["error"]
    assert _enter(client, p, ids, ana, "40", quote="not there").status_code == 400
    _enter(client, p, ids, ana, "40")
    _enter(client, p, ids, ana, "42", "N, control", "6 (3 to 8) in 42 controls")
    _enter(client, p, ids, kim, "3", "N, control", "6 (3 to 8) in 42 controls")
    assert client.post(f"{b}/auto/papers/{p.rpartition('/')[2]}", json={"seen": {}, "reviewer_id": ana}).status_code == 400
    client.post(f"{b}/double", json={"on": False})
    assert _field(client, p, ana)["value"] == "40" and _field(client, p, ana)["status"] == "verified"
    assert _field(client, p, ana, "N, control")["status"] == "empty", "they differ, so one of them does not win by itself"


def test_a_calculated_value_keeps_its_numbers(made) -> None:
    client, b, p, ids, (ana, kim), db, pid, rev = made
    body = {"field_id": ids["SD, treatment"], "kind": "iqr", "numbers": {"q1": "3", "median": "5", "q3": "8"}, "n": "40", "quote": QUOTE, "page": 1, "save": True}
    for who in (ana, kim):
        assert client.post(f"{p}/convert?reviewer={who}", json=body | {"reviewer_id": who}).status_code == 200
    field = _field(client, p, ana, "SD, treatment")
    assert field["status"] == "verified" and "Lower quartile (Q1) 3" in field["note"]


def test_values_can_be_added_later(made) -> None:
    client, b, p, ids, (ana, kim), db, pid, rev = made
    client.post(f"{b}/double", json={"on": False})
    client.post(f"{b}/double", json={"on": True, "names": ["Ana", "Kim"]})
    since = db.double_screening(pid)["since"]
    assert client.get(f"{b}").json()["double_values"] is False
    assert client.post(f"{b}/double", json={"add": "values"}).json()["values"] is True
    assert db.double_screening(pid)["since"] == since and client.post(f"{b}/double", json={"add": "values"}).status_code == 400
