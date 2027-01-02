"""Ask all papers, the PowerPoint of the review, and the monthly look for new papers. All texts, people and numbers are invented."""

from __future__ import annotations

import io
import json
import re
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import SearchRun
from meta_engine.export.pptx import Slide, write
from meta_engine.web import ask_papers, autopilot, example, search_again, slides
from tests.test_phase11_fulltext_dataset import _pdf
from tests.test_phase18_autopilot import auto  # noqa: F401
from tests.test_phase48_figures_registers_updates import _study, project  # noqa: F401

QUOTE = "Hypertension was present in 12 of 100 adults."
ASKED = "Which papers report hypertension?"


class Reader:
    """A pretend AI that answers with a real quote, an invented one, and words with a number that is not in the quote."""

    is_cloud, model = True, "fake"

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.broken = 0
        self.found = [
            {"quote": QUOTE, "page": 1, "says": "12 of 100 adults had it."},
            {"quote": "Nobody had any side effect at all.", "page": 1, "says": "No side effects."},
        ]
        self.answer = [
            {"text": "Both papers found it in 12 of 100 adults.", "points": [1, 2]}, {"text": "The risk was 47% higher.", "points": [1]},
            {"text": "This rests on nothing.", "points": []}, {"text": "This names a point that is not there.", "points": [9]},
        ]

    def generate_json(self, prompt, schema) -> str:
        self.prompts.append(prompt)
        if self.broken:
            self.broken -= 1
            raise RuntimeError("boom")
        return json.dumps({"_Words": {"words": ["high blood pressure"]}, "_Passages": {"found": self.found}, "_Together": {"answer": self.answer}}[schema.__name__])

    def close(self) -> None: ...


@pytest.fixture
def papers(auto, monkeypatch):  # noqa: F811
    client, _, path = auto
    ai = Reader()
    monkeypatch.setattr(autopilot, "build_extraction_backend", lambda *a, **k: ai)
    base = f"/api/projects/{client.post('/api/projects', json={'title': 'Pressure', 'framework': 'pico', 'elements': {'population': 'adults'}}).json()['id']}"
    for n in (1, 2):
        assert client.post(f"{base}/pdfs?title=Paper {n}", content=_pdf() + b"\n%" + str(n).encode(), headers={"Content-Type": "application/pdf"}).status_code == 200
    return client, base, ai, path


def _ask(client, base, **more):
    sent = client.post(f"{base}/ask-papers", json={"question": ASKED, "consent": True, **more})
    assert sent.status_code == 200, sent.text
    for _ in range(500):
        job = client.get(f"{base}/auto/job").json()
        if not job["running"]:
            return client.get(f"{base}/ask-papers").json(), job
        time.sleep(0.02)
    raise AssertionError("still running")


def test_only_points_whose_quote_is_in_the_paper_are_shown(papers) -> None:
    client, base, ai, _ = papers
    data, job = _ask(client, base)
    q = data["questions"][0]
    assert not job["error"] and (q["read"], q["asked"], q["left_out"], q["stopped"]) == (2, 2, 2, False)
    assert {p["quote"] for p in q["points"]} == {QUOTE} and len(q["points"]) == 2 and {p["title"] for p in q["points"]} == {"Paper 1", "Paper 2"}
    page = q["points"][0]["page"]
    assert page >= 1 and f"[[PAGE {page}]]" in ai.prompts[0]
    # A sentence with a number that no quote has, or without a real point, is not shown
    assert [s["text"] for s in q["answer"]] == ["Both papers found it in 12 of 100 adults."]


def test_words_with_a_number_that_the_quote_does_not_have_are_dropped(papers) -> None:
    client, base, ai, _ = papers
    ai.found = [{"quote": QUOTE, "page": 2, "says": "About 13% had it."}]
    assert {p["says"] for p in _ask(client, base)[0]["questions"][0]["points"]} == {""}


