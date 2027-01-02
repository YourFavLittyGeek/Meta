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
from meta_engine.core.models import CanonicalStudy, RawRecord, SearchRun
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.screener import ScreeningResultItem, settle_proposal
from meta_engine.web import autopilot, planner
from meta_engine.web.server import create_app
from tests.test_phase11_fulltext_dataset import _pdf

QUOTE = "Hypertension was present in 12 of 100 adults."
PLAN = {
    "condition": ["hypertension", "high blood pressure"], "population": [], "context": ["Egypt"],
    "rest": {
    "include_if": ["Reports a prevalence"], "exclude_if": ["Review"],
    "outcomes": [{"asked": ["number with hypertension"], "name": "hypertension", "type": "proportion"}],
    "variables": [
        {"asked": "country", "name": "Country", "type": "text", "description": "Where it was done"},
        {"asked": "design", "name": "Design", "type": "choice", "description": "", "options": ["cohort", "survey"]},
    ],
    },
}
TALK = {
    "has_topic": True, "already_has": "nothing", "already_has_words": "", "name": "Hypertension in Egypt", "kind": "how common", "who": "", "what": "",
    "compared_with": "", "result": "htn", "place": "Egypt", "wanted": ["country"], "questions": [], "reply": "You want to know how common it is.",
}


def whole_paper(prompt, schema, verdict, holds="clear"):
    """The opinion of a pretend AI about a full text, and its check of each quoted sentence."""
    if schema.__name__ == "_Opinion":
        return json.dumps({"study": "A trial.", "speaks_for": ["It is a trial."], "speaks_against": [], "reason": "My reason.", "verdict": verdict})
    if schema.__name__ == "_Proofs":
        return json.dumps({"proofs": [{"number": int(n), "shows": "Something else.", "holds": holds} for n in re.findall(r"^(\d+)\. .* Proof on page", prompt, re.M)]})
    return None


class FakeAi:
    opinion: str = "include"
    is_cloud = True
    model = "fake"
    prompts: list[str] = []
    fail: list[Exception] = []
    talk: dict = TALK
    plan: dict = PLAN
    change: dict = {}
    answers: list = []

    again: dict = {"reason": "It is true.", "verdict": "exclude"}

    def second(self, title) -> str:
        return "exclude"

    def generate_json(self, prompt, schema) -> str:
        self.prompts.append(prompt)
        if self.fail:
            raise self.fail.pop(0)
        if schema is planner._Talk:
            return json.dumps(self.talk)
        if schema is planner._Change:
            return json.dumps(self.change)
        if schema.__name__ == "PlanAnswer":
            return json.dumps({k: v for k, v in self.plan.items() if k in schema.model_fields})
        ids = re.findall(r"STUDY_ID: (\S+)\nTitle: (.*)", prompt)
        if schema.__name__ == "SecondReadingBatch":
            return json.dumps({"readings": [{"study_id": i, "reason": "It reports own data.", "verdict": self.second(t)} for i, t in ids]})
        if ids:
            return json.dumps({"decisions": [
                {"study_id": i, "checks": [{"part": "Other reason", "met": "no", "finding": "A review."}] if "review" in t else [], "decision": "exclude" if "review" in t else "include", "rule_code": "E1" if "review" in t else "I1", "evidence_quote": t, "rationale": "because"}
                for i, t in ids
            ]})
        if told := whole_paper(prompt, schema, self.opinion):
            return told
        if schema.__name__ == "_Second":
            return json.dumps(self.again)
        if schema.__name__ == "_Answers":
            return json.dumps({"answers": self.answers})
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
    monkeypatch.setattr("meta_engine.web.starmap.look_up", lambda *a: None)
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


def _chat(client, base):
    for _ in range(400):
        chat = client.get(f"{base}/chat").json()
        if not chat["working"]:
            return chat
        time.sleep(0.02)
    raise AssertionError("still working")


