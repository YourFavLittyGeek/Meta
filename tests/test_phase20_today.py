"""The PDF drop box finds the paper of each file without saving anything, and Today lists what is left."""

from __future__ import annotations

import pytest

from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchRun
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.web import autopilot
from tests.test_phase11_fulltext_dataset import _build_text_pdf_bytes
from tests.test_phase18_autopilot import SEARCH, _done, _pdf, _project, auto  # noqa: F401

PDF = {"content-type": "application/pdf"}
TITLES = {
    "10.1/1": "Prevalence of hypertension among teachers in Cairo",
    "10.1/12": "Prevalence of hypertension among teachers in Cairo and Giza",
    "10.1/3": "Renal denervation for resistant hypertension: first experience",
    "10.1/4": "Renal denervation for resistant hypertension; first experience",
    "10.1/5": "Salt intake and blood pressure in coastal villages",
    "10.1/6": "Hypertension care in primary clinics of upper Egypt",
}


def _paper(*lines: str) -> bytes:
    filler = [f"Filler sentence number {n} so that this page is not taken for a cover page." for n in range(6)]
    return _build_text_pdf_bytes([[*lines, *filler], ["References", TITLES["10.1/6"], "doi 10.1/6"]])


@pytest.fixture
def review(auto):
    client, _, path = auto
    made = client.post("/api/projects", json={"title": "By hand", "framework": "cocopop", "question": "q", "elements": {}, "inclusion": [], "exclusion": [{"text": "Wrong"}]})
    pid = made.json()["id"]
    with Database(path) as db:
        run = db.create_search_run(SearchRun(project_id=pid, source_db="pubmed", method="api", query_string="q", raw_hit_count=6))
        db.insert_raw_records([
            RawRecord(project_id=pid, run_id=run.run_id, source_db="pubmed", title=t, authors=[f"Name{n} A"], year=2000 + 3 * n, abstract="x", doi=d)
            for n, (d, t) in enumerate(TITLES.items())
        ])
        deduplicate_project(db, pid, auto_merge_fuzzy=False)
        ids = {s.doi: s.study_id for s in db.list_canonical_studies(pid)}
    assert len(ids) == 6
    base = f"/api/projects/{pid}"
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    return client, base, ids, rev


def _choose(client, base, rev, ids, decision="include", stage="abstract", **more):
    for i in ids:
        done = client.post(f"{base}/decisions", json={"study_id": i, "stage": stage, "decision": decision, "reviewer_id": rev, **more})
        assert done.status_code == 200, done.text


def _match(client, base, content, name="file.pdf"):
    return client.post(f"{base}/pdfs/match", params={"name": name}, content=content, headers=PDF)


def _todo(client, base):
    return [(i["text"], i["view"]) for i in client.get(f"{base}/today").json()["items"]]


def test_files_find_their_paper_and_nothing_is_saved(review) -> None:
    client, base, ids, rev = review
    _choose(client, base, rev, [i for d, i in ids.items() if d not in ("10.1/5",)])

    def found(content, name="file.pdf"):
        m = _match(client, base, content, name).json()
        return m["status"], m["study_id"]

    # The longer title holds the shorter one, and the DOI 10.1/12 starts with 10.1/1
    assert found(_paper(TITLES["10.1/12"], "doi:10.1/12")) == ("match", ids["10.1/12"])
    assert found(_paper(TITLES["10.1/1"])) == ("match", ids["10.1/1"])
    # A title broken over two lines, with a word divided at the end of a line
    assert found(_paper("Prevalence of hyper-", "tension among teachers in Cairo")) == ("match", ids["10.1/1"])
    # Two papers with the same title: only the DOI can tell them apart
    assert found(_paper(TITLES["10.1/3"]))[0] == "guess"
    assert found(_paper(TITLES["10.1/3"], "https://doi.org/10.1/3")) == ("match", ids["10.1/3"])
    # A paper that only cites one of ours, on its first page or in its references
    assert found(_paper("A comment on something else entirely", "See doi 10.1/1."))[0] == "guess"
    assert found(_paper("Something else entirely about kidneys"))[0] == "none"
    # A scan has no text, so the file name is all there is, and that is only a guess
    assert found(_build_text_pdf_bytes([[""]]), "Hypertension care in primary clinics of up.pdf") == ("guess", ids["10.1/6"])
    assert found(_paper(TITLES["10.1/5"])) == ("not_chosen", None)
    assert not any(p["has_pdf"] for p in client.get(base).json()["papers"])

    assert _match(client, base, b"%PDF-1.4 broken").status_code == 400
    assert _match(client, base, b"").status_code == 400


