"""What kind of review it is, what contradicts what, and whether the plan is complete: all decided by rules, not by the AI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from meta_engine.ai import completeness, statements
from meta_engine.core.config import get_settings
from meta_engine.web.intent import find_years, plain_terms, suggest_setup
from meta_engine.web.server import create_app
from tests.ai_eval.run import SCENARIOS, play, score
from tests.test_phase18_autopilot import PLAN, TALK, _chat, auto  # noqa: F401

HELD_BACK = json.loads((Path(__file__).parent / "ai_eval" / "held_back.json").read_text(encoding="utf-8"))


@pytest.fixture
def plain(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    yield TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    get_settings.cache_clear()


def _start(client, text: str) -> str:
    return f"/api/projects/{client.post('/api/chats', json={'text': text, 'consent': True}).json()['id']}"


def test_every_scenario_passes_without_an_ai(plain) -> None:
    failed = {s["id"]: bad for s in SCENARIOS if (bad := [k for k, ok in score(s["want"], play(plain, s["say"], False)).items() if not ok])}
    assert failed == {}


def test_contradictions_in_sentences_the_rules_were_not_written_for() -> None:
    assert [s for s in HELD_BACK["conflict"] if not statements.contradictions(s)] == []
    assert [s for s in HELD_BACK["fine"] if statements.contradictions(s)] == []
    for text in HELD_BACK["conflict"]:  # every choice that is offered settles the matter
        for c in statements.contradictions(text):
            for o in c["options"]:
                assert not [x for x in statements.contradictions(statements.settle(text, o["edits"])) if x["kind"] == c["kind"]], (text, o["label"])


def test_a_contradiction_waits_for_the_person(plain) -> None:
    base = _start(plain, "Effect of metformin on HbA1c in adults with type 2 diabetes. Include only children under 12. Include only randomised trials. Exclude randomised trials.")
    chat = plain.get(f"{base}/chat").json()
    assert chat["questions"][0]["about"] == "conflict" and chat["questions"][0]["options"] == ["Adults", "Children under 12", "Both, as two groups"]
    assert "edits" not in chat["questions"][0] and chat["questions"][0]["words"][1] == "Include only children under 12"
    chat = plain.post(f"{base}/chat", json={"skip": True}).json()
    assert chat["plan"] is None and chat["questions"][0]["about"] == "conflict"  # skipping does not choose
    chat = plain.post(f"{base}/chat", json={"answers": {"conflict": "Children under 12"}}).json()
    assert chat["plan"] is None and "randomised" in chat["questions"][0]["ask"]  # the second one
    chat = plain.post(f"{base}/chat", json={"answers": {"conflict": "Include randomised trials"}}).json()
    plan = chat["plan"]
    assert plan["elements"]["population"] == "children under 12 with type 2 diabetes" and plan["elements"]["outcome"] == "HbA1c"
    assert not any("andomi" in r["text"] for r in plan["exclusion"]) and "Study design: randomised controlled trials" in [r["text"] for r in plan["inclusion"]]
    assert chat["check"]["ready"] is True


def test_own_words_can_settle_it_too(plain) -> None:
    base = _start(plain, "Does exercise reduce falls in older adults? Include only infants.")
    chat = plain.post(f"{base}/chat", json={"answers": {"conflict": "older adults of course"}}).json()
    assert chat["plan"] and "older adults" in chat["plan"]["elements"]["population"]
    base = _start(plain, "Does exercise reduce falls in older adults? Include only infants.")
    chat = plain.post(f"{base}/chat", json={"answers": {"conflict": "infants please"}}).json()
    assert chat["plan"] is None and chat["questions"][0]["about"] == "conflict"  # the question still says older adults


def test_a_contradiction_made_by_hand_stops_the_plan(plain) -> None:
    base = _start(plain, "Effect of vitamin D on falls in adults")
    plan = plain.post(f"{base}/chat", json={"skip": True}).json()["plan"]
    changed = plan | {"inclusion": [*plan["inclusion"], {"text": "Pregnant women"}], "exclusion": [*plan["exclusion"], {"text": "Pregnant women"}]}
    check = plain.post(f"{base}/chat", json={"plan": changed}).json()["check"]
    assert not check["ready"] and check["points"][0]["state"] == "conflict"
    assert "Pregnant women" in plain.post(f"{base}/chat/confirm", json={"name": "D"}).json()["error"]
    late = plan | {"start_year": 2020, "end_year": 2010}
    assert "after the last year" in plain.post(f"{base}/chat/confirm", json={"name": "D", "plan": late}).json()["error"]
    assert plain.post(f"{base}/chat/confirm", json={"name": "D", "plan": plan}).json() == {"view": "search"}


def test_essential_points_are_settled_on_purpose(plain) -> None:
    base = _start(plain, "What is the prevalence of Alzheimer's disease?")
    chat = plain.post(f"{base}/chat", json={"skip": True}).json()
    assert [p["field"] for p in chat["check"]["points"] if p["state"] == "missing"] == ["population"] and not chat["check"]["ready"]
    assert "Still open: population" in plain.post(f"{base}/chat/confirm", json={"name": "D"}).json()["error"]
    chat = plain.post(f"{base}/chat", json={"plan": chat["plan"] | {"open": ["population"]}}).json()
    assert chat["check"]["ready"] and plain.post(f"{base}/chat/confirm", json={"name": "D"}).json() == {"view": "search"}
    asked = _start(plain, "What is the prevalence of Alzheimer's disease?")
    chat = plain.post(f"{asked}/chat", json={"answers": {"population": "Any age"}}).json()  # the same, as an answer
    assert chat["plan"]["open"] == ["population"] and chat["check"]["ready"]


def test_what_dalil_added_is_marked(plain) -> None:
    base = _start(plain, "Effect of yoga on back pain in adults. Exclude pregnant women, dialysis patients.")
    plan = plain.post(f"{base}/chat", json={"skip": True}).json()["plan"]
    rules = {r["text"]: r.get("added", False) for r in plan["exclusion"]}
    assert rules["Pregnant women"] is False and rules["Dialysis patients"] is False and rules["Review, editorial or case report"] is True


@pytest.mark.parametrize(("text", "answer", "design", "pools"), [
    ("Network meta-analysis comparing all SSRIs for depression", "Compare two treatments instead", "intervention", True),
    ("Network meta-analysis comparing all SSRIs for depression", "Plan it without pooling", "network", False),
    ("Dose-response meta-analysis of alcohol and breast cancer", "Compare high with low instead", "association", True),
])
def test_an_unsupported_review_goes_on_as_the_person_chooses(plain, text: str, answer: str, design: str, pools: bool) -> None:
    base = _start(plain, text)
    chat = plain.post(f"{base}/chat", json={"answers": {"design": answer}}).json()
    assert chat["plan"]["design"] == design and chat["check"]["pools"] is pools and bool(chat["check"]["stop"]) is not pools


def test_new_cases_are_not_pooled_with_all_cases(plain) -> None:
    base = _start(plain, "Incidence of surgical site infection after caesarean section in Africa")
    assert plain.get(f"{base}/chat").json()["questions"][0]["about"] == "measure"
    chat = plain.post(f"{base}/chat", json={"answers": {"measure": "Cases per person-years"}}).json()
    assert chat["plan"]["design"] == "incidence_rate" and chat["plan"]["outcomes"] == [] and "Person-years" in [v["name"] for v in chat["plan"]["variables"]]


def test_an_ai_that_mixes_them_is_corrected(auto) -> None:  # noqa: F811
    client, ai, _ = auto
    ai.talk = TALK | {"result": "Alzheimer's disease", "place": ""}
    ai.plan = PLAN | {"condition": ["Alzheimer's disease", "AD"], "rest": PLAN["rest"] | {
        "include_if": ["Reports prevalence or incidence of dementia", "Population-based"], "outcomes": [{"asked": [], "name": "Prevalence", "type": "proportion"}, {"asked": [], "name": "Incidence", "type": "proportion"}]}}
    base = _start(client, "What is the prevalence of Alzheimer's disease?")
    _chat(client, base)
    client.post(f"{base}/chat", json={"skip": True, "consent": True})
    plan = _chat(client, base)["plan"]
    assert [o["name"] for o in plan["outcomes"]] == ["Prevalence"] and plan["elements"]["condition"] == "Alzheimer's disease"
    assert "Reports prevalence of dementia" in [r["text"] for r in plan["inclusion"]] and all(r.get("added") for r in plan["inclusion"])


def test_an_analysis_that_does_not_fit_the_review_needs_a_reason(plain) -> None:
    base = _start(plain, "Network meta-analysis comparing all SSRIs for depression in adults")
    plan = plain.post(f"{base}/chat", json={"skip": True}).json()["plan"]
    assert plain.post(f"{base}/chat/confirm", json={"name": "D", "plan": plan | {"open": ["outcome", "population"]}}).status_code == 200
    assert "network" in plain.get(f"{base}/analysis").json()["stop"]["text"]
    rows = [{"label": f"S{n}", "events_t": 5 + n, "total_t": 50, "events_c": 9 + n, "total_c": 50} for n in range(3)]
    roles = [c["id"] for t in plain.get(f"{base}/analysis").json()["types"] if t["id"] == "binary" for c in t["columns"]][:4]
    body = {"outcome": "Remission", "type": "binary", "measure": "RR", "checked": True, "rows": [dict(zip(["label", *roles], r.values())) for r in rows]}
    assert "why this analysis is right" in plain.post(f"{base}/analysis", json=body).json()["error"]
    done = plain.post(f"{base}/analysis", json=body | {"reason": "Only the trials of sertraline against placebo"}).json()
    assert "sertraline against placebo" in " ".join(plain.get(f"{base}/analysis/{done['id']}").json()["warnings"])


def test_a_text_is_taken_apart() -> None:
    parts = statements.take_apart("Topic: sepsis vs. shock\nInclusion criteria:\n- adults\n- RCTs\n\nBackground: children often get it")
    assert [(p.kind, p.body) for p in parts] == [("question", "sepsis vs. shock"), ("include", "adults"), ("include", "RCTs"), ("other", "children often get it")]
    assert statements.contradictions("Topic: sepsis\nInclusion: adults\nBackground: children often get it") == []
    assert completeness.find_design("Effect of tea on sleep. Exclude umbrella reviews.", "pico") == "intervention"
    assert plain_terms("SGLT2 inhibitors (dapagliflozin, empagliflozin)") == ["SGLT2 inhibitors", "dapagliflozin", "empagliflozin"]
    assert find_years("since 2010 and until 2020") == (2010, 2020)
    assert suggest_setup("Background: SGLT2 lowers risk. Objective: to assess the effect of tea on sleep in adults.")["elements"]["intervention"] == "tea"
