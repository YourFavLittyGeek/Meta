"""RoB 2: the rules row by row as in the guidance, a judgement for each outcome, and two assessors who cannot see each other."""

from __future__ import annotations

import io
import itertools

import pytest
from openpyxl import load_workbook
from starlette.testclient import TestClient

from meta_engine.analysis import rob2
from meta_engine.analysis.appraisal import list_risk_of_bias
from meta_engine.analysis.dataset import build_study_inputs, create_outcome_fields, guess_field_map
from meta_engine.analysis.models import OutcomeType
from meta_engine.web.server import create_app
from tests.test_phase9_review_flow import _seed, _study_of

L, S, H = "low", "some concerns", "high"
YES, NO, BAD, OPEN_, ANY = "Y PY", "N PN", "N PN NI", "Y PY NI", "Y PY PN N NI"

# The rows of the tables of the guidance of 22 August 2019. A question that is not named must not be asked
ROWS = {
    (0, "assignment"): [  # table 4. The flow chart has the row that it leaves out: not random, but concealed
        ({"1.1": OPEN_, "1.2": YES, "1.3": BAD}, L), ({"1.1": OPEN_, "1.2": YES, "1.3": YES}, S), ({"1.1": NO, "1.2": YES, "1.3": ANY}, S),
        ({"1.1": ANY, "1.2": "NI", "1.3": BAD}, S), ({"1.1": ANY, "1.2": "NI", "1.3": YES}, H), ({"1.1": ANY, "1.2": NO, "1.3": ANY}, H),
    ],
    (2, "assignment"): [  # table 10
        ({"3.1": YES}, L), ({"3.1": BAD, "3.2": YES}, L), ({"3.1": BAD, "3.2": NO, "3.3": NO}, L), ({"3.1": BAD, "3.2": NO, "3.3": OPEN_, "3.4": NO}, S),
        ({"3.1": BAD, "3.2": NO, "3.3": OPEN_, "3.4": OPEN_}, H),
    ],
    (3, "assignment"): [  # table 12
        ({"4.1": BAD, "4.2": NO, "4.3": NO}, L), ({"4.1": BAD, "4.2": NO, "4.3": OPEN_, "4.4": NO}, L), ({"4.1": BAD, "4.2": NO, "4.3": OPEN_, "4.4": OPEN_, "4.5": NO}, S),
        ({"4.1": BAD, "4.2": NO, "4.3": OPEN_, "4.4": OPEN_, "4.5": OPEN_}, H), ({"4.1": BAD, "4.2": "NI", "4.3": NO}, S), ({"4.1": BAD, "4.2": "NI", "4.3": OPEN_, "4.4": NO}, S),
        ({"4.1": BAD, "4.2": "NI", "4.3": OPEN_, "4.4": OPEN_, "4.5": NO}, S), ({"4.1": BAD, "4.2": "NI", "4.3": OPEN_, "4.4": OPEN_, "4.5": OPEN_}, H),
        ({"4.1": YES, "4.2": ANY}, H), ({"4.1": ANY, "4.2": YES}, H),
    ],
    (4, "assignment"): [  # table 14
        ({"5.1": YES, "5.2": NO, "5.3": NO}, L), ({"5.1": BAD, "5.2": NO, "5.3": NO}, S), ({"5.1": ANY, "5.2": NO, "5.3": "NI"}, S), ({"5.1": ANY, "5.2": "NI", "5.3": NO}, S),
        ({"5.1": ANY, "5.2": "NI", "5.3": "NI"}, S), ({"5.1": ANY, "5.2": YES, "5.3": ANY}, H), ({"5.1": ANY, "5.2": ANY, "5.3": YES}, H),
    ],
}
# Table 6: part 1 and part 2 on their own, then the worse of the two counts
PART_1 = [({}, L), ({"2.3": NO}, L), ({"2.3": "NI"}, S), ({"2.3": YES, "2.4": NO}, S), ({"2.3": YES, "2.4": OPEN_, "2.5": YES}, S), ({"2.3": YES, "2.4": OPEN_, "2.5": BAD}, H)]
PART_2 = [({"2.6": YES}, L), ({"2.6": BAD, "2.7": NO}, S), ({"2.6": BAD, "2.7": OPEN_}, H)]
UNAWARE, AWARE = [{"2.1": NO, "2.2": NO}], [{"2.1": OPEN_, "2.2": ANY}, {"2.1": ANY, "2.2": OPEN_}]
ORDER = [L, S, H]
ROWS[1, "assignment"] = [
    (who | a | b, ORDER[max(ORDER.index(x), ORDER.index(y))]) for (a, x), (b, y) in itertools.product(PART_1, PART_2) for who in (AWARE if a else UNAWARE)
]
# Table 8
FINE, TROUBLE = "N PN NA", "Y PY NI"
ROWS[1, "adherence"] = [
    row for who, more in ((UNAWARE, {}), (AWARE, {"2.3a": "Y PY NA"})) for w in who for row in (
        (w | more | {"2.4a": FINE, "2.5a": FINE}, L),
        *((w | more | bad | {"2.6a": last}, to) for bad in ({"2.4a": TROUBLE, "2.5a": FINE}, {"2.4a": FINE, "2.5a": TROUBLE}, {"2.4a": TROUBLE, "2.5a": TROUBLE}) for last, to in ((YES, S), (BAD, H))),
    )
] + [(w | {"2.3a": BAD, "2.4a": ANY + " NA", "2.5a": ANY + " NA", "2.6a": last}, to) for w in AWARE for last, to in ((YES, S), (BAD, H))]


