"""A review that was started outside Murph: read, checked, brought in, and finished here."""

import io
import json
import time
import zipfile

import openpyxl
import pytest
from starlette.testclient import TestClient

from meta_engine.core.config import Settings
from meta_engine.core.db import Database
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.web import assistant, autopilot, bring, planner
from meta_engine.web.server import create_app
from tests.test_phase11_fulltext_dataset import _build_text_pdf_bytes
from tests.test_phase44_zotero import desk  # noqa: F401
from tests.test_phase53_proactive import Model

HEAD = ["Study", "Final decision", "Reason", "n death DrugA", "N DrugA", "n death Placebo", "N Placebo", "FU"]
ROWS = [
    ["Smith 2015", "Inc", "", 12, 100, 20, 99, 6],
    ["Lee 2016", "Ex", "Wrong population"],
    ["Khan 2017", "Inc", "", 14, 120, 22, 118, 6],
    ["Rossi 2018", "Inc", "", 8, 90, 15, 92, 12],
]


def _excel(*rows, sheet="Included") -> bytes:
    book = openpyxl.Workbook()
    book.active.title = sheet
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _ris(names, extra="") -> bytes:
    return "".join(f"TY  - JOUR\nTI  - Drug A for stroke, trial number {n} of the {s} group\nAU  - {s}, J\nPY  - {2015 + n}\nDO  - 10.1234/{n}\n{extra}ER  - \n" for n, s in enumerate(names)).encode()


def _word(*lines) -> bytes:
    out = io.BytesIO()
    text = "".join(f"<w:p><w:r><w:t>{x}</w:t></w:r></w:p>" for x in lines)
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{text}</w:body></w:document>')
    return out.getvalue()


class Work:
    def __init__(self, path, model):
        self.path, self.model = path, model
        self.web = TestClient(create_app(path), base_url="http://127.0.0.1")

    def post(self, url, body=None, code=200):
        r = self.web.post(url, json=body or {})
        assert r.status_code == code, r.text
        return r.json()

    def get(self, url):
        r = self.web.get(url)
        assert r.status_code == 200, r.text
        return r.json()

    def start(self, **body):
        self.at = f"/api/imports/{self.post('/api/imports', body)['id']}"
        return self

    def add(self, name, content, code=200):
        r = self.web.post(f"{self.at}/file", params={"name": name}, content=content, headers={"Content-Type": "application/octet-stream"})
        assert r.status_code == code, r.text
        return r.json()

    def change(self, *changes):
        return self.post(self.at, {"changes": list(changes)})

    def say(self, text):
        return self.post(f"{self.at}/say", {"text": text, "consent": True})

    def confirm(self, name="Kim"):
        return self.post(f"{self.at}/confirm", {"name": name})["pid"]


@pytest.fixture
def work(tmp_path, monkeypatch):
    for module in (assistant, planner):  # no AI, whatever is set up on this computer
        monkeypatch.setattr(module, "get_settings", lambda: Settings(_env_file=None, gemini_api_key="", llm_provider="gemini"))
    return Work(tmp_path / "a.db", Model())


@pytest.fixture
def clever(tmp_path, monkeypatch):
    model, settings = Model(), Settings(_env_file=None, gemini_api_key="k", llm_provider="gemini")
    for module in (assistant, autopilot):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(autopilot, "build_extraction_backend", lambda *a, **k: model)
    return Work(tmp_path / "a.db", model)


def _stages(work, pid):
    return {s["name"]: s["done"] for s in work.get(f"/api/projects/{pid}")["stages"]}


