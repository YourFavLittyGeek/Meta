"""More tools to judge studies, searching through citations, and further measures and plots."""

from __future__ import annotations

import io

import openpyxl
import pytest
from starlette.testclient import TestClient

from meta_engine.analysis.appraisal import TOOLS, TRUST, list_risk_of_bias, suggest_overall
from meta_engine.connectors import openalex
from meta_engine.core.db import Database
from meta_engine.core.models import SearchMethod
from meta_engine.export.prisma import compute_prisma_counts, render_prisma_svg
from meta_engine.web import citation_search
from meta_engine.web.server import create_app

STAR, NONE, TWO = "one star", "no star", "two stars"
LOW, SOME, HIGH = "low", "some concerns", "high"


@pytest.fixture
def web(tmp_path):
    client = TestClient(create_app(tmp_path / "a.db"), base_url="http://127.0.0.1")
    pid = client.post("/api/projects", json={"title": "T", "framework": "pico", "elements": {"population": "adults"}, "inclusion": [], "exclusion": []}).json()["id"]
    base = f"/api/projects/{pid}"
    ris = "".join(f"TY  - JOUR\nTI  - Trial number {i} of a new treatment for migraine\nDO  - 10.1/{i}\nPY  - 2020\nER  - \n" for i in (1, 2))
    client.post(f"{base}/import?source=pubmed&name=a.ris", content=ris.encode(), headers={"Content-Type": "application/octet-stream"})
    me = client.post(f"{base}/reviewers", json={"name": "Me"}).json()["id"]
    with Database(tmp_path / "a.db") as db:
        studies = {s.doi: s.study_id for s in db.list_canonical_studies(pid)}
    return client, base, pid, tmp_path / "a.db", studies, me


def _include(client, base, study, me) -> None:
    assert client.post(f"{base}/decisions", json={"study_id": study, "stage": "abstract", "decision": "include", "reviewer_id": me}).status_code == 200


@pytest.mark.parametrize(("tool", "answers", "overall"), [
    ("robins_e", ["low, except for uncontrolled confounding"] + [LOW] * 6, "low, except for uncontrolled confounding"),
    ("robins_e", [SOME] + [LOW] * 5 + ["very high"], "very high"),
    ("nos_cohort", [STAR] * 4 + [TWO] + [STAR] * 3, LOW), ("nos_cohort", [STAR, STAR, NONE, NONE, STAR, STAR, STAR, NONE], "moderate"),
    ("nos_cohort", [STAR] * 4 + [NONE] + [STAR] * 3, HIGH), ("nos_case-control", [STAR] * 4 + [TWO, STAR, NONE, NONE], HIGH),
    ("amstar2", ["yes"] * 16, "high confidence"), ("amstar2", ["no", "yes", "no"] + ["yes"] * 13, "moderate confidence"),
    ("amstar2", ["yes", "partial yes"] + ["yes"] * 14, "high confidence"),
    ("amstar2", ["yes", "no"] + ["yes"] * 14, "low confidence"), ("amstar2", ["yes", "no", "yes", "no"] + ["yes"] * 12, "critically low confidence"),
    ("inspect_sr", ["no concerns", SOME, "no concerns", "serious concerns"], "serious concerns"),
])
def test_the_rules_of_the_new_tools(tool, answers, overall) -> None:
    assert suggest_overall(tool, answers) == overall


def test_every_answer_can_be_drawn_and_every_rule_ends_in_an_answer_of_the_tool() -> None:
    from meta_engine.analysis.appraisal import RiskOfBias, render_risk_of_bias_svg

    assert sum(len(c) for c in TOOLS["inspect_sr"].checks) == 21
    for tool in TOOLS.values():
        for n in range(3):
            answers = [tool.options(i)[n % len(tool.options(i))] for i in range(len(tool.items))]
            assert suggest_overall(tool.id, answers) in (None, *tool.overall)
            for overall in tool.overall:
                assert tool.name in render_risk_of_bias_svg([("A", RiskOfBias(tool=tool.id, answers=answers, overall=overall))], tool.id)


