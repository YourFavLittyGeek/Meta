"""The project menu, the trash, saved conversations, short requests for a protocol, one open part in screening, and the tools of My papers."""

from __future__ import annotations

import io
import sqlite3
import zipfile

import httpx
import pytest
from starlette.testclient import TestClient

from meta_engine.connectors import open_access
from meta_engine.core.config import Settings
from meta_engine.core.db import Database
from meta_engine.core.models import CanonicalStudy, RawRecord
from meta_engine.export.citations import NO_DETAILS, Citation
from meta_engine.export.styles import ama, harvard, in_text
from meta_engine.pipeline.screener import ScreeningResultItem, settle_proposal
from meta_engine.web import conversations, preferences, references
from meta_engine.web.intent import content_words, suggest_setup, tidy, wants_plan
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase18_autopilot import TALK, _chat, auto  # noqa: F401

LAZY = "formulate a pico protocol for metanalysis about prevelancd of ad jn caa"


@pytest.fixture
def web(tmp_path):
    return TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")


def _project(web, title="Salt"):
    return web.post("/api/projects", json={"title": title, "framework": "pico"}).json()["id"]


def _ris(web, url, text):
    return web.post(url, content=text.encode(), headers={"Content-Type": "application/octet-stream"})


def _state(web, pid, action, **more):
    return web.post(f"/api/projects/{pid}/state", json={"action": action, **more})


def _paper(title, doi="", year=2020, author="Smith, John"):
    return f"TY  - JOUR\nTI  - {title}\nAU  - {author}\n{f'DO  - {doi}' + chr(10) if doi else ''}PY  - {year}\nT2  - J Test\nER  - \n\n"


# --- Projects ---


def test_a_project_goes_to_the_archive_the_trash_and_back(web) -> None:
    pid = _project(web)
    assert _state(web, pid, "rename", name="  Salt  and blood pressure ").status_code == 200
    assert _state(web, pid, "rename", name=" ").status_code == 400
    assert _state(web, pid, "delete", name="Salt and blood pressure").status_code == 400  # only from the trash
    for action, listed, state in (("archive", 0, "archived"), ("unarchive", 1, "active"), ("trash", 0, "trashed"), ("restore", 1, "active")):
        assert _state(web, pid, action).status_code == 200
        assert len(web.get("/api/projects").json()) == listed
        everything = web.get("/api/projects?all=1").json()
        assert [(p["title"], p["state"]) for p in everything] == [("Salt and blood pressure", state)]
    assert _state(web, pid, "restore").status_code == 400


