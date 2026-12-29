"""Values read from a figure, trial registers, a search that is run again, and the order of screening."""

from __future__ import annotations

import json
import math
from pathlib import Path

import httpx
import pytest
from starlette.testclient import TestClient

from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.figures import Axis, People, cox, mean_sd, people_from_curve, tidy_curve
from meta_engine.analysis.models import OutcomeType
from meta_engine.connectors.clinicaltrials import ClinicalTrialsClient
from meta_engine.connectors.search_builder import suggest
from meta_engine.core.config import Settings
from meta_engine.core.models import PICO, SourceDB
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.pipeline.likely import order
from meta_engine.web import setup
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase9_review_flow import _seed, _study_of

R = json.loads((Path(__file__).parent / "reference" / "figures_survival.json").read_text())


# --- Figures ---------------------------------------------------------------------------------


def test_axes_and_error_bars() -> None:
    assert Axis(700, 0, 500, 10).read(600) == pytest.approx(5)
    assert Axis(700, 1, 500, 100, log=True).read(600) == pytest.approx(10)
    assert Axis(700, 0, 500, 10).step(600) == pytest.approx(0.05)
    assert mean_sd(5, 5.4, "se", 25) == pytest.approx((5, 2))
    assert mean_sd(10.2, 12.3, "ci", 20)[1] == pytest.approx(4.487041, abs=1e-6)  # as in R, see test_phase36
    assert mean_sd(5, 3, "sd", 1) == (5, 2)
    for bad in ((700, 0, 700.5, 10), (700, 5, 500, 5), (700, 0, 500, math.nan)):
        with pytest.raises(ValueError):
            Axis(*bad)
    with pytest.raises(ValueError):
        Axis(700, 0, 500, 10, log=True)
    with pytest.raises(ValueError):
        mean_sd(5, 5, "sd", 10)


def test_the_cox_model_equals_r() -> None:
    t = R["tie"]
    of = lambda g: People(tuple(x for x, y in zip(t["t"], t["g"]) if y == g), tuple(bool(x) for x, y in zip(t["e"], t["g"]) if y == g))  # noqa: E731
    assert cox(of(1), of(0)) == pytest.approx((t["b"], t["se"]), rel=1e-7)


def test_curves_give_back_the_hazard_ratio() -> None:
    assert len(R["sim"]) == 12
    for trial in R["sim"]:
        for exact in (True, False):
            a, c = (people_from_curve(list(zip(x["t"], x["s"])), list(zip(x["rt"], x["rn"])), x["ev"] if exact else None) for x in (trial["a"], trial["c"]))
            assert len(a.times) == len(c.times) == trial["n"]
            b, se = cox(a, c)
            assert abs(b - trial["b"]) < 0.06 and 0.98 < se / trial["se"] < 1.08
            if exact:
                assert sum(a.events) == pytest.approx(trial["a"]["ev"], rel=0.1)


def test_impossible_curves_are_refused() -> None:
    good = [(1, 0.9), (2, 0.8), (3, 0.7)]
    assert tidy_curve([(3, 0.7), (1, 0.9), (2, 0.91)])[2] == (2.0, 0.9)  # a slip of the hand
    for points, risk, events in (
        ([(1, 0.5), (2, 0.9), (3, 0.4)], [(0, 50)], None), ([(1, 90), (2, 80), (3, 70)], [(0, 50)], None), (good[:2], [(0, 50)], None), (good, [(1, 50)], None),
        (good, [(0, 50), (2, 60)], None), (good, [(0, 50)], 51), (good, [], None),
    ):
        with pytest.raises(ValueError):
            people_from_curve(points, risk, events)
    # Everybody died, and a curve without any drop
    assert sum(people_from_curve([(1, 0.5), (2, 0.2), (3, 0.0)], [(0, 40)]).events) == 40
    with pytest.raises(ValueError, match="at least one event"):
        cox(people_from_curve([(1, 1), (2, 1), (3, 1)], [(0, 40)]), people_from_curve(good, [(0, 40)]))


@pytest.fixture
def paper(tmp_path):
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    client, b = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600"), f"/api/projects/{pid}"
    create_outcome_fields(db, pid, "Pain", OutcomeType.CONTINUOUS)
    create_outcome_fields(db, pid, "Death", OutcomeType.TIME_TO_EVENT)
    study = _study_of(db, pid, raw["a"])
    client.post(f"{b}/decisions", json={"study_id": study, "stage": "abstract", "decision": "include", "reviewer_id": rev})
    text = [["Pain fell in both groups (Figure 1).", "Figure 1. Mean pain with standard errors."], ["No picture on this page."], ["Fig. 2: Survival by group."]]
    client.post(f"{b}/pdfs?study_id={study}", content=_build_text_pdf_bytes(text), headers={"Content-Type": "application/pdf"})
    rid = client.get(f"{b}/fulltext").json()[0]["report"]
    yield client, f"{b}/papers/{rid}", b, db, pid, {f.name: f.field_id for f in db.list_extraction_fields(pid)}, rev
    db.close()


