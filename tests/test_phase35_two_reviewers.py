"""Two reviewers who screen independently: nothing shows one decision before both are in."""

from __future__ import annotations

import io
import json
import math

import pytest
from openpyxl import load_workbook
from starlette.testclient import TestClient

from meta_engine.analysis.agreement import cohen_kappa
from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningStage, StudyStatus
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase9_review_flow import _seed, _study_of

# Values of kappa2 and agree in the R package irr 0.85. i include, e exclude, u unsure
_R = [
    ("ee ii ie ee ii ee ii ee ee ee ee ie ee ee ee ii ee ii ee ee ie ee ee ee ii ii ee ei ee ii ii ee ii ee ei ii ee ee ee ee ii ee ee ii ie ee ee ii ie ii ii ee ii ie ee ee ii ie ii ii", 0.691780821918, 85.0),
    ("ee ii eu uu ue ii ue ee ue ee ii ue ee ee ei eu iu ee ue ii ii ue ee ee uu uu ii ee uu ee ii uu uu ee ii ii eu ee uu uu ee ue ui uu ee ii ii uu ee ii uu uu ee ii iu ee ii ii ee ei", 0.621689785624, 75.0),
]


@pytest.mark.parametrize(("answers", "kappa", "same"), _R)
def test_kappa_equals_irr(answers: str, kappa: float, same: float) -> None:
    pairs = [(x[0], x[1]) for x in answers.split()]
    found = cohen_kappa(pairs)
    assert found.kappa == pytest.approx(kappa, abs=1e-11) and 100 * found.share == pytest.approx(same)

    # The interval, against the same variance worked out in another way: the slope of kappa for each cell, by small steps
    cells = sorted(set(pairs) | {(a, b) for a in "ieu" for b in "ieu"})
    share = {c: pairs.count(c) / len(pairs) for c in cells}

    def value(p: dict) -> float:
        total = sum(p.values())
        chance = sum(sum(v for (a, _), v in p.items() if a == k) * sum(v for (_, b), v in p.items() if b == k) for k in "ieu") / total**2
        return (sum(p[k, k] for k in "ieu") / total - chance) / (1 - chance)

    slope = {c: (value(share | {c: share[c] + 1e-6}) - value(share | {c: share[c] - 1e-6})) / 2e-6 for c in cells}
    error = math.sqrt((sum(share[c] * slope[c] ** 2 for c in cells) - sum(share[c] * slope[c] for c in cells) ** 2) / len(pairs))
    assert (found.high - found.low) / 2 == pytest.approx(1.959964 * error, abs=1e-6)


def test_kappa_without_any_difference_is_not_defined() -> None:
    assert cohen_kappa([("i", "i")] * 9).kappa is None and cohen_kappa([]).n == 0 and cohen_kappa([("i", "i"), ("e", "e")]).kappa == 1
    assert cohen_kappa([("i", "e")]).low is None


@pytest.fixture
def made(tmp_path):
    db, pid, raw, _ = _seed(tmp_path / "t.db")
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    b = f"/api/projects/{pid}"
    now = client.post(f"{b}/double", json={"on": True, "names": ["me", "Kim"]}).json()  # "Me" is there already
    me, kim = (r["id"] for r in now["reviewers"])
    ids = [_study_of(db, pid, r) for r in raw.values()]
    yield client, b, pid, db, ids, me, kim
    db.close()


def _say(client, b, study, who, decision, stage="abstract", **more):
    return client.post(f"{b}/decisions", json={"study_id": study, "stage": stage, "decision": decision, "reviewer_id": who, **more})


SECRET = "only I know this reason"


def test_nothing_gives_the_first_decision_away(made) -> None:
    client, b, pid, db, ids, me, kim = made
    before = {p: client.get(f"{b}{p}").content for p in ("/screening", "/fulltext", "/auto", "/prisma.svg", "/citations/csv?set=all", "/files", "/final-check")}
    counts = compute_prisma_counts(db, pid)
    first = _say(client, b, ids[0], me, "exclude", reason="E1", note=SECRET)
    assert first.status_code == 200
    seen = first.json()
    assert (seen["decision"], seen["reason"], seen["note"], seen["opinions"], seen["mine"]) == (None, None, None, [], True)
    # Every address of the project that only reads, for either reviewer
    pages = [r.path.replace("{pid}", pid) for r in client.app.routes if hasattr(r, "methods") and "GET" in (r.methods or ()) and r.path.startswith("/api/projects/{pid}") and r.path.count("{") == 1]
    assert len(pages) > 15
    for page in pages:
        if page.endswith("backup.dalil"):
            continue  # a backup has to hold everything
        for who in ("", f"?reviewer={me}", f"?reviewer={kim}"):
            answer = client.get(page + who)
            assert SECRET.encode() not in answer.content, page
    assert {p: client.get(f"{b}{p}").content for p in before} == before
    assert compute_prisma_counts(db, pid) == counts and db.get_canonical_study(ids[0]).status == StudyStatus.PENDING_SCREEN
    assert not db.list_screening_events(pid) and SECRET not in json.dumps([e.payload for e in db.list_audit_events(pid)])
    assert all("decision" not in e.payload for e in db.list_audit_events(pid, entity_type="screening_event"))
    for who, mine in ((me, True), (kim, False)):
        row = next(r for r in client.get(f"{b}/screening?reviewer={who}").json() if r["id"] == ids[0])
        assert row["mine"] is mine and row["decision"] is None
    assert client.get(f"{b}/double").json()["stages"][0]["done"] == [1, 0]