def test_nothing_goes_to_an_outside_service_without_consent(papers) -> None:
    client, base, ai, _ = papers
    assert "Agree" in client.post(f"{base}/ask-papers", json={"question": ASKED}).json()["error"]
    assert "question" in client.post(f"{base}/ask-papers", json={"question": " ", "consent": True}).json()["error"]
    assert "at least one" in client.post(f"{base}/ask-papers", json={"question": ASKED, "consent": True, "papers": []}).json()["error"] and ai.prompts == []


def test_a_paper_that_says_nothing_is_named_and_one_paper_can_be_asked(papers) -> None:
    client, base, ai, _ = papers
    ai.found = []
    key = client.get(f"{base}/ask-papers").json()["papers"][0]["key"]
    q = _ask(client, base, papers=[key])[0]["questions"][0]
    assert q["points"] == q["answer"] == [] and [p["key"] for p in q["silent"]] == [key] and q["asked"] == 1


def test_a_failure_is_told_and_what_was_read_is_kept(papers, monkeypatch) -> None:
    client, base, ai, _ = papers
    real, calls = autopilot._ai_call, []

    def call(*a):
        calls.append(1)
        if len(calls) == 2:
            raise ValueError("The AI took too long.")
        return real(*a)

    monkeypatch.setattr(autopilot, "_ai_call", call)
    q = _ask(client, base)[0]["questions"][0]
    assert q["read"] == 1 and q["failed"][0]["why"] == "The AI took too long." and len(q["points"]) == 1
    monkeypatch.setattr(autopilot, "_ai_call", lambda *a: (_ for _ in ()).throw(ValueError("No AI.")))
    data, job = _ask(client, base)
    assert job["error"] == "No AI." and len(data["questions"]) == 1


def test_a_question_can_be_removed_and_the_use_of_ai_is_reported(papers) -> None:
    client, base, _, path = papers
    q = _ask(client, base)[0]["questions"][0]
    from meta_engine.web import ai_statement, export
    with Database(path) as db:
        pid = base.split("/")[-1]
        assert export.ai_use(db, pid)[0][0] == "Answering questions about the papers"
        assert any("answers to questions of the reviewers" in str(t) for _, t in ai_statement.lines(db, pid))
    assert client.post(f"{base}/ask-papers/{q['id']}/remove", json={}).json()["questions"] == []
    assert client.post(f"{base}/ask-papers/nothing/remove", json={}).status_code == 404


def test_two_independent_people_get_no_answer_by_the_ai(papers, monkeypatch) -> None:
    client, base, ai, _ = papers
    monkeypatch.setattr(Database, "double_screening", lambda self, pid: {"reviewers": ["a", "b"], "bias": False, "values": False, "since": ""})
    assert "independently" in client.get(f"{base}/ask-papers").json()["blocked"]
    assert "independently" in client.post(f"{base}/ask-papers", json={"question": ASKED, "consent": True}).json()["error"] and ai.prompts == []


def test_an_ai_on_this_computer_first_looks_for_other_words(papers, monkeypatch) -> None:
    client, base, ai, _ = papers
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    get_settings.cache_clear()
    monkeypatch.setattr(type(get_settings()), "llm_ready", property(lambda self: True))
    _ask(client, base, consent=False)
    assert "other words" in ai.prompts[0]


@pytest.mark.parametrize(("text", "found"), [
    ("Which trials had side effects?", True), ("Why do these two studies disagree?", True), ("What dose did the studies use?", True), ("which papers measured pain at night", True),
    ("Which papers are still missing a PDF?", False), ("How many studies did I exclude?", False), ("Which studies should I screen next?", False), ("Why is heterogeneity high when studies differ?", False),
    ("What does a hazard ratio mean?", False), ("Add the dose of each study", False),
])
def test_the_chat_knows_a_question_that_only_the_papers_can_answer(papers, text, found) -> None:
    _, base, _, path = papers
    with Database(path) as db:
        said = ask_papers.meant(db, base.split("/")[-1], text)
    assert bool(said) is found
    if said:
        assert "all 2 papers" in said[0] and said[1][0]["view"] == "ask" and said[1][0]["question"] == text


