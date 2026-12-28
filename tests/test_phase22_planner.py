"""Planning as a conversation: a project from the first message, questions, then a plan that follows the framework."""

from __future__ import annotations

from datetime import date

import pytest
from starlette.testclient import TestClient

from meta_engine.connectors.query_builder import build_pubmed_query
from meta_engine.core.config import get_settings
from meta_engine.core.frameworks import FIELDS, FRAMEWORKS, convert
from meta_engine.core.models import PICO
from meta_engine.web import planner
from meta_engine.web.intent import find_design, find_framework, find_time, find_wanted, find_years, is_open, quick_name
from meta_engine.web.server import create_app
from tests.test_phase18_autopilot import PLAN, TALK, _chat, auto  # noqa: F401

THIS = date.today().year
METFORMIN = TALK | {
    "name": "Metformin for fertility in PCOS", "kind": "treatment", "who": "women with PCOS", "what": "metformin", "result": "pregnancy", "place": "Mars", "wanted": ["BMI", "smoking"],
    "questions": [{"about": "comparison", "ask": "placebo", "options": ["Placebo or no treatment", "Clomiphene"]}, {"about": "outcome", "ask": "Which outcome?", "options": ["a", "b"]}],
}
TREATMENT = {
    "population": ["women", "polycystic ovary syndrome", "PCOS"], "intervention": ["metformin"], "comparison": ["placebo", "no treatment"], "outcome": ["pregnancy", "live birth"], "time": ["x"],
    "rest": PLAN["rest"] | {"include_if": ["RCT", "randomised trial", "Reports pregnancy"], "outcomes": [{"asked": [], "name": "pregnancy", "type": "proportion"}]},
}
TEXT = "does metformin help women with PCOS get pregnancy? i need BMI"


def test_every_framework_is_complete() -> None:
    for f in FRAMEWORKS.values():
        fields = [e["field"] for e in f["elements"]]
        assert set(fields) <= set(FIELDS) and set(f["searched"]) <= {*fields, "study_design"}
        assert {q["about"] for q in f["questions"]} <= {*FIELDS, "start_year"}
        plan = {"framework": f["id"], "elements": {n: n for n in FIELDS}, "said": {}}
        assert {p["field"] for p in planner.sentence(plan) if "field" in p} == set(fields)
        empty = planner.sentence({"framework": f["id"], "elements": {}, "said": {}})
        assert "[" not in "".join(p["text"] for p in empty)
        assert PICO(framework=f["id"]).framework_name == f["name"]
        assert set(planner.plan_schema(f["id"]).model_fields) == {n for n in fields if n not in ("time", "study_design", "research_type")} | {"rest"}
    with pytest.raises(ValueError):
        PICO(framework="other")


@pytest.mark.parametrize(("text", "guess", "found"), [
    ("does metformin improve the pregnancy rate in PCOS", "cocopop", "pico"), ("prevalence of hypertension in Egypt", "pico", "cocopop"),
    ("sensitivity and specificity of ultrasound for appendicitis", "pico", "pird"), ("risk factors for stroke", "pico", "peco"),
    ("effect of smoking on lung cancer", "peco", "peco"), ("experiences of nurses in intensive care", "pico", "pico_qual"),
    ("scoping review of telehealth", "pico", "pcc"), ("does CRP predict death in sepsis", "pico", "pfo"), ("vitamin D and depression", "peco", "peco"),
])
def test_the_question_decides_the_framework(text: str, guess: str, found: str) -> None:
    assert find_framework(text, guess) == found


