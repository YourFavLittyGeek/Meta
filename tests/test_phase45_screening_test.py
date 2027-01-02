"""The test of an AI on real reviews. PubMed and the AI are made up here; how Murph screens is not."""

from __future__ import annotations

import json
import re
import threading
import time

import httpx
import pytest

from meta_engine.core.config import get_settings
from meta_engine.web import autopilot, local_ai, screening_test
from tests.test_phase16_appraisal import web  # noqa: F401
from tests.test_phase18_autopilot import whole_paper

REVIEWS = screening_test.data()["reviews"]
RIGHT = {p for r in REVIEWS for p in r["right"]}
ORDER = [p for r in REVIEWS for p in (*r["right"], *r["wrong"])]


def _xml(pmids: list[str]) -> str:
    return "<PubmedArticleSet>" + "".join(
        f"<PubmedArticle><MedlineCitation><PMID>{p}</PMID><Article><ArticleTitle>Paper number {p}</ArticleTitle><Abstract><AbstractText>Made up text {p} for the test.</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle>"
        for p in pmids
    ) + "</PubmedArticleSet>"


class FakeAI:
    """Judges by the number of the paper. `says` maps it to a decision; None gives no answer."""

    is_cloud = False

    def __init__(self, says, gate=None):
        self.says, self.gate, self.prompts, self.model, self.full = says, gate, [], "fake", []

    def generate_json(self, prompt, schema):
        if "TABLES AND FIGURES OF ONE PAPER" in prompt:
            self.full.append(prompt)
            return json.dumps({"answers": []})
        if "FULL-TEXT DOCUMENT" in prompt:  # the invented papers: this AI goes by one word in each
            self.full.append(prompt)
            bad = re.search(r"enrolled 88 children|cohort study we|Wistar|Fish oil|narrative review|9 \(6 to 12\)", prompt)
            if schema.__name__ == "_Second":
                return json.dumps({"reason": "", "verdict": "exclude"})
            if schema.__name__ == "_Answers":
                quote = re.search(r"Methods\. ([^.]+)\.|(This narrative[^.]+)\.", prompt)
                said = quote[1] or quote[2]
                return json.dumps({"answers": [{"question": str(n), "answer": "does not fit" if bad and n == 1 else "fits", "quote": said, "page": 2} for n in range(1, 7)]})
            return whole_paper(prompt, schema, "exclude" if bad else "include")
        self.prompts.append(prompt)
        if self.gate:
            self.gate(len(self.prompts))
        if schema.__name__ == "SecondReadingBatch":
            return json.dumps({"readings": [{"study_id": sid, "reason": "", "verdict": "exclude"} for sid in re.findall(r"### STUDY_ID: (\w+)", prompt)]})
        out = []
        for sid, pmid in re.findall(r"### STUDY_ID: (\w+)\nTitle: Paper number (\d+)", prompt):
            decision = self.says(pmid)
            if decision:
                out.append({"study_id": sid, "checks": [{"part": "Population", "met": "no", "finding": "Other people."}] if decision == "exclude" else [], "decision": decision, "evidence_quote": f"Paper number {pmid}", "rationale": f"Because of {pmid}.", "rule_code": "E1" if decision == "exclude" else None})
        return json.dumps({"decisions": out})

    def close(self):
        pass


@pytest.fixture
def bench(web, monkeypatch, tmp_path):  # noqa: F811
    """Set `bench.ai`, then `bench.go()`."""
    class Bench:
        pass

    b = Bench()
    web = web[0]
    b.web, b.missing, b.asked, b.fail = web, set(), [], None

    def efetch(self, pmids, **_):
        from meta_engine.connectors.pubmed import parse_efetch_xml

        b.asked.append(list(pmids))
        if b.fail:
            raise b.fail
        return parse_efetch_xml(_xml([p for p in pmids if p not in b.missing]), run_id="", project_id="")

    monkeypatch.setattr(screening_test.PubMedClient, "efetch", efetch)
    monkeypatch.setattr(local_ai, "_models", lambda: ["one:4b", "two:9b", "nomic-embed-text:latest"])
    monkeypatch.setattr(screening_test, "build_screening_backend", lambda settings, **_: b.ai)
    monkeypatch.setattr(screening_test, "build_extraction_backend", lambda settings, **_: b.ai)
    monkeypatch.setattr(screening_test.prompts, "model_digest", lambda settings, model: f"files of {model}")
    monkeypatch.setattr(screening_test, "_states", {})

    def state(wait=True):
        for _ in range(600):
            now = web.get("/api/screening-test").json()
            if not (wait and now["running"]):
                return now
            time.sleep(0.05)
        raise AssertionError("it did not end")

    b.state = state
    b.post = lambda action, model="one:4b", **more: web.post("/api/screening-test", json={"action": action, "model": model, **more})
    b.go = lambda model="one:4b": (b.post("start", model), state())[1]
    return b


