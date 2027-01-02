"""The words under a forest plot: which side is better depends on whether more of the outcome is good. Invented numbers."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest
from starlette.testclient import TestClient

from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.forest_table import render_forest_table_svg
from meta_engine.core.db import Database
from meta_engine.web import direction, example, revman
from meta_engine.web.server import create_app


def _words(svg: str) -> list[str]:
    """The two labels, from left to right."""
    found = [(float(t.get("x")), t.text) for t in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text") if (t.text or "").startswith(("Favo", "Lower with", "Higher with"))]
    return [w for _, w in sorted(found)]


@pytest.fixture()
def made(tmp_path):
    path = tmp_path / "e.db"
    with Database(path) as db:
        example.build(db)
        found = {r.config.outcome_name: (p.project_id, r) for p in db.list_projects() for r in list_analysis_history(db, p.project_id)}
    yield path, found


def test_the_better_side_follows_the_answer(made) -> None:
    _, found = made
    r = found["Seizures cut by half"][1]
    for style, favours, treatment, control in (("cochrane", "Favours", "[experimental]", "[control]"), ("jama", "Favors", "treatment", "control")):
        assert _words(render_forest_table_svg(r, style)) == ["Lower with treatment", "Higher with treatment"]
        assert _words(render_forest_table_svg(r, style, "more")) == [f"{favours} {control}", f"{favours} {treatment}"]
        assert _words(render_forest_table_svg(r, style, "less")) == [f"{favours} {treatment}", f"{favours} {control}"]


def test_the_answer_is_saved_for_the_outcome_and_used_in_every_file(made) -> None:
    path, found = made
    pid, r = found["Seizures cut by half"]
    with TestClient(create_app(str(path)), base_url="http://127.0.0.1") as client:
        url = f"/api/projects/{pid}/analysis/{r.analysis_id}"
        with Database(path) as db:
            who = next(x.reviewer_id for x in db.list_reviewers(pid) if not x.is_ai)
        labels = lambda: [e.text for e in ET.fromstring(client.get(f"/api/projects/{pid}/review.rm5").content).iter() if e.tag.startswith("GRAPH_LABEL")]  # noqa: E731
        assert client.get(url).json()["better"] == "more" and labels() == ["Favours control", "Favours treatment"]
        assert client.post(url + "/direction", json={"better": "less", "reviewer_id": who}).json() == {"better": "less"}
        assert client.get(url).json()["better"] == "less" and labels() == ["Favours treatment", "Favours control"]
        assert client.post(url + "/direction", json={"better": None, "reviewer_id": who}).status_code == 200
        assert labels() == ["Lower with treatment", "Higher with treatment"]
        assert client.post(url + "/direction", json={"better": "more"}).status_code == 400
        assert client.post(url + "/direction", json={"better": "best", "reviewer_id": who}).status_code == 400


def test_a_second_analysis_of_the_outcome_keeps_the_answer(made) -> None:
    path, found = made
    pid, r = found["New brain bleed"]
    again = r.model_copy(update={"analysis_id": "other", "config": r.config.model_copy(update={"outcome_name": " new  Brain bleed"})})
    other = r.model_copy(update={"config": r.config.model_copy(update={"outcome_name": "Recovery"})})
    with Database(path) as db:
        assert direction.better(db, pid, again) == "less" and direction.better(db, pid, other) is None
    assert b"Lower with treatment" in revman.write("x", [other], {})


def test_the_same_slides_are_the_same_file(monkeypatch) -> None:
    import time

    from meta_engine.export import pptx

    slide = pptx.Slide("Invented")
    first = pptx.write([slide], "Invented")
    later = time.time() + 90
    monkeypatch.setattr(time, "time", lambda: later)
    assert pptx.write([slide], "Invented") == first