def _project(client) -> str:
    made = client.post("/api/chats", json={"text": "Prevalence of htn in Egypt. I need country", "consent": True})
    assert made.status_code == 200, made.text
    base = f"/api/projects/{made.json()['id']}"
    assert _chat(client, base)["questions"]
    client.post(f"{base}/chat", json={"skip": True, "consent": True})
    plan = _chat(client, base)["plan"]
    assert plan and client.post(f"{base}/chat/confirm", json={"name": "R"}).json()["error"].startswith("Still open: population")
    # "Any population", on purpose, and without what Murph collects for every review of this kind
    client.post(f"{base}/chat", json={"plan": plan | {"open": ["population"], "variables": [v for v in plan["variables"] if v["name"] in ("Country", "Design")]}})
    done = client.post(f"{base}/chat/confirm", json={"name": "R"})
    assert done.json() == {"view": "auto"}, done.text
    return base


SEARCH = {"what": "search", "consent": True, "searches": [{"source": "pubmed", "query": "hypertension", "limit": 50}]}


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


def test_the_papers_are_read_right_away_when_asked(auto) -> None:
    client, _, path = auto
    base = _project(client)
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    client.post(f"{base}/auto/run", json=SEARCH)
    rows = [{"id": r["id"], "decision": r["ai"]["decision"]} for r in _done(client, base)["records"]]
    body = {"reviewer_id": rev, "decisions": rows, "read": True}
    assert client.post(f"{base}/auto/screening", json=body).status_code == 400  # this AI is not on this computer
    assert client.get(f"{base}/auto").json()["step"] == "screen"  # and nothing was saved
    client.post(f"{base}/auto/screening", json={**body, "consent": True})
    state = _done(client, base)
    assert state["job"]["error"] == "" and state["step"] == "values"
    assert [p["read"] for p in state["papers"] if p["has_pdf"]] == [True]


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


def test_reasons_are_held_to_the_paper_and_to_themselves() -> None:
    study = CanonicalStudy(project_id="p", title="Metformin in PCOS", abstract="We randomised 320 women\nto metformin or placebo.")
    checks = [{"part": "Population", "met": "yes", "finding": "320 women."}, {"part": "Study design", "met": "yes", "finding": "Randomised."}]
    item = ScreeningResultItem(study_id="s", decision="include", rule_code="I1", evidence_quote="randomised 320 women to metformin", rationale="It fits.", checks=checks)
    good = settle_proposal(item, study)
    assert good.rationale == "Population: met. 320 women.\nStudy design: met. Randomised.\nIt fits." and good.evidence_quote and good.rule_code == "I1"
    assert settle_proposal(item.model_copy(update={"evidence_quote": "Half of the women conceived"}), study).evidence_quote is None  # invented
    odd = settle_proposal(ScreeningResultItem.model_validate(item.model_dump() | {"checks": [checks[0], checks[1] | {"met": "no"}]}), study)
    assert odd.decision.value == "uncertain" and "study design not met" in odd.rationale and odd.rule_code is None
    assert settle_proposal(item.model_copy(update={"checks": []}), study).rationale == "It fits."


def test_a_busy_site_is_tried_again(monkeypatch) -> None:
    monkeypatch.setattr(open_access, "RETRY_AFTER", 0)
    monkeypatch.setattr(open_access, "_public", lambda url: True)
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        if "europepmc" in str(request.url):
            return httpx.Response(200, json={})
        if "openalex" in str(request.url):
            return httpx.Response(200, json={"locations": [{"is_oa": True, "pdf_url": "https://x.org/a.pdf"}]})
        if request.url.host != "x.org":
            return httpx.Response(404)
        asked.append(1)
        return httpx.Response(503) if len(asked) == 1 else httpx.Response(200, content=b"%PDF-1.4 text")

    found = list(OpenAccessClient(httpx.Client(transport=httpx.MockTransport(answer))).pdfs("10.1/a", None))
    assert found == [b"%PDF-1.4 text"] and len(asked) == 2


def test_the_licences_of_the_parts_are_there(tmp_path: Path) -> None:
    text = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600").get("/licences.txt").text
    for part in ("react 19", "pdfjs-dist", "ibm-plex-sans", "pydantic", "pypdf", "Python Software Foundation", "Permission is hereby granted", "SIL OPEN FONT LICENSE"):
        assert part.lower() in text.lower(), part
