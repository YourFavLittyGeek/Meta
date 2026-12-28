"""Europe PMC, retracted papers, details that do not fit a DOI, and the list a strict reader would make."""

from __future__ import annotations

import httpx
import pytest

from meta_engine.connectors.europepmc import EuropePMCClient
from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import build_query, translate_raw_query
from meta_engine.core.db import Database
from meta_engine.core.models import (
    PICO,
    CanonicalStudy,
    ExtractionField,
    FieldDataType,
    Project,
    Report,
    RetrievalStatus,
    SearchMethod,
    SearchRun,
    SourceDB,
    StudyStatus,
)
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.web import paper_check
from tests.test_phase16_appraisal import web  # noqa: F401  (fixture)


def _result(n: int, source: str = "PPR") -> dict:
    return {
        "id": f"X{n}", "source": source, "doi": f"10.1/{n}", "title": f"Effect <i>in vivo</i> of p &lt;0.05 number{n}.", "pubYear": "2020",
        "abstractText": "<h4>Background</h4>Text", "authorList": {"author": [{"lastName": "Haddad", "initials": "R"}, {"collectiveName": "The Group"}]},
        "bookOrReportDetails": {"publisher": "medRxiv"},
    }


def test_europe_pmc_reads_every_page_and_marks_preprints() -> None:
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(dict(request.url.params))
        if len(asked) == 1:
            return httpx.Response(503)
        first = request.url.params["cursorMark"] == "*"
        return httpx.Response(200, json={"hitCount": 3, "nextCursorMark": "b" if first else "c", "resultList": {"result": [_result(1), _result(2)] if first else [_result(3, "AGR")]}})

    with Database(":memory:") as db, httpx.Client(transport=httpx.MockTransport(answer)) as http:
        project = db.create_project(Project(title="T", pico=PICO(population="adults")))
        with EuropePMCClient(http_client=http, sleep_fn=lambda _: None) as client:
            run, records = client.fetch_and_store(db, project.project_id, "x")
        assert (run.raw_hit_count, len(records)) == (3, 3) and asked[-1]["synonym"] == "false"
        assert records[0].title == "Effect in vivo of p <0.05 number1." and records[0].abstract == "Background: Text"
        assert records[0].authors == ["Haddad R", "The Group"] and records[0].journal == "medRxiv" and records[0].year == 2020
        deduplicate_project(db, project.project_id)
        early = paper_check.preprints(db, project.project_id)
        assert {s.title[-2] for s in db.list_canonical_studies(project.project_id) if s.study_id in early} == {"1", "2"}


def test_europe_pmc_says_when_it_refuses_a_search() -> None:
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"errMsg": "Bad query"}))) as http, EuropePMCClient(http_client=http) as client:
        with pytest.raises(RuntimeError, match="Bad query"):
            client.search("((")


def test_europe_pmc_query() -> None:
    query = build_query(PICO(population="adults OR elderly", intervention="vitamin D", start_year=2015), SourceDB.EUROPEPMC)
    assert query.endswith("AND PUB_YEAR:[2015 TO 2100] NOT SRC:MED") and 'TITLE_ABS:"vitamin D"' in query and 'TITLE_ABS:"elderly"' in query.replace("TITLE_ABS:elderly", 'TITLE_ABS:"elderly"')
    assert translate_raw_query(query, SourceDB.EUROPEPMC).is_valid
    assert build_query(PICO(), SourceDB.EUROPEPMC) == ""


@pytest.mark.parametrize(("change", "wrong"), [
    ({}, []), ({"title": "RETRACTED: Effect of drug on pain"}, []), ({"title": "Effect of drug on pain: a randomised controlled trial in ten hospitals"}, []),
    ({"title": "Soil bacteria in alpine lakes"}, ["Title"]), ({"publication_year": 2021}, []), ({"publication_year": 2010}, ["Year"]),
    ({"authorships": [{"author": {"display_name": "Bo Li"}}]}, ["First author"]), ({"authorships": []}, []),
    ({"authorships": [{"author": {"display_name": "The SPRINT Research Group"}}]}, []), ({"title": None, "publication_year": None}, []),
])
def test_details_that_do_not_fit(change, wrong) -> None:
    paper = {"title": "Effect of drug on pain", "year": 2020, "authors": ["Müller A"]}
    work = {"title": "Effect of drug on pain", "publication_year": 2020, "authorships": [{"author": {"display_name": "Anna Muller"}}]}
    assert [d["what"] for d in paper_check.differences(paper, work | change)] == wrong