def test_a_finished_table_becomes_a_project_that_can_be_analysed(work):
    work.start().add("library.ris", _ris(["Smith", "Lee", "Khan", "Rossi"]))
    view = work.add("review.xlsx", _excel(HEAD, *ROWS))
    assert view["stage"] == "final" and view["ready"]
    assert view["summary"] == {"papers": 4, "included": 3, "excluded_abstract": 0, "excluded_fulltext": 1, "not_retrieved": 0, "to_read": 0, "open": 0, "values": 15, "known": 0, "rows": 8, "judged": 0, "duplicates": 0}
    assert view["outcomes"] == [{"name": "Death", "type": "binary", "whole": True}]
    assert work.get("/api/projects") == []  # nothing is saved before the person agrees
    pid = work.confirm()
    done = _stages(work, pid)
    assert done["Screening"] and done["Full text"] and done["Extraction"] and not done["Risk of bias"]
    with Database(work.path) as db:
        cells = set(bring.cells(db, pid).values())
    assert len(cells) == 15 and any(c.startswith("review.xlsx") and c.endswith("D2") for c in cells)
    card = work.post(f"/api/projects/{pid}/assistant", {"messages": [{"role": "user", "text": "run the analysis of death"}]})["actions"][0]
    assert card["type"] == "run_analysis" and "3 studies" in card["detail"]
    saved = work.post(f"/api/projects/{pid}/assistant/apply", {"action": card})
    assert saved["analysis"] in {h["id"] for h in work.get(f"/api/projects/{pid}/analysis")["history"]}


def test_rows_that_disagree_or_cannot_be_right_stop_the_import(work):
    view = work.start().add("review.xlsx", _excel(HEAD, *ROWS, ["Meyer 2019", "Inc", "", 8, 90, 150, 92, 12], ["Lee 2016", "Inc", "", 9, 90, 16, 92, 12]))
    kinds = {i["kind"]: i for i in view["issues"]}
    assert {"conflict", "wrong"} <= set(kinds) and not view["ready"]
    assert "Events, control" in kinds["wrong"]["why"]
    work.post(f"{work.at}/confirm", {"name": "Kim"}, code=400)
    work.change({"do": "pick", "paper": kinds["conflict"]["paper"], "value": kinds["conflict"]["options"][0]["row"]})
    assert work.say("Meyer 2019: excluded, wrong dose")["ready"]


def test_labels_and_notes_of_reference_programs_become_decisions(work):
    note = "N1  - RAYYAN-INCLUSION: {\"Kim\"=>\"Excluded\"} | RAYYAN-EXCLUSION-REASONS: wrong population\n"
    view = work.start().add("rayyan.ris", _ris(["Smith", "Lee"], note))
    assert view["stage"] == "decisions" and view["summary"]["excluded_abstract"] == 2


def test_separate_files_can_say_included_or_excluded(work):
    work.start().add("kept.ris", _ris(["Smith", "Lee"]))
    view = work.get(work.at)
    view = work.change({"do": "file", "file": view["files"][0]["id"], "every": "include"}, {"do": "stage", "value": "final"})
    assert view["summary"]["included"] == 2


def test_own_searches_are_screened_here_and_counted_in_prisma(work):
    work.start().add("pubmed.nbib", b"PMID- 11111111\nTI  - A trial of salt and blood pressure\nDP  - 2010\n\nPMID- 22222222\nTI  - Another trial of salt in older adults\nDP  - 2012\n")
    view = work.change({"do": "stage", "value": "papers"})
    f = view["files"][0]
    assert f["search"] and f["source"] == "pubmed"
    pid = work.confirm()
    with Database(work.path) as db:
        counts = compute_prisma_counts(db, pid)
    assert counts.identified_total == 2 and counts.pending_abstract == 2 and not counts.warnings


def test_prisma_uses_typed_numbers_and_never_invents_them(work):
    work.start().add("review.xlsx", _excel(HEAD, *ROWS))
    pid = work.confirm()
    base = f"/api/projects/{pid}"
    with Database(work.path) as db:
        counts = compute_prisma_counts(db, pid)
    assert not counts.is_complete and counts.warnings and counts.excluded_abstract == 0
    assert any(i["id"] == "outside" for i in work.get(f"{base}/advice")["items"])
    numbers = {"duplicates": 20, "excluded_abstract": 290, "excluded_fulltext": 6, "not_retrieved": 1}
    work.post(f"{base}/brought/numbers", {"searches": [{"source": "PubMed", "date": "2024-05-03", "query": "", "found": 220}, {"source": "Cochrane Library", "date": "", "query": "", "found": 100}], "counts": numbers})
    with Database(work.path) as db:
        counts = compute_prisma_counts(db, pid)
    assert counts.identified_total == 320 and counts.identified_per_db == {"pubmed": 220, "Cochrane Library": 100}
    assert counts.screened == 300 and counts.reports_sought == 10 and counts.fulltext_assessed == 9 and counts.included_final == 3
    assert counts.excluded_fulltext_by_reason["Reason not written down"] == 5 and not counts.reconciliation_errors
    work.post(f"{base}/brought/numbers", {"searches": [{"source": "PubMed", "date": "", "query": "", "found": 500}], "counts": numbers})
    with Database(work.path) as db:
        assert compute_prisma_counts(db, pid).reconciliation_errors
    assert not any(i["id"] == "outside" for i in work.get(f"{base}/advice")["items"])