def test_a_file_is_not_added_twice(review) -> None:
    client, base, ids, rev = review
    _choose(client, base, rev, ids.values())
    content = _paper(TITLES["10.1/6"])
    assert client.post(f"{base}/pdfs", params={"study_id": ids["10.1/6"]}, content=content, headers=PDF).status_code == 200
    assert _match(client, base, content).json()["status"] == "stored"
    assert _match(client, base, _paper(TITLES["10.1/6"], "accepted manuscript")).json()["status"] == "has_pdf"
    _choose(client, base, rev, [ids["10.1/6"]], "exclude", "fulltext", reason="E1")
    assert _match(client, base, _paper(TITLES["10.1/6"], "accepted manuscript")).json()["status"] == "excluded"


def test_today_follows_a_review_by_hand(review) -> None:
    client, base, ids, rev = review
    assert client.post(f"{base}/duplicates", json={}).status_code == 400
    todo = _todo(client, base)
    assert ("Screen 6 abstracts", "screen") in todo
    assert any("may be the same study" in t for t, _ in todo)
    _choose(client, base, rev, [ids["10.1/5"], ids["10.1/6"]])
    _choose(client, base, rev, [i for d, i in ids.items() if d not in ("10.1/5", "10.1/6")], "exclude", reason="E1")

    def left():
        return [t for t in _todo(client, base) if t[1] != "search"]

    assert left() == [("Add 2 PDFs", "pdfs")]
    client.post(f"{base}/pdfs", params={"study_id": ids["10.1/6"]}, content=_pdf(), headers=PDF)
    client.post(f"{base}/retrieval", json={"study_id": ids["10.1/5"], "status": "retrieved"})  # read in print
    assert left() == [("Decide on 2 full texts", "fulltext")]
    _choose(client, base, rev, [ids["10.1/5"], ids["10.1/6"]], stage="fulltext")
    assert left() == [("Choose what to collect from each paper", "extract")]
    client.post(f"{base}/fields", json={"outcome": "HTN", "outcome_type": "proportion"})
    assert left()[0][0] == "Collect the values of 1 paper"


def test_today_follows_automatic_mode(auto, monkeypatch) -> None:
    client, *_ = auto
    base = _project(client)
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    assert _todo(client, base) == [("Check the search and start it", "auto/search")]
    client.post(f"{base}/auto/run", json=SEARCH)
    state = _done(client, base)
    assert _todo(client, base) == [("Check the AI's suggestions for 3 abstracts", "auto/screen")]
    client.post(f"{base}/auto/screening", json={"reviewer_id": rev, "decisions": [{"id": r["id"], "decision": r["ai"]["decision"]} for r in state["records"]]})
    _done(client, base)
    assert _todo(client, base) == [("Add 1 PDF", "auto/papers"), ("Let the AI read 1 paper", "auto/papers")]
    client.post(f"{base}/auto/run", json={"what": "read", "consent": True})
    state = _done(client, base)
    assert ("Check the values of 1 paper", "auto/values") in _todo(client, base)
    missing = next(p for p in state["papers"] if not p["has_pdf"])
    client.post(f"{base}/retrieval", json={"study_id": missing["id"], "status": "not_retrieved", "reason": "none"})
    assert [t for t, _ in _todo(client, base)] == ["Check the values of 1 paper"]


def test_today_while_the_ai_works_or_has_failed(auto) -> None:
    client, ai, path = auto
    base = _project(client)
    with Database(path) as db:
        key = autopilot._key(db, base.rsplit("/", 1)[1])
    import threading

    end = threading.Event()
    job = autopilot.Job("read", "Reading the papers", 1, 4, thread=threading.Thread(target=end.wait, daemon=True))
    autopilot._jobs[key] = job
    job.thread.start()
    now = client.get(f"{base}/today").json()
    assert now["working"] == {"step": "Reading the papers", "done": 1, "total": 4} and now["items"] == []
    end.set()
    job.thread.join()
    job.error = "No internet connection."
    now = client.get(f"{base}/today").json()
    assert now["working"] is None and now["items"][0] == {"text": "No internet connection.", "view": "auto/search", "problem": True}


def test_papers_without_a_search(auto) -> None:
    client, *_ = auto
    pid = client.post("/api/projects", json={"title": "Only PDFs", "framework": "cocopop", "question": "q", "elements": {}, "inclusion": [], "exclusion": []}).json()["id"]
    base = f"/api/projects/{pid}"
    assert _todo(client, base) == [("Start with a search or your PDFs", "search")]
    assert _match(client, base, _pdf()).json()["status"] == "none"
    client.post(f"{base}/pdfs", params={"title": "One"}, content=_pdf(), headers=PDF)
    assert _match(client, base, _pdf()).json() == {"status": "stored", "study_id": None, "title": "One"}
    assert _todo(client, base) == [("Choose what to collect from each paper", "extract")]
    assert client.get("/api/projects/none/today").status_code == 404