def test_a_bar_is_saved_with_its_figure(paper) -> None:
    client, p, b, db, pid, ids, rev = paper
    body = {"field_id": ids["Pain: SD, treatment"], "reviewer_id": rev, "kind": "bars", "page": 1, "y": [700, "0", 500, "10"], "marks": [600, 592], "bar": "se", "n": "25"}
    shown = client.post(f"{p}/figure", json=body).json()
    assert shown["values"] == [["Mean", "5"], ["SD", "2"]] and shown["quote"] == "Figure 1. Mean pain with standard errors." and shown["step"] == "0.05"
    assert not db.map_effective_extraction_values(pid)
    fields = {f["name"]: f for f in client.post(f"{p}/figure", json=body | {"save": True}).json()["fields"]}
    mean, sd = fields["Pain: Mean, treatment"], fields["Pain: SD, treatment"]
    assert (mean["value"], sd["value"], sd["status"]) == ("5", "2", "verified") and "error bar shows the SE" in sd["note"] and "page 1" in sd["note"]
    assert mean["figure"] == "group" and fields["Pain: N, treatment"]["figure"] is None and fields["Death: Hazard ratio"]["figure"] == "curves"
    # A page without a caption needs a quote of the reader's own, and a wrong N is not accepted
    assert "quote" in client.post(f"{p}/figure", json=body | {"page": 2, "save": True}).json()["error"]
    client.post(f"{p}/verify", json={"field_id": ids["Pain: N, treatment"], "reviewer_id": rev, "value": "30", "quote": "Pain fell in both groups", "page": 1})
    assert "is 30, not 25" in client.post(f"{p}/figure", json=body | {"save": True}).json()["error"]
    for wrong in ({"bar": "x"}, {"n": "2.5"}, {"marks": [600]}, {"marks": [600, 600]}, {"y": [700, "", 500, "10"]}, {"kind": "curves"}, {"kind": "pie"}, {"page": 9}, {"field_id": ids["Pain: N, control"]}):
        assert client.post(f"{p}/figure", json=body | wrong).status_code == 400, wrong


def test_a_box_plot(paper) -> None:
    client, p, _, _, _, ids, rev = paper
    body = {"field_id": ids["Pain: Mean, control"], "reviewer_id": rev, "kind": "box", "page": 1, "y": [700, 0, 500, 10], "marks": [640, 600, 540], "n": "40"}
    same = client.post(f"{p}/convert", json={"field_id": ids["Pain: Mean, control"], "kind": "iqr", "numbers": {"q1": 3, "median": 5, "q3": 8}, "n": 40}).json()
    shown = dict(client.post(f"{p}/figure", json=body).json()["values"])
    assert float(shown["Mean"]) == pytest.approx(float(same["mean"]), rel=1e-3) and float(shown["SD"]) == pytest.approx(float(same["sd"]), rel=1e-3)
    assert client.post(f"{p}/figure", json=body | {"whiskers": True}).status_code == 400


def test_survival_curves_fill_three_values(paper) -> None:
    client, p, b, db, pid, ids, rev = paper
    trial = R["sim"][3]
    arms = [{"points": [[100 + 10 * t, 700 - 400 * s] for t, s in zip(x["t"], x["s"])], "risk": list(zip(x["rt"], x["rn"])), "events": str(x["ev"])} for x in (trial["a"], trial["c"])]
    body = {"field_id": ids["Death: HR 95% CI lower"], "reviewer_id": rev, "kind": "curves", "page": 3, "y": [700, "0", 300, "100"], "x": [100, "0", 460, "36"], "arms": arms}
    shown = client.post(f"{p}/figure", json=body).json()
    hr, low, high = (float(v) for _, v in shown["values"])
    assert hr == pytest.approx(math.exp(trial["b"]), rel=0.06) and low < hr < high and not shown["warning"]
    turned = [a | {"points": [[x, 1000 - y] for x, y in a["points"]]} for a in arms]  # the same curves as the share with the event
    assert client.post(f"{p}/figure", json=body | {"arms": turned, "rises": True}).json()["values"] == shown["values"]
    assert "too narrow" in client.post(f"{p}/figure", json=body | {"arms": [a | {"risk": a["risk"][:1]} for a in arms]}).json()["warning"]
    assert client.post(f"{p}/figure", json=body | {"arms": arms[:1]}).status_code == 400
    fields = {f["name"]: f for f in client.post(f"{p}/figure", json=body | {"save": True}).json()["fields"]}
    assert [fields[f"Death: {n}"]["value"] for n in ("Hazard ratio", "HR 95% CI lower", "HR 95% CI upper")] == [v for _, v in shown["values"]]
    assert "Guyot 2012" in fields["Death: Hazard ratio"]["note"] and fields["Death: Hazard ratio"]["quote"] == "Fig. 2: Survival by group."
    log = [e.payload for e in db.list_audit_events(pid, entity_type="conversion")]
    assert len(log) == 3 and log[0]["arms"][0]["points"] == arms[0]["points"]
    assert client.get(f"{b}/extracted.xlsx").status_code == 200