def test_the_protocol_comes_from_a_word_file(work):
    work.start().add("protocol.docx", _word("Drug A after stroke: systematic review", "Population: Adults with stroke", "Intervention: Drug A", "Inclusion criteria", "Randomised trials", "Exclusion criteria", "Animal studies"))
    work.add("review.xlsx", _excel(HEAD, *ROWS))
    project = work.get(f"/api/projects/{work.confirm()}")
    assert "Drug A after stroke" in project["title"]
    with Database(work.path) as db:
        saved = db.get_project(project["id"])
    assert saved.pico.population == "Adults with stroke" and "Randomised trials" in [c.description for c in saved.criteria.inclusion]


def test_everything_can_be_written_in_the_chat(work):
    made = work.post("/api/chats", {"text": "I already started a review and want to finish it here. I searched PubMed on 2024-05-03 and found 320 results"})
    assert set(made) == {"import"}
    work.at = f"/api/imports/{made['import']}"
    view = work.say("Study\tDecision\tReason\nSmith 2015\tIncluded\t\nLee 2016\tExcluded\twrong population\nKhan 2017\t?\t")
    assert view["summary"]["papers"] == 3 and view["searches"][0]["found"] == 320
    work.say("Khan 2017: excluded, wrong dose")
    work.say("I am Kim Lee")
    view = work.say("bring it in")
    assert view["messages"][-1]["finish"] and view["name"] == "Kim Lee"
    pid = work.confirm("")
    assert work.get(f"/api/projects/{pid}/brought")["decided"]["included"] == 1


def test_files_are_messages_and_files_that_come_together_get_one_answer(work):
    work.start(text="I searched PubMed on 2024-05-03 and found 320 results", files=True)
    work.add("library.ris", _ris(["Smith", "Lee", "Khan", "Rossi"]))
    talk = work.add("review.xlsx", _excel(HEAD, *ROWS))["messages"]
    assert [m["role"] for m in talk] == ["user", "assistant"] and talk[0]["files"] == ["library.ris", "review.xlsx"]
    assert "That makes 4 papers: 3 included, 1 excluded by full text, 15 values." in talk[1]["text"] and "“FU”" in talk[1]["text"] and "320" in talk[1]["changes"][0]
    work.say("I am Kim Lee")
    assert [m["role"] for m in work.add("protocol.docx", _word("Population: Adults with stroke"))["messages"]] == ["user", "assistant"] * 3


def test_a_plan_in_the_making_goes_into_the_import(work):
    pid = work.post("/api/chats", {"text": "Does Drug A lower mortality in adults with stroke?"})["id"]
    view = work.start(pid=pid, files=True, text="here is my data").add("review.xlsx", _excel(HEAD, *ROWS))
    assert view["project"] is None and any("stroke" in e["value"].lower() for e in view["design"]["elements"])
    made = work.confirm()
    assert [p["id"] for p in work.get("/api/projects")] == [made]  # the draft is in the trash