def test_deleting_forever_takes_everything_of_that_project_and_nothing_else(web, tmp_path) -> None:
    a, b = _project(web, "Salt"), _project(web, "Stroke")
    for pid in (a, b):
        assert _ris(web, f"/api/projects/{pid}/import?source=library&name=a.ris", _paper("Salt reduction in adults with raised blood pressure", "10.1000/salt")).status_code == 200
    for pid in (a, b):
        (tmp_path / "pdfs" / pid).mkdir(parents=True)
        (tmp_path / "pdfs" / pid / "x.pdf").write_bytes(b"x")
    with Database(tmp_path / "t.db") as db:
        shape = [tuple(r) for r in db.conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")]
        tables = [t for t in db.list_tables() if any(c["name"] == "project_id" for c in db.conn.execute(f"PRAGMA table_info({t})"))]
        kept = {t: db.conn.execute(f"SELECT count(*) FROM {t} WHERE project_id = ?", (b,)).fetchone()[0] for t in tables}
    assert _state(web, a, "trash").status_code == 200
    assert web.get("/api/references").json()["papers"][0]["in"][0]["project"] == b
    assert _state(web, a, "delete", name="Wrong").status_code == 400
    assert _state(web, a, "delete", name="Salt").status_code == 200
    with Database(tmp_path / "t.db") as db:
        assert [tuple(r) for r in db.conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")] == shape
        assert all(db.conn.execute(f"SELECT count(*) FROM {t} WHERE project_id = ?", (a,)).fetchone()[0] == 0 for t in tables)
        assert {t: db.conn.execute(f"SELECT count(*) FROM {t} WHERE project_id = ?", (b,)).fetchone()[0] for t in tables} == kept
        assert not db.conn.execute("PRAGMA foreign_key_check").fetchall() and db.conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with pytest.raises(sqlite3.DatabaseError):  # the guard is back
            db.conn.execute("DELETE FROM audit_events")
    assert not (tmp_path / "pdfs" / a).exists() and (tmp_path / "pdfs" / b / "x.pdf").exists()
    assert [p["id"] for p in web.get("/api/projects?all=1").json()] == [b]


def test_a_failed_delete_changes_nothing(web, tmp_path, monkeypatch) -> None:
    pid = _project(web)
    with Database(tmp_path / "t.db") as db:
        shape = [tuple(r) for r in db.conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")]
        monkeypatch.setattr(db, "list_tables", lambda: ["projects", "no_such_table", "x"])
        real = db.conn.execute("SELECT count(*) FROM audit_events").fetchone()[0]
        db.conn.execute("CREATE TABLE keeps (id TEXT, p TEXT REFERENCES projects(project_id))")
        db.conn.execute("INSERT INTO keeps VALUES ('1', ?)", (pid,))
        db.conn.commit()
        with pytest.raises(RuntimeError):
            db.delete_project(pid)
        db.conn.execute("DROP TABLE keeps")
        db.conn.commit()
        assert db.get_project(pid) and db.conn.execute("SELECT count(*) FROM audit_events").fetchone()[0] == real
        assert [tuple(r) for r in db.conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")] == shape


# --- Conversations ---


def test_conversations_are_kept_and_can_be_opened_again(web, tmp_path) -> None:
    pid = _project(web)
    with Database(tmp_path / "t.db") as db:
        first = conversations.keep(db, pid, None, "Which papers are open?", "Three.", [{"type": "exclude", "label": "x"}])
        assert conversations.keep(db, pid, first, "And now?", "Two.", []) == first
        second = conversations.keep(db, pid, "unknown", "Hello", "Hi.", [])
    url = f"/api/projects/{pid}/conversations"
    assert [(c["title"], c["messages"]) for c in web.get(url).json()] == [("Hello", 1), ("Which papers are open?", 2)]
    assert web.post(f"{url}/{first}", json={"turn": 1, "index": 0, "state": "done", "text": "Done: x"}).status_code == 200
    turns = web.get(f"{url}/{first}").json()["turns"]
    assert turns[1]["actions"][0]["state"] == "done" and turns[4] == {"role": "event", "text": "Done: x"}
    assert web.post(f"{url}/{first}", json={"turn": 1, "index": 0, "state": "odd"}).status_code == 400
    assert web.post(f"{url}/{second}", json={"remove": True}).status_code == 200
    assert [c["id"] for c in web.get("/api/conversations").json()] == [first]
    _state(web, pid, "trash")
    assert web.get("/api/conversations").json() == []


def test_the_last_conversation_is_first_when_the_clock_stands_still(web, tmp_path, monkeypatch) -> None:
    """The clock of Windows can give two events the same time."""
    pid = _project(web)
    monkeypatch.setattr("meta_engine.core.db.utc_now_iso", lambda: "2026-01-01T00:00:00+00:00")
    with Database(tmp_path / "t.db") as db:
        a = conversations.keep(db, pid, None, "First", "1", [])
        b = conversations.keep(db, pid, None, "Second", "2", [])
        order = lambda: [c["id"] for c in web.get(f"/api/projects/{pid}/conversations").json()]  # noqa: E731
        assert order() == [b, a]
        conversations.keep(db, pid, a, "Again", "3", [])
        assert order() == [a, b]


def test_the_first_message_of_a_plan_is_in_the_history(auto) -> None:  # noqa: F811
    client, ai, *_ = auto
    pid = client.post("/api/chats", json={"text": LAZY, "consent": True}).json()["id"]
    rows = client.get("/api/conversations").json()
    assert [(r["kind"], r["project"], r["title"]) for r in rows] == [("planning", pid, LAZY)]


# --- Short requests ---


def test_typing_mistakes_are_mended_and_names_are_left_alone() -> None:
    assert tidy(LAZY) == "formulate a pico protocol for metanalysis about prevalence of ad in caa"
    for right in ("Metformin and preeclampsia in JN virus", "systemic lupus associated with metastatic disease", "formulary compartment syndrome", "diagnosis of incidental findings"):
        assert tidy(right) == right
    s = suggest_setup(LAZY)
    assert (s["framework"], s["elements"]["condition"], s["title"]) == ("cocopop", "ad", "Prevalence of ad in caa")
    assert wants_plan(LAZY) and wants_plan("give me a plan for statins in children") and not wants_plan("does metformin help women with PCOS")
    assert not content_words("hello, can you help me start a review") and content_words("review of statins") == ["statins"]


@pytest.mark.parametrize("said", [
    {"who": "patients with cerebral amyloid angiopathy", "result": "Alzheimer's disease"}, {}, {"has_topic": False}, {"who": "CAA", "what": "AD"},
])
@pytest.mark.parametrize("plan_is_readable", [True, False])
def test_a_short_request_for_a_protocol_always_gets_the_protocol(auto, monkeypatch, said, plan_is_readable) -> None:  # noqa: F811
    """Whatever a small model makes of it, the person gets a plan to correct and never only a polite sentence."""
    client, ai, *_ = auto
    empty = {"who": "", "what": "", "compared_with": "", "result": "", "place": "", "wanted": [], "questions": [], "kind": "how common", "reply": "I understand that you want a protocol."}
    monkeypatch.setattr(ai, "talk", TALK | empty | said, raising=False)
    if not plan_is_readable:
        monkeypatch.setattr(ai, "plan", {"rest": "nonsense"}, raising=False)
    pid = client.post("/api/chats", json={"text": LAZY, "consent": True}).json()["id"]
    chat = _chat(client, f"/api/projects/{pid}")
    assert chat["plan"] and "Here is the protocol" in chat["messages"][-1]["text"], chat
    assert any(chat["plan"]["elements"].values())


def test_an_answer_that_cannot_be_read_does_not_stop_the_protocol(auto, monkeypatch) -> None:  # noqa: F811
    client, ai, *_ = auto
    monkeypatch.setattr(ai, "generate_json", lambda prompt, schema: "I understand you want a protocol")
    pid = client.post("/api/chats", json={"text": LAZY, "consent": True}).json()["id"]
    chat = _chat(client, f"/api/projects/{pid}")
    assert not chat["error"] and chat["plan"]["elements"]["condition"] == "ad" and chat["plan"]["elements"]["population"] == "caa"


# --- Screening ---


def _item(decision, *met):
    parts = ["Population", "Intervention", "Comparison", "Outcome", "Study design"]
    return ScreeningResultItem(study_id="s", decision=decision, rationale="Because.", evidence_quote="We randomised 320 women", checks=[{"part": p, "met": m, "finding": "f"} for p, m in zip(parts, met)])


@pytest.mark.parametrize("decision,met,expected", [
    ("uncertain", ("yes", "yes", "yes", "unclear", "yes"), "include"),  # 3 of 4 fit and one is open
    ("uncertain", ("yes", "yes", "yes", "unclear", "unclear"), "include"),  # the design is not one of the four parts
    ("uncertain", ("yes", "yes", "unclear", "unclear", "yes"), "uncertain"),
    ("include", ("yes", "yes", "unclear", "unclear", "yes"), "include"),  # neither is a must, and the full text will tell
    ("include", ("unclear", "unclear", "yes", "yes", "yes"), "uncertain"),  # two musts are open
    ("uncertain", ("unclear", "yes", "yes", "yes", "yes"), "uncertain"),  # a must is open and the AI is not sure: its opinion stays
    ("include", ("yes", "yes", "yes", "unclear", "yes"), "include"),
    ("uncertain", ("yes", "yes", "no", "unclear", "yes"), "uncertain"),
    ("include", ("yes", "yes", "no", "yes", "yes"), "uncertain"),
    ("exclude", ("no", "yes", "yes", "unclear", "yes"), "exclude"),
])
def test_one_open_part_is_an_include(decision, met, expected) -> None:
    study = CanonicalStudy(project_id="p", title="T", abstract="We randomised 320 women.")
    settled = settle_proposal(_item(decision, *met), study)
    assert settled.decision.value == expected
    assert ("Check it in the full text" in settled.rationale) == (decision == "uncertain" and expected == "include")


def test_without_an_abstract_nothing_is_included_by_that_rule() -> None:
    assert settle_proposal(_item("uncertain", "yes", "yes", "yes", "unclear"), CanonicalStudy(project_id="p", title="T")).decision.value == "uncertain"


# --- My papers ---


def _papers(web):
    return {p["title"]: p for p in web.get("/api/references").json()["papers"]}


def test_numbers_are_read_from_any_pasted_text() -> None:
    text = "https://doi.org/10.1000/ABC.1. and PMID: 31452104, https://pubmed.ncbi.nlm.nih.gov/12345678/ in 2020; PMC123456"
    dois, pmids = references.read_numbers(text)
    assert [d.lower() for d in dois] == ["10.1000/abc.1"] and pmids == ["31452104", "12345678"]


def test_papers_are_added_by_number(web, monkeypatch) -> None:
    rec = RawRecord(project_id="", run_id="", source_db="pubmed", title="Statins in older adults: a trial", doi="10.1000/st", pmid="31452104", authors=["Doe J"], year=2021, journal="J")
    monkeypatch.setattr(references, "_look_up", lambda dois, pmids: ([rec], ["10.1000/none"]))
    lid = web.post("/api/libraries", json={"action": "create", "name": "Heart"}).json()["id"]
    pid = _project(web)
    first = web.post("/api/references/add", json={"text": "31452104 10.1000/none", "library": lid}).json()
    assert (first["added"], first["already"], first["missing"]) == (1, 0, ["10.1000/none"])
    assert web.post("/api/references/add", json={"text": "31452104", "library": lid}).json()["already"] == 1
    assert web.post("/api/references/add", json={"text": "31452104", "project": pid}).json()["added"] == 1
    assert _papers(web)[rec.title]["in"][0]["project"] == pid
    assert web.post("/api/references/add", json={"text": "nothing"}).status_code == 400


def test_a_correction_shows_in_my_papers_and_the_project_keeps_its_record(web, tmp_path) -> None:
    pid = _project(web)
    _ris(web, f"/api/projects/{pid}/import?source=library&name=a.ris", _paper("Salt reducton in adults with raised blood pressure", "10.1000/salt"))
    paper = web.get("/api/references").json()["papers"][0]
    new = {"title": "Salt reduction in adults", "authors": "Smith, John\nDoe, Jane", "year": "2021", "journal": "Lancet", "doi": "10.1000/salt", "volume": "7", "kind": "article"}
    assert web.post("/api/references/edit", json={"id": paper["id"], "values": new | {"year": "x"}}).status_code == 400
    assert web.post("/api/references/edit", json={"id": paper["id"], "values": new}).status_code == 200
    after = web.get("/api/references").json()["papers"]
    assert len(after) == 1 and (after[0]["title"], after[0]["year"], after[0]["edited"]) == ("Salt reduction in adults", 2021, True)
    text = web.post("/api/references/cite", json={"ids": [paper["id"]], "style": "vancouver"}).json()["text"]
    assert "Lancet" in text and "2021;7" in text and "Doe J" in text
    with Database(tmp_path / "t.db") as db:
        assert db.list_canonical_studies(pid)[0].title.startswith("Salt reducton")
    assert web.post("/api/references/edit", json={"id": paper["id"], "undo": True}).status_code == 200
    assert web.get("/api/references").json()["papers"][0]["title"].startswith("Salt reducton")


def test_duplicates_are_found_and_joined_and_the_trash_gives_back(web) -> None:
    lid = web.post("/api/libraries", json={"action": "create", "name": "Heart"}).json()["id"]
    one, two = "Salt reduction in adults with raised blood pressure", "Salt reduction in adults with raised blood pressures"
    other = "Phase 2 trial of a new drug for heart failure in adults"
    _ris(web, f"/api/libraries/import?library={lid}&name=a.ris", _paper(one, "10.1000/a") + _paper(two, year=2021) + _paper(other) + _paper(other.replace("2", "3")))
    papers = _papers(web)
    groups = web.get("/api/references/duplicates").json()["groups"]
    assert [sorted(g) for g in groups] == [sorted([papers[one]["id"], papers[two]["id"]])]
    web.post("/api/references/paper", json={"ids": [papers[two]["id"]], "tag": "key"})
    joined = web.post("/api/references/merge", json={"ids": groups[0], "keep": papers[one]["id"]})
    assert joined.status_code == 200, joined.text
    after = _papers(web)
    assert after[one]["tags"] == ["key"] and after[two]["trashed"] and not after[one]["trashed"]
    assert web.get("/api/references/duplicates").json()["groups"] == []
    assert web.post("/api/libraries/papers", json={"action": "restore", "ids": [after[two]["id"]]}).status_code == 200
    assert not _papers(web)[two]["trashed"]
    web.post("/api/libraries/papers", json={"action": "trash", "ids": [after[two]["id"]]})
    web.post("/api/libraries/papers", json={"action": "delete", "ids": [after[two]["id"]]})
    assert two not in _papers(web)


def test_searches_are_kept(web) -> None:
    sid = web.post("/api/references/searches", json={"name": "Salt 2020", "look": {"words": "salt", "year": "2020", "tag": ""}}).json()["id"]
    assert web.get("/api/references").json()["searches"] == [{"id": sid, "name": "Salt 2020", "look": {"words": "salt", "year": "2020"}}]
    assert web.post("/api/references/searches", json={"name": "Empty", "look": {}}).status_code == 400
    web.post("/api/references/searches", json={"remove": sid})
    assert web.get("/api/references").json()["searches"] == []


def test_a_paper_without_a_project_has_its_own_pdf(web, tmp_path) -> None:
    lid = web.post("/api/libraries", json={"action": "create", "name": "Heart"}).json()["id"]
    _ris(web, f"/api/libraries/import?library={lid}&name=a.ris", _paper("Salt reduction in adults with raised blood pressure"))
    pid = web.get("/api/references").json()["papers"][0]["id"]
    content = _build_text_pdf_bytes([["Salt reduction in adults"]])
    send = lambda content: web.post(f"/api/references/own-pdf?id={pid}", content=content, headers={"Content-Type": "application/pdf"})  # noqa: E731
    assert send(b"%PDF damaged").status_code == 400 and not list((tmp_path / "pdfs" / "library").iterdir())
    assert send(content).status_code == 200
    pdf = web.get("/api/references").json()["papers"][0]["pdf"]
    assert pdf["project"] == "" and web.get(f"/api/references/own-pdf/{pdf['key']}").content.startswith(b"%PDF")
    web.post("/api/libraries/papers", json={"action": "trash", "ids": [pid]})
    web.post("/api/libraries/papers", json={"action": "delete", "ids": [pid]})
    assert not list((tmp_path / "pdfs" / "library").iterdir())


def test_a_library_inside_another_follows_its_name(web) -> None:
    a = web.post("/api/libraries", json={"action": "create", "name": "Heart"}).json()["id"]
    web.post("/api/libraries", json={"action": "create", "name": "Heart / Trials"})
    web.post("/api/libraries", json={"action": "rename", "id": a, "name": "Cardio"})
    assert sorted(x["name"] for x in web.get("/api/references").json()["libraries"]) == ["Cardio", "Cardio / Trials"]


def test_new_citation_styles() -> None:
    s = CanonicalStudy(project_id="p", title="Salt reduction in adults.", authors=["Smith, John A", "Doe, Jane"], year=2020, journal="J Test", doi="10.1000/x")
    c = Citation(s, NO_DETAILS | {"kind": "article", "volume": "3", "number": "2", "pages": "10-14"})
    assert ama(c) == "Smith JA, Doe J. Salt reduction in adults. J Test. 2020;3(2):10-14. doi:10.1000/x"
    assert harvard(c) == "Smith, J.A. and Doe, J. (2020) ‘Salt reduction in adults’, J Test, 3(2), pp. 10–14. Available at: https://doi.org/10.1000/x."
    assert in_text("apa", [c]) == "(Smith & Doe, 2020)" and in_text("harvard", [c]) == "(Smith and Doe, 2020)" and in_text("ama", [c, c, c]) == "[1-3]"


# --- Full text ---


def _find(monkeypatch, settings, doi, answers, **more):
    """Everything that is asked, and what is found, with these answers of the internet."""
    monkeypatch.setattr(open_access, "_public", lambda url: True)
    monkeypatch.setattr(open_access, "RETRY_AFTER", 0)
    monkeypatch.setattr(open_access, "get_settings", lambda: Settings(_env_file=None, **settings))
    asked = []

    def answer(request):
        asked.append(request)
        reply = next((a for part, a in answers.items() if part in str(request.url)), None)
        return reply or httpx.Response(404)

    client = open_access.OpenAccessClient(httpx.Client(transport=httpx.MockTransport(answer)), **more)
    found = [(client.found.source, client.found.version) for _ in client.pdfs(doi, None)]
    return found, asked, client


PDF = httpx.Response(200, content=b"%PDF-1.7 text")


def test_only_the_services_that_are_on_and_have_a_key_are_asked(monkeypatch) -> None:
    _, asked, client = _find(monkeypatch, {"semanticscholar_enabled": False}, "10.1016/x", {})
    assert {r.url.host for r in asked} == {"www.ebi.ac.uk", "api.openalex.org", "api.crossref.org"}
    keys = {"elsevier_api_key": "E", "wiley_api_key": "W", "core_api_key": "C", "unpaywall_email": "me@example.org"}
    _, asked, client = _find(monkeypatch, keys, "10.1016/x", {})
    hosts = {r.url.host for r in asked}
    assert {"api.elsevier.com", "api.core.ac.uk", "api.unpaywall.org", "api.semanticscholar.org"} <= hosts and "api.wiley.com" not in hosts
    assert [r.url.host for r in asked if "me%40example.org" in str(r.url) or "me@example.org" in str(r.url)] == ["api.unpaywall.org"]


def test_a_key_stays_with_its_service_and_a_first_page_is_not_the_paper(monkeypatch) -> None:
    moved = httpx.Response(302, headers={"location": "https://files.example.org/a.pdf"})
    found, asked, _ = _find(monkeypatch, {"wiley_api_key": "SECRET"}, "10.1002/x", {"api.wiley.com": moved, "files.example.org": PDF})
    assert found == [("Wiley", "")]
    assert [r.url.host for r in asked if "SECRET" in str(dict(r.headers)) + str(r.url)] == ["api.wiley.com"]
    first = httpx.Response(200, headers={"X-ELS-Status": "WARNING - Response limited to first page"}, content=b"%PDF-1.7 page")
    assert _find(monkeypatch, {"elsevier_api_key": "E"}, "10.1016/x", {"api.elsevier.com": first})[0] == []


def test_a_preprint_of_a_published_paper_comes_last_and_only_when_wanted(monkeypatch) -> None:
    works = httpx.Response(200, json={"oa_locations": [{"url_for_pdf": "https://pre.example.org/a", "version": "submittedVersion"}, {"url_for_pdf": "https://pub.example.org/a", "version": "publishedVersion"}]})
    answers = {"api.unpaywall.org": works, "pre.example.org": PDF, "pub.example.org": PDF}
    settings = {"unpaywall_email": "me@example.org"}
    assert _find(monkeypatch, settings, "10.1000/x", answers)[0] == [("Unpaywall", "")]
    assert _find(monkeypatch, settings, "10.1000/x", answers, preprints=True)[0] == [("Unpaywall", ""), ("Unpaywall", "preprint")]
    assert _find(monkeypatch, {}, "10.48550/arXiv.1706.03762", {"arxiv.org": PDF})[0][0] == ("arXiv", "")


def test_the_full_text_goes_to_the_project_or_to_my_papers(web, monkeypatch, tmp_path) -> None:
    pid = _project(web)
    title, loose = "Salt reduction in adults with raised blood pressure", "Statins in older adults who had a stroke before"
    _ris(web, f"/api/projects/{pid}/import?source=library&name=a.ris", _paper(title, "10.1000/a"))
    _ris(web, "/api/libraries/import?name=b.ris", _paper(loose, "10.1000/b") + _paper("A paper that nobody has given a number", ""))

    def pdf(text):
        return _build_text_pdf_bytes([[text, *["More words of the paper, so that its text can be judged."] * 6 * (len(text) > 20)]])

    class Client:
        found = open_access.Link("https://x.org", "Unpaywall", "accepted manuscript")
        asked = ["PubMed Central", "OpenAlex"]

        def __init__(self, **_): ...
        def close(self): ...
        def pdfs(self, doi, pmid):
            yield pdf("Something else entirely about kidneys")
            if doi.endswith("a"):
                yield pdf(title)

    monkeypatch.setattr(references, "OpenAccessClient", Client)
    ids = {t: p["id"] for t, p in _papers(web).items()}
    one = web.post("/api/references/find-pdf", json={"id": ids[title]}).json()
    assert (one["found"], one["source"], one["version"], one["pdf"]["project"]) == (True, "Unpaywall", "accepted manuscript", pid)
    assert web.post("/api/references/find-pdf", json={"id": ids[title]}).status_code == 400  # it has one now
    assert web.post("/api/references/find-pdf", json={"id": ids[loose]}).json() == {"found": False, "why": "No free copy in PubMed Central, OpenAlex."}
    assert "no DOI" in web.post("/api/references/find-pdf", json={"id": ids["A paper that nobody has given a number"]}).json()["why"]

    monkeypatch.setattr(references.Path, "home", lambda: tmp_path)
    (tmp_path / "Downloads").mkdir()
    ask = lambda: web.post("/api/references/take-download", json={"id": ids[loose]}).json()  # noqa: E731
    assert not ask()["found"]
    (tmp_path / "Downloads" / "other.pdf").write_bytes(pdf("Kidneys again and nothing else in here"))
    assert not ask()["found"]
    (tmp_path / "Downloads" / "scan.pdf").write_bytes(pdf("Bill"))  # nothing to read, so it is not guessed
    assert not ask()["found"]
    (tmp_path / "Downloads" / "1-s2.0.pdf").write_bytes(pdf(loose))
    got = ask()
    assert got["found"] and got["file"] == "1-s2.0.pdf" and got["pdf"]["project"] == "" and (tmp_path / "Downloads" / "1-s2.0.pdf").exists()
    pack = web.get(f"/api/references/pdfs?ids={','.join(ids.values())}")
    with zipfile.ZipFile(io.BytesIO(pack.content)) as z:
        assert sorted(z.namelist()) == [f"Smith 2020 - {title}.pdf", f"Smith 2020 - {loose}.pdf"]


def test_full_text_settings(web, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(preferences, "ENV_FILE", tmp_path / ".env")
    save = lambda **c: web.post("/api/settings", json=c)  # noqa: E731
    assert save(library_link="https://proxy.example.edu/login?url=https://doi.org/{doi}").status_code == 200
    for bad in ("http://x.edu/{doi}", "https://x.edu/", "javascript:{doi}", "https://x.edu/{doi} "[:-1] + "\nA=1"):
        assert save(library_link=bad).status_code == 400
    assert save(unpaywall_email="me").status_code == 400 and save(unpaywall_email="me@example.org").status_code == 200
    assert save(wiley_api_key="abc-1", core_enabled=False).status_code == 200
    text = (tmp_path / ".env").read_text()
    assert "UNPAYWALL_EMAIL=me@example.org" in text and "WILEY_API_KEY=abc-1" in text and "abc-1" not in web.get("/api/settings").text