# --- Slides ----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def shown(tmp_path_factory):
    path = tmp_path_factory.mktemp("slides") / "example.db"
    with Database(path) as db:
        example.build(db)
        yield db


def _texts(file: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(file)) as z:
        names = z.namelist()
        for n in names:
            ET.fromstring(z.read(n))  # damaged XML would make PowerPoint refuse the file
        types = z.read("[Content_Types].xml").decode()
        assert all(f"/{n}" in types for n in names if n.startswith("ppt/") and n.endswith(".xml"))
        found = []
        for i in range(1, 1 + sum(bool(re.fullmatch(r"ppt/slides/slide\d+\.xml", n)) for n in names)):
            slide = z.read(f"ppt/slides/slide{i}.xml").decode()
            ids = re.findall(r'<p:cNvPr id="(\d+)"', slide)
            assert len(ids) == len(set(ids))
            found.append(" | ".join(t.text or "" for t in ET.fromstring(slide).iter("{http://schemas.openxmlformats.org/drawingml/2006/main}t")))
        return found


def test_the_slides_have_the_saved_numbers(shown) -> None:
    from meta_engine.analysis.engine import list_analysis_history
    from meta_engine.export.prisma import compute_prisma_counts
    from meta_engine.web.analysis import _interval

    done = 0
    for p in shown.list_projects():
        pages = _texts(write(slides.build(shown, p.project_id), p.title))
        text, counts = "\n".join(pages), compute_prisma_counts(shown, p.project_id)
        assert pages[0].startswith(p.title[:50]) and f"Records found: {counts.identified_total:,}" in text and f"Studies included: {counts.included_final:,}" in text
        for r in list_analysis_history(shown, p.project_id):
            done += 1
            assert _interval(r, "random") in text and all(e.label[:30] in text for e in r.included_studies)
            assert "write it here" in text  # the conclusion stays with the people
    assert done


def test_a_result_that_is_out_of_date_says_so(shown, monkeypatch) -> None:
    from meta_engine.analysis.engine import list_analysis_history

    pid = next(p.project_id for p in shown.list_projects() if list_analysis_history(shown, p.project_id))
    monkeypatch.setattr(slides.dependencies, "outdated", lambda db, pid, history: {r.analysis_id: ["x"] for r in history})
    assert "OUT OF DATE" in "\n".join(_texts(write(slides.build(shown, pid), "x")))


def test_strange_letters_do_not_damage_the_file() -> None:
    s = Slide("A <b> & \x01 \"title\"")
    s.text(1, 1, 1, 1, "x\x0b < 5 & \ud800 y")
    s.table(1, 1, [1, 1], [["a", "<"], ["&", "\x00"]])
    assert _texts(write([s], "<&>"))[0].startswith('A <b> & ')


def test_the_slides_are_on_the_files_page_also_of_an_empty_project(project) -> None:  # noqa: F811
    client, b, *_ = project
    assert client.get(f"{b}/slides.pptx").headers["content-type"] == slides.PPTX and _texts(client.get(f"{b}/slides.pptx").content)
    assert not [f for f in client.get(f"{b}/files").json() if f["path"] == "slides.pptx"]
    client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "migraine", "limit": 100})
    assert [f["file"] for f in client.get(f"{b}/files").json() if f["path"] == "slides.pptx"] == ["slides-migraine.pptx"]


def test_other_kinds_of_analysis_are_on_the_slides_too(shown, monkeypatch) -> None:
    run = {"id": "m", "kind": "network", "outcome": "Pain", "methods": "", "results": "Drug A was better than drug B.", "warnings": [], "studies": 3}
    monkeypatch.setattr(slides.models, "latest", lambda db, pid: [run])
    assert "Drug A was better than drug B." in "\n".join(_texts(write(slides.build(shown, shown.list_projects()[0].project_id), "x")))


# --- New papers ------------------------------------------------------------------------------