def _files(bench):
    from pathlib import Path

    folder = next(iter(screening_test._states))
    return sorted(p.name for p in Path(folder).parent.glob("screening-test*"))


def test_the_papers_of_the_test():
    assert screening_test.total() == len(set(ORDER)) == 120
    for r in REVIEWS:
        assert not set(r["right"]) & set(r["wrong"]) and r["pmid"] not in (*r["right"], *r["wrong"])
        assert len(r["right"]) >= 15 and len(r["wrong"]) == 20 and r["include"] and r["exclude"]


def test_a_perfect_ai_and_one_that_excludes_everything(bench):
    bench.ai = FakeAI(lambda p: "include" if p in RIGHT else "exclude")
    row = bench.go()["results"][0]
    assert (row["found"], row["right"], row["set_aside"], row["wrong"], row["none"], row["lost"]) == (60, 60, 60, 60, 0, [])
    f = row["fulltext"]
    assert (f["good"], f["kept"], f["included"], f["bad"], f["set_aside"], f["wrongly_included"]) == (7, 7, 7, 6, 6, 0)
    assert not any(p["name"] in text for p in screening_test.full()["papers"] for text in bench.ai.full)  # the trap is not given away
    assert row["interval"][0] == pytest.approx(0.9398, abs=1e-3) and row["interval"][1] == 1
    assert [n for n in _files(bench)] == ["screening-test.json"]  # the file it worked in is gone

    bench.ai = FakeAI(lambda p: "exclude")
    rows = bench.go("two:9b")["results"]
    assert [r["id"] for r in rows] == ["one:4b", "two:9b"]  # the one that finds more comes first
    assert rows[1]["found"] == 0 and len(rows[1]["lost"]) == 60 and rows[1]["lost"][0]["why"][0].startswith("Because of")


def test_not_sure_counts_as_found_and_no_answer_does_not(bench):
    silent, unsure = set(REVIEWS[0]["right"][:3]), set(REVIEWS[1]["right"][:4])
    bench.ai = FakeAI(lambda p: None if p in silent else "uncertain" if p in unsure else "include")
    row = bench.go()["results"][0]
    assert (row["found"], row["unsure"], row["none"], row["set_aside"]) == (57, 4, 3, 0)
    assert [r["none"] for r in row["reviews"]] == [3, 0, 0]


def test_it_asks_as_dalil_screens_and_gives_nothing_away(bench):
    bench.ai = FakeAI(lambda p: "include")
    bench.go()
    first = bench.ai.prompts[0]
    assert "PRISMA 2020 Title & Abstract screening" in first and REVIEWS[0]["pico"]["population"] in first and "[E1] " + REVIEWS[0]["exclude"][0] in first
    for text in bench.ai.prompts:
        assert not any(r["doi"] in text or r["cite"].split(" and ")[0] in text for r in REVIEWS)
    sets = [set(re.findall(r"Paper number (\d+)", p)) for p in bench.ai.prompts]
    assert sum(1 for s in sets if s & RIGHT and s - RIGHT) >= len(sets) - 2  # right and wrong papers come mixed