def test_rules_that_read_plain_words() -> None:
    assert find_time("pregnancy within 6 months") == "6 months" and find_time("papers from the last 5 years") == "" and find_time("children at 5 years old") == ""
    assert find_design("only RCTs please") == "randomised controlled trials" and find_design("any study") == ""
    assert find_years("published in the last 10 years") == (THIS - 10, None) and find_years("after 2010") == (2011, None)
    assert find_years("from 2010 to 2020") == (2010, 2020) and find_years("before 2000") == (None, 1999) and find_years("12 papers") == (None, None)
    assert find_wanted("does it work? I need BMI, age and HOMA-IR from each paper") == ["BMI", "age", "HOMA-IR"] and find_wanted("I want to do a review") == []
    assert is_open("Any year") and is_open("At any time") and not is_open("No treatment") and not is_open("Within 6 months")
    assert len(quick_name("does " + "very long words " * 20)) <= 60


def test_switching_keeps_what_was_there() -> None:
    first = dict.fromkeys(FIELDS, "") | {"condition": "htn", "population": "adults"}
    pico = convert(first, "cocopop", "pico")
    assert pico["outcome"] == "htn" and convert(pico, "pico", "cocopop")["condition"] == "htn"
    assert convert(pico | {"intervention": "salt"}, "pico", "peco")["intervention"] == "salt"


def test_the_search_leaves_out_what_abstracts_do_not_name() -> None:
    query = build_pubmed_query(PICO(framework="picot", population="PCOS", intervention="metformin", comparison="placebo", outcome="pregnancy", time="6 months"), include_mesh=False)
    assert "metformin" in query and "placebo" not in query and "6 months" not in query


def test_a_message_makes_a_named_project_then_questions_then_the_plan(auto) -> None:  # noqa: F811
    client, ai, _ = auto
    ai.talk, ai.plan = METFORMIN, TREATMENT
    assert client.post("/api/chats", json={"text": TEXT}).status_code == 400  # nothing is sent before the person agrees
    assert client.get("/api/projects").json() == []
    base = f"/api/projects/{client.post('/api/chats', json={'text': TEXT, 'consent': True}).json()['id']}"
    chat = _chat(client, base)
    assert chat["title"] == "Metformin for fertility in PCOS" == client.get("/api/projects").json()[0]["title"]
    assert chat["framework"] == "pico" and chat["parts"]["population"] == "women with PCOS" and chat["parts"]["context"] == ""  # Mars was never said
    assert [q["about"] for q in chat["questions"]] == ["comparison", "time", "study_design"]
    assert chat["questions"][0]["ask"].endswith("?")  # a single word is no question
    assert chat["questions"][0]["options"] == ["Placebo or no treatment", "Clomiphene", "Any other treatment"]
    assert client.get(base).json()["draft"] is True and client.get(f"{base}/today").json()["items"][0]["text"] == "Finish the plan"

    client.post(f"{base}/chat", json={"consent": True, "answers": {"comparison": "Placebo or no treatment", "time": "Within 6 months", "study_design": "Randomised trials only"}})
    chat = _chat(client, base)
    plan = chat["plan"]
    assert plan["framework"] == "picot" and "PICOT" in chat["messages"][-1]["text"] and plan["elements"]["time"] == "6 months"
    assert "".join(p["text"] for p in chat["sentence"]) == "In women with PCOS, does metformin, compared with placebo or no treatment, affect pregnancy within 6 months?"
    assert plan["elements"]["population"] == "polycystic ovary syndrome, PCOS"  # "women" alone would find every paper about women
    assert [r["text"] for r in plan["inclusion"] if "andomi" in r["text"]] == ["Study design: randomised trials"]
    assert any("randomised trials" in r["text"] for r in plan["inclusion"]) and plan["outcomes"] == [{"name": "Pregnancy", "type": "binary"}]
    names = [v["name"] for v in plan["variables"]]
    assert "BMI" in names and "smoking" not in names  # kept although the AI forgot it, and nothing invented

    # A change by words, a question, and a change by hand
    ai.change = {"reply": "Added.", "edits": [{"action": "add_terms", "part": "Intervention", "terms": ["Glucophage"]}, {"action": "remove_variable", "text": "BMI"}, {"action": "add_terms", "part": "Moon", "terms": ["x"]}]}
    client.post(f"{base}/chat", json={"consent": True, "text": "add glucophage, drop BMI, only the last 10 years"})
    chat = _chat(client, base)
    assert chat["plan"]["elements"]["intervention"] == "metformin, Glucophage" and chat["plan"]["start_year"] == THIS - 10
    assert len(chat["messages"][-1]["changes"]) == 3 and "BMI" not in [v["name"] for v in chat["plan"]["variables"]]
    ai.change = {"reply": "Added.", "edits": [{"action": "add_terms", "part": "Outcome", "terms": ["side effects"]}]}
    client.post(f"{base}/chat", json={"consent": True, "text": "add side effects"})
    chat = _chat(client, base)
    assert chat["plan"]["elements"]["outcome"] == "pregnancy, live birth" and [o["name"] for o in chat["plan"]["outcomes"]] == ["Pregnancy", "Side effects"]
    client.post(f"{base}/chat", json={"consent": True, "text": "Why PICOT?"})
    after = _chat(client, base)
    assert after["plan"] == chat["plan"] and after["messages"][-1]["changes"] == []
    switched = client.post(f"{base}/chat", json={"framework": "peco"}).json()
    assert switched["plan"]["framework"] == "peco" and "linked to" in "".join(p["text"] for p in switched["sentence"])
    client.post(f"{base}/chat", json={"plan": switched["plan"] | {"framework": "pico"}})

    client.post(f"{base}/chat", json={"title": "My review"})
    assert "Enter your name" in client.post(f"{base}/chat/confirm", json={}).json()["error"]
    assert client.post(f"{base}/chat/confirm", json={"name": "Dana"}).json() == {"view": "auto"}
    project = client.get(base).json()
    assert project["title"] == "My review" and project["draft"] is False and project["automatic"] is True and project["framework"] == "PICO"
    protocol = client.get(f"{base}/protocol").json()
    assert protocol["versions"][0]["note"] == "Plan confirmed" and protocol["question"].startswith("In women with PCOS")
    assert client.post(f"{base}/chat", json={"text": "more", "consent": True}).status_code == 400


