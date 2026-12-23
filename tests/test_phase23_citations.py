"""Reference files in and out, and the words that are coloured while screening."""

from __future__ import annotations

import csv
import io

import pytest
from starlette.testclient import TestClient

from meta_engine.core.db import Database
from meta_engine.core.models import Criteria, Criterion, PICO, Project, Reviewer, ReviewerRole, ScreeningEvent, ScreeningEventSource, ScreeningStage, ScreeningVerdict
from meta_engine.export.citations import last_first
from meta_engine.web.server import create_app

BIB = r"""
@comment{x}
@article{smith2020, title = {Salt and {Blood} Pressure: 50\% of adults}, author = {Smith, John and M{\"u}ller, Eva and {The SALT Group}},
  journal = "J. Test", year = 2020, volume = {12}, number={3}, pages = {10--19}, doi = {10.1/ABC}, abstract = {A {nested} text, with commas = and signs.} }
@inproceedings{b, title={Second one}, booktitle={Proc}, date={2019-05-01}, author={Garc\'{i}a, Ana}}
"""


@pytest.fixture
def web(tmp_path):
    with Database(tmp_path / "t.db") as db:
        pid = db.create_project(Project(
            title="Salt: a review", pico=PICO(framework="peco", population="adults", intervention="salt, sodium", outcome="blood pressure"),
            criteria=Criteria(inclusion=[Criterion(code="I1", kind="include", description="Cohort study")], exclusion=[Criterion(code="E1", kind="exclude", description="Animal study"), Criterion(code="E2", kind="exclude", description="Not randomised")]),
        )).project_id
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    return client, f"/api/projects/{pid}"


def _import(client, base, name, content, source="library"):
    return client.post(f"{base}/import?source={source}&name={name}", content=content, headers={"Content-Type": "application/octet-stream"})


def test_names() -> None:
    assert [last_first(n) for n in ("Smith JA", "John van der Berg", "Smith, John", "Plato", "Ana Maria Lopez")] == ["Smith, JA", "van der Berg, John", "Smith, John", "Plato", "Lopez, Ana Maria"]


def test_bibtex_in_and_every_format_back_and_forth(web) -> None:
    client, base = web
    assert _import(client, base, "zotero.bib", BIB.encode()).status_code == 200
    rows = {r["title"]: r for r in client.get(f"{base}/screening").json()}
    first = rows["Salt and Blood Pressure: 50% of adults"]
    assert first["authors"] == ["Smith, John", "Müller, Eva", "The SALT Group"] and first["doi"] == "10.1/abc" and first["journal"] == "J. Test"
    assert first["abstract"] == "A nested text, with commas = and signs." and rows["Second one"]["authors"] == ["García, Ana"] and rows["Second one"]["year"] == 2019
    assert client.get(f"{base}/citations").json() == {"final": 0, "screened": 0, "all": 2}

    for fmt, name in (("ris", "a.ris"), ("ris", "endnote.txt"), ("bib", "a.bib"), ("endnote", "a.xml"), ("csv", "a.csv")):
        file = client.get(f"{base}/citations/{fmt}?set=all")
        assert "Salt-a-review-all." in file.headers["content-disposition"]
        other = client.post("/api/projects", json={"title": fmt, "framework": "pico"}).json()["id"]
        assert _import(client, f"/api/projects/{other}", name, file.content).status_code == 200, fmt
        back = {r["title"]: r for r in client.get(f"/api/projects/{other}/screening").json()}
        assert set(back) == set(rows), fmt
        got = back[first["title"]]
        assert [a.rstrip(",") for a in got["authors"]] == first["authors"] and (got["doi"], got["year"], got["journal"], got["abstract"]) == (first["doi"], 2020, "J. Test", first["abstract"]), fmt
    text = client.get(f"{base}/citations/ris?set=all").text
    assert "VL  - 12" in text and "SP  - 10" in text and "EP  - 19" in text


