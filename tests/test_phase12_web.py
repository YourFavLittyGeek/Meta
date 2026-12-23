"""The local API behind the browser app."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image
from starlette.testclient import TestClient

from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.core.models import Reviewer, ReviewerRole, ScreeningEvent, ScreeningEventSource, ScreeningVerdict
from meta_engine.pipeline.extractor import find_exact_quote
from meta_engine.pipeline.fulltext import add_standalone_pdf, add_study_pdf
from meta_engine.web.server import STATIC, create_app
from tests.test_phase11_fulltext_dataset import _pdf, _screened
from tests.test_phase9_review_flow import _seed

QUOTE = "Hypertension was present in 12 of 100 adults."


@pytest.fixture
def web(tmp_path: Path):
    db, pid, s, rev = _screened(tmp_path / "t.db")
    fields = {f.name.split(": ")[1]: f.field_id for f in create_outcome_fields(db, pid, "HTN", OutcomeType.PROPORTION)}
    rid = add_study_pdf(db, pid, s["a"], _pdf()).report_id
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    yield client, db, pid, rid, rev, fields, s
    db.close()


def _verify(web, **change):
    client, _, pid, rid, rev, fields, _ = web
    body = {"field_id": fields["Events"], "reviewer_id": rev, "value": "12", "quote": QUOTE, "page": 2, **change}
    return client.post(f"/api/projects/{pid}/papers/{rid}/verify", json=body)


def _field(data, label):
    return next(f for f in data["fields"] if f["label"] == label)


def test_project_and_verification(web) -> None:
    client, db, pid, rid, _, fields, _ = web
    assert client.get("/api/projects").json()[0]["id"] == pid
    project = client.get(f"/api/projects/{pid}").json()
    assert [p["has_pdf"] for p in project["papers"]].count(True) == 1 and len(project["papers"]) == 3
    assert client.get(f"/api/projects/{pid}/papers/{rid}/pdf").content.startswith(b"%PDF")

    # A viewer drops spaces and adds line breaks. The stored quote is the paper's own wording.
    ok = _verify(web, quote="Hypertensionwas present\nin 12 of 100 adults.")
    assert ok.status_code == 200, ok.text
    assert _field(ok.json(), "Events")["status"] == "verified"
    stored = db.get_effective_extraction_value(pid, fields["Events"], report_id=rid)
    assert stored.source_quote == QUOTE and stored.is_human_verified
    assert _verify(web, field_id=fields["Total"], value="not reported", quote="", page=None).status_code == 200
    papers = client.get(f"/api/projects/{pid}").json()["papers"]
    assert next(p for p in papers if p["key"] == rid)["verified"] == 2


@pytest.mark.parametrize(
    "change, text",
    [
        ({"quote": "Hypertension was present in 13 of 100 adults."}, "not on page 2"),
        ({"page": 1}, "This page is a scan"),
        ({"page": 9}, "from 1 to 2"),
        ({"quote": ""}, "Select the sentence"),
        ({"value": " "}, "Enter the value"),
        ({"value": "twelve"}, "expects integer"),
        ({"reviewer_id": "someone"}, "reviewer"),
    ],
)
def test_bad_values_are_refused(web, change, text) -> None:
    response = _verify(web, **change)
    assert response.status_code == 400 and text in response.json()["error"]


def test_proposals_show_what_needs_attention(web) -> None:
    client, db, pid, rid, _, fields, _ = web

    def propose(label, value, quote=QUOTE):
        db.append_extraction_value_version(
            project_id=pid, field_id=fields[label], report_id=rid, raw_value=value, normalized_value=value, source_quote=quote, page_number=2
        )

    propose("Events", "12")
    propose("Total", "120")
    data = client.get(f"/api/projects/{pid}/papers/{rid}").json()
    assert _field(data, "Events")["status"] == "check"
    assert _field(data, "Total")["status"] == "problem" and "120" in _field(data, "Total")["note"]
    _verify(web)
    propose("Events", "14")
    events = _field(client.get(f"/api/projects/{pid}/papers/{rid}").json(), "Events")
    assert (events["value"], events["status"]) == ("12", "verified") and "14" in events["note"]


def test_scanned_page_needs_confirmation(web, tmp_path: Path) -> None:
    client, db, pid, _, rev, fields, _ = web
    Image.new("RGB", (400, 500), "white").save(tmp_path / "scan.pdf")
    rid = add_standalone_pdf(db, pid, "Scan", (tmp_path / "scan.pdf").read_bytes()).report_id
    body = {"field_id": fields["Events"], "reviewer_id": rev, "value": "12", "quote": "12 of 100", "page": 1}
    url = f"/api/projects/{pid}/papers/{rid}/verify"
    assert "scan" in client.post(url, json=body).json()["error"]
    assert client.post(url, json=body | {"read_from_scan": True}).status_code == 200


def test_uploads_fields_and_reviewers(web) -> None:
    client, _, pid, _, _, _, s = web
    pdf = {"content-type": "application/pdf"}
    key = client.post(f"/api/projects/{pid}/pdfs?study_id={s['b']}", content=_pdf(5), headers=pdf).json()["key"]
    client.post(f"/api/projects/{pid}/pdfs?title=Loose", content=_pdf(6), headers=pdf)
    papers = {p["title"]: p for p in client.get(f"/api/projects/{pid}").json()["papers"]}
    assert papers["Loose"]["from_search"] is False
    assert any(p["key"] == key and p["has_pdf"] for p in papers.values())
    assert client.post(f"/api/projects/{pid}/pdfs", content=b"nope", headers=pdf).status_code == 400
    assert client.post(f"/api/projects/{pid}/fields", json={"outcome": "Age", "outcome_type": "single_mean"}).json() == {"created": 3}
    assert client.post(f"/api/projects/{pid}/fields", json={"outcome": "", "outcome_type": "single_mean"}).status_code == 400
    assert client.post(f"/api/projects/{pid}/reviewers", json={"name": "Me"}).json()["name"] == "Me"
    assert client.get("/api/projects/none").status_code == 404
    assert client.get(f"/api/projects/{pid}/papers/none").status_code == 404


def test_cloud_ai_needs_consent(web, monkeypatch) -> None:
    client, _, pid, rid, *_ = web
    seen = []

    def fake(*args, cloud_consent_granted, **kwargs):
        seen.append(cloud_consent_granted)
        raise RuntimeError("offline")

    monkeypatch.setattr("meta_engine.web.server.extract_report_data", fake)
    for body in ({}, {"consent": "yes"}, {"consent": True}):
        response = client.post(f"/api/projects/{pid}/papers/{rid}/propose", json=body)
        assert response.status_code == 400 and "offline" in response.json()["error"]
    assert seen == [False, False, True]


def test_other_websites_are_refused(web) -> None:
    client, _, pid, *_ = web
    url = f"/api/projects/{pid}/reviewers"
    assert client.get("/api/projects", headers={"host": "evil.example"}).status_code == 400
    assert client.post(url, content='{"name":"x"}', headers={"content-type": "text/plain"}).status_code == 403
    assert client.post(url, json={"name": "x"}, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.get("/%2e%2e/server.py").status_code == 404


def test_built_app_is_served(web) -> None:
    client = web[0]
    page = client.get("/")
    assert page.status_code == 200 and "default-src 'self'" in page.headers["content-security-policy"]
    worker = next((STATIC / "assets").glob("pdf.worker*.mjs"))
    assert client.get(f"/assets/{worker.name}").headers["content-type"].startswith("text/javascript")


def test_find_exact_quote() -> None:
    assert find_exact_quote("The e\ufb03cacy was  5 of\n10.", "efficacy was5 of 10") == "e\ufb03cacy was  5 of\n10"
    assert find_exact_quote("5 of 10", "5 of 11") is None
    assert find_exact_quote("5 of 10", " ") is None


def test_fields_keep_the_order_they_were_added(web) -> None:
    client, _, pid, rid, *_ = web
    for n in range(5):
        client.post(f"/api/projects/{pid}/fields", json={"outcome": f"O{n}", "outcome_type": "proportion"})
    labels = [f["label"] for f in client.get(f"/api/projects/{pid}/papers/{rid}").json()["fields"]]
    assert labels == ["Events", "Total"] * 6


def test_screening_and_fulltext_decisions(tmp_path: Path) -> None:
    db, pid, raw, rev = _seed(tmp_path / "s.db")
    client = TestClient(create_app(tmp_path / "s.db"), base_url="http://127.0.0.1:8600")
    base = f"/api/projects/{pid}"

    def stage(name):
        return next(s["info"] for s in client.get(base).json()["stages"] if s["name"] == name)

    def decide(study, decision, stage="abstract", **extra):
        return client.post(f"{base}/decisions", json={"study_id": study, "stage": stage, "decision": decision, "reviewer_id": rev, **extra})

    records = client.get(f"{base}/screening").json()
    assert len(records) == 3 and all(r["decision"] is None and r["ai"] is None for r in records)
    a, b, c = (r["id"] for r in records)
    ai = db.create_reviewer(Reviewer(project_id=pid, display_name="AI", role=ReviewerRole.AI_ASSISTANT, is_ai=True))
    db.append_screening_event(ScreeningEvent(
        project_id=pid, study_id=b, source_type=ScreeningEventSource.AI_PROPOSAL, reviewer_id=ai.reviewer_id, decision=ScreeningVerdict.EXCLUDE, rule_code="E1"
    ))
    proposed = next(r for r in client.get(f"{base}/screening").json() if r["id"] == b)
    assert proposed["decision"] is None and proposed["ai"]["decision"] == "exclude"  # a proposal is not a decision

    assert decide(a, "exclude").json()["decision"] == "exclude"  # no reason needed at this stage
    assert decide(a, "include", note="Changed my mind").json()["note"] == "Changed my mind"
    decide(b, "include")
    assert decide(c, "exclude", reason="E1").json()["reason"] == "E1"
    assert decide(c, "exclude", reason="E9").status_code == 400
    assert decide("none", "include").status_code == 400
    assert stage("Screening") == "3 of 3 records"

    assert {r["id"] for r in client.get(f"{base}/fulltext").json()} == {a, b}
    assert decide(a, "include", "fulltext").status_code == 400  # not retrieved yet
    client.post(f"{base}/pdfs?study_id={a}", content=_pdf(), headers={"content-type": "application/pdf"})
    assert "PRISMA" in decide(a, "exclude", "fulltext").json()["error"]
    assert decide(a, "exclude", "fulltext", reason="E1").json()["decision"] == "exclude"
    assert client.post(f"{base}/retrieval", json={"study_id": b, "status": "not_retrieved"}).status_code == 400
    assert client.post(f"{base}/retrieval", json={"study_id": b, "status": "not_retrieved", "reason": "No access"}).status_code == 200
    assert next(r for r in client.get(f"{base}/fulltext").json() if r["id"] == b)["retrieval_reason"] == "No access"
    assert stage("Full text") == "2 of 2 papers"
    db.close()


def test_the_very_first_requests_can_come_together(tmp_path) -> None:
    """The home page asks for several things at once, also when the database is only just being made."""
    from concurrent.futures import ThreadPoolExecutor

    from starlette.testclient import TestClient

    from meta_engine.web.server import create_app

    for n in range(15):
        app = create_app(tmp_path / f"{n}.db")
        with ThreadPoolExecutor(8) as pool:
            codes = list(pool.map(lambda _: TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False).get("/api/projects").status_code, range(8)))
        assert codes == [200] * 8