@pytest.fixture
def online(monkeypatch):
    seen = {"openalex": [], "pubmed": [], "down": set()}

    def openalex(self, params, *a, **k):
        seen["openalex"].append(params["filter"])
        if "openalex" in seen["down"]:
            raise httpx.ConnectError("no")
        works = [
            {"doi": "https://doi.org/10.1000/bad", "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/77"}, "title": "Retracted: Bad trial", "publication_year": 2020, "is_retracted": False},
            {"doi": "https://doi.org/10.1000/other", "ids": {}, "title": "Soil bacteria in lakes", "publication_year": 1990, "is_retracted": True},
        ]
        return {"results": works if params["filter"].startswith("doi:") else []}

    def pubmed(self, term, **k):
        seen["pubmed"].append(term)
        if "pubmed" in seen["down"]:
            raise httpx.ConnectError("no")
        return (1, ["77"]) if "77[uid]" in term else (0, [])

    monkeypatch.setattr(OpenAlexClient, "_get_with_retry", openalex)
    monkeypatch.setattr(PubMedClient, "esearch", pubmed)
    return seen


def test_one_bad_doi_cannot_hide_a_retracted_paper(web, online, monkeypatch) -> None:  # noqa: F811
    client, base, pid, path, _, _ = web
    with Database(path) as db:
        for n in range(6):
            db.upsert_canonical_study(CanonicalStudy(study_id=f"s{n}", project_id=pid, title=f"Trial number {n}", doi=f"10.1000/{n}"))
        db.upsert_canonical_study(CanonicalStudy(study_id="odd", project_id=pid, title="Odd", doi="10.9/7"))
    monkeypatch.setattr(PubMedClient, "esearch", lambda self, term, **k: (int('"10.1000/4"[aid]' in term), []))
    data = client.post(f"{base}/final-check/papers", json={}).json()
    assert "10.9/7" not in str(online["openalex"])  # it would make OpenAlex leave out the others
    found = [i["text"] for i in _group(data, "Papers")["items"]]
    assert [t for t in found if t.startswith("Retracted")] == ["Retracted: Trial number 4"]
    assert not any("as retracted" in p for p in _group(data, "Papers")["passed"])


def _group(data, name):
    return next(g for g in data["groups"] if g["name"] == name)


def test_retracted_papers_are_marked_and_nothing_is_decided(web, online) -> None:  # noqa: F811
    client, base, pid, path, study, _ = web
    assert client.post(f"{base}/final-check/papers", json={}).status_code == 400  # no paper has a number
    with Database(path) as db:
        db.upsert_canonical_study(CanonicalStudy(study_id="bad", project_id=pid, title="Bad trial", doi="10.1000/BAD", year=2020, status=StudyStatus.INCLUDED))
        db.upsert_canonical_study(CanonicalStudy(study_id="other", project_id=pid, title="Effect of drug on pain", doi="10.1000/other", year=2020))
        db.upsert_canonical_study(CanonicalStudy(study_id="new", project_id=pid, title="WITHDRAWN: A review", pmid="5"))
        db.upsert_canonical_study(CanonicalStudy(study_id="fine", project_id=pid, title="Withdrawn patients in trials"))
    before = client.get(f"{base}/final-check").json()
    assert before["online"]["date"] is None and before["online"]["waiting"] == 3
    data = client.post(f"{base}/final-check/papers", json={}).json()
    # Only numbers leave the computer
    assert online["openalex"] == ["doi:10.1000/bad|10.1000/other", "pmid:5"] and "77[uid]" in online["pubmed"][0] and "pain" not in str(online)
    texts = {i["text"]: i for i in _group(data, "Papers")["items"]}
    assert "According to PubMed." in texts["Retracted: Bad trial"]["why"] and texts["Retracted: Bad trial"]["must"]
    assert "According to OpenAlex." in texts["Retracted: Effect of drug on pain"]["why"] and "Retracted: WITHDRAWN: A review" in texts
    assert "Soil bacteria" in texts["Its details do not fit its DOI: Effect of drug on pain"]["why"]
    assert not any("patients in trials" in t for t in texts if t.startswith("Retracted"))
    records = {r["id"]: r for r in client.get(f"{base}/screening").json()}
    assert records["bad"]["retracted"] == ["PubMed"] and records["bad"]["decision"] is None and records[study]["retracted"] == []
    assert data["online"]["waiting"] == 0