def _later(monkeypatch, days: float) -> None:
    """Murph is opened again some days from now."""
    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(days=days)

    monkeypatch.setattr(search_again, "datetime", Later)


def _open(client):
    assert client.post("/api/search-looks", json={}).status_code == 200
    for _ in range(500):
        if not client.get("/api/search-looks").json()["running"]:
            return
        time.sleep(0.01)
    raise AssertionError("still looking")


def test_the_monthly_look_tells_and_adds_nothing(project, monkeypatch) -> None:  # noqa: F811
    client, b, pid, now, folder = project
    client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "migraine", "limit": 100})
    now["studies"] = [_study(n) for n in (1, 2, 3, 4)]
    before = client.get(f"{b}/prisma.svg").text
    _open(client)
    assert client.get(f"{b}/search").json()["look"] is None  # the search is from today
    _later(monkeypatch, 31)
    _open(client)
    data = client.get(f"{b}/search").json()
    assert data["look"]["count"] == 2 and len(data["look"]["titles"]) == 2 and data["records"] == 2 and len(data["runs"]) == 1
    assert client.get(f"{b}/prisma.svg").text == before
    assert "2 new papers found with your saved search" in [i["text"] for i in client.get(f"{b}/today").json()["items"]]
    with Database(folder / "t.db") as db:  # the next look is a month after this one
        assert search_again.due(db, pid, datetime.now(timezone.utc) + timedelta(days=29)) == []
    after = client.post(f"{b}/search/again", json={"source": "clinicaltrials"}).json()
    assert after["look"] is None and after["records"] == 4


def test_papers_put_aside_are_not_told_again(project, monkeypatch) -> None:  # noqa: F811
    client, b, pid, now, folder = project
    client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "migraine", "limit": 100})
    now["studies"] = [_study(n) for n in (1, 2, 3)]
    _later(monkeypatch, 31)
    _open(client)
    assert client.post(f"{b}/search/look/aside", json={}).json()["look"]["count"] == 0
    now["studies"] = [_study(n) for n in (1, 2, 3, 5)]
    with Database(folder / "t.db") as db:
        assert search_again.look(db, pid, list(search_again.last_runs(db.list_search_runs(pid)).values()))["count"] == 1


def test_a_look_that_fails_is_quiet_and_tried_again_the_next_day(project, monkeypatch) -> None:  # noqa: F811
    client, b, pid, _, folder = project
    client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "migraine", "limit": 100})
    monkeypatch.setattr("meta_engine.web.setup.fetch", lambda *a: (_ for _ in ()).throw(ValueError("The database could not be reached.")))
    _later(monkeypatch, 31)
    _open(client)
    look = client.get(f"{b}/search").json()["look"]
    assert look["count"] == 0 and look["failed"][0]["why"] == "The database could not be reached."
    with Database(folder / "t.db") as db:
        real = datetime.now(timezone.utc)
        assert search_again.due(db, pid, real + timedelta(days=30, hours=1)) and not search_again.due(db, pid, real + timedelta(hours=5))


def test_the_look_can_be_turned_off_and_imported_files_are_not_searched(project, monkeypatch) -> None:  # noqa: F811
    client, b, pid, _, folder = project
    with Database(folder / "t.db") as db:
        db.create_search_run(SearchRun(project_id=pid, source_db="pubmed", method="ris", query_string="old", raw_hit_count=1, executed_at="2020-01-01T00:00:00"))
        assert search_again.due(db, pid, datetime.now(timezone.utc)) == []
        db.create_search_run(SearchRun(project_id=pid, source_db="pubmed", method="api", query_string="old", raw_hit_count=1, executed_at="2020-01-01T00:00:00"))
        assert len(search_again.due(db, pid, datetime.now(timezone.utc))) == 1
    monkeypatch.setenv("SEARCH_MONTHLY", "false")
    get_settings.cache_clear()
    monkeypatch.setattr(search_again, "look", lambda *a: pytest.fail("It was turned off."))
    _open(client)
    get_settings.cache_clear()