@pytest.mark.parametrize(("domain", "effect"), list(ROWS))
def test_the_rules_are_those_of_the_guidance(domain: int, effect: str) -> None:
    seen = {}
    for row, expected in ROWS[domain, effect]:
        for given in itertools.product(*(v.split() for v in row.values())):
            signals = dict(zip(row, given))
            assert set(rob2.asked(domain, effect, signals)) == set(row), signals
            assert rob2.judge(domain, effect, signals) == expected, signals
            assert rob2.clean(signals, effect) == signals
            seen[tuple(sorted(signals.items()))] = expected

    def every(signals: dict) -> int:  # walk through every way to answer: each one must be a row above
        left = [q for q in rob2.asked(domain, effect, signals) if q not in signals]
        return sum(every(signals | {left[0]: a}) for a in rob2.options(left[0])) if left else int(tuple(sorted(signals.items())) in seen)

    assert every({}) == len(seen)


def test_an_open_question_gives_no_judgement_and_old_answers_are_dropped() -> None:
    assert rob2.judge(2, "assignment", {"3.1": "N"}) is None
    assert rob2.clean({"3.1": "Y", "3.2": "N", "2.4": "Y", "9": "Y", "1.1": "maybe"}, "assignment") == {"3.1": "Y"}
    assert "NI" not in rob2.options("3.2") and "NA" not in rob2.options("2.4")


GOOD = {"1.1": "Y", "1.2": "Y", "1.3": "N", "2.1": "N", "2.2": "N", "2.6": "Y", "3.1": "Y", "4.1": "N", "4.2": "N", "4.3": "N", "5.1": "Y", "5.2": "N", "5.3": "N"}


@pytest.fixture
def made(tmp_path):
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    client, b = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600"), f"/api/projects/{pid}"
    create_outcome_fields(db, pid, "Death", OutcomeType.BINARY)
    ids = [_study_of(db, pid, raw[k]) for k in ("a", "b")]
    for i in ids:
        for stage in ("abstract", "fulltext"):
            client.post(f"{b}/decisions", json={"study_id": i, "stage": stage, "decision": "include", "reviewer_id": rev})
    yield client, b, pid, db, ids, rev
    db.close()


def _judge(client, b, study, who, answers=(L,) * 5, overall=L, **more):
    return client.post(f"{b}/risk-of-bias", json={"id": study, "tool": "rob2", "answers": list(answers), "overall": overall, "reviewer_id": who, **more})


def test_answers_that_lead_elsewhere_need_a_reason(made) -> None:
    client, b, pid, db, ids, me = made
    assert _judge(client, b, ids[0], me, signals=GOOD).status_code == 200
    refused = _judge(client, b, ids[0], me, signals=GOOD | {"1.2": "N"})
    assert refused.status_code == 400 and "Randomisation process" in refused.json()["error"]
    saved = _judge(client, b, ids[0], me, signals=GOOD | {"1.2": "N"}, note="It was a cluster trial").json()["papers"]
    assert next(p for p in saved if p["id"] == ids[0])["judgement"]["signals"]["1.2"] == "N"
    asked = client.post(f"{b}/risk-of-bias/suggest", json={"tool": "rob2", "answers": [], "signals": {"3.1": "N"}}).json()
    assert asked["asked"][2] == ["3.1", "3.2"] and asked["domains"] == [None] * 5 and asked["overall"] is None
    sheet = load_workbook(io.BytesIO(client.get(f"{b}/risk-of-bias.xlsx").content))["RoB 2 questions"]
    assert sheet["E1"].value.startswith("1.1 ") and sheet["F2"].value == "No"


def test_an_outcome_can_have_its_own_judgement(made) -> None:
    client, b, pid, db, ids, me = made
    _judge(client, b, ids[0], me)
    own = _judge(client, b, ids[0], me, (L, L, L, H, L), H, outcome="Death").json()
    assert own["outcomes"] == ["Death"] and _judge(client, b, ids[0], me, outcome="Pain").status_code == 400
    assert list_risk_of_bias(db, pid)[ids[0]].overall == L and list_risk_of_bias(db, pid, "Death")[ids[0]].overall == H and list_risk_of_bias(db, pid, "Pain")[ids[0]].overall == L
    build = build_study_inputs(db, pid, "Death", OutcomeType.BINARY, guess_field_map(db.list_extraction_fields(pid), "Death", OutcomeType.BINARY))
    assert {s.study_id: s.risk_of_bias for s in build.studies}.get(ids[0], H) == H
    figure = next(f for f in client.get(f"{b}/files").json() if f["title"].startswith("Risk of bias for Death"))
    assert "Death" in client.get(f"{b}/{figure['path']}").text and client.get(f"{b}/files.zip").status_code == 200
    head = [c.value for c in load_workbook(io.BytesIO(client.get(f"{b}/risk-of-bias.xlsx").content)).active[1]]
    assert head[2] == "Outcome"


