"""The suggested search asks for few parts, each with many names, and every search can be reported in full."""

from __future__ import annotations

import io
import re
import zipfile

import pytest

from meta_engine.connectors.mesh import look_up
from meta_engine.connectors.query_builder import validate_query_syntax
from meta_engine.connectors.search_builder import blocks, core, loose_parts, suggest
from meta_engine.core.models import DATABASES, PICO, SourceDB
from meta_engine.web import search_words
from tests.test_phase13_web_start import web  # noqa: F401  (fixture)

ALZHEIMER = {
    "heading": "Alzheimer Disease", "supplement": False, "wide": False, "thing": True, "action": False,
    "names": ["Alzheimer Disease", "Alzheimer's Disease", "Alzheimer Diseases", "Alzheimer Dementia", "Senile Dementia"],
}


@pytest.mark.parametrize(("term", "left", "groups"), [
    ("patients with Alzheimer's disease", "Alzheimer's disease", []), ("Adults with type 2 diabetes", "type 2 diabetes", []),
    ("people who have a stroke", "stroke", []), ("women with suspected endometriosis", "endometriosis", []), ("burn survivors", "burn survivors", []),
    ("adults", "", []), ("general population", "", []), ("children with asthma", "asthma", ["children"]), ("pregnant women", "", ["pregnancy"]),
    ("patient education", "patient education", []), ("older adults", "", []),
])
def test_a_term_is_reduced_to_what_abstracts_say(term, left, groups) -> None:
    assert core(term) == (left, groups)


def test_the_outcome_is_only_searched_when_it_is_needed() -> None:
    drug = PICO(population="patients with Alzheimer's disease", intervention="donepezil", comparison="placebo", outcome="cognition")
    found, left = blocks(drug)
    assert [b["part"] for b in found] == ["Population", "Intervention"] and left == ["Outcome"]
    query = suggest(drug, SourceDB.PUBMED, {"alzheimer's disease": ALZHEIMER})["query"]
    assert "patients with" not in query and "cognition" not in query and "placebo" not in query
    assert '"Alzheimer Disease"[Mesh]' in query and '"Senile Dementia*"[tiab]' in query and "donepezil*[tiab]" in query
    risk = PICO(framework="peco", population="adults", intervention="smoking", outcome="dementia")
    assert [b["part"] for b in blocks(risk)[0]] == ["Exposure", "Outcome"]


def test_every_database_gets_a_valid_search_with_the_years() -> None:
    pico = PICO(population="children with Alzheimer's disease, (early OR late) onset", intervention="drug \"x\", TNF inhibitors", outcome="death", start_year=2010, end_year=2020)
    for source in DATABASES:
        query = suggest(pico, source, {"alzheimer's disease": ALZHEIMER})["query"]
        assert validate_query_syntax(query).is_valid, query
        if source == SourceDB.SCHOLAR:  # a few words of each part, in at most 256 characters
            assert len(query) <= 256 and "(early OR late) onset" in query
            continue
        if source == SourceDB.CROSSREF:  # it knows no brackets and no operators
            assert "early late onset" in query and "(" not in query and query.endswith("year:2010-2020")
            continue
        assert ("20" in query or source == SourceDB.CENTRAL) and ("(early | late) onset" if source == SourceDB.SEMANTIC else "(early OR late) onset") in query and re.search("child", query)  # CENTRAL takes the years in its date box
        assert suggest(PICO(), source)["query"] == ""


def test_parts_that_only_lose_papers_are_left_to_screening() -> None:
    pico = PICO(population="inflammatory diseases", intervention="emicizumab", outcome="bleeding")
    names = {"emicizumab": ALZHEIMER, "inflammatory diseases": None}
    assert loose_parts(pico, names, {"Population": 100_000, "Intervention": 7_000}) == ["Population"]  # MeSH knows none of its words
    assert loose_parts(pico, names, {"Population": 100_000, "Intervention": 70_000}) == []
    known = names | {"inflammatory diseases": ALZHEIMER}
    assert loose_parts(pico, known, {"Population": 100_000, "Intervention": 7_000}) == []
    assert loose_parts(pico, known, {"Population": 100_000, "Intervention": 900}) == ["Population"]  # few enough to read them all
    assert suggest(pico, SourceDB.PUBMED, names, ["Population"])["left_out"] == ["Population", "Outcome"]


