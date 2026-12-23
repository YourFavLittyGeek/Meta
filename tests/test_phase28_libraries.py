"""The user's own libraries beside the projects: create, rename, copy, move, delete, tags, notes and references as text."""

from __future__ import annotations

import sqlite3

import pytest
from starlette.testclient import TestClient

from meta_engine.core.db import Database
from meta_engine.core.migrations import MIGRATIONS, migrate_database
from meta_engine.core.models import CanonicalStudy
from meta_engine.export.citations import NO_DETAILS, Citation
from meta_engine.export.styles import apa, vancouver
from meta_engine.web.server import create_app

RIS = """TY  - JOUR
TI  - Salt reduction in adults with raised blood pressure
AU  - Smith, John
DO  - 10.1/salt
PY  - 2020
T2  - J Test
VL  - 3
KW  - sodium
ER  - 

TY  - JOUR
TI  - Short
AU  - Doe, Jane
PY  - 2019
ER  - 
"""
OTHER = "TY  - THES\nTI  - A thesis that is in no project at all\nAU  - Roe, Al\nPB  - Cairo University\nPY  - 2018\nER  - \n"


@pytest.fixture
def web(tmp_path):
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    a, b = (client.post("/api/projects", json={"title": t, "framework": "pico"}).json()["id"] for t in ("Salt", "Stroke"))
    assert _file(client, f"/api/projects/{a}/import?source=library&name=a.ris", RIS).status_code == 200
    return client, a, b


def _file(client, url, text):
    return client.post(url, content=text.encode(), headers={"Content-Type": "application/octet-stream"})


def _papers(client):
    return {p["title"]: p for p in client.get("/api/references").json()["papers"]}


def _new(client, name="Reading"):
    return client.post("/api/libraries", json={"action": "create", "name": name}).json()["id"]


def _do(client, action, ids, **more):
    return client.post("/api/libraries/papers", json={"action": action, "ids": ids, **more})


SALT = "Salt reduction in adults with raised blood pressure"
THESIS = "A thesis that is in no project at all"


def test_a_library_is_created_renamed_copied_and_deleted(web) -> None:
    client, a, _ = web
    lib = _new(client, "  Reading   list ")
    data = client.get("/api/references").json()
    assert data["libraries"] == [{"id": lib, "name": "Reading list"}] and {p["title"] for p in data["projects"]} == {"Salt", "Stroke"}
    ids = [p["id"] for p in _papers(client).values()]
    assert _do(client, "copy", ids, to=lib).json() == {"added": 2, "already": 0} and _do(client, "copy", ids, to=lib).json() == {"added": 0, "already": 2}
    assert len(_papers(client)) == len(client.get("/api/references").json()["papers"]) == 2  # also the one with a short title and no DOI
    assert client.post("/api/libraries", json={"action": "rename", "id": lib, "name": "To read"}).status_code == 200
    twin = client.post("/api/libraries", json={"action": "duplicate", "id": lib, "name": "Copy"}).json()["id"]
    of_project = client.post("/api/libraries", json={"action": "duplicate", "id": a, "project": True, "name": "From salt"}).json()["id"]
    assert set(_papers(client)[SALT]["libraries"]) == {lib, twin, of_project}
    assert client.post("/api/libraries", json={"action": "rename", "id": a, "project": True, "name": "Salt and pressure"}).status_code == 200
    assert client.get(f"/api/projects/{a}").json()["title"] == "Salt and pressure"
    for one in (lib, twin, of_project):
        assert client.post("/api/libraries", json={"action": "delete", "id": one}).status_code == 200
    assert client.get("/api/references").json()["libraries"] == [] and len(_papers(client)) == 2
    assert client.post("/api/libraries", json={"action": "delete", "id": a}).status_code == 404  # a project is not deleted as a library
    assert client.post("/api/libraries", json={"action": "create", "name": " "}).status_code == 400
    _new(client, "Same")
    assert "already" in client.post("/api/libraries", json={"action": "create", "name": "same"}).json()["error"]


def test_papers_move_between_libraries_but_not_out_of_a_project(web) -> None:
    client, a, b = web
    one, two = _new(client, "One"), _new(client, "Two")
    paper = _papers(client)[SALT]["id"]
    _do(client, "copy", [paper], to=one)
    assert _do(client, "move", [paper], **{"from": one}, to=two).json()["added"] == 1 and _papers(client)[SALT]["libraries"] == [two]
    assert "PRISMA" in _do(client, "move", [paper], to=one).json()["error"] and "PRISMA" in _do(client, "delete", [paper]).json()["error"]
    assert _do(client, "move", [paper], **{"from": two}, to=two).status_code == 400 and _do(client, "copy", ["x"], to=one).status_code == 404
    before = client.get(f"/api/projects/{a}/screening").json()
    assert _do(client, "remove", [paper], **{"from": two}).status_code == 200 and _papers(client)[SALT]["libraries"] == []
    assert client.get(f"/api/projects/{a}/screening").json() == before