# --- Trial registers -------------------------------------------------------------------------


def _study(n: int) -> dict:
    return {"hasResults": n == 1, "protocolSection": {
        "identificationModule": {"nctId": f"NCT0000000{n}", "briefTitle": "Short", "officialTitle": f"Drug X for migraine, trial {n}", "secondaryIdInfos": [{"id": "2019-001234-12"}]},
        "statusModule": {"overallStatus": "ACTIVE_NOT_RECRUITING", "studyFirstPostDateStruct": {"date": "2021-05-03"}}, "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Example Institute"}},
        "descriptionModule": {"briefSummary": "Does it help?"}, "conditionsModule": {"conditions": ["Migraine"]}, "designModule": {"studyType": "INTERVENTIONAL", "designInfo": {"allocation": "RANDOMIZED"}, "enrollmentInfo": {"count": 90, "type": "ESTIMATED"}},
        "referencesModule": {"references": [{"pmid": "111", "type": "DERIVED"}, {"pmid": "222", "type": "BACKGROUND"}]},
    }}


def _registry(studies, pages=1):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["query.term"] == "bad":
            return httpx.Response(400, text="Error parsing query")
        at = int(request.url.params.get("pageToken", 0))
        size = -(-len(studies) // pages)
        more = {"nextPageToken": str(at + size)} if at + size < len(studies) else {}
        return httpx.Response(200, json={"totalCount": len(studies), "studies": studies[at : at + size]} | more)
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def project(tmp_path, monkeypatch):
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    pid = client.post("/api/projects", json={"title": "Migraine", "framework": "pico", "elements": {"population": "migraine", "intervention": "drug X"}}).json()["id"]
    now = {"studies": [_study(1), _study(2)]}
    monkeypatch.setitem(setup._CLIENTS, SourceDB.CTGOV, lambda settings: ClinicalTrialsClient(Settings(_env_file=None), _registry(now["studies"], 2)))
    return client, f"/api/projects/{pid}", pid, now, tmp_path


def test_a_register_is_searched_and_counted_as_one(project) -> None:
    client, b, _, now, _ = project
    found = client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "migraine", "limit": 100}).json()
    assert found["records"] == 2 and found["runs"][0]["partial"] is False
    assert {s["id"]: s["online"] for s in found["sources"]}["ictrp"] is False
    record = next(r for r in client.get(f"{b}/screening").json() if r["title"].endswith("trial 1"))
    assert record["trial"] == {"id": "NCT00000001", "url": "https://clinicaltrials.gov/study/NCT00000001", "status": "Active, not recruiting", "results": True}
    assert record["authors"] == ["Example Institute"] and record["year"] == 2021 and "People: 90 (planned)." in record["abstract"] and "Interventional, randomized" in record["abstract"]
    assert "ClinicalTrials.gov (register): n = 2" in client.get(f"{b}/prisma.svg").text
    assert "did not understand" in client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "bad", "limit": 100}).json()["error"]
    assert "Import its results" in client.post(f"{b}/search", json={"source": "ictrp", "query": "migraine", "limit": 100}).json()["error"]


def test_the_search_for_registers_leaves_out_years_and_outcome() -> None:
    pico = PICO(population="adults with migraine, headache", intervention="drug X, xamine", outcome="pain", start_year=2010)
    assert suggest(pico, SourceDB.CTGOV)["query"] == '(migraine OR headache) AND ("drug X" OR xamine)'
    assert suggest(pico, SourceDB.ICTRP)["query"] == 'migraine AND "drug X"'