def test_files_may_come_before_the_ai_has_read_the_question(work, monkeypatch):
    answers = []
    monkeypatch.setattr(planner, "_answer", lambda db, pid, consent, by_hand=False: answers.append(pid))
    monkeypatch.setattr(planner, "thinking", lambda db, pid: True)
    pid = work.post("/api/chats", {"text": "Does Drug A lower mortality in adults with stroke?"})["id"]
    view = work.start(pid=pid, files=True, text="here is my data").add("review.xlsx", _excel(HEAD, *ROWS))
    assert answers == [pid] and not any(e["value"] for e in view["design"]["elements"])
    work.change({"do": "design", "name": "intervention", "value": "Drug A, 5 mg"})
    with Database(work.path) as db:
        planner._advance(db, pid, None, False)
    design = work.get(work.at)["design"]
    values = {e["field"]: e["value"] for e in design["elements"]}
    assert "stroke" in values["population"].lower() and values["intervention"] == "Drug A, 5 mg" and design["title"]


@pytest.mark.parametrize("thinking", [False, True])
def test_the_question_is_kept_when_the_ai_never_answers(work, monkeypatch, thinking):
    question = "Does Drug A lower mortality in adults with stroke?"
    monkeypatch.setattr(planner, "_answer", lambda *a, **k: None)
    pid = work.post("/api/chats", {"text": question})["id"]
    monkeypatch.setattr(planner, "thinking", lambda db, pid: thinking)  # switched off, or still busy when the person goes on
    design = work.start(pid=pid, files=True, text="here is my data").add("review.xlsx", _excel(HEAD, *ROWS))["design"]
    assert design["question"] == question
    assert any("stroke" in e["value"].lower() for e in design["elements"]) is not thinking
    made = work.confirm()
    with Database(work.path) as db:
        project = db.get_project(made)
    assert project.research_question == question and "stroke" in project.pico.population.lower() and "Drug A" in project.pico.intervention
    assert project.title.lower() != "review"  # not the name of the file


def test_having_the_papers_is_not_having_the_numbers():
    from meta_engine.web.intent import suggest_setup

    kinds = {t: suggest_setup(t)["kind"] for t in ("Collect deaths after stroke\nI already have the papers.", "I have the PDFs. Does salt raise blood pressure?", "I already have the papers and their numbers", "I already have the numbers", "Does salt raise blood pressure?")}
    assert list(kinds.values()) == ["extraction", "extraction", "analysis", "analysis", "review"]


def test_the_ai_looks_at_new_files_but_never_finishes(clever):
    clever.start(text="I already did the review", files=True).add("review.xlsx", _excel(HEAD, *ROWS))
    clever.model.answers["Answer"] = {"reply": "FU looks like the follow-up. In months?", "changes": [{"do": "finish"}, {"do": "count", "name": "duplicates", "count": 9}]}
    view = clever.post(f"{clever.at}/say", {"look": True, "consent": True})
    assert view["messages"][-1]["text"].startswith("FU looks") and not view["messages"][-1].get("finish") and view["counts"] == {}
    assert "review.xlsx" in clever.model.prompts[-1] and "UNSURE" in clever.model.prompts[-1]


def test_an_ordinary_question_does_not_start_an_import():
    assert not bring.wants("Does salt raise blood pressure in adults?")
    assert not bring.wants("Do statins started after a stroke lower mortality?")


def test_the_ai_may_only_use_what_the_person_wrote(clever):
    clever.start().add("review.xlsx", _excel(HEAD, *ROWS))
    clever.model.answers["Answer"] = {"reply": "Done.", "changes": [
        {"do": "column", "name": "FU", "value": "skip"},
        {"do": "count", "name": "duplicates", "count": 77},
        {"do": "search", "name": "Embase", "count": 410},
        {"do": "rows", "columns": ["Study", "Decision"], "rows": [["Ghost 2020", "Included"]]},
    ]}
    view = clever.say("leave the follow-up away, and Embase gave me 410")
    assert view["summary"]["papers"] == 4 and view["counts"] == {} and view["searches"][0]["found"] == 410
    assert next(c for c in view["files"][0]["sheets"][0]["columns"] if c["name"] == "FU")["role"] == "skip"


def test_undo_puts_the_project_in_the_trash_and_opens_the_import_again(work):
    work.start().add("review.xlsx", _excel(HEAD, *ROWS))
    pid = work.confirm()
    again = work.post(f"/api/projects/{pid}/brought/undo")["id"]
    assert work.get("/api/projects") == [] and work.get(f"/api/imports/{again}")["ready"]


