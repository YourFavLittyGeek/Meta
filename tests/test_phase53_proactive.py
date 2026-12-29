"""Advice, drafts and checklists: the AI prepares, a person decides, and nothing counts before that."""

from __future__ import annotations

import io
import json
import time
import zipfile

import pytest
from starlette.testclient import TestClient

from meta_engine.ai.loader import text
from meta_engine.analysis.appraisal import TOOLS
from meta_engine.core.config import Settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, RetrievalStatus, ScreeningStage, ScreeningVerdict, SearchRun, StudyStatus
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.fulltext import add_study_pdf, decide, record_retrieval
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.web import advice, assistant, autopilot, drafts
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes

SEQUENCE = "The allocation sequence was made by a computer in Oslo."
CONCEALED = "Sealed opaque envelopes hid the next assignment from staff."
OUTCOME = "Death within one year of follow up"
LOW = ["low"] * 5


class Model:
    is_cloud = True
    model = "fake"

    def __init__(self) -> None:
        self.answers: dict[str, object] = {}
        self.prompts: list[str] = []

    def generate_json(self, prompt, schema) -> str:
        self.prompts.append(prompt)
        return json.dumps(self.answers.get(schema.__name__, {}))

    def close(self) -> None:
        pass


@pytest.fixture
def work(tmp_path, monkeypatch):
    path, model = tmp_path / "a.db", Model()
    settings = Settings(_env_file=None, gemini_api_key="k", llm_provider="gemini")
    for module in (advice, assistant, autopilot):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(autopilot, "build_extraction_backend", lambda *a, **k: model)
    monkeypatch.setattr(autopilot, "_tried", {})
    client = TestClient(create_app(path), base_url="http://127.0.0.1")
    body = {"title": "T", "framework": "pico", "elements": {"population": "adults", "intervention": "salt"}, "inclusion": [{"text": "Adults"}], "exclusion": []}
    pid = client.post("/api/projects", json=body).json()["id"]
    base = f"/api/projects/{pid}"
    client.me = client.post(f"{base}/reviewers", json={"name": "Me"}).json()["id"]
    with Database(path) as db:
        db.create_search_run(SearchRun(project_id=pid, source_db="pubmed", method="api", query_string="q", raw_hit_count=2))
    return client, base, pid, path, model


def _study(path, pid, title="Trial one", pdf=True) -> str:
    with Database(path) as db:
        run = db.list_search_runs(pid)[0]
        raw = RawRecord(project_id=pid, run_id=run.run_id, source_db="pubmed", title=title, abstract="text", doi=f"10.1/{len(title)}{title[-1]}")
        db.insert_raw_records([raw])
        deduplicate_project(db, pid, auto_merge_fuzzy=False)
        study = next(s for s in db.list_canonical_studies(pid) if s.title == title)
        db.upsert_canonical_study(study.model_copy(update={"status": StudyStatus.INCLUDED}))
        if pdf:
            add_study_pdf(db, pid, study.study_id, _build_text_pdf_bytes([["Methods.", SEQUENCE], [title, CONCEALED, OUTCOME]]))
        return study.study_id


def _wait(client, base) -> dict:
    for _ in range(200):
        job = client.get(f"{base}/advice").json()["job"]
        if not job["running"]:
            return job
        time.sleep(0.02)
    raise AssertionError("still running")


def _items(client, base) -> dict[str, dict]:
    return {i["id"]: i for i in client.get(f"{base}/advice").json()["items"]}


def test_a_paper_nobody_could_get_needs_no_judgement(work) -> None:
    client, base, pid, path, _ = work
    judged, gone = _study(path, pid), _study(path, pid, "Trial two", pdf=False)
    client.post(f"{base}/risk-of-bias", json={"id": judged, "tool": "rob2", "answers": LOW, "overall": "low", "note": "", "reviewer_id": client.me})
    assert next(r for r in client.get(f"{base}/amstar").json()["rows"] if r["id"] == "9")["answer"] == "no"
    with Database(path) as db:
        record_retrieval(db, pid, gone, RetrievalStatus.NOT_RETRIEVED, reason="No answer from the authors")
    assert next(r for r in client.get(f"{base}/amstar").json()["rows"] if r["id"] == "9")["answer"] == "yes"
    assert "not judged" not in client.get(f"{base}/final-check").text