def test_trust_is_kept_beside_the_risk_of_bias(web) -> None:
    client, base, pid, path, studies, me = web
    study = studies["10.1/1"]
    _include(client, base, study, me)
    view = client.get(f"{base}/risk-of-bias").json()
    assert view["trust"] and "inspect_sr" not in {t["id"] for t in view["tools"]}
    assert client.post(f"{base}/risk-of-bias", json={"id": study, "tool": "rob2", "answers": [LOW] * 5, "overall": LOW, "reviewer_id": me}).status_code == 200
    body = {"id": study, "tool": "inspect_sr", "answers": ["no concerns", SOME, "no concerns", "no concerns"], "overall": SOME, "reviewer_id": me, "signals": {"inspect_sr.2.1": "yes", "bad": "yes"}}
    saved = client.post(f"{base}/risk-of-bias", json=body).json()
    assert saved["kind"] == TRUST and saved["papers"][0]["judgement"]["signals"] == {"inspect_sr.2.1": "yes"}
    assert client.post(f"{base}/risk-of-bias/suggest", json=body).json()["asked"][3][-1] == "inspect_sr.4.11"
    with Database(path) as db:
        assert list_risk_of_bias(db, pid)[study].overall == LOW
        assert list_risk_of_bias(db, pid, kind=TRUST)[study].overall == SOME
    book = openpyxl.load_workbook(io.BytesIO(client.get(f"{base}/risk-of-bias.xlsx").content))
    assert book.sheetnames == ["RoB 2", "INSPECT-SR", "INSPECT-SR checks"]
    assert "Trustworthiness (INSPECT-SR)" in client.get(f"{base}/risk-of-bias/inspect_sr.svg").text


# --- Citations ---------------------------------------------------------------------------------------


WORDS = ("kidneys", "glucose", "walking", "anaesthesia", "hearing", "vaccines", "nursing", "fractures", "dentistry", "sleep")


def _work(n: int, refs=(), title: str | None = "") -> dict:
    return {"id": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.1/{n}", "title": f"{WORDS[n % 10]} {WORDS[n // 10]} in {WORDS[(n + 3) % 10]}" if title == "" else title, "publication_year": 2019, "referenced_works": [f"https://openalex.org/W{r}" for r in refs]}


@pytest.fixture
def works(monkeypatch):
    all_ = {1: _work(1, (2, 30, 31, 32)), 2: _work(2, (30,)), 30: _work(30), 31: _work(31), 32: _work(32, title=None), 40: _work(40, (1,)), 41: _work(41, (1, 2))}
    asked: list[str] = []

    def answer(self, params):
        kind, _, ids = params["filter"].partition(":")
        asked.append(params["filter"])
        ids = ids.split("|")
        if kind == "cites":
            found = [w for w in all_.values() if any(r.rsplit("/", 1)[-1] in ids for r in w["referenced_works"])]
        elif kind == "doi":
            found = [w for w in all_.values() if w["doi"].removeprefix("https://doi.org/") in ids]
        else:
            found = [w for w in all_.values() if w["id"].rsplit("/", 1)[-1] in ids]
        size = params["per-page"]
        at = (params.get("page", 1) - 1) * size
        return {"meta": {"count": len(found)}, "results": found[at : at + size]}

    monkeypatch.setattr(openalex.OpenAlexClient, "_get_with_retry", answer)
    return asked


def test_citations_are_followed_both_ways_and_counted_apart(web, works) -> None:
    client, base, pid, path, studies, me = web
    assert not client.get(f"{base}/search").json()["cite"]
    assert client.get(f"{base}/search/citations").status_code == 400  # no paper passed screening
    for s in studies.values():
        _include(client, base, s, me)
    assert client.get(f"{base}/search").json()["cite"]
    look = client.get(f"{base}/search/citations").json()
    assert (look["papers"], look["known"], look["back"], look["forward"], look["included"]) == (2, 2, 4, 3, False)
    assert client.post(f"{base}/search/citations", json={}).status_code == 400
    done = client.post(f"{base}/search/citations", json={"back": True, "forward": True}).json()
    # 2 is a paper of the project already, so it counts as a duplicate; 32 has no title; paper 1 cites 2 and is found as a citing paper
    assert (done["records"], done["studies"], done["duplicates"]["total"]) == (8, 6, 0)
    assert [r["saved"] for r in done["runs"] if r["citations"]] == [3, 3]
    with Database(path) as db:
        counts = compute_prisma_counts(db, pid)
        assert counts.identified_per_db == {"citation_searching": 6, "pubmed": 2} and counts.reconciles and counts.duplicates_removed == 2
        svg = render_prisma_svg(counts)
        assert "Citation searching: n = 6" in svg and "Databases and files: n = 2" in svg
        assert {r.query_string for r in db.list_search_runs(pid) if r.method == SearchMethod.CITATIONS} == {"Reference lists of 2 screened papers", "Papers that cite 2 screened papers"}
    again = client.post(f"{base}/search/citations", json={"back": True, "forward": True}).json()
    assert again["records"] == 8 and again["studies"] == 6  # nothing is counted twice
    assert client.get(f"{base}/search-report.docx").status_code == 200


def test_too_many_citing_papers_are_cut_and_marked(web, works, monkeypatch) -> None:
    client, base, pid, path, studies, me = web
    monkeypatch.setattr(citation_search, "MOST", 1)
    _include(client, base, studies["10.1/1"], me)
    runs = client.post(f"{base}/search/citations", json={"forward": True}).json()["runs"]
    assert runs[0]["saved"] == 1 and runs[0]["partial"]
