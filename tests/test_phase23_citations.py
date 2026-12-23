"""Reference files in and out, and the words that are coloured while screening."""

from __future__ import annotations

import csv
import io

import pytest
from starlette.testclient import TestClient

from meta_engine.core.db import Database
from meta_engine.core.models import Criteria, Criterion, PICO, Project, Reviewer, ReviewerRole, ScreeningEvent, ScreeningEventSource, ScreeningStage, ScreeningVerdict
from meta_engine.connectors.file_importer import _split_authors
from meta_engine.export.citations import details, last_first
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


CHAPTER = """TY  - CHAP
TI  - Salt in the diet of older adults
AU  - Smith, John
A2  - Doe, Jane
A2  - van der Berg, Eva
T2  - Handbook of Nutrition
PB  - Wiley & Sons
CY  - Chichester
SN  - 978-1-1195-3660-4
PY  - 2020
SP  - 10
EP  - 20
KW  - sodium
KW  - Blood Pressure, High
N1  - Read chapter 3
ER  - 

TY  - BOOK
TI  - A whole book about sodium
A2  - Series, Ed
A3  - Lopez Garcia, Ana Maria
PB  - Springer
PY  - 2019
ER  - 

TY  - THES
TI  - A thesis about sodium intake
AU  - Lopez Garcia, Ana Maria
PB  - Cairo University
PY  - 2018
ER  - 
"""


def test_kind_editors_publisher_and_notes_survive_every_format(web) -> None:
    client, base = web
    assert _import(client, base, "a.ris", CHAPTER.encode()).status_code == 200

    def table(where):
        text = client.get(f"{where}/citations/csv?set=all").content.decode("utf-8-sig")
        return {r["Title"]: r for r in csv.DictReader(io.StringIO(text))}

    first = table(base)
    chapter, book, thesis = (first[t] for t in ("Salt in the diet of older adults", "A whole book about sodium", "A thesis about sodium intake"))
    assert {k: chapter[k] for k in ("Type", "Editors", "Journal", "Publisher", "Place", "ISSN", "ISBN", "Keywords", "Notes", "Pages")} == {
        "Type": "Book chapter", "Editors": "Doe, Jane; van der Berg, Eva", "Journal": "Handbook of Nutrition", "Publisher": "Wiley & Sons", "Place": "Chichester",
        "ISSN": "", "ISBN": "978-1-1195-3660-4", "Keywords": "sodium; Blood Pressure, High", "Notes": "Read chapter 3", "Pages": "10-20",
    }
    assert (book["Type"], book["Editors"]) == ("Book", "Lopez Garcia, Ana Maria")
    assert (thesis["Type"], thesis["Publisher"], thesis["Authors"]) == ("Thesis", "Cairo University", "Lopez Garcia, Ana Maria")

    for fmt, name, sign in (("ris", "a.ris", "TY  - CHAP"), ("bib", "a.bib", "@incollection{"), ("endnote", "a.xml", 'name="Book Section"'), ("csv", "a.csv", "Book chapter")):
        file = client.get(f"{base}/citations/{fmt}?set=all")
        assert sign in file.text, fmt
        other = client.post("/api/projects", json={"title": fmt, "framework": "pico"}).json()["id"]
        assert _import(client, f"/api/projects/{other}", name, file.content).status_code == 200, fmt
        assert table(f"/api/projects/{other}") == first, fmt


def test_details_of_other_sources() -> None:
    bib = details({"id": "x", "entry_type": "phdthesis", "author": "Doe, Jane", "school": "K{\\\"o}ln", "keywords": "a, b", "editor": "M{\\\"u}ller, Eva and Roe, Al"})
    assert (bib["kind"], bib["publisher"], bib["keywords"], bib["editors"]) == ("thesis", "Köln", "a; b", "Müller, Eva; Roe, Al")
    nbib = details({"PMID": ["1"], "IS": ["1234-567X (Electronic)", "1234-5678 (Linking)"], "MH": ["*Hypertension", "Sodium, Dietary"]})
    assert (nbib["kind"], nbib["issn"], nbib["keywords"]) == ("article", "1234-567X", "Hypertension; Sodium, Dietary")
    zotero = details({"Item Type": "bookSection", "Type": "x", "Editor": "Doe, Jane", "Manual Tags": "a; b", "Automatic Tags": None, "ISSN": None})
    assert (zotero["kind"], zotero["editors"], zotero["keywords"]) == ("chapter", "Doe, Jane", "a; b")
    assert details({"type": "book-chapter"})["kind"] == "chapter" and details({"type": "editorial"})["kind"] == ""


def test_keywords_of_endnote_tagged_files(web) -> None:
    client, base = web
    enw = "%0 Book Section\n%A Smith, John\n%E Doe, Jane\n%T From EndNote\n%B A book\n%I Wiley\n%K salt\nblood pressure\n%@ 1234-5678\n"
    assert _import(client, base, "a.enw", enw.encode()).status_code == 200
    text = client.get(f"{base}/citations/ris?set=all").text
    assert all(line in text for line in ("TY  - CHAP", "A2  - Doe, Jane", "T2  - A book", "PB  - Wiley", "KW  - salt\r\nKW  - blood pressure", "SN  - 1234-5678"))


def test_a_published_preprint_is_an_article(web) -> None:
    client, base = web
    ris = "TY  - {}\nTI  - The same paper about sodium intake\nAU  - Smith, John\nDO  - 10.1/same\nPY  - 2020\nER  - \n"
    for kind, name in (("INPR", "a.ris"), ("JOUR", "b.ris")):
        assert _import(client, base, name, ris.format(kind).encode()).status_code == 200
    text = client.get(f"{base}/citations/ris?set=all").text
    assert text.count("TY  - ") == 1 and "TY  - JOUR" in text


@pytest.mark.parametrize(("text", "authors"), [
    ("Smith, John", ["Smith, John"]), ("Smith, J.", ["Smith, J."]), ("van der Berg, John Peter", ["van der Berg, John Peter"]), ("Smith, John A.", ["Smith, John A."]),
    ("Smith J, Doe K", ["Smith J", "Doe K"]), ("John Smith, Jane Doe", ["John Smith", "Jane Doe"]), ("Smith, J., Doe, K. L.", ["Smith, J.", "Doe, K. L."]),
    ("Smith J, Doe K, Roe L", ["Smith J", "Doe K", "Roe L"]), ("Smith, John; Doe, Jane", ["Smith, John", "Doe, Jane"]), ("", []),
])
def test_authors_in_one_cell(text, authors) -> None:
    assert _split_authors(text) == authors