def test_advice_is_on_from_the_start_and_can_be_put_away(work) -> None:
    client, base, *_ = work
    first = client.get(f"{base}/advice").json()
    assert first["mode"] == "advice" and {"one-database", "no-exclusion", "no-design"} <= {i["id"] for i in first["items"]}
    assert all(i["text"] and i["why"] for i in first["items"])
    said = client.post(f"{base}/advice", json={"how": "never", "id": "no-design", "text": "x"}).json()
    client.post(f"{base}/advice", json={"how": "later", "id": "no-exclusion", "text": "x"})
    assert said["hidden"] == 1 and not {"no-design", "no-exclusion"} & set(_items(client, base))
    assert {"no-design", "no-exclusion"} <= {i["id"] for i in client.post(f"{base}/advice", json={"how": "restore"}).json()["items"]}
    assert client.post(f"{base}/ai-mode", json={"mode": "quiet"}).json()["items"] == []
    assert client.post(f"{base}/ai-mode", json={"mode": "everything"}).status_code == 400
    assert client.post(f"{base}/advice", json={"how": "delete", "id": "x"}).status_code == 400


def test_not_now_comes_back_the_next_day(work, monkeypatch) -> None:
    client, base, *_ = work
    client.post(f"{base}/advice", json={"how": "later", "id": "no-design", "text": "x"})

    class Tomorrow(advice.date):
        @classmethod
        def today(cls):
            return cls(2999, 1, 1)

    monkeypatch.setattr(advice, "date", Tomorrow)
    assert "no-design" in _items(client, base)


def test_working_by_itself_needs_an_agreement(work) -> None:
    client, base, pid, path, model = work
    _study(path, pid)
    assert client.post(f"{base}/ai-mode", json={"mode": "work"}).status_code == 400
    assert client.post(f"{base}/prepare", json={}).json() == {"started": False} and model.prompts == []
    assert client.post(f"{base}/ai-mode", json={"mode": "work", "consent": True}).json()["mode"] == "work"
    model.answers["_Answers"] = {"answers": []}
    assert client.post(f"{base}/prepare", json={}).json() == {"started": True}
    _wait(client, base)
    assert len(model.prompts) == 1 and client.post(f"{base}/prepare", json={}).json() == {"started": False}
    # The agreement goes with this computer, not with a copy of the project
    assert client.post(f"{base}/ai-mode", json={"mode": "advice"}).json()["agreed"] is True


def test_a_draft_keeps_only_what_stands_in_the_paper_and_counts_nowhere(work) -> None:
    client, base, pid, path, model = work
    study = _study(path, pid)
    model.answers["_Answers"] = {"answers": [
        {"question": "1.1", "answer": "Yes", "quote": SEQUENCE, "page": 1},
        {"question": "1.2", "answer": "Yes", "quote": CONCEALED, "page": 1},  # it stands on page 2
        {"question": "1.3", "answer": "No", "quote": "Baseline differences were small and due to chance.", "page": 1},  # made up
        {"question": "2.1", "answer": "No information", "quote": "", "page": None},
        {"question": "3.1", "answer": "Yes", "quote": SEQUENCE, "page": 1},  # true, but about something else
        {"question": "9.9", "answer": "Yes", "quote": SEQUENCE, "page": 1},
    ]}
    assert "ai-bias" not in _items(client, base)  # that stage is still closed
    first = _study(path, pid, "Trial zero")
    client.post(f"{base}/risk-of-bias", json={"id": first, "tool": "rob2", "answers": LOW, "overall": "low", "note": "", "reviewer_id": client.me})
    assert "ai-bias" in _items(client, base)
    assert client.post(f"{base}/risk-of-bias/draft", json={"id": study, "tool": "rob2"}).status_code == 400
    assert model.prompts == []
    assert client.post(f"{base}/risk-of-bias/draft", json={"id": study, "tool": "rob2", "consent": True}).status_code == 200
    assert _wait(client, base)["error"] == ""
    paper = next(p for p in client.get(f"{base}/risk-of-bias").json()["papers"] if p["id"] == study)
    draft = paper["draft"]["rob2"]
    assert draft["evidence"] == {"1.1": {"quote": SEQUENCE, "page": 1}, "1.2": {"quote": CONCEALED, "page": 2}}
    assert draft["signals"] == {"1.1": "Y", "1.2": "Y"} and draft["answers"] == [None] * 5 and "2.1" in draft["asked"]
    assert paper["judgement"] is None and "ai-bias" not in _items(client, base) and "bias-ready" in _items(client, base)
    said = zipfile.ZipFile(io.BytesIO(client.get(f"{base}/use-of-ai.docx").content)).read("word/document.xml").decode()
    assert "to draft answers about the risk of bias" in said
    assert SEQUENCE in model.prompts[0] and "—" not in text("risk_of_bias", title="", paper_ends="", tool="", paper="", unknown="", more="", questions="")