class FakePubMed:
    """MeSH with two headings, and a PubMed that counts."""

    asked: list[str] = []

    def __init__(self, **_) -> None: ...
    def __enter__(self):
        return self

    def __exit__(self, *_) -> None: ...

    def find_ids(self, database, term, *, retmax):
        self.asked.append(term)
        return ["1"] if "hypertension" in term else ["2"] if "disease" in term else []

    def get_json(self, url, params):
        names = {"1": ["Hypertension", "Blood Pressure, High", "High Blood Pressure"], "2": ["Disease"]}[params["id"]]
        return {"result": {params["id"]: {"ds_meshterms": names, "ds_recordtype": "descriptor", "ds_idxlinks": [{"treenum": "C14.907"}]}}}

    def esearch(self, query, **_):
        return len(query), []


def test_mesh_is_only_used_for_the_same_thing() -> None:
    client = FakePubMed()
    assert look_up(client, "hypertension")["names"] == ["Hypertension", "High Blood Pressure"]  # no index entries with commas
    assert look_up(client, "severe hypertension")["heading"] == "Hypertension"
    assert look_up(client, "coeliac disease") is None  # "disease" is far too wide


def test_the_reviewer_chooses_what_is_searched(web, monkeypatch) -> None:  # noqa: F811
    client, base, *_ = web
    monkeypatch.setattr(search_words, "PubMedClient", FakePubMed)
    protocol = client.get(f"{base}/protocol").json()
    protocol["elements"] |= {"condition": "hypertension", "population": "patients with severe hypertension, strange words"}
    protocol["note"] = "x"
    client.post(f"{base}/protocol", json=protocol)
    first = client.get(f"{base}/search").json()
    assert first["words"]["wanted"] and first["words"]["total"] is None
    ready = client.post(f"{base}/search-words", json={}).json()
    words, pubmed = ready["words"], ready["sources"][0]
    assert not words["wanted"] and words["total"] and words["unknown"] == ["strange words"] and '"High Blood Pressure*"[tiab]' in pubmed["query"]
    asked = len(FakePubMed.asked)
    again = client.post(f"{base}/search-words", json={"skip": [words["blocks"][1]["part"]]}).json()
    assert len(FakePubMed.asked) == asked and [b["used"] for b in again["words"]["blocks"]] == [True, False]  # looked up only once
    assert "strange" not in again["sources"][0]["query"]
    assert client.post(f"{base}/search-words", json={"skip": [b["part"] for b in words["blocks"]]}).status_code == 400
    narrow = client.post(f"{base}/search-words", json={"narrow": True}).json()
    assert "High Blood" not in narrow["sources"][0]["query"] and "patients with severe hypertension" in narrow["sources"][0]["query"]


def test_the_search_report_has_every_search(web) -> None:  # noqa: F811
    client, base, *_ = web
    client.post(f"{base}/import?source=embase&name=a.ris", content="TY  - JOUR\nTI  - Salt & <pressure>\nAU  - Haddad, R\nPY  - 2020\nER  - \n", headers={"content-type": "application/octet-stream"})
    answer = client.get(f"{base}/search-report.docx")
    assert answer.status_code == 200 and "search-report-" in answer.headers["content-disposition"]
    import xml.dom.minidom

    with zipfile.ZipFile(io.BytesIO(answer.content)) as z:
        for name in z.namelist():
            xml.dom.minidom.parseString(z.read(name))
        text = re.sub(r"<[^>]+>", " ", z.read("word/document.xml").decode())
    assert "Embase, imported file" in text and "a.ris" in text and "[to be filled in]" in text and "Duplicates removed: 0" in text
    assert "search-report.docx" in [f["path"] for f in client.get(f"{base}/files").json()]
    with zipfile.ZipFile(io.BytesIO(client.get(f"{base}/files.zip").content)) as z:
        assert "Tables/search-report.docx" in z.namelist()
