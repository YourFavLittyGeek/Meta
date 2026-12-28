"""The stages open one after the other, and every paper can be found and given its PDF in one table."""

from __future__ import annotations

from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.core.db import Database
from meta_engine.export.prisma import compute_prisma_counts
from tests.test_phase11_fulltext_dataset import _pdf
from tests.test_phase18_autopilot import SEARCH, _done, _project, auto  # noqa: F401
from tests.test_phase20_today import PDF, _choose, review  # noqa: F401
from tests.test_phase24_extraction import library  # noqa: F401

QUOTE = "Hypertension was present in 12 of 100 adults."


def _locked(client, base):
    return {s["name"]: s["locked"] for s in client.get(base).json()["stages"] if s["locked"]}


def _new(client, title="N"):
    return client.post("/api/projects", json={"title": title, "framework": "cocopop", "question": "q", "elements": {}, "inclusion": [], "exclusion": []}).json()["id"]


def test_a_stage_opens_when_the_ones_before_it_are_done(review, auto) -> None:  # noqa: F811
    client, base, ids, rev = review
    pid, (a, b, *rest) = base.rsplit("/", 1)[-1], ids.values()
    later = ["Full text", "Extraction", "Risk of bias", "Analysis", "PRISMA"]
    assert _locked(client, base) == dict.fromkeys(later, "Finish Screening first")
    _choose(client, base, rev, [a, b])
    assert "Full text" in _locked(client, base)  # some abstracts are left
    _choose(client, base, rev, rest, "exclude")
    assert _locked(client, base) == dict.fromkeys(later[1:], "Finish Full text first")

    # A paper that cannot be had must not hold up the rest
    client.post(f"{base}/retrieval", json={"study_id": b, "status": "not_retrieved", "reason": "No access"})
    key = client.post(f"{base}/pdfs?study_id={a}", content=_pdf(), headers=PDF).json()["key"]
    assert "Extraction" in _locked(client, base)
    _choose(client, base, rev, [a], stage="fulltext")
    assert _locked(client, base) == dict.fromkeys(later[2:], "Finish Extraction first")
    with Database(auto[2]) as db:
        fields = create_outcome_fields(db, pid, "HTN", OutcomeType.PROPORTION)
    for f, value in zip(fields, ("12", "100"), strict=True):
        done = client.post(f"{base}/papers/{key}/verify", json={"field_id": f.field_id, "reviewer_id": rev, "value": value, "quote": QUOTE, "page": 2})
        assert done.status_code == 200, done.text
    assert _locked(client, base) == dict.fromkeys(later[3:], "Finish Risk of bias first")
    judged = {"id": a, "tool": "rob2", "answers": ["low"] * 5, "overall": "low", "note": "", "reviewer_id": rev}
    assert client.post(f"{base}/risk-of-bias", json=judged).status_code == 200
    assert _locked(client, base) == {}  # PRISMA does not wait for a meta-analysis

    # New work in an early stage does not hide what is there already
    with Database(auto[2]) as db:
        create_outcome_fields(db, pid, "Stroke", OutcomeType.PROPORTION)
    assert _locked(client, base) == dict.fromkeys(later[3:], "Finish Extraction first")


def test_your_own_papers_need_no_search(auto) -> None:  # noqa: F811
    client = auto[0]
    base = f"/api/projects/{_new(client)}"
    assert set(_locked(client, base).values()) == {"Finish Search first"}
    client.post(f"{base}/pdfs?title=Mine", content=_pdf(), headers=PDF)
    stages = {s["name"]: s for s in client.get(base).json()["stages"]}
    assert [n for n, s in stages.items() if s["unused"]] == ["Search", "Screening", "Full text", "PRISMA"]
    assert stages["Extraction"]["locked"] is None and stages["Analysis"]["locked"] == "Finish Extraction first"


