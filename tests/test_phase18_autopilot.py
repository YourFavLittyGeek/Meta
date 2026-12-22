"""Automatic mode: the AI works step by step, and nothing counts before the reviewer confirms it."""

from __future__ import annotations

import csv
import io
import json
import re
import time
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from meta_engine.connectors import open_access
from meta_engine.connectors.open_access import OpenAccessClient
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchRun
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.web import autopilot
from meta_engine.web.server import create_app
from tests.test_phase11_fulltext_dataset import _pdf

QUOTE = "Hypertension was present in 12 of 100 adults."
PLAN = {
    "title": "Hypertension in Egypt", "condition": ["hypertension", "high blood pressure"], "population": [], "context": ["Egypt"],
    "rest": {
    "include_if": ["Reports a prevalence"], "exclude_if": ["Review"],
    "outcomes": [{"asked": ["number with hypertension"], "name": "hypertension", "type": "proportion"}],
    "variables": [
        {"asked": "country", "name": "Country", "type": "text", "description": "Where it was done"},
        {"asked": "design", "name": "Design", "type": "choice", "description": "", "options": ["cohort", "survey"]},
    ],
    },
}


class FakeAi:
    is_cloud = True
    model = "fake"
    prompts: list[str] = []
    fail: list[Exception] = []
    understood: dict = {}

    def generate_json(self, prompt, schema) -> str:
        self.prompts.append(prompt)
        if self.fail:
            raise self.fail.pop(0)
        if schema is autopilot._Understood:
            return json.dumps(self.understood)
        if schema is autopilot.OneGroupPlan:
            return json.dumps(PLAN)
        ids = re.findall(r"STUDY_ID: (\S+)\nTitle: (.*)", prompt)
        if ids:
            return json.dumps({"decisions": [
                {"study_id": i, "decision": "exclude" if "review" in t else "include", "rule_code": "E1" if "review" in t else "I1", "evidence_quote": t, "rationale": "because"}
                for i, t in ids
            ]})
        cell = {"source_quote": QUOTE, "page_number": 2, "confidence": 0.9}
        return json.dumps({
            "hypertension_events": {"raw_value": "12", **cell}, "hypertension_total": {"raw_value": "999", **cell},
            "country": {"raw_value": None}, "design": {"raw_value": "survey", **cell},
        })

    def close(self) -> None: ...


