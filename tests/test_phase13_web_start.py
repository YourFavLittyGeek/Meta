"""Starting a project from the browser app: request, setup, search, duplicates, analysis."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.query_builder import build_openalex_query
from meta_engine.core.models import PICO, SearchRun
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.core.db import Database
from meta_engine.pipeline.deduplicator import find_open_duplicate_studies
from meta_engine.web.intent import suggest_setup
from meta_engine.web.server import create_app

RIS = """TY  - JOUR
TI  - Prevalence of hypertension in Cairo adults
AU  - Hassan, A
PY  - 2019
DO  - 10.1/a
ER  -
TY  - JOUR
TI  - Prevalence of hypertension in Cairo adult
AU  - Hassan, A
PY  - 2020
ER  -
TY  - JOUR
TI  - Renal outcomes after transplantation
AU  - Said, M
PY  - 2018
DO  - 10.1/b
ER  -
TY  - JOUR
TI  - Renal outcomes after transplantation (reprint)
AU  - Said, M
PY  - 2018
DO  - 10.1/B
ER  -
"""
SETUP = {
    "title": "HTN", "framework": "cocopop", "elements": {"condition": "hypertension, high blood pressure", "population": "adults", "context": "Egypt"},
    "start_year": "2010", "end_year": "", "inclusion": [{"text": "Measured"}], "exclusion": [{"text": "Review"}, {"text": ""}, {"text": "Children"}],
}


@pytest.mark.parametrize(
    "text, kind, elements",
    [
        ("Meta-analysis from scratch of prevalence of hypertension among adults in Egypt", "review", {"condition": "hypertension", "population": "adults", "context": "Egypt"}),
        ("mortality rate of COVID-19 in ICU patients", "review", {"condition": "COVID-19", "population": "ICU patients", "context": ""}),
        ("effect of metformin versus placebo on weight loss in adults", "review", {"intervention": "metformin", "comparison": "placebo", "outcome": "weight loss", "population": "adults"}),
        ("extract data from my PDFs", "extraction", {"intervention": "", "population": ""}),
        ("I already have the numbers, make a forest plot", "analysis", {"intervention": ""}),
        ("Does aspirin prevent stroke?", "review", {"intervention": ""}),
    ],
)
def test_requests_are_understood(text, kind, elements) -> None:
    got = suggest_setup(text)
    assert got["kind"] == kind
    assert {k: got["elements"][k] for k in elements} == elements


@pytest.fixture
def web(tmp_path: Path):
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    pid = client.post("/api/projects", json=SETUP).json()["id"]
    return client, f"/api/projects/{pid}", pid, tmp_path / "t.db"


def _import(web, text=RIS, name="export.ris", source="scopus"):
    client, base, *_ = web
    return client.post(f"{base}/import?source={source}&name={name}", content=text.encode(), headers={"content-type": "application/octet-stream"})


def test_protocol_codes_are_never_reused(web) -> None:
    client, base, *_ = web
    p = client.get(f"{base}/protocol").json()
    assert [r["code"] for r in p["exclusion"]] == ["E1", "E2"] and p["start_year"] == 2010
    body = {**p, "exclusion": [p["exclusion"][0], {"text": "New"}]}  # E2 retired
    assert "why" in client.post(f"{base}/protocol", json=body).json()["error"]
    p = client.post(f"{base}/protocol", json={**body, "note": "Narrower"}).json()
    assert [r["code"] for r in p["exclusion"]] == ["E1", "E3"]
    p = client.post(f"{base}/protocol", json={**p, "exclusion": [{"text": "Again"}], "note": "x"}).json()
    assert p["exclusion"][0]["code"] == "E4" and len(p["versions"]) == 3
    assert client.post(f"{base}/protocol", json={**p, "start_year": "soon", "note": "x"}).status_code == 400
    assert client.post("/api/projects", json={**SETUP, "title": " "}).status_code == 400


def test_import_and_duplicates(web) -> None:
    client, base, pid, path = web
    data = _import(web).json()
    assert (data["records"], data["studies"], data["duplicates"]["total"]) == (4, 3, 1)  # same DOI joined
    assert (data["runs"][0]["saved"], data["runs"][0]["partial"]) == (4, False)
    with Database(path) as db:  # a search cut off by the limit is reported as incomplete
        db.create_search_run(SearchRun(project_id=pid, source_db="pubmed", method="api", query_string="x", raw_hit_count=9))
    cut = client.get(f"{base}/search").json()["runs"][0]
    assert (cut["saved"], cut["found"], cut["partial"]) == (0, 9, True)
    pair = data["duplicates"]["pairs"][0]
    ids = {"a": pair["a"]["id"], "b": pair["b"]["id"]}
    client.post(f"{base}/duplicates", json={**ids, "same": False})
    assert client.get(f"{base}/search").json()["duplicates"]["total"] == 0
    client.post(f"{base}/duplicates", json={**ids, "same": True})
    after = client.get(f"{base}/search").json()
    assert (after["studies"], after["duplicates"]["total"]) == (2, 0)
    for bad in (_import(web, "nothing here"), _import(web, name="x.exe"), _import(web, "\x00", name="x.xlsx")):
        assert bad.status_code == 400
    assert len(client.get(f"{base}/search").json()["runs"]) == 2  # failed imports leave nothing behind
    with Database(path) as db:
        assert find_open_duplicate_studies(db, pid) == ([], 0)
    assert client.get(f"{base}/prisma.svg").headers["content-type"].startswith("image/svg+xml")


def test_search_errors_are_explained(web, monkeypatch) -> None:
    client, base, *_ = web
    sources = {s["id"]: s for s in client.get(f"{base}/search").json()["sources"]}
    assert "high blood pressure" in sources["pubmed"]["query"] and "Egypt" not in sources["pubmed"]["query"]

    def search(**body):
        return client.post(f"{base}/search", json={"source": "pubmed", "query": "x", "limit": 10, **body}).json()["error"]

    assert "empty" in search(query=" ")
    assert "mistake" in search(query="(a AND b")
    assert "10000" in search(limit=10**6)

    def offline(*args, **kwargs):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(PubMedClient, "fetch_and_store", offline)
    assert "internet" in search()
    assert client.post(f"{base}/search", json={"source": "scopus", "query": "x", "limit": 10}).status_code == 400  # no key


def test_typed_numbers_to_result(web) -> None:
    client, base, *_ = web
    rows = [{"label": f"S{i}", "events": e, "total": n, "subgroup": g} for i, (e, n, g) in enumerate([("12", "100", "A"), ("30", "150", "A"), ("8", "90", "B"), ("22", "110", "B")])]
    body = {"outcome": "HTN", "type": "proportion", "measure": "PLOGIT", "rows": rows, "checked": True}
    assert "checked" in client.post(f"{base}/analysis", json={**body, "checked": False}).json()["error"]
    bad = client.post(f"{base}/analysis", json={**body, "rows": [*rows, {"label": "S1", "events": "200", "total": "100"}, {"label": "Z", "events": "x", "total": "9"}, {"label": "Q", "events": "1"}]}).json()["error"]
    assert "listed twice" in bad and "exceeds" in bad and "Z: Events" in bad and "Q has no Total" in bad
    aid = client.post(f"{base}/analysis", json=body).json()["id"]
    result = client.get(f"{base}/analysis/{aid}").json()
    assert result["studies"] == 4 and "%" in result["main"] and len(result["subgroups"]) == 2 and "GLMM" in result["model"]
    fixed = client.post(f"{base}/analysis", json={**body, "model": "fixed"}).json()["id"]
    assert client.get(f"{base}/analysis/{fixed}").json()["prediction"] is None
    history = client.get(f"{base}/analysis").json()["history"]
    assert [h["id"] for h in history] == [fixed, aid]
    for name in ("forest.svg", "funnel.svg", "analysis.xlsx"):
        assert client.get(f"{base}/analysis/{aid}/{name}").status_code == 200
    assert client.get(f"{base}/analysis/{aid}/other").status_code == 404
    assert client.get(f"{base}/analysis/none").status_code == 404


def test_openalex_searches_abstracts_within_the_years() -> None:
    query = build_openalex_query(PICO(framework="cocopop", condition="hypertension", population="adults", start_year=2015))
    assert query == "(hypertension) AND (adults) AND publication_year:2015-"
    sent = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(dict(request.url.params))
        return httpx.Response(200, json={"meta": {"count": 0}, "results": []})

    with httpx.Client(transport=httpx.MockTransport(answer)) as http:
        client = OpenAlexClient(http_client=http)
        client.search_works(query)
        client.search_works("(hypertension)")
    assert sent[0]["search.title_and_abstract"] == "(hypertension) AND (adults)"
    assert sent[0]["filter"] == "publication_year:2015-"
    assert "filter" not in sent[1] and "search" not in sent[1]