def test_a_local_ai_reads_only_the_sentences_that_matter() -> None:
    page = "Salt is common in food. " + SEQUENCE + " The weather was good. Two people were lost to follow-up."
    doc = ParsedDocument(source_path="x", parser_name="x", pages=[ParsedPage(page_number=1, markdown=page)])
    seen: list[str] = []

    def ask(prompt, schema):
        seen.append(prompt)
        return schema.model_validate({"answers": [{"question": "3.1", "answer": "No", "quote": "Two people were lost to follow-up.", "page": None}]})

    found = drafts.draft_one(doc, TOOLS["rob2"], "T", ask, short=True)
    assert SEQUENCE in seen[0] and "weather" not in seen[0]
    assert found["signals"] == {} and found["evidence"]["3.1"]["page"] == 1


def test_one_paper_that_fails_does_not_stop_the_others(work, monkeypatch) -> None:
    client, base, pid, path, model = work
    for title in ("Trial one", "Trial two", "Trial three"):
        _study(path, pid, title)
    good = json.dumps({"answers": [{"question": "1.1", "answer": "Yes", "quote": SEQUENCE, "page": 1}]})
    replies = [good, "this is no JSON", good]
    monkeypatch.setattr(model, "generate_json", lambda prompt, schema: replies.pop(0))
    client.post(f"{base}/auto/run", json={"what": "bias", "consent": True})
    job = _wait(client, base)
    papers = client.get(f"{base}/risk-of-bias").json()["papers"]
    assert (job["error"], job["failed"], sum(bool(p["draft"]) for p in papers)) == ("", 1, 2)


def test_values_and_bias_are_asked_while_the_paper_is_fresh(work) -> None:
    client, base, pid, path, model = work
    client.post(f"{base}/fields", json={"variables": [{"name": "Country", "type": "text", "description": "", "options": []}]})
    for title in ("Trial one", "Trial two"):
        study = _study(path, pid, title)
        with Database(path) as db:
            for stage in ("abstract", "fulltext"):
                decide(db, pid, client.me, ScreeningStage(stage), ScreeningVerdict("include"), study)
    model.answers["_Answers"] = {"answers": []}
    client.post(f"{base}/ai-mode", json={"mode": "work", "consent": True})
    client.post(f"{base}/prepare", json={})
    assert _wait(client, base)["error"] == ""
    asked = ["bias" if "risk of bias of this study" in p else "values" for p in model.prompts]
    assert asked.count("bias") == 2 and asked[asked.index("bias") + 1] == "values"
    starts = {p.split("END OF THE DOCUMENT")[0] for p in model.prompts}
    assert len(starts) == 2  # both questions begin with the same text, one for each paper


def test_two_people_never_see_a_draft(work) -> None:
    client, base, pid, path, model = work
    study = _study(path, pid)
    with Database(path) as db:
        db.append_audit_event(project_id=pid, entity_type=drafts.ROB, entity_id=study, action="drafted", payload={"tool": "rob2", "signals": {}, "answers": LOW, "evidence": {}, "asked": []})
    assert client.get(f"{base}/risk-of-bias").json()["papers"][0]["draft"]
    r = client.post(f"{base}/double", json={"on": True, "names": ["Me", "Kim"], "bias": True})
    assert r.status_code == 200, r.text
    assert client.get(f"{base}/risk-of-bias").json()["papers"][0]["draft"] == {}
    assert client.post(f"{base}/risk-of-bias/draft", json={"id": study, "tool": "rob2", "consent": True}).status_code == 400
    assert client.post(f"{base}/auto/run", json={"what": "bias", "consent": True}).status_code == 400
    assert "ai-bias" not in _items(client, base) and model.prompts == []


def _analyse(client, base, rows, **extra) -> str:
    sent = [{"label": f"S{i}", "events_treat": str(a), "total_treat": str(n), "events_ctrl": str(c), "total_ctrl": str(n), "risk_of_bias": risk} for i, (a, c, n, risk) in enumerate(rows)]
    r = client.post(f"{base}/analysis", json={"outcome": "Death", "type": "binary", "measure": "RR", "model": "random", "rows": sent, "checked": True} | extra)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_the_start_of_grade_follows_the_numbers_and_leaves_the_rest_open(work) -> None:
    client, base, *_ = work
    aid = _analyse(client, base, [(10, 12, 40, "high"), (9, 8, 40, "high"), (7, 9, 40, "low")])
    grade = client.get(f"{base}/analysis/{aid}").json()["grade"]
    ratings = grade["draft"]["ratings"]
    assert grade["saved"] is None and ratings["indirectness"] is None and ratings["publication_bias"] is None
    assert ratings["risk_of_bias"]["levels"] == -1 and "high risk of bias" in ratings["risk_of_bias"]["reason"]
    assert ratings["inconsistency"] == {"levels": 0, "reason": ""}
    assert ratings["imprecision"] == {"levels": -1, "reason": "The interval includes no effect and only 240 people took part"}