def test_a_failed_answer_can_be_tried_again_or_done_without_ai(auto) -> None:  # noqa: F811
    client, ai, _ = auto
    ai.fail = [RuntimeError("401 refused")]
    base = f"/api/projects/{client.post('/api/chats', json={'text': 'Prevalence of htn in Egypt', 'consent': True}).json()['id']}"
    chat = _chat(client, base)
    assert chat["stuck"] and "refused the key" in chat["error"] and chat["title"] == "Prevalence of htn in Egypt"
    ai.fail = [RuntimeError("401 refused")]
    client.post(f"{base}/chat", json={"retry": True, "consent": True})
    assert _chat(client, base)["stuck"]
    chat = client.post(f"{base}/chat", json={"retry": True, "by_hand": True}).json()
    assert not chat["stuck"] and chat["framework"] == "cocopop" and chat["questions"]
    assert client.post(f"{base}/chat", json={"remove": True}).json() == {}
    assert client.get("/api/projects").json() == []


def test_greetings_and_people_who_have_the_papers(auto) -> None:  # noqa: F811
    client, ai, _ = auto
    ai.talk = TALK | {"has_topic": False, "result": "", "place": "", "wanted": [], "reply": "Which condition?"}
    base = f"/api/projects/{client.post('/api/chats', json={'text': 'hello', 'consent': True}).json()['id']}"
    chat = _chat(client, base)
    assert chat["messages"][-1]["text"] == "Which condition?" and not chat["questions"] and chat["plan"] is None
    ai.talk = TALK | {"already_has": "papers", "already_has_words": "I have 12 papers", "result": "htn"}
    client.post(f"{base}/chat", json={"text": "I have 12 papers on htn in Egypt", "consent": True})
    client.post(f"{base}/chat", json={"text": "adults", "consent": True}) if _chat(client, base)["questions"] else None
    assert _chat(client, base)["plan"]["goal"] == "extraction"
    assert client.post(f"{base}/chat/confirm", json={"name": "Dana"}).json() == {"view": "extract"}