def test_a_file_goes_into_a_library_and_from_there_into_a_project(web) -> None:
    client, _, b = web
    lib = _new(client)
    assert _file(client, f"/api/libraries/import?library={lib}&name=a.ris", OTHER + "\n" + RIS).json() == {"added": 3, "already": 0}
    assert _file(client, f"/api/libraries/import?library={lib}&name=a.ris", OTHER).json() == {"added": 0, "already": 1}
    assert _file(client, f"/api/libraries/import?library={lib}&name=a.exe", OTHER).status_code == 400
    thesis = _papers(client)[THESIS]
    assert thesis["in"] == [] and client.get(f"/api/references/paper?id={thesis['id']}").json()["details"]["kind"] == "Thesis"
    assert _do(client, "copy", [thesis["id"]], to=b, to_project=True).json() == {"added": 1, "already": 0}
    assert _do(client, "copy", [thesis["id"]], to=b, to_project=True).json() == {"added": 0, "already": 1}
    assert [r["title"] for r in client.get(f"/api/projects/{b}/screening").json()] == [THESIS]
    assert "TY  - THES" in client.get(f"/api/projects/{b}/citations/ris?set=all").text and "reference library: n = 1" in client.get(f"/api/projects/{b}/prisma.svg").text
    assert _papers(client)[THESIS]["libraries"] == [lib] and _papers(client)[THESIS]["in"][0]["project"] == b


def test_a_paper_of_no_project_is_kept_until_it_is_deleted(web) -> None:
    client, *_ = web
    lib = _new(client)
    _file(client, f"/api/libraries/import?library={lib}&name=a.ris", OTHER)
    client.post("/api/libraries", json={"action": "delete", "id": lib})
    assert _papers(client)[THESIS]["libraries"] == []
    assert _do(client, "delete", [_papers(client)[THESIS]["id"]]).status_code == 200 and THESIS not in _papers(client)


def test_tags_notes_and_export(web) -> None:
    client, a, _ = web
    ids = [p["id"] for p in _papers(client).values()]
    say = lambda **body: client.post("/api/references/paper", json=body)
    assert say(ids=ids, tag="Key trial").status_code == say(ids=ids[:1], tag="key TRIAL").status_code == 200
    paper = _papers(client)[SALT]
    assert say(ids=[paper["id"]], note=" Read table 2 ").status_code == 200
    paper = _papers(client)[SALT]
    assert paper["tags"] == ["Key trial"] and paper["note"] == "Read table 2"
    ris = client.get(f"/api/references/export/ris?ids={paper['id']}").text
    assert ris.count("TY  - ") == 1 and "KW  - Key trial" in ris and "KW  - sodium" in ris and "N1  - Read table 2" in ris and "VL  - 3" in ris
    assert client.get(f"/api/references/export/ris?project={a}").text.count("TY  - ") == 2 and client.get("/api/references/export/exe").status_code == 400
    assert client.post("/api/references/cite", json={"ids": [paper["id"]], "style": "apa"}).json()["text"] == f"Smith, J. (2020). {SALT}. J Test, 3. https://doi.org/10.1/salt"
    say(ids=ids, tag="Key trial", on=False)
    say(ids=[paper["id"]], note="")
    assert not any(p["tags"] or p["note"] for p in _papers(client).values())
    assert say(ids=ids, note="x").status_code == say(ids=ids, tag=" ").status_code == 400


def test_references_as_text() -> None:
    def ref(kind="article", authors=("Smith, John Paul", "Doe J"), journal="J Test", **more):
        return Citation(CanonicalStudy(project_id="", title="A title", authors=list(authors), year=2020, journal=journal), NO_DETAILS | {"kind": kind, **more})

    article = ref(volume="3", number="2", pages="10-20")
    assert vancouver(article) == "Smith JP, Doe J. A title. J Test. 2020;3(2):10-20."
    assert apa(article) == "Smith, J. P., & Doe, J. (2020). A title. J Test, 3(2), 10–20."
    chapter = ref("chapter", journal="Big Book", publisher="Wiley", place="London", editors="Roe, Al", pages="1-5")
    assert vancouver(chapter) == "Smith JP, Doe J. A title. In: Roe A, editor. Big Book. London: Wiley; 2020. p. 1-5."
    assert apa(chapter) == "Smith, J. P., & Doe, J. (2020). A title. In A. Roe (Ed.), Big Book (pp. 1–5). Wiley."
    many = ref(authors=[f"Author{chr(65 + n)}, X" for n in range(8)])
    assert "AuthorF X, et al. A title" in vancouver(many)
    assert vancouver(ref("report", ("World Health Organization",), None, publisher="WHO", place="Geneva")) == "World Health Organization. A title. Geneva: WHO; 2020."
    assert apa(ref("thesis", ("Roe, Al",), None, publisher="Cairo University")) == "Roe, A. (2020). A title [Doctoral dissertation, Cairo University]."


def test_an_older_database_gets_the_libraries_without_losing_anything(tmp_path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    migrate_database(conn, migrations=MIGRATIONS[:1])
    conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('p', 'Old', '{}', '{}', '2026-01-01')")
    conn.commit()
    conn.close()
    with Database(path) as db:
        assert db.schema_version() == 2 and db.list_projects()[0].title == "Old" and "libraries" in db.list_tables() and not db.foreign_key_check()