def test_only_included_studies_are_final_and_reasons_are_given(web, tmp_path) -> None:
    client, base = web
    _import(client, base, "a.bib", BIB.encode())
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    a, b = (r["id"] for r in client.get(f"{base}/screening").json())
    say = lambda study, stage, decision, reason=None: client.post(f"{base}/decisions", json={"study_id": study, "stage": stage, "decision": decision, "reason": reason, "reviewer_id": rev, "note": ""})
    with Database(tmp_path / "t.db") as db:  # an AI suggestion is not a decision
        ai = db.create_reviewer(Reviewer(project_id=base.rsplit("/", 1)[1], display_name="AI", role=ReviewerRole.AI_ASSISTANT))
        db.append_screening_event(ScreeningEvent(project_id=base.rsplit("/", 1)[1], study_id=a, reviewer_id=ai.reviewer_id, stage=ScreeningStage.ABSTRACT, decision=ScreeningVerdict.INCLUDE, source_type=ScreeningEventSource.AI_PROPOSAL, rationale="x"))
    assert "Not decided" in client.get(f"{base}/citations/csv?set=all").text and "Included" not in client.get(f"{base}/citations/csv?set=all").text
    say(a, "abstract", "include")
    say(b, "abstract", "exclude", "E1")
    client.post(f"{base}/retrieval", json={"study_id": a, "status": "retrieved"})
    assert client.get(f"{base}/citations").json() == {"final": 0, "screened": 1, "all": 2}
    say(a, "fulltext", "include")
    assert client.get(f"{base}/citations").json() == {"final": 1, "screened": 1, "all": 2}
    rows = list(csv.DictReader(io.StringIO(client.get(f"{base}/citations/csv?set=all").content.decode("utf-8-sig"))))
    assert {r["Decision"]: r["Reason"] for r in rows} == {"Included from the full text": "", "Excluded from the abstract": "Animal study"}
    assert client.get(f"{base}/citations/exe").status_code == 400


def test_other_files_from_reference_managers(web) -> None:
    client, base = web
    enw = "%0 Journal Article\n%A Smith, John\n%A Doe, Jane\n%T From EndNote\n%J J\n%D 2018\n%R 10.2/x\n\n%0 Journal Article\n%T Another\n"
    assert _import(client, base, "a.enw", enw.encode()).status_code == 200
    zotero = '"Key","Item Type","Publication Year","Author","Title","Publication Title","DOI","Abstract Note"\n"K","journalArticle","2017","Solo, Han","From Zotero","J2","10.3/y","text"\n'
    assert _import(client, base, "z.csv", zotero.encode()).status_code == 200
    rows = {r["title"]: r for r in client.get(f"{base}/screening").json()}
    assert rows["From EndNote"]["authors"] == ["Smith, John", "Doe, Jane"] and rows["From Zotero"]["authors"] == ["Solo, Han"] and rows["From Zotero"]["abstract"] == "text" and "Another" in rows
    bomb = b'<!DOCTYPE x [<!ENTITY a "b">]><xml><records/></xml>'
    assert "not allowed" in _import(client, base, "a.xml", bomb).json()["error"]
    assert _import(client, base, "a.txt", b"just text").status_code == 400
    assert "reference library" in client.get(f"{base}/prisma.svg").text


def test_words_to_colour_can_be_changed(web) -> None:
    client, base = web
    words = client.get(base).json()["keywords"]
    assert {"salt", "blood pressure", "cohort"} <= set(words["include"]) and "mice" in words["exclude"] and "randomised" not in words["exclude"]
    words = client.post(f"{base}/keywords", json={"side": "exclude", "word": "Salt", "on": True}).json()
    assert "Salt" in words["exclude"] and "salt" not in words["include"]
    words = client.post(f"{base}/keywords", json={"side": "exclude", "word": "mice", "on": False}).json()
    assert "mice" not in words["exclude"] and "mice" not in client.get(base).json()["keywords"]["exclude"]
    assert client.post(f"{base}/keywords", json={"side": "x", "word": "mice", "on": True}).status_code == 400