def test_work_can_be_brought_into_a_project_without_changing_its_decisions(work):
    work.start().add("review.xlsx", _excel(HEAD, *ROWS))
    pid = work.confirm()
    card = work.post(f"/api/projects/{pid}/assistant", {"messages": [{"role": "user", "text": "start the import"}]})["actions"][0]
    work.at = f"/api/imports/{work.post(f'/api/projects/{pid}/assistant/apply', {'action': card})['import']}"
    view = work.add("more.xlsx", _excel(["Study", "Final decision", "Reason"], ["Smith 2015", "Excluded", "other"], ["Weber 2021", "Included", ""]))
    assert view["project"]["id"] == pid and view["summary"]["known"] == 1
    assert work.confirm() == pid
    result = work.get(f"/api/projects/{pid}/brought")
    assert result["kept"] == 1 and not result["undo"]
    with Database(work.path) as db:
        assert compute_prisma_counts(db, pid).included_final == 4


def test_numbers_are_found_in_the_pdf_and_confirmed_by_hand(work):
    work.start().add("library.ris", _ris(["Smith", "Lee", "Khan", "Rossi"]))
    work.add("review.xlsx", _excel(HEAD, *ROWS))
    pid = work.confirm()
    base = f"/api/projects/{pid}"
    title = "Drug A for stroke, trial number 0 of the Smith group"
    pdf = _build_text_pdf_bytes([[title, "Death occurred in 12 of 100 patients with Drug A and in 20 of 99 with placebo."]])
    study = work.web.post(f"{base}/pdfs/match", params={"name": "s.pdf"}, content=pdf, headers={"Content-Type": "application/pdf"}).json()
    assert study["status"] == "match", study
    assert work.web.post(f"{base}/pdfs", params={"study_id": study["study_id"]}, content=pdf, headers={"Content-Type": "application/pdf"}).status_code == 200
    paper = next(p for p in work.get(f"{base}/brought/compare")["papers"] if p["has_pdf"])
    found = {v["value"]: v for v in work.get(f"{base}/brought/compare?paper={paper['key']}")["values"]}
    assert found["12"]["page"] == 1 and "12 of 100" in found["12"]["quote"] and found["12"]["sure"] and found["6"]["quote"] is None
    notes = [f["note"] for f in work.get(f"{base}/papers/{paper['key']}")["fields"]]
    assert any("review.xlsx" in n and "D2" in n for n in notes), notes
    me = work.get(base)["reviewers"][0]["id"]
    v = found["12"]
    work.post(f"{base}/papers/{paper['key']}/verify", {"reviewer_id": me, "field_id": v["field"], "value": "12", "quote": v["quote"], "page": 1})
    assert work.get(f"{base}/brought")["unquoted"] == 14


def test_files_that_cannot_be_read_say_what_to_do(work):
    assert "XML" in work.start().add("library.enl", b"x", code=400)["error"]


def test_a_long_list_is_quick(work):
    rows = [[f"Paper about topic {n} and its many other words {n * 7919 % 10007}", 2000 + n % 20, "Included" if n % 10 == 0 else "Excluded", ""] for n in range(1500)]
    work.start().add("big.xlsx", _excel(["Title", "Year", "Decision", "Reason"], *rows))
    begun = time.time()
    pid = work.confirm()
    assert time.time() - begun < 15
    assert json.dumps(work.get(f"/api/projects/{pid}/brought")["decided"]["excluded_abstract"]) == "1350"


def test_a_zotero_collection_brings_its_tags_as_decisions(work, desk):  # noqa: F811
    paper = next(x for x in desk[0]["users/0/collections/HEART001/items"] if x["key"] == "STROKE01")
    paper["data"]["tags"] = [{"tag": "included"}]
    work.start()
    view = work.post(f"{work.at}/zotero", {"library": "users/0", "key": "HEART001"})
    assert view["files"][0]["name"] == "Zotero: My Library › Heart"
    assert [(w["word"], w["means"]) for w in view["words"]] == [("included", "include")]