SECRET = "only I know this reason"


def test_two_assessors_cannot_see_each_other(made) -> None:
    client, b, pid, db, ids, me = made
    who = client.post(f"{b}/double", json={"on": True, "names": ["Me", "Kim"], "bias": True}).json()
    kim = who["reviewers"][1]["id"]
    assert _judge(client, b, ids[0], me, (L, L, L, H, L), H, note=SECRET).status_code == 200
    pages = [r.path.replace("{pid}", pid) for r in client.app.routes if hasattr(r, "methods") and "GET" in (r.methods or ()) and r.path.startswith("/api/projects/{pid}") and r.path.count("{") == 1]
    for page in pages:
        if not page.endswith("backup.dalil"):
            for q in ("", f"?reviewer={kim}", f"?reviewer={me}"):
                assert SECRET.encode() not in client.get(page + q).content, page
    assert list_risk_of_bias(db, pid) == {} and SECRET not in str(db.list_audit_events(pid)) and SECRET not in str(db.list_audit_events())
    look = lambda r: next(p for p in client.get(f"{b}/risk-of-bias?reviewer={r}").json()["papers"] if p["id"] == ids[0])  # noqa: E731
    paper = look(me)
    assert (paper["mine"], paper["judgement"], paper["opinions"]) == (True, None, [])
    assert look(kim)["mine"] is False
    third = client.post(f"{b}/reviewers", json={"name": "Third"}).json()["id"]
    assert _judge(client, b, ids[0], third).status_code == 400

    split = next(p for p in _judge(client, b, ids[0], kim).json()["papers"] if p["id"] == ids[0])
    assert split["disagreement"] and {o["reviewer"]: o["overall"] for o in split["opinions"]} == {"Me": H, "Kim": L}
    assert list_risk_of_bias(db, pid) == {}  # it does not count before they agree
    joint = next(p for p in _judge(client, b, ids[0], kim, (L, L, L, S, L), S).json()["papers"] if p["id"] == ids[0])
    assert joint["judgement"]["overall"] == S and not joint["disagreement"]

    _judge(client, b, ids[1], me)
    _judge(client, b, ids[1], kim)
    assert list_risk_of_bias(db, pid)[ids[1]].overall == L
    row = client.get(f"{b}/double").json()["stages"][-1]
    assert (row["stage"], row["both"], row["same"], row["done"]) == ("bias", 2, 1, [2, 2])
    sheet = load_workbook(io.BytesIO(client.get(f"{b}/risk-of-bias.xlsx").content))["Both assessors"]
    assert sheet.max_row == 5


def test_an_open_disagreement_is_not_covered_by_the_general_judgement(made) -> None:
    client, b, pid, db, ids, me = made
    _judge(client, b, ids[0], me)
    kim = client.post(f"{b}/double", json={"on": True, "names": ["Me", "Kim"], "bias": True}).json()["reviewers"][1]["id"]
    assert list_risk_of_bias(db, pid, "Death")[ids[0]].overall == L
    _judge(client, b, ids[0], me, (H, L, L, L, L), H, outcome="Death")
    assert ids[0] not in list_risk_of_bias(db, pid, "Death")
    _judge(client, b, ids[0], kim, outcome="Death")
    assert ids[0] not in list_risk_of_bias(db, pid, "Death") and list_risk_of_bias(db, pid)[ids[0]].overall == L
    _judge(client, b, ids[0], me, (H, L, L, L, L), H, outcome="Death")
    assert list_risk_of_bias(db, pid, "Death")[ids[0]].overall == H


def test_screening_with_two_does_not_force_two_assessors(made) -> None:
    client, b, pid, db, ids, me = made
    client.post(f"{b}/double", json={"on": True, "names": ["Me", "Kim"], "bias": False})
    _judge(client, b, ids[0], me)
    assert list_risk_of_bias(db, pid)[ids[0]].overall == L


def test_turning_it_off_lets_a_waiting_judgement_count(made) -> None:
    client, b, pid, db, ids, me = made
    client.post(f"{b}/double", json={"on": True, "names": ["Me", "Kim"], "bias": True})
    _judge(client, b, ids[0], me)
    assert list_risk_of_bias(db, pid) == {}
    client.post(f"{b}/double", json={"on": False})
    assert list_risk_of_bias(db, pid)[ids[0]].overall == L
