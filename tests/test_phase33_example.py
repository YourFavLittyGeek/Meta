"""The made-up example library, and the search for free PDFs that starts by itself."""

import sqlite3
import time

import pytest
from starlette.testclient import TestClient

from meta_engine.connectors.open_access import OpenAccessClient
from meta_engine.web import example
from meta_engine.web.server import create_app


@pytest.fixture
def web(tmp_path):
    with TestClient(create_app(tmp_path / "meta_engine.db"), base_url="http://127.0.0.1") as client:
        yield client


@pytest.fixture
def shown(web, monkeypatch):
    def outside(*_, **__):
        raise AssertionError("Made-up papers must not be looked for on the internet")

    monkeypatch.setattr(OpenAccessClient, "pdfs", outside)
    monkeypatch.setattr(example.time, "sleep", lambda _: None)
    assert web.post("/api/example", json={"on": True}).status_code == 200
    return web


def _by_name(web):
    return {p["title"]: p["id"] for p in web.get("/api/projects").json()}


def _is_open(db) -> bool:
    try:
        return bool(db.conn.execute("SELECT 1"))
    except sqlite3.ProgrammingError:
        return False


def test_the_example_leaves_the_own_projects_alone(web, tmp_path, monkeypatch) -> None:
    mine = web.post("/api/chats", json={"text": "Does tea help sleep?", "consent": False}).json()["id"]
    assert web.get("/api/settings").json()["example"] is False
    assert web.post("/api/example", json={"on": "yes"}).status_code == 400
    web.post("/api/example", json={"on": True})
    assert web.get("/api/settings").json()["example"] is True
    names = _by_name(web)
    assert len(names) == 4 and mine not in names.values()
    pid = next(iter(names.values()))
    web.post(f"/api/projects/{pid}/state", json={"action": "trash"})
    web.post("/api/example", json={"on": False})
    assert web.get(f"/api/projects/{mine}/chat").status_code == 200
    assert web.get(f"/api/projects/{pid}").status_code == 404
    # What was changed in the example is kept until it is started again
    web.post("/api/example", json={"on": True})
    before = _by_name(web)
    # Windows deletes no file that is open, so the old library has to be closed by then
    opened, still, delete = [], [], example._drop_old
    monkeypatch.setattr(example.Database, "__init__", lambda self, *a, real=example.Database.__init__: (opened.append(self), real(self, *a))[1])
    monkeypatch.setattr(example, "_drop_old", lambda *a: (still.extend(d for d in opened if _is_open(d)), delete(*a)))
    web.post("/api/example", json={"on": True, "again": True})
    assert opened and not still
    assert len(_by_name(web)) == 4 and not set(before.values()) & set(_by_name(web).values())
    assert len([d for d in (tmp_path / "example").iterdir() if d.is_dir()]) == 1


def test_the_example_shows_every_step(shown) -> None:
    projects = {pid: shown.get(f"/api/projects/{pid}").json() for pid in _by_name(shown).values()}
    done = [p for p in projects.values() if all(s["done"] for s in p["stages"])]
    assert len(done) == 2 and sum(p["automatic"] for p in projects.values()) == 2
    papers = shown.get("/api/references").json()["papers"]
    assert len(papers) > 250 and all(p["journal"].startswith("Example") and p["doi"].startswith("10.5555/") for p in papers)
    assert len(shown.get("/api/library").json()["ideas"]) > 100
    for p in done:  # nobody is asked to judge a paper that could not be obtained
        assert all(q["judgement"] for q in shown.get(f"/api/projects/{p['id']}/risk-of-bias").json()["papers"])


def _wait(web, pid):
    for _ in range(200):
        job = web.get(f"/api/projects/{pid}/auto/job").json()
        if not job["running"]:
            assert not job["error"]
            return
        time.sleep(0.05)
    raise AssertionError("The job did not end")


def test_free_pdfs_are_found_after_screening_by_hand_and_again(shown) -> None:
    pid = next(i for t, i in _by_name(shown).items() if "tremor" in t)
    waiting = shown.get(f"/api/projects/{pid}/auto").json()["records"]
    reviewer = shown.get(f"/api/projects/{pid}").json()["reviewers"][0]["id"]
    rows = [{"id": w["id"], "decision": w["ai"]["decision"]} for w in waiting]
    answer = shown.post(f"/api/projects/{pid}/auto/screening", json={"reviewer_id": reviewer, "decisions": rows})
    assert answer.status_code == 200, answer.text
    _wait(shown, pid)
    papers = shown.get(f"/api/projects/{pid}/auto").json()["papers"]
    found, tried = [p for p in papers if p["has_pdf"]], [p for p in papers if p["retrieval"] == "sought"]
    assert found and tried
    shown.post(f"/api/projects/{pid}/auto/run", json={"what": "pdfs", "again": True})
    _wait(shown, pid)
    assert len([p for p in shown.get(f"/api/projects/{pid}/auto").json()["papers"] if p["has_pdf"]]) == len(found)


def test_the_search_for_pdfs_can_be_turned_off(web, monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    assert web.get("/api/settings").json()["fulltext_auto"] is True
    assert web.post("/api/settings", json={"fulltext_auto": False}).json()["fulltext_auto"] is False