def test_method_advice_never_depends_on_significance(work) -> None:
    client, base, *_ = work
    _analyse(client, base, [(5, 60, 200, "low"), (60, 5, 200, "low"), (30, 30, 200, "low")], model="fixed")
    assert "random:Death" in _items(client, base)
    _analyse(client, base, [(1, 2, 900, "low"), (0, 1, 900, "low"), (2, 1, 900, "low")])
    assert "rare:Death" in _items(client, base)


def test_a_remark_needs_facts_that_hold_its_numbers(work) -> None:
    client, base, _, _, model = work
    _analyse(client, base, [(10, 20, 100, "low"), (12, 25, 100, "low")])
    model.answers["_Remarks"] = {"remarks": [
        {"text": "The rules name no design.", "advice": "Add it.", "facts": [1, 2]},
        {"text": "Only 987 people took part.", "advice": "Search more.", "facts": [1]},
        {"text": "“Adults” is not in the rules.", "advice": "Add it.", "facts": list(range(1, 12))},
        {"text": "No fact.", "advice": "Trust me.", "facts": [4000]},
    ]}
    assert client.get(f"{base}/review").json() is None
    assert client.post(f"{base}/auto/run", json={"what": "review"}).status_code == 400
    client.post(f"{base}/auto/run", json={"what": "review", "consent": True})
    assert _wait(client, base)["error"] == ""
    review = client.get(f"{base}/review").json()
    assert [r["text"] for r in review["remarks"]] == ["The rules name no design."] and len(review["remarks"][0]["facts"]) == 2 and not review["changed"]


def test_only_a_sentence_that_was_kept_goes_into_the_checklist(work) -> None:
    client, base, *_ = work
    _analyse(client, base, [(10, 20, 100, "high"), (12, 25, 100, "low"), (8, 15, 100, "low")])

    def rows(answer) -> dict[str, dict]:
        return {r["item"]: r for r in answer.json()["rows"]}

    def file() -> str:
        return zipfile.ZipFile(io.BytesIO(client.get(f"{base}/prisma-checklist.docx").content)).read("word/document.xml").decode()

    found = rows(client.get(f"{base}/prisma-checklist"))
    assert found["5"]["draft"] == "We included studies by these criteria: Adults. We grouped the studies by outcome."
    assert "left out the studies at high risk of bias" in found["13f"]["draft"] and "without the studies at high risk of bias" in found["20d"]["draft"]
    assert found["20a"]["draft"] == "Death: 3 studies with 600 people. The risk of bias was low in 2 and high in 1."
    assert found["14"]["draft"] == "No synthesis had 10 studies, so we did not test for missing results."
    assert found["23b"]["draft"] == "The evidence has these limits. Death: only 3 studies and 1 study at high risk of bias."
    assert not found["26"]["draft"] and not found["24a"]["draft"]  # only the authors know
    assert "We included studies by" not in file()
    found = rows(client.post(f"{base}/prisma-checklist", json={"item": "5", "text": "We included adults only."}))
    assert found["5"]["own"] == "We included adults only." and "We included adults only." in file()
    assert rows(client.post(f"{base}/prisma-checklist", json={"item": "5", "text": ""}))["5"]["own"] == ""
    assert client.post(f"{base}/prisma-checklist", json={"item": "99", "text": "x"}).status_code == 400


def test_the_chat_knows_what_was_judged_and_what_is_open(work) -> None:
    client, base, pid, path, _ = work
    study = _study(path, pid)
    client.post(f"{base}/risk-of-bias", json={"id": study, "tool": "rob2", "answers": [*LOW[:4], "high"], "overall": "high", "note": "", "reviewer_id": client.me})
    _analyse(client, base, [(10, 20, 100, "high"), (12, 25, 100, "low"), (8, 15, 100, "low")])
    from starlette.requests import Request

    with Database(path) as db:
        request = Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"", "path_params": {"pid": pid}})
        told = "\n".join(drafts.facts(db, request))
    assert "risk of bias high" in told and "About the latest analysis of Death: RR, random effects" in told and "CHECK, to think about: Only one database" in told
