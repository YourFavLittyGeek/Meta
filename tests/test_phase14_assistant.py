"""The assistant suggests, and nothing changes until the reviewer approves."""

from __future__ import annotations

import json

import pytest
from starlette.testclient import TestClient

from meta_engine.core.config import Settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchRun
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.web import assistant
from meta_engine.web.server import create_app

SETUP = {
    "title": "HTN", "framework": "cocopop", "elements": {"condition": "hypertension", "population": "adults", "context": "Egypt"},
    "start_year": "", "end_year": "", "inclusion": [{"text": "Measured"}], "exclusion": [{"text": "Review"}],
}


class FakeModel:
    is_cloud = True
    model = "fake"

    def __init__(self) -> None:
        self.answer: object = {}
        self.prompts: list[str] = []

    def generate_json(self, prompt, schema) -> str:
        self.prompts.append(prompt)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer if isinstance(self.answer, str) else json.dumps(self.answer)

    def close(self) -> None:
        pass


@pytest.fixture
def chat(tmp_path, monkeypatch):
    path = tmp_path / "a.db"
    model = FakeModel()
    settings = Settings(_env_file=None, gemini_api_key="k", llm_provider="gemini")
    monkeypatch.setattr(assistant, "get_settings", lambda: settings)
    monkeypatch.setattr(assistant, "build_extraction_backend", lambda *a, **k: model)
    client = TestClient(create_app(path), base_url="http://127.0.0.1")
    base = f"/api/projects/{client.post('/api/projects', json=SETUP).json()['id']}"

    def ask(actions=(), text="hi", consent=True):
        if actions is not None:
            model.answer = {"reply": "I suggest this.", "actions": list(actions)}
        return client.post(f"{base}/assistant", json={"messages": [{"role": "user", "text": text}], "consent": consent, "view": "search"})

    def approve(action, consent=False):
        return client.post(f"{base}/assistant/apply", json={"action": action, "consent": consent})

    return client, base, path, model, ask, approve


def test_nothing_is_sent_without_consent(chat) -> None:
    *_, model, ask, _ = chat
    assert ask(consent=False).status_code == 400
    assert model.prompts == []


def test_suggestions_change_nothing_until_approved(chat) -> None:
    client, base, _, _, ask, approve = chat
    card = ask([{"type": "set_terms", "element": "condition", "terms": ["hypertension", "high blood pressure", "HTN, arterial"]}]).json()["actions"][0]
    assert card["detail"] == "From: hypertension\nTo: hypertension, high blood pressure, HTN arterial"
    assert client.get(f"{base}/protocol").json()["elements"]["condition"] == "hypertension"
    assert approve(card).json()["message"] == "Saved as protocol version 2."
    saved = client.get(f"{base}/protocol").json()
    assert saved["elements"]["condition"] == "hypertension, high blood pressure, HTN arterial"
    assert "suggested by the assistant" in saved["versions"][0]["note"]
    assert [r["code"] for r in saved["exclusion"]] == ["E1"]
    again = approve(card)  # the same card again no longer matches the protocol
    assert again.status_code == 400 and "changed" in again.json()["error"]


def test_search_card_follows_the_protocol(chat) -> None:
    _, _, _, _, ask, approve = chat
    terms, search = ask([{"type": "set_terms", "element": "condition", "terms": ["hypertension", "HTN"]}, {"type": "search", "source": "pubmed"}]).json()["actions"]
    now = approve(terms).json()["searches"]["pubmed"]
    assert "HTN" in now and "HTN" not in search["query"]
    stale = approve(search)
    assert stale.status_code == 400 and "changed" in stale.json()["error"]


def test_other_approved_changes(chat) -> None:
    client, base, _, _, ask, approve = chat
    cards = ask([
        {"type": "set_years", "start_year": 2015},
        {"type": "add_rule", "rule": "exclude", "text": "Children only"},
        {"type": "add_outcome", "outcome": "Hypertension", "outcome_type": "proportion"},
    ]).json()["actions"]
    assert len(cards) == 3 and all(approve(c).status_code == 200 for c in cards)
    saved = client.get(f"{base}/protocol").json()
    assert saved["start_year"] == 2015 and saved["exclusion"][-1] == {"code": "E2", "text": "Children only"}
    assert client.get(base).json()["field_count"] == 2


def test_bad_suggestions_are_dropped(chat) -> None:
    *_, model, ask, approve = chat
    bad = [
        {"type": "include_study", "study": "x"}, {"type": "verify"}, "text", {"type": "open", "view": "secret"},
        {"type": "set_terms", "element": "title", "terms": ["x"]}, {"type": "read_paper", "paper": 1},
    ]
    data = ask(bad).json()
    assert data["actions"] == [] and "could not be used" in data["reply"]
    for action in ({"type": "include_study"}, {"type": "set_terms", "element": "__class__", "terms": ["x"]}, {"type": "add_outcome", "outcome": "x", "outcome_type": "?"}, None):
        assert approve(action).status_code == 400
    for answer in ("not json", "[]", "{}"):
        model.answer = answer
        assert "could not be read" in ask(None).json()["error"]
    model.answer = RuntimeError("429 RESOURCE_EXHAUSTED {long details}")
    assert ask(None).json()["error"].startswith("The limit of your Google Gemini plan")


def test_screening_suggestions_need_consent_and_are_not_decisions(chat, monkeypatch) -> None:
    client, base, path, model, ask, approve = chat
    pid = base.rsplit("/", 1)[1]
    with Database(path) as db:
        run = db.create_search_run(SearchRun(project_id=pid, source_db="pubmed", method="api", query_string="x", raw_hit_count=60))
        db.insert_raw_records([
            RawRecord(project_id=pid, run_id=run.run_id, source_db="pubmed", title=f"Study number {n}", abstract=f"SECRET-ABSTRACT {n}", pmid=str(n))
            for n in range(60)
        ])
        deduplicate_project(db, pid, auto_merge_fuzzy=False)
    card = ask([{"type": "suggest_screening"}]).json()["actions"][0]
    assert "48 abstracts" in card["title"] and "to Google Gemini" in card["detail"]
    assert "SECRET-ABSTRACT" not in model.prompts[-1]  # abstracts are never part of the chat
    assert approve(card).status_code == 400

    class Screener(FakeModel):
        def generate_json(self, prompt, schema) -> str:
            with Database(path) as db:
                ids = [s.study_id for s in db.list_canonical_studies(pid) if s.study_id[:6] in prompt]
            return json.dumps({"decisions": [{"study_id": i, "decision": "include", "rule_code": "I1", "evidence_quote": None, "rationale": "fits"} for i in ids]})

    monkeypatch.setattr("meta_engine.pipeline.screener.build_screening_backend", lambda *a, **k: Screener())
    assert approve(card, consent=True).json()["message"].startswith("48 suggestions are ready")
    records = client.get(f"{base}/screening").json()
    assert sum(r["ai"] is not None for r in records) == 48 and all(r["decision"] is None for r in records)
    assert client.get(base).json()["papers"] == [] and client.get(f"{base}/fulltext").json() == []  # AI selects nothing
    assert "12 abstracts" in ask([{"type": "suggest_screening"}]).json()["actions"][0]["title"]


def test_only_this_computer_counts_as_local() -> None:
    def local(**kw) -> bool:
        return Settings(_env_file=None, **kw).llm_stays_local

    assert local(llm_provider="ollama")
    assert not local(llm_provider="ollama", ollama_base_url="http://ai.example.com:11434")
    assert not local(llm_provider="gemini")