def test_one_service_down_is_said_and_both_down_keeps_the_last_look(web, online) -> None:  # noqa: F811
    client, base, pid, path, _, _ = web
    with Database(path) as db:
        db.upsert_canonical_study(CanonicalStudy(study_id="bad", project_id=pid, title="Bad trial", doi="10.1000/bad", pmid="77"))
    online["down"] = {"openalex"}
    data = client.post(f"{base}/final-check/papers", json={}).json()["online"]
    assert data["asked"] == ["PubMed"] and data["failed"] == ["OpenAlex"]
    online["down"] = {"openalex", "pubmed"}
    answer = client.post(f"{base}/final-check/papers", json={})
    assert answer.status_code == 400 and "could not be reached" in answer.text
    assert client.get(f"{base}/screening").json()[-1]["retracted"] or any(r["retracted"] for r in client.get(f"{base}/screening").json())


def test_weak_results_are_listed_once_for_each_outcome(web) -> None:  # noqa: F811
    client, base, _, path, _, _ = web

    def run(outcome, rows):
        body = {"outcome": outcome, "type": "binary", "measure": "RR", "model": "random", "rows": rows, "checked": True}
        assert client.post(f"{base}/analysis", json=body).status_code == 200

    def row(label, a, n, c, m, rob="low"):
        return {"label": label, "events_treat": str(a), "total_treat": str(n), "events_ctrl": str(c), "total_ctrl": str(m), "risk_of_bias": rob}

    run("Death", [row("A", 400, 1000, 200, 1000, "high"), row("B", 2, 20, 3, 20), row("C", 1, 20, 4, 20)])
    run("Pain", [row("A", 5, 20, 9, 20)])
    run("Pain", [row("A", 5, 20, 9, 20), row("B", 6, 20, 9, 20)])  # the last one counts
    texts = " / ".join(i["text"] for i in _group(client.get(f"{base}/final-check").json(), "Results")["items"])
    assert "Death: only 3 studies" in texts and "Death: the certainty was not rated" in texts
    assert "Pain: only 2 studies" in texts and "rests on one study" not in texts and "Pain: only 80 people in total" in texts
    assert "Death: only 2," not in texts


def test_search_and_values(web) -> None:  # noqa: F811
    client, base, pid, path, _, me = web
    with Database(path) as db:
        db.create_search_run(SearchRun(project_id=pid, source_db=SourceDB.PUBMED, method=SearchMethod.API, executed_at="2020-01-05T00:00:00Z"))
        report = db.create_report(Report(project_id=pid, title="Added paper", pdf_path="a.pdf", retrieval_status=RetrievalStatus.RETRIEVED))
        for n, (value, quote, sure) in enumerate((("12", "12 of 100", True), ("88", "12 of 100", True), ("7", None, True), ("5", "5 people", False), ("NR", None, True))):
            field = db.create_extraction_field(ExtractionField(project_id=pid, name=f"F{n}", data_type=FieldDataType.INTEGER))
            db.append_extraction_value_version(project_id=pid, field_id=field.field_id, report_id=report.report_id, raw_value=value, source_quote=quote, is_human_verified=sure, verified_by_reviewer_id=me if sure else None)
    data = client.get(f"{base}/final-check").json()
    texts = " / ".join(i["text"] for i in _group(data, "Search and screening")["items"])
    assert "Only one database was searched" in texts and "The last search is from January 2020" in texts
    values = {i["text"]: i["papers"] for i in _group(data, "Extracted values")["items"]}
    assert values == {
        "1 value from DALIL is not confirmed": ["Added paper"], "1 number is not in its quote": ["F1 = 88 in Added paper"], "1 number has no quote": ["F2 = 7 in Added paper"],
    }
    assert "Trial <one>" in _group(data, "Risk of bias")["items"][0]["papers"]
    assert client.get("/api/projects/none/final-check").status_code == 404
