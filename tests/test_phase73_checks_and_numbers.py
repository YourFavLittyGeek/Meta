"""The four extra databases, the check of references, the steps that improve a search, and the numbers about the papers."""

from __future__ import annotations

import httpx
import pytest

from meta_engine.connectors import more_sources
from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.search_builder import suggest
from meta_engine.core.config import EXTRA_CONNECTORS, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import PICO, CanonicalStudy, Project, SourceDB
from meta_engine.web import autopilot, ref_check, search_rounds
from tests.test_phase16_appraisal import web  # noqa: F401  (fixture)

CROSSREF = {
    "DOI": "10.1000/one", "title": ["Exercise training for adults with heart failure"], "container-title": ["Heart Trials"], "issued": {"date-parts": [[2019, 3]]}, "type": "journal-article",
    "author": [{"family": "Haddad", "given": "Rana"}, {"family": "Lind", "given": "Per"}], "volume": "7", "page": "11-19", "abstract": "<jats:title>Aims</jats:title><jats:p>To test it.</jats:p>",
}


@pytest.fixture
def extras(monkeypatch):
    for name in EXTRA_CONNECTORS:
        monkeypatch.setenv(f"{name.upper()}_ENABLED", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _fetch(source: SourceDB, answer, limit=None):
    with Database(":memory:") as db, httpx.Client(transport=httpx.MockTransport(answer)) as http:
        project = db.create_project(Project(title="T", pico=PICO(population="adults")))
        with more_sources.EXTRA_CLIENTS[source](http_client=http, sleep_fn=lambda _: None) as client:
            return client.fetch_and_store(db, project.project_id, "heart year:2015-2020" if source in (SourceDB.SEMANTIC, SourceDB.CROSSREF) else "heart", max_records=limit)


def test_the_extra_databases_are_off_until_someone_turns_them_on(web) -> None:  # noqa: F811
    client = web[0]
    get_settings.cache_clear()
    plugins = {p["id"]: p for p in client.get("/api/settings").json()["plugins"]}
    assert all(not plugins[n]["on"] and not plugins[n]["needs_key"] for n in EXTRA_CONNECTORS)


def test_semantic_scholar_reads_every_page_and_tells_when_it_is_busy(extras) -> None:
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(dict(request.url.params))
        if len(asked) == 1:
            return httpx.Response(429)
        n = 2 if "token" in request.url.params else 1
        row = {"paperId": f"p{n}", "title": f"Paper {n}", "year": 2018, "authors": [{"name": "R. Haddad"}], "journal": {"name": "Heart"}, "externalIds": {"ArXiv": "2001.00001"} if n == 2 else {"DOI": "10.1000/ONE", "PubMed": 77}}
        return httpx.Response(200, json={"total": 2, "data": [row], "token": None if n == 2 else "next"})

    run, records = _fetch(SourceDB.SEMANTIC, answer)
    assert (run.raw_hit_count, len(records)) == (2, 2) and asked[1]["query"] == "heart" and asked[1]["year"] == "2015-2020"
    assert records[0].doi == "10.1000/one" and records[0].pmid == "77" and records[0].raw_payload["type"] == "article"
    assert records[1].doi == "10.48550/arxiv.2001.00001" and records[1].raw_payload["type"] == "preprint"
    with pytest.raises(RuntimeError, match="busy"):
        _fetch(SourceDB.SEMANTIC, lambda _: httpx.Response(429))


def test_crossref_counts_only_what_was_looked_at(extras) -> None:
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(dict(request.url.params))
        return httpx.Response(200, json={"message": {"total-results": 138_189, "items": [CROSSREF] * int(request.url.params["rows"])}})

    run, records = _fetch(SourceDB.CROSSREF, answer, 3)
    assert run.raw_hit_count == 3 and "from-pub-date:2015" in asked[0]["filter"] and asked[0]["query.bibliographic"] == "heart"
    assert records[0].abstract == "Aims: To test it." and records[0].year == 2019 and records[0].authors == ["Haddad Rana", "Lind Per"] and records[0].raw_payload["pages"] == "11-19"


def test_arxiv_and_datacite(extras) -> None:
    entry = "<entry><id>http://arxiv.org/abs/2001.0000{n}v2</id><title>Deep\n learning</title><summary>Text</summary><published>2020-01-02T00:00:00Z</published><author><name>Rana Haddad</name></author></entry>"
    feed = '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/"><opensearch:totalResults>2</opensearch:totalResults>{}</feed>'
    run, records = _fetch(SourceDB.ARXIV, lambda r: httpx.Response(200, text=feed.format(entry.replace("{n}", "1" if r.url.params["start"] == "0" else "2"))))
    assert [r.doi for r in records] == ["10.48550/arxiv.2001.00001", "10.48550/arxiv.2001.00002"] and records[0].title == "Deep learning" and run.raw_hit_count == 2
    item = {"attributes": {"doi": "10.5/x", "titles": [{"title": "Data of a trial"}], "creators": [{"familyName": "Haddad", "givenName": "R"}], "publicationYear": 2021, "types": {"resourceTypeGeneral": "Dataset"}, "publisher": "Zenodo"}}
    _, records = _fetch(SourceDB.DATACITE, lambda r: httpx.Response(200, json={"meta": {"total": 1}, "data": [item], "links": {}}))
    assert records[0].year == 2021 and records[0].journal == "Zenodo" and records[0].authors == ["Haddad R"]


def test_suggested_searches_in_the_style_of_each_database() -> None:
    pico = PICO(population="heart failure, HF", intervention="exercise, walking", start_year=2015, end_year=2020)
    words = {s: suggest(pico, s)["query"] for s in more_sources.EXTRA_CLIENTS}
    assert " + " in words[SourceDB.SEMANTIC] and "|" in words[SourceDB.SEMANTIC] and " AND " not in words[SourceDB.SEMANTIC] and words[SourceDB.SEMANTIC].endswith("year:2015-2020")
    assert 'all:"heart failure"' in words[SourceDB.ARXIV] and "submittedDate:[2015" in words[SourceDB.ARXIV]
    assert "publicationYear:[2015 TO 2020]" in words[SourceDB.DATACITE]
    assert not set('"()|') & set(words[SourceDB.CROSSREF]) and " AND " not in words[SourceDB.CROSSREF]


# --- Checking references --------------------------------------------------------------------------


@pytest.mark.parametrize(("text", "count"), [
    ("1. First paper of all.\nHeart 2019\n2. Second paper here.\n3. Third paper here.", 3), ("[1] First paper.\n[2] Second paper.", 2),
    ("First paper, one line.\nSecond paper, one line.", 2), ("First paper,\non two lines.\n\nSecond paper,\non two lines.", 2), ("References\n10.1000/one\n10.1000/two", 2),
])
def test_a_pasted_list_is_split(text, count) -> None:
    assert len(ref_check.split_list(text)) == count


@pytest.mark.parametrize(("text", "doi"), [
    ("Lancet 1998. doi:10.1016/S0140-6736(97)11096-0.", "10.1016/s0140-6736(97)11096-0"), ("(see https://doi.org/10.1136/bmj.n71)", "10.1136/bmj.n71"), ("arXiv:1706.03762", "10.48550/arxiv.1706.03762"), ("no number", None),
])
def test_a_doi_is_read_without_the_signs_around_it(text, doi) -> None:
    assert ref_check.from_line(text)["doi"] == doi


@pytest.fixture
def services(monkeypatch):
    down: set[str] = set()

    def answer(request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        if host in down:
            return httpx.Response(503)
        if host == "api.crossref.org":
            if path == "/works":
                return httpx.Response(200, json={"message": {"items": [CROSSREF]}})
            work = {"/works/10.1000/one": CROSSREF, "/works/10.1000/bad": CROSSREF | {"DOI": "10.1000/bad", "updated-by": [{"type": "retraction"}]}}.get(path)
            return httpx.Response(200, json={"message": work}) if work else httpx.Response(404)
        if host == "api.openalex.org":
            return httpx.Response(200, json={"results": []})
        if host == "www.ebi.ac.uk":
            return httpx.Response(200, json={"resultList": {"result": []}})
        return httpx.Response(404)

    real = httpx.Client
    monkeypatch.setattr(ref_check.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(answer)))
    return down


@pytest.mark.parametrize(("line", "state", "wrong"), [
    ("Haddad R, Lind P. Exercise training for adults with heart failure. Heart Trials 2019;7:11-19.", "ok", []),
    ("Haddad R, Lind P. Exercise training for adults with heart failure. Heart Trials 2009;7:11-19. doi:10.1000/one", "differs", ["Year"]),
    ("Novak T. Exercise training for adults with heart failure. J Invented 2023;1:1.", "near", ["Year", "Authors"]),
    ("Novak T. Lemon tea for the wounds of giraffes, a large randomised trial. J Invented 2023;1:1. doi:10.1000/none", "none", []),
    ("10.1000/one", "ok", []),
])
def test_references_that_are_real_wrong_or_not_found(web, services, line, state, wrong) -> None:  # noqa: F811
    client = web[0]
    entries = client.post("/api/reference-check/read", json={"text": line}).json()["entries"]
    found = client.post("/api/reference-check", json={"entries": entries}).json()["results"][0]
    assert found["state"] == state and [d["what"] for d in found["differs"]] == wrong
    assert ("This DOI does not exist." in found["notes"]) == (state == "none")


def test_retracted_wrong_doi_and_a_service_that_is_down(web, services) -> None:  # noqa: F811
    client = web[0]

    def ask(**entry):
        return client.post("/api/reference-check", json={"entries": [{"text": entry["title"], **entry}]}).json()["results"][0]

    assert ask(title="Exercise training for adults with heart failure", doi="10.1000/bad")["paper"]["retracted"] is True
    other = ask(title="Sleep of penguins in the long winter", doi="10.1000/one")
    assert other["state"] == "none" and "belongs to another paper" in other["notes"][0]
    services.add("api.crossref.org")  # then nobody can say that a paper does not exist
    missing = ask(title="Sleep of penguins in the long winter")
    assert missing["state"] == "failed" and missing["failed"] == ["Crossref"]


def test_a_file_is_read_and_the_real_papers_are_kept(web) -> None:  # noqa: F811
    client = web[0]
    octet = {"Content-Type": "application/octet-stream"}
    ris = b"TY  - JOUR\nTI  - Exercise training\nAU  - Haddad, R\nPY  - 2019\nER  - \n"
    assert client.post("/api/reference-check/file?name=a.ris", content=ris, headers=octet).json()["entries"][0]["title"] == "Exercise training"
    assert len(client.post("/api/reference-check/file?name=a.txt", content=b"One paper of 2019.\nAnother paper of 2020.", headers=octet).json()["entries"]) == 2
    assert client.post("/api/reference-check", json={"entries": [{"text": "x"}] * 7}).status_code == 400
    paper = {"title": "Exercise training", "authors": ["Haddad R"], "year": 2019, "journal": "Heart Trials", "doi": "10.1000/one", "volume": "7"}
    kept = client.post("/api/reference-check/keep", json={"name": "Checked", "papers": [paper]}).json()
    assert kept["added"] == 1
    saved = next(p for p in client.get("/api/references").json()["papers"] if p["doi"] == "10.1000/one")
    assert saved["title"] == "Exercise training"


# --- Improving a search ---------------------------------------------------------------------------


@pytest.fixture
def counts(monkeypatch):
    def esearch(self, query, **k):
        if "[ti]" in query:
            return 900, ["1"]
        return {3: 4, 2: 400, 1: 90_000}[query.count("[tiab]")], ["1"]

    monkeypatch.setattr(PubMedClient, "esearch", esearch)
    monkeypatch.setattr(search_rounds.get_settings(), "llm_provider", "none", raising=False)


def _step(client, base, tried=(), **body):
    return client.post(f"{base}/search/step", json={"source": "pubmed", "tried": list(tried), **body}).json()


def test_a_rule_makes_a_narrow_search_wider_and_a_wide_one_narrower(web, counts, monkeypatch) -> None:  # noqa: F811
    client, base = web[0], web[1]
    monkeypatch.setattr(type(get_settings()), "llm_ready", property(lambda self: False))
    first = _step(client, base, query="(heart[tiab]) AND (walk[tiab]) AND (rare[tiab])")
    assert first["count"] == 4 and first["size"] == "few" and first["by"] == ""
    second = _step(client, base, [first])
    assert second["count"] == 400 and second["size"] == "fine" and second["by"] == "rule" and "Without this part" in second["why"]
    counted = {"a[tiab] AND b[tiab]": 0, "a[tiab] AND c[tiab]": 10, "b[tiab] AND c[tiab]": 30}  # the first change finds nothing, and none finds enough
    with monkeypatch.context() as m:
        m.setattr(PubMedClient, "esearch", lambda self, query, **k: (counted[query], []))
        assert _step(client, base, [{"query": "a[tiab] AND b[tiab] AND c[tiab]", "count": 0}])["count"] == 30
    # What the review is about stays in the search, even when leaving it out would find more
    with Database(web[3]) as db:
        project = db.get_project(web[2])
        pico = project.pico.model_copy(update={"intervention": "walking"})
    with monkeypatch.context() as m:
        m.setattr(PubMedClient, "esearch", lambda self, query, **k: (1000, []))
        query = search_rounds._by_rule(PubMedClient(), SourceDB.PUBMED, [{"query": "walking[tiab] AND heart[tiab]", "count": 1}], pico.intervention)[0]
    assert query == "walking[tiab]"
    wide = _step(client, base, [{"query": "heart[tiab]", "count": 90_000}])
    assert wide["query"] == "heart[ti]" and wide["size"] == "fine"
    assert client.get(f"{base}/search").json()["runs"] == []  # counting is no search of the review


def test_the_ai_is_only_asked_with_consent_and_a_bad_answer_is_not_used(web, counts, monkeypatch) -> None:  # noqa: F811
    client, base, pid, path = web[:4]
    settings = type(get_settings())
    monkeypatch.setattr(settings, "llm_ready", property(lambda self: True))
    monkeypatch.setattr(settings, "llm_stays_local", property(lambda self: False))
    asked = []

    def answer(_s, consent, prompt, schema, job=None):
        asked.append(prompt)
        return schema(query=said[0], why="Added a name.")

    monkeypatch.setattr(autopilot, "_ai_call", answer)
    tried = [{"query": "(heart[tiab]) AND (walk[tiab]) AND (rare[tiab])", "count": 4}]
    said = ["(heart[tiab]) AND (walk*[tiab])"]
    assert _step(client, base, tried)["by"] == "rule" and not asked
    good = _step(client, base, tried, consent=True)
    assert good["by"] == "ai" and good["query"] == said[0] and "4 papers: (heart[tiab])" in asked[0]
    with Database(path) as db:
        logged = db.list_audit_events(pid, entity_type="search_rounds")
    assert len(logged) == 1 and logged[0].payload["made_by"]["prompts"][0]["name"] == "search_rounds"
    for bad in ("(heart[tiab]", "", tried[0]["query"], "(a[tiab]) AND (b[tiab]) AND (c[tiab])"):  # broken, empty, the same, and no better
        said[0] = bad
        assert _step(client, base, tried, consent=True)["by"] == "rule"
    assert client.post(f"{base}/search/step", json={"source": "pubmed", "tried": tried * 5}).status_code == 400
    assert client.post(f"{base}/search/step", json={"source": "crossref_search", "query": "x", "tried": []}).status_code == 400


# --- Numbers about the papers ---------------------------------------------------------------------


def test_numbers_about_the_papers(web, monkeypatch) -> None:  # noqa: F811
    client, base, pid, path = web[:4]
    with Database(path) as db:
        for n in range(3):
            db.upsert_canonical_study(CanonicalStudy(study_id=f"n{n}", project_id=pid, title=f"Trial {n}", doi=f"10.1000/N{n}", year=2018 + 2 * n))

    def work(n):
        return {"doi": f"https://doi.org/10.1000/n{n}", "ids": {}, "type": "article", "cited_by_count": 10 * n, "publication_year": 2018, "open_access": {"is_oa": n == 0},
                "primary_location": {"source": {"id": "https://openalex.org/S1", "display_name": "Heart Trials", "type": "journal"}}, "primary_topic": {"display_name": "Heart failure"},
                "authorships": [{"author": {"display_name": "Rana Haddad"}, "countries": ["EG", "SE"]}]}

    monkeypatch.setattr(OpenAlexClient, "_get_with_retry", lambda self, params: {"results": [work(n) for n in range(2)] if params["filter"].startswith("doi:") else []})
    real = httpx.Client
    stats = {"results": [{"id": "https://openalex.org/S1", "display_name": "Heart Trials", "summary_stats": {"2yr_mean_citedness": 4.26, "h_index": 50}, "is_in_doaj": True}]}
    monkeypatch.setattr(httpx, "Client", lambda **k: real(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=stats))))
    before = client.get(f"{base}/numbers?papers=open").json()
    assert before["date"] is None and before["journals"] == [] and before["years"]
    after = client.post(f"{base}/numbers?papers=open", json={}).json()
    monkeypatch.setattr(httpx, "Client", real)
    assert after["known"] == 2 and after["journals"] == [{"id": "S1", "count": 2, "name": "Heart Trials", "cites": 4.3, "h": 50, "doaj": True}]
    assert after["countries"] == [{"name": "EG", "count": 2}, {"name": "SE", "count": 2}] and after["authors"] == [{"name": "Rana Haddad", "count": 2}]
    assert [c["count"] for c in after["cited"]] == [10] and after["free"] == 1
    years = {y["name"]: y["count"] for y in after["years"]}
    assert years["2018"] >= 1 and years["2019"] >= 0 and "2021" in years  # years without a paper are shown as well
    assert client.get(f"{base}/numbers?papers=open").json()["known"] == 2