def test_stop_and_go_on(bench, monkeypatch):
    reached, release = threading.Event(), threading.Event()

    def gate(n):
        if n == 3:
            reached.set()
            release.wait(10)

    bench.ai = FakeAI(lambda p: "include", gate)
    bench.post("start")
    assert reached.wait(10)
    assert bench.post("start").status_code == 400  # only one at a time
    bench.post("stop")
    release.set()
    now = bench.state()
    before = now["started"]["one:4b"]
    assert 0 < before < 120 and not now["results"] and not now["error"]
    assert len([n for n in _files(bench) if n.endswith(".db")]) == 1
    with monkeypatch.context() as newer:  # a stopped test with other instructions is not offered
        newer.setattr(screening_test, "_rules", lambda: "changed")
        assert bench.state()["started"] == {}
    first = {p for text in bench.ai.prompts[:2] for p in re.findall(r"Paper number (\d+)", text)}

    bench.ai = FakeAI(lambda p: "include")
    now = bench.go()
    again = [p for text in bench.ai.prompts for p in re.findall(r"Paper number (\d+)", text)]
    assert not first & set(again) and len(again) == 120 - before and len(bench.asked) == 1  # nothing twice
    assert now["results"][0]["found"] == 60 and now["started"] == {}


def test_a_stopped_test_with_older_instructions_starts_again(bench, monkeypatch):
    def gate(n):
        if n == 2:
            bench.post("stop")

    bench.ai = FakeAI(lambda p: "include", gate)
    bench.post("start")
    assert bench.state()["started"]
    monkeypatch.setattr(screening_test, "_rules", lambda: "changed")
    bench.ai = FakeAI(lambda p: "include")
    assert bench.go()["results"][0]["right"] == 60
    assert len({p for text in bench.ai.prompts for p in re.findall(r"Paper number (\d+)", text)}) == 120
    assert _files(bench) == ["screening-test.json"]


def test_your_own_work_goes_first(bench, monkeypatch):
    busy = threading.Event()

    class Working:
        running = property(lambda self: not busy.is_set())

    monkeypatch.setattr(autopilot, "_jobs", {("a", "b"): Working()})
    bench.ai = FakeAI(lambda p: "include")
    bench.post("start")
    for _ in range(100):
        if bench.state(wait=False)["waiting"]:
            break
        time.sleep(0.05)
    assert bench.state(wait=False)["waiting"] and not bench.ai.prompts
    busy.set()
    assert bench.state()["results"][0]["found"] == 60


def test_what_can_go_wrong_is_said(bench, monkeypatch):
    bench.ai = FakeAI(lambda p: "include")
    assert "not on this computer" in bench.post("start", "three:1b").json()["error"]
    assert "Gemini" in bench.post("start", "gemini").json()["error"]
    assert bench.post("fly").status_code == 400
    bench.fail = httpx.ConnectError("no network")
    assert "could not be fetched from PubMed" in bench.go()["error"]
    bench.fail, bench.missing = None, set(ORDER[:10])
    now = bench.go()
    assert "did not return all papers" in now["error"] and not now["results"]
    bench.missing = set(ORDER[:2])
    assert bench.go()["results"][0]["right"] == 58  # two fewer do not stop it, and are not counted
    monkeypatch.setattr(local_ai, "_models", lambda: None)
    assert "not running" in bench.post("start").json()["error"]


def test_nothing_is_sent_out_without_consent(bench, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "made-up")
    get_settings.cache_clear()
    bench.ai = FakeAI(lambda p: "include")
    assert bench.state()["gemini"]
    assert "Agree" in bench.post("start", "gemini").json()["error"] and not bench.ai.prompts
    bench.post("start", "gemini", consent=True)
    assert bench.state()["results"][0]["id"] == "gemini"
    get_settings.cache_clear()


def test_older_instructions_are_marked_and_your_projects_stay_out_of_it(bench, monkeypatch):
    bench.ai = FakeAI(lambda p: "include")
    before = bench.web.get("/api/projects").json()
    bench.go()
    assert bench.web.get("/api/projects").json() == before
    monkeypatch.setattr(screening_test, "_rules", lambda: "changed")
    assert bench.state()["results"][0]["old"]


def test_interval():
    assert screening_test.interval(0, 0) == [0.0, 1.0]
    low, high = screening_test.interval(54, 60)  # R: prop.test(54, 60, correct = FALSE)
    assert (round(low, 4), round(high, 4)) == (0.7985, 0.9534)