def test_automatic_mode_opens_the_values_once_a_paper_is_read(auto) -> None:  # noqa: F811
    client = auto[0]
    base = _project(client)
    assert _locked(client, base)["Screening"] == "Finish Search first"
    rev = client.get(base).json()["reviewers"][0]["id"]
    client.post(f"{base}/auto/run", json=SEARCH)
    rows = [{"id": r["id"], "decision": r["ai"]["decision"]} for r in _done(client, base)["records"]]
    assert "Full text" in _locked(client, base)
    client.post(f"{base}/auto/screening", json={"reviewer_id": rev, "decisions": rows})
    assert _done(client, base)["step"] == "papers"
    stages = {s["name"]: s for s in client.get(base).json()["stages"]}
    assert stages["Full text"]["info"] == "1 of 2 PDFs" and stages["Full text"]["locked"] is None and stages["Extraction"]["locked"]
    client.post(f"{base}/auto/run", json={"what": "read", "consent": True})
    assert _done(client, base)["step"] == "values"
    assert "Extraction" not in _locked(client, base)


def test_every_paper_is_listed_once_and_can_get_its_pdf(library, monkeypatch) -> None:  # noqa: F811
    client, db, pid, second, _, asked = library
    data = client.get("/api/references").json()
    assert len(data["papers"]) == 3 and not asked
    both = next(p for p in data["papers"] if len(p["in"]) == 2)
    assert both["authors"] == ["Haddad R", "Aziz M"] and both["doi"] == "10.1000/0" and both["pdf"] is None
    client.post(f"/api/projects/{second}/pdfs?title=A trial that only I have", content=_pdf(), headers=PDF)
    mine = next(p for p in client.get("/api/references").json()["papers"] if p["title"] == "A trial that only I have")
    assert mine["in"][0]["verdict"] == "added" and mine["in"][0]["id"] is None and mine["pdf"]["project"] == second


def test_a_pdf_can_be_kept_before_screening_and_changes_no_count(review, auto) -> None:  # noqa: F811
    client, base, ids, rev = review
    pid, (a, b, *_) = base.rsplit("/", 1)[-1], ids.values()
    _choose(client, base, rev, [b], "exclude")
    with Database(auto[2]) as db:
        before = compute_prisma_counts(db, pid)
        reports = len(db.list_reports(pid))
    assert client.post(f"/api/references/pdf?project={pid}&id={a}", content=b"not a pdf", headers=PDF).status_code == 400
    with Database(auto[2]) as db:
        assert len(db.list_reports(pid)) == reports  # nothing is left behind
    for study in (a, b):
        assert client.post(f"/api/references/pdf?project={pid}&id={study}", content=_pdf(), headers=PDF).status_code == 200
    assert client.post(f"/api/references/pdf?project={_new(client)}&id={a}", content=_pdf(), headers=PDF).status_code == 400
    with Database(auto[2]) as db:
        assert compute_prisma_counts(db, pid) == before
    assert client.get(base).json()["papers"] == [] and "Full text" in _locked(client, base)
    assert sum(1 for p in client.get("/api/references").json()["papers"] if p["pdf"]) == 2
    _choose(client, base, rev, [a])  # once it passes screening, the PDF is there
    assert [p["has_pdf"] for p in client.get(base).json()["papers"]] == [True]


def test_today_does_not_point_to_a_locked_stage(review) -> None:  # noqa: F811
    client, base, ids, rev = review
    a, *rest = ids.values()
    _choose(client, base, rev, [a])
    client.post(f"{base}/pdfs?study_id={a}", content=_pdf(), headers=PDF)
    _choose(client, base, rev, [a], stage="fulltext")
    todo = [i["view"] for i in client.get(f"{base}/today").json()["items"]]
    assert "Extraction" in _locked(client, base) and todo == ["search", "screen"]  # the pair of similar titles comes first
    _choose(client, base, rev, rest, "exclude")
    assert client.get(f"{base}/today").json()["items"][-1]["view"] == "extract"