def test_both_decisions_open_together_and_can_be_settled(made) -> None:
    client, b, pid, db, ids, me, kim = made
    _say(client, b, ids[0], me, "exclude", reason="E1")
    _say(client, b, ids[0], me, "include")  # a change of mind before the other has decided
    assert _say(client, b, ids[0], kim, "include").json()["decision"] == "include"
    assert db.get_canonical_study(ids[0]).status == StudyStatus.NEEDS_FULLTEXT
    _say(client, b, ids[1], kim, "exclude", reason="E1")
    split = _say(client, b, ids[1], me, "include").json()
    assert split["decision"] == "conflict" and {(o["reviewer"], o["decision"]) for o in split["opinions"]} == {("Me", "include"), ("Kim", "exclude")}
    _say(client, b, ids[1], me, "exclude", reason="E1")  # after seeing the other one, so kappa must not count it
    stage = client.get(f"{b}/double").json()["stages"][0]
    assert (stage["both"], stage["same"], stage["done"], stage["total"]) == (2, 1, [2, 2], 3)
    assert _say(client, b, ids[1], kim, "include", settle=True).status_code == 400  # they agree by now
    assert _say(client, b, ids[2], "nobody", "include").status_code == 400
    third = client.post(f"{b}/reviewers", json={"name": "Third"}).json()["id"]
    refused = _say(client, b, ids[2], third, "include")
    assert refused.status_code == 400 and "Me and Kim decide independently" in refused.json()["error"]
    book = load_workbook(io.BytesIO(client.get(f"{b}/reviewers.xlsx").content))
    rows = [[c.value for c in r] for r in book["Title and abstract"].iter_rows(min_row=2)]
    assert sorted((r[3], r[5], r[7], r[8]) for r in rows) == [("Include", "Exclude", "No", "Exclude"), ("Include", "Include", "Yes", "Include")]
    assert any(f["file"] == "decisions-of-both-reviewers.xlsx" for f in client.get(f"{b}/files").json())


def test_the_full_text_waits_for_both_too(made) -> None:
    client, b, pid, db, ids, me, kim = made
    _say(client, b, ids[0], me, "include")
    assert client.get(f"{b}/fulltext").json() == []
    _say(client, b, ids[0], kim, "include")
    client.post(f"{b}/pdfs?study_id={ids[0]}", content=_build_text_pdf_bytes([["Text"]]), headers={"Content-Type": "application/pdf"})
    assert _say(client, b, ids[0], me, "include", "fulltext").json()["decision"] is None
    assert client.get(f"{b}/fulltext?reviewer={me}").json()[0]["mine"] is True and db.get_canonical_study(ids[0]).status == StudyStatus.NEEDS_FULLTEXT
    _say(client, b, ids[0], kim, "include", "fulltext")
    assert db.get_canonical_study(ids[0]).status == StudyStatus.INCLUDED


def test_turning_it_off_lets_the_waiting_decisions_count(made) -> None:
    client, b, pid, db, ids, me, kim = made
    _say(client, b, ids[0], me, "include")
    _say(client, b, ids[1], kim, "exclude", reason="E1")
    assert client.post(f"{b}/double", json={"on": False}).json()["reviewers"] is None
    rows = {r["id"]: r["decision"] for r in client.get(f"{b}/screening").json()}
    assert (rows[ids[0]], rows[ids[1]], rows[ids[2]]) == ("include", "exclude", None)
    assert db.get_canonical_study(ids[0]).status == StudyStatus.NEEDS_FULLTEXT and db.get_canonical_study(ids[1]).status == StudyStatus.EXCLUDED_ABSTRACT
    assert _say(client, b, ids[2], me, "include").json()["decision"] == "include"


def test_earlier_decisions_of_one_person_stay(tmp_path) -> None:
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    client, b = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600"), f"/api/projects/{pid}"
    study = _study_of(db, pid, raw["a"])
    assert _say(client, b, study, rev, "include").json()["decision"] == "include"  # one person is never held up
    now = client.post(f"{b}/double", json={"on": True, "names": ["Me", "Kim"]}).json()
    assert now["decided"] == 1 and len(db.list_screening_events(pid, stage=ScreeningStage.ABSTRACT)) == 1
    assert now["stages"][0]["both"] == 0
    for bad in (["Me", "me "], ["Me", ""], ["Me"]):
        client.post(f"{b}/double", json={"on": False})
        assert client.post(f"{b}/double", json={"on": True, "names": bad}).status_code == 400
    db.close()


def test_many_suggestions_cannot_be_confirmed_at_once(made) -> None:
    client, b, pid, db, ids, me, kim = made
    answer = client.post(f"{b}/auto/screening", json={"reviewer_id": me, "decisions": [{"id": ids[0], "decision": "include"}]})
    assert answer.status_code == 400 and not db.list_screening_events(pid, include_waiting=True)