def test_the_who_export_is_read(project) -> None:
    client, b, pid, _, folder = project
    xml = """<?xml version="1.0" encoding="UTF-8"?><Trials_downloaded_from_ICTRP><Trial><Internal_Number>1</Internal_Number><TrialID>ISRCTN12345678</TrialID><Public_title>Short</Public_title>
    <Scientific_title>Drug X for migraine in adults</Scientific_title><Primary_sponsor>Example Institute</Primary_sponsor><Date_registration>03/05/2019</Date_registration><Source_Register>ISRCTN</Source_Register>
    <web_address>https://www.isrctn.com/ISRCTN12345678</web_address><Recruitment_Status>Recruiting</Recruitment_Status><Condition>Migraine&lt;br&gt;;</Condition><Primary_outcome>Pain at 2 hours;</Primary_outcome><Target_size>80</Target_size></Trial>
    <Trial><TrialID>x</TrialID><Public_title>Bad link</Public_title><web_address>javascript:alert(1)</web_address></Trial></Trials_downloaded_from_ICTRP>"""
    sent = client.post(f"{b}/import?source=ictrp&name=ICTRP-Results.xml", content=xml.encode(), headers={"Content-Type": "application/octet-stream"})
    assert sent.json()["records"] == 2
    good, bad = sorted(client.get(f"{b}/screening").json(), key=lambda r: r["title"], reverse=True)
    assert good["trial"] == {"id": "ISRCTN12345678", "url": "https://www.isrctn.com/ISRCTN12345678", "status": "Recruiting", "results": False} and good["year"] == 2019
    again = xml.replace("ISRCTN12345678</TrialID>", "NCT00000001</TrialID>").encode()
    client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "migraine", "limit": 100})
    both = client.post(f"{b}/import?source=ictrp&name=two.xml", content=again, headers={"Content-Type": "application/octet-stream"}).json()
    assert (both["records"], both["studies"], both["duplicates"]["total"]) == (6, 4, 0)  # the same number is the same trial, another number is another one
    assert good["abstract"] == "Conditions: Migraine.\nMain outcomes: Pain at 2 hours.\nPeople: 80." and bad["trial"]["url"] is None


# --- The search again ------------------------------------------------------------------------


def test_only_new_records_come_in(project) -> None:
    client, b, pid, now, _ = project
    assert "not been searched" in client.post(f"{b}/search/again", json={"source": "clinicaltrials"}).json()["error"]
    client.post(f"{b}/search", json={"source": "clinicaltrials", "query": "migraine", "limit": 100})
    rev = client.post(f"{b}/reviewers", json={"name": "Ana"}).json()["id"]
    for r in client.get(f"{b}/screening").json():
        client.post(f"{b}/decisions", json={"study_id": r["id"], "stage": "abstract", "decision": "exclude", "reviewer_id": rev})
    now["studies"] = [_study(3), _study(1), _study(2)]
    data = client.post(f"{b}/search/again", json={"source": "clinicaltrials"}).json()
    run = data["runs"][0]
    assert data["again"] == ["clinicaltrials"] and (run["found"], run["saved"], run["known"], run["partial"], run["query"]) == (3, 1, 2, False, "migraine")
    assert data["records"] == data["studies"] == 3 and data["duplicates"]["total"] == 0
    assert [r["title"][-1] for r in client.get(f"{b}/screening").json() if r["decision"] is None] == ["3"]
    assert client.post(f"{b}/search/again", json={"source": "clinicaltrials"}).json()["runs"][0]["saved"] == 0
    assert client.get(f"{b}/search-report.docx").status_code == 200 and client.get(f"{b}/draft.docx").status_code == 200


# --- The order of screening ------------------------------------------------------------------


def _papers():
    right = [(f"r{i}", f"Vagus nerve stimulation in epilepsy, part {i}", "Seizure frequency fell with stimulation of the vagus nerve.") for i in range(10)]
    wrong = [(f"w{i}", f"Dietary fibre and the gut, part {i}", "Bowel habits of adults who eat more fibre and vegetables.") for i in range(60)]
    return [p for i in range(60) for p in (wrong[i], *right[i // 6 : i // 6 + 1 if i % 6 == 0 else 0])]


def test_the_most_likely_papers_come_first() -> None:
    papers = _papers()
    first = order(papers, "epilepsy vagus nerve stimulation", [], [])
    assert sorted(first) == sorted(p[0] for p in papers) and all(i[0] == "r" for i in first[:10])
    # The decisions win over a protocol that says nothing useful
    assert all(i[0] == "r" for i in order(papers, "adults", ["r1", "r2"], ["w1", "w2", "w3"])[:10])
    assert order([], "x", [], []) == [] and order([("a", "", ""), ("b", "", "")], "", [], []) == ["a", "b"]


def test_each_of_two_reviewers_gets_an_order_of_their_own(tmp_path) -> None:
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    client, b = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600"), f"/api/projects/{pid}"
    assert client.get(f"{b}/screening/order?reviewer={rev}").json()["learned"] == 0
    ana, kim = (r["id"] for r in client.post(f"{b}/double", json={"on": True, "names": ["Ana", "Kim"]}).json()["reviewers"])
    client.post(f"{b}/decisions", json={"study_id": _study_of(db, pid, raw["a"]), "stage": "abstract", "decision": "include", "reviewer_id": ana})
    assert [client.get(f"{b}/screening/order?reviewer={r}").json()["learned"] for r in (ana, kim)] == [1, 0]
    assert compute_prisma_counts(db, pid).screened == 0
    db.close()