@pytest.fixture
def auto(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    get_settings.cache_clear()
    ai = FakeAi()
    ai.prompts, ai.fail = [], []
    monkeypatch.setattr(autopilot, "build_extraction_backend", lambda *a, **k: ai)
    monkeypatch.setattr(autopilot, "build_screening_backend", lambda *a, **k: ai)
    monkeypatch.setattr("meta_engine.pipeline.extractor.build_extraction_backend", lambda *a, **k: ai)

    def search(db, request, body):
        pid = request.path_params["pid"]
        run = db.create_search_run(SearchRun(project_id=pid, source_db=body["source"], method="api", query_string=body["query"], raw_hit_count=3))
        db.insert_raw_records([
            RawRecord(project_id=pid, run_id=run.run_id, source_db=body["source"], title=t, abstract="text", doi=f"10.1/{n}")
            for n, t in enumerate(["Hypertension among adults", "Pressure in villages", "A review of everything"])
        ])
        deduplicate_project(db, pid, auto_merge_fuzzy=False)

    monkeypatch.setattr(autopilot.setup, "run_search", search)

    class Free:
        def pdfs(self, doi, pmid):
            if doi == "10.1/0":
                yield b"%PDF damaged"
                yield _pdf()

        def close(self) -> None: ...

    monkeypatch.setattr(autopilot, "OpenAccessClient", Free)
    monkeypatch.setattr(autopilot, "_is_this_paper", lambda title, doc: True)
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    yield client, ai, tmp_path / "t.db"
    get_settings.cache_clear()


def _done(client, base):
    for _ in range(400):
        state = client.get(f"{base}/auto").json()
        if not state["job"]["running"]:
            return state
        time.sleep(0.02)
    raise AssertionError("still running")


def _project(client) -> str:
    plan = client.post("/api/auto/plan", json={"text": "Prevalence of htn", "variables": "country", "consent": True}).json()
    made = client.post("/api/auto/projects", json={"title": plan["title"], **plan["setup"], "outcomes": plan["outcomes"], "variables": plan["variables"]})
    assert made.status_code == 200, made.text
    return f"/api/projects/{made.json()['id']}"


SEARCH = {"what": "search", "consent": True, "searches": [{"source": "pubmed", "query": "hypertension", "limit": 50}]}


def test_plan_keeps_everything_asked_for_and_saves_nothing(auto) -> None:
    client, ai, _ = auto
    ask = {"text": "Prevalence of hypertension in Egypt", "variables": "number with hypertension, Country\n- mean age (years, all adults); design"}
    refused = client.post("/api/auto/plan", json=ask)
    assert refused.status_code == 400 and ai.prompts == []  # not without consent
    plan = client.post("/api/auto/plan", json={**ask, "consent": True}).json()
    assert plan["setup"]["elements"]["condition"] == "hypertension, high blood pressure"
    assert plan["setup"]["framework"] == "cocopop"
    assert plan["outcomes"] == [{"name": "Hypertension", "type": "proportion"}]
    # The AI forgot the age, so it is added as it was typed
    assert [v["name"] for v in plan["variables"]] == ["Country", "Design", "mean age (years, all adults)"]
    assert client.get("/api/projects").json() == []


def test_one_box_for_question_and_variables(auto) -> None:
    client, ai = auto[0], next(v for v in auto if isinstance(v, FakeAi)) if isinstance(auto, tuple) else auto
    text = "Prevalence of hypertension in Egypt. I need country, design and the mean age"
    ai.understood = {"has_topic": True, "already_has": "papers", "already_has_words": "I have the papers", "question": "Prevalence of hypertension in Egypt", "wanted": ["country", "design", "mean age", "smoking status"], "reply": ""}
    assert client.post("/api/auto/understand", json={"text": text}).status_code == 400  # nothing is sent before the person agrees
    names = [v["name"].lower() for v in client.post("/api/auto/understand", json={"text": text, "consent": True}).json()["plan"]["variables"]]
    assert {"country", "design", "mean age"} <= set(names) and "smoking status" not in names

    ai.understood = {"has_topic": False, "already_has": "nothing", "already_has_words": "", "question": "", "wanted": [], "reply": "Which condition?"}
    assert client.post("/api/auto/understand", json={"text": "hello", "consent": True}).json() == {"reply": "Which condition?"}
    ai.understood = {"has_topic": True, "already_has": "papers", "already_has_words": "I have 12 papers", "question": "stroke", "wanted": [], "reply": ""}
    assert client.post("/api/auto/understand", json={"text": "I have 12 papers on stroke", "consent": True}).json()["start"]["kind"] == "extraction"
    assert client.get("/api/projects").json() in ([], {"projects": []})


def test_a_bad_plan_saves_nothing(auto) -> None:
    client, *_ = auto
    body = {"title": "T", "framework": "cocopop", "elements": {}, "outcomes": [{"name": "x", "type": "proportion"}], "variables": [{"name": "D", "type": "choice", "options": "one"}]}
    assert "two choices" in client.post("/api/auto/projects", json=body).json()["error"]
    assert client.get("/api/projects").json() == []


def test_the_whole_way(auto) -> None:
    client, ai, path = auto
    base = _project(client)
    assert client.get(base).json()["automatic"] is True
    assert client.get(f"{base}/auto").json()["step"] == "search"
    places = {s["id"]: s["in_place"] for s in client.get(f"{base}/search").json()["sources"]}
    assert places["pubmed"].startswith('("Egypt"[tiab] OR "Egypt"[ad]) AND ') and places["openalex"].startswith('("Egypt") AND ')
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    assert client.post(f"{base}/auto/run", json={**SEARCH, "consent": False}).status_code == 400
    assert client.post(f"{base}/auto/run", json=SEARCH).status_code == 200
    state = _done(client, base)
    assert state["job"]["error"] == "" and state["step"] == "screen" and state["waiting"] == 0
    assert all(r["decision"] is None for r in state["records"])  # suggestions only
    by = {r["title"]: r for r in state["records"]}
    assert by["A review of everything"]["ai"]["decision"] == "exclude"

    rows = [{"id": r["id"], "decision": r["ai"]["decision"]} for r in state["records"]]
    assert client.post(f"{base}/auto/screening", json={"reviewer_id": "nobody", "decisions": rows}).status_code == 400
    assert client.get(f"{base}/auto").json()["step"] == "screen"
    client.post(f"{base}/auto/screening", json={"reviewer_id": rev, "decisions": rows})
    state = _done(client, base)
    assert state["step"] == "papers"
    papers = {p["title"]: p for p in state["papers"]}
    assert papers["Hypertension among adults"]["has_pdf"] and not papers["Pressure in villages"]["has_pdf"]
    assert papers["Pressure in villages"]["retrieval"] == "sought"
    assert {r["title"]: r["reason"] for r in state["records"]}["A review of everything"] == "E1"

    client.post(f"{base}/auto/run", json={"what": "read", "consent": True})
    state = _done(client, base)
    assert state["job"]["error"] == "" and state["step"] == "values"
    key = papers["Hypertension among adults"]["key"]
    fields = {f["name"]: f for f in client.get(f"{base}/auto/papers/{key}").json()["fields"]}
    assert {n: f["ready"] for n, f in fields.items()} == {"Hypertension: Events": "value", "Hypertension: Total": "", "Country": "absent", "Design": "value"}
    assert client.get(f"{base}/auto/table").json()["rows"] == []
    seen = {f["id"]: f["value"] for f in fields.values()}
    stale = {**seen, fields["Hypertension: Events"]["id"]: "13"}
    assert client.post(f"{base}/auto/papers/{key}", json={"reviewer_id": rev, "seen": stale}).status_code == 400
    after = client.post(f"{base}/auto/papers/{key}", json={"reviewer_id": rev, "seen": seen}).json()["fields"]
    status = {f["name"]: f["status"] for f in after}
    assert status["Hypertension: Events"] == "verified" and status["Hypertension: Total"] == "problem"  # 999 is not in the quote
    assert client.get(f"{base}/auto").json()["step"] == "values"
    fix = {"field_id": fields["Hypertension: Total"]["id"], "reviewer_id": rev, "value": "100", "quote": QUOTE, "page": 2}
    assert client.post(f"{base}/papers/{key}/verify", json=fix).status_code == 200
    assert client.get(f"{base}/auto").json()["step"] == "papers"  # one paper still has no PDF

    table = list(csv.reader(io.StringIO(client.get(f"{base}/auto/table.csv").content.decode("utf-8-sig"))))
    assert table[1][0] == "Hypertension among adults" and table[1][4:8] == ["Whole study", "12", QUOTE, "2"] and "not reported" in table[1]
    client.post(f"{base}/retrieval", json={"study_id": papers["Pressure in villages"]["id"], "status": "not_retrieved", "reason": "x"})
    assert client.get(f"{base}/auto").json()["step"] == "table"


def test_a_stopped_or_failed_step_goes_on_where_it_was(auto, monkeypatch) -> None:
    client, ai, _ = auto
    base = _project(client)
    ai.fail = [RuntimeError("401 refused")]
    client.post(f"{base}/auto/run", json=SEARCH)
    state = _done(client, base)
    assert "refused the key" in state["job"]["error"] and state["waiting"] == 3 and state["step"] == "screen"
    client.post(f"{base}/auto/run", json={"what": "screen", "consent": True})
    assert _done(client, base)["waiting"] == 0

    monkeypatch.setattr(autopilot, "_screen", lambda own, job, *a: job.wait(30))
    client.post(f"{base}/auto/run", json={"what": "screen", "consent": True})
    assert "still working" in client.post(f"{base}/auto/run", json={"what": "pdfs"}).json()["error"]
    client.post(f"{base}/auto/stop", json={})
    assert _done(client, base)["job"]["error"] == ""


def test_wrong_paper_is_recognised() -> None:
    class Doc:
        total_pages = 1

        def page_text(self, n):
            return "Prevalence of hyper-\ntension among Egyptian adults. " + "text " * 60

    assert autopilot._is_this_paper("Prevalence of Hypertension among Egyptian Adults", Doc())
    assert not autopilot._is_this_paper("Outcomes of kidney transplantation in children", Doc())


def test_formulas_are_not_run_by_a_spreadsheet() -> None:
    assert autopilot._cell("=HYPERLINK(1)") == "'=HYPERLINK(1)" and autopilot._cell("-3.5") == "-3.5" and autopilot._cell("") == ""


def _client(monkeypatch, address="93.184.216.34"):
    monkeypatch.setattr(open_access.socket, "getaddrinfo", lambda host, _: [(0, 0, 0, "", ("10.0.0.5" if "inside" in host else address, 0))])
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        if "europepmc" in request.url.path:
            return httpx.Response(200, json={"resultList": {"result": [{"pmcid": "PMC1"}]}})
        if request.url.host == "api.openalex.org":
            return httpx.Response(200, json={"best_oa_location": None, "locations": [
                {"is_oa": True, "pdf_url": u} for u in ("https://a.org/page", "https://a.org/moved", "https://inside.org/x", "https://a.org/good.pdf")
            ] + [{"is_oa": False, "pdf_url": "https://a.org/paid.pdf"}]})
        if request.url.path == "/moved":
            return httpx.Response(302, headers={"location": "http://inside.org/secret.pdf"})
        if request.url.path == "/good.pdf":
            return httpx.Response(200, content=b"%PDF-1.7 " + b"x" * 5000)
        return httpx.Response(200 if request.url.path == "/page" else 404, content=b"<html>" * 500)

    return OpenAccessClient(httpx.Client(transport=httpx.MockTransport(answer))), asked


def test_only_free_public_pdfs_are_fetched(monkeypatch) -> None:
    client, asked = _client(monkeypatch)
    assert [c[:4] for c in client.pdfs("10.1/x", None)] == [b"%PDF"]
    assert not any("inside" in a or "paid" in a for a in asked)
    assert list(client.pdfs(None, None)) == []


def test_quotes_are_found_across_line_breaks_and_on_the_right_page(tmp_path: Path) -> None:
    from meta_engine.pipeline.extractor import GroundedFieldValue, _locate_quote
    from meta_engine.pipeline.pdf_parser import parse_pdf

    (tmp_path / "p.pdf").write_bytes(_pdf())
    doc = parse_pdf(tmp_path / "p.pdf")
    moved = _locate_quote(GroundedFieldValue(raw_value="12", source_quote="Hypertension was\npresent in 12  of 100 adults.", page_number=1), doc)
    assert (moved.source_quote, moved.page_number, moved.raw_value) == (QUOTE, 2, "12")
    joined = GroundedFieldValue(raw_value="12", source_quote="Hypertension was present. In 12 of 100 adults it was treated.", page_number=2)
    assert _locate_quote(joined, doc) == joined