def test_the_same_conversation_without_an_ai(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    base = f"/api/projects/{client.post('/api/chats', json={'text': 'effect of metformin versus placebo on weight loss in adults. I need age and BMI from each paper'}).json()['id']}"
    chat = client.get(f"{base}/chat").json()
    assert chat["framework"] == "pico" and chat["questions"]
    chat = client.post(f"{base}/chat", json={"answers": {"start_year": "The last 5 years"}}).json()
    assert chat["plan"]["start_year"] == THIS - 5 and [v["name"] for v in chat["plan"]["variables"]] == ["Age", "BMI"]
    assert client.post(f"{base}/chat/confirm", json={"name": "Dana"}).json() == {"view": "search"}
    assert client.get(base).json()["automatic"] is False
    get_settings.cache_clear()


def test_a_test_question_names_the_test_and_the_disease(auto) -> None:  # noqa: F811
    client, ai, _ = auto
    text = "sensitivity of ultrasound for appendicitis in children"
    ai.talk = TALK | {"kind": "test accuracy", "who": "children", "what": "sensitivity of ultrasound", "result": "", "place": "", "wanted": []}
    ai.plan = {"population": ["children"], "intervention": ["ultrasound sensitivity", "ultrasonography"], "comparison": [], "outcome": ["sensitivity", "diagnostic accuracy", "true positive rate"], "rest": PLAN["rest"] | {"variables": [{"asked": "", "name": "Sensitivity", "type": "number", "description": ""}]}}
    base = f"/api/projects/{client.post('/api/chats', json={'text': text, 'consent': True}).json()['id']}"
    assert [q["about"] for q in _chat(client, base)["questions"]] == ["comparison", "start_year"]
    client.post(f"{base}/chat", json={"skip": True, "consent": True})
    chat = _chat(client, base)
    assert chat["plan"]["elements"]["intervention"] == "ultrasound, ultrasonography" and chat["plan"]["elements"]["outcome"] == "appendicitis" and "detect appendicitis" in "".join(p["text"] for p in chat["sentence"])
    # The two depend on each other, so nothing is pooled. The four numbers are collected for a program that can
    assert chat["plan"]["outcomes"] == [] and "cannot pool how accurate a test is" in chat["messages"][-1]["text"]
    assert [v["name"] for v in chat["plan"]["variables"]][:4] == ["True positives", "False positives", "False negatives", "True negatives"]


def test_what_to_collect_is_not_the_topic(auto) -> None:  # noqa: F811
    client, ai, _ = auto
    ai.talk = TALK | {"already_has": "papers", "already_has_words": "I have 12 papers", "who": "stroke rehabilitation", "result": "sample size and barthel index", "place": "", "wanted": ["sample size", "barthel index"]}
    ai.plan = PLAN | {"population": ["stroke"], "rest": PLAN["rest"] | {"outcomes": [{"asked": ["sample size"], "name": "Sample size", "type": "single_mean"}, {"asked": ["barthel index"], "name": "Barthel index", "type": "single_mean"}]}}
    text = "I have 12 papers on stroke rehabilitation, i want sample size and barthel index"
    base = f"/api/projects/{client.post('/api/chats', json={'text': text, 'consent': True}).json()['id']}"
    _chat(client, base)
    client.post(f"{base}/chat", json={"skip": True, "consent": True})
    chat = _chat(client, base)
    assert "".join(p["text"] for p in chat["sentence"]) == "What do my papers report about stroke rehabilitation?"
    assert [o["name"] for o in chat["plan"]["outcomes"]] == ["Barthel index"] and "Sample size" in [v["name"] for v in chat["plan"]["variables"]]
