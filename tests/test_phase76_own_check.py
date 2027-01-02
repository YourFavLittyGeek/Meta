"""A second judgement of some of the reviewer's own exclusions. All papers are made up."""

from __future__ import annotations

import pytest

from meta_engine.core.db import Database
from meta_engine.core.models import RetrievalStatus, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline.fulltext import decide, record_retrieval
from meta_engine.web import criteria_check, own_check
from tests.test_phase18_autopilot import auto  # noqa: F401
from tests.test_phase74_screening_help import many  # noqa: F811, F401

X, I, A = ScreeningVerdict.EXCLUDE, ScreeningVerdict.INCLUDE, ScreeningStage.ABSTRACT


def _exclude(path, base, reviewer, ids, stage=A, verdict=X) -> None:
    with Database(path) as db:
        for i in ids:
            decide(db, base.rsplit("/", 1)[1], reviewer, stage, verdict, i, rule_code="E1" if verdict == X else None)


def _run(client, base, reviewer, stage, answers):
    """`answers(n)` is the decision on the nth paper."""
    say = {"stage": stage, "reviewer_id": reviewer}
    c = client.post(f"{base}/own-check", json={**say, "action": "start"}).json()
    for n, i in enumerate(list(c["left"])):
        c = client.post(f"{base}/own-check", json={**say, "action": "answer", "id": i, "decision": answers(n)}).json()
    return c


def test_nothing_changes_until_the_reviewer_settles_it(many) -> None:  # noqa: F811
    client, _, path, base, reviewer, state = many
    ids, say = [r["id"] for r in state["records"]], {"stage": "abstract", "reviewer_id": reviewer}
    see = f"{base}/own-check?stage=abstract&reviewer={reviewer}"
    _exclude(path, base, reviewer, ids[:9])
    assert client.get(see).json()["status"] == ""  # too few to say anything
    assert client.post(f"{base}/own-check", json={**say, "action": "start"}).status_code == 400
    _exclude(path, base, reviewer, ids[9:])
    assert client.get(see).json() == {"status": "offer", "total": 15, "done": 0, "left": [], "differ": [], "back": 0, "others": 15, "most": None}

    c = _run(client, base, reviewer, "abstract", lambda n: ("include", "uncertain")[n] if n < 2 else "exclude")
    assert (c["status"], c["done"], len(c["differ"])) == ("settle", 15, 2) and c["differ"][0]["reason"] and "reason" in c["differ"][1]
    first, second = (d["id"] for d in c["differ"])
    decisions = lambda: {r["id"]: r["decision"] for r in client.get(f"{base}/screening?reviewer={reviewer}").json()}  # noqa: E731
    assert set(decisions().values()) == {"exclude"}
    assert any("second look" in i["text"] and "2 papers" in i["text"] for g in client.get(f"{base}/final-check").json()["groups"] for i in g["items"])

    client.post(f"{base}/own-check", json={**say, "action": "settle", "id": first, "keep": False})
    c = client.post(f"{base}/own-check", json={**say, "action": "settle", "id": second, "keep": True}).json()
    assert (c["status"], c["total"], c["back"], c["others"]) == ("done", 15, 1, 0)
    assert decisions()[first] == "include" and decisions()[second] == "exclude"
    assert client.post(f"{base}/own-check", json={**say, "action": "settle", "id": first, "keep": False}).status_code == 400
    assert not any("second look" in i["text"] for g in client.get(f"{base}/final-check").json()["groups"] for i in g["items"])


def test_what_the_sample_says_about_the_others(many, monkeypatch) -> None:  # noqa: F811
    client, _, path, base, reviewer, state = many
    monkeypatch.setitem(own_check.SIZE, A, (5, 5))
    _exclude(path, base, reviewer, [r["id"] for r in state["records"]][:12])
    c = _run(client, base, reviewer, "abstract", lambda n: "exclude")
    assert (c["status"], c["back"], c["others"]) == ("done", 0, 7) and c["most"] == pytest.approx(0.434, abs=1e-3)
    with Database(path) as db:
        pid = base.rsplit("/", 1)[1]
        other = own_check.view(db, pid, A, "somebody else")
        assert other["status"] == ""  # only one's own exclusions
        db.append_audit_event(project_id=pid, entity_type="double_screening", entity_id=pid, action="set", payload={"reviewers": [reviewer, "x"], "since": "2999"})
        assert own_check.view(db, pid, A, reviewer)["status"] == ""  # two people judge every paper already


def test_full_texts_too(many) -> None:  # noqa: F811
    client, _, path, base, reviewer, state = many
    pid, ids = base.rsplit("/", 1)[1], [r["id"] for r in state["records"]][:6]
    _exclude(path, base, reviewer, ids, verdict=I)
    with Database(path) as db:
        for i in ids:
            record_retrieval(db, pid, i, RetrievalStatus.RETRIEVED)
    _exclude(path, base, reviewer, ids, ScreeningStage.FULLTEXT)
    c = _run(client, base, reviewer, "fulltext", lambda n: "include" if n == 0 else "exclude")
    back = c["differ"][0]["id"]
    c = client.post(f"{base}/own-check", json={"stage": "fulltext", "reviewer_id": reviewer, "action": "settle", "id": back, "keep": False}).json()
    assert (c["status"], c["total"], c["back"]) == ("done", 6, 1)
    assert {p["id"]: p["decision"] for p in client.get(f"{base}/fulltext").json()}[back] == "include"
    # The AI checked it before and would have left it out as well: it learns the decision, not the name of this check
    with Database(path) as db:
        assert "Second look" not in criteria_check.examples(db, pid)
        assert client.get(f"{base}/own-check?stage=abstract&reviewer={reviewer}").json()["status"] == ""
