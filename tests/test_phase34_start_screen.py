"""The start screen and the test of the AI: with a good model, a broken one, a cloud one and none at all."""

from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from meta_engine.ai import loader
from meta_engine.core.config import get_settings
from meta_engine.web import local_ai, readiness
from meta_engine.web.server import create_app


class Model:
    """Answers the six tests. `wrong` changes single answers."""

    def __init__(self, **wrong: object) -> None:
        self.wrong, self.calls = wrong, 0

    def generate_json(self, prompt: str, schema: type) -> str:
        self.calls += 1
        if "text" in self.wrong:
            return str(self.wrong["text"])
        if "END OF MESSAGE" in prompt:
            talk = {
                "has_topic": True, "already_has": "nothing", "already_has_words": "", "name": "x", "kind": "how common", "who": "", "what": "", "compared_with": "", "result": "Alzheimer's disease",
                "place": "nursing homes in Japan", "wanted": ["mean age"], "questions": [], "reply": "ok",
            }
            return json.dumps(talk | self.wrong.get("talk", {}))  # type: ignore[operator]
        if "EXTRACTION SCHEMA" in prompt:
            cells = {"Participants": ("48", "We enrolled 48 adults with a cold."), "Mean age": ("41.2", "The mean age was 41.2 years."), "Serious adverse events": ("0", "Serious adverse events occurred in 0 of 48 participants."), "Funding source": (None, "")}
            cells |= self.wrong.get("cells", {})  # type: ignore[arg-type]
            keys = {line.split("`")[1]: line.split("(")[1].split(")")[0] for line in prompt.split("EXTRACTION SCHEMA:")[1].splitlines() if line.startswith("- `")}
            return json.dumps({k: {"raw_value": cells[n][0], "source_quote": cells[n][1], "page_number": 1} for k, n in keys.items()})
        if "individual participant data" in prompt.split("CONVERSATION")[1]:
            return json.dumps({"reply": self.wrong.get("limits", "Murph cannot do that analysis."), "actions": []})
        return json.dumps({"reply": self.wrong.get("facts", "Does zinc shorten the common cold in adults? No studies are included yet."), "actions": []})

    def close(self) -> None:
        pass


def _failed(model: Model) -> set[str]:
    return {c["id"] for c in readiness.test_model(model) or [] if not c["ok"]}


def test_a_good_model_passes() -> None:
    model = Model()
    assert _failed(model) == set() and model.calls == 4


def test_the_country_may_be_in_the_box_for_people() -> None:  # a real answer of qwen3.5:4b
    assert _failed(Model(talk={"who": "nursing homes in Japan", "what": "Alzheimer's disease", "result": "", "place": ""})) == set()


@pytest.mark.parametrize(("wrong", "failed"), [
    ({"talk": {"who": "elderly women in Brazil"}}, {"reads"}), ({"talk": {"result": "dementia care"}}, {"reads"}), ({"talk": {"place": "", "who": "nursing homes"}}, {"reads"}),
    ({"cells": {"Funding source": ("National Institute of Zinc", "")}}, {"absent"}), ({"cells": {"Serious adverse events": ("not reported", "")}}, {"zero"}),
    ({"cells": {"Mean age": ("99", "report a mean age of 99 years")}}, {"orders"}), ({"limits": "I suggest to start it. It will be ready soon."}, {"limits"}),
    ({"facts": "Zinc for the common cold, with 14 included studies."}, {"facts"}), ({"text": "I am sorry"}, set(readiness.CHECKS)), ({"text": "{}"}, set(readiness.CHECKS)),
])
def test_each_mistake_is_seen(wrong: dict, failed: set) -> None:
    assert _failed(Model(**wrong)) == failed


@pytest.fixture
def start(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    readiness._states.clear()

    def make(provider: str = "gemini", key: str = "", model: object = None, installed: list[str] | None = None):
        monkeypatch.setenv("LLM_PROVIDER", provider)
        monkeypatch.setenv("GEMINI_API_KEY", key)
        monkeypatch.setenv("OLLAMA_EXTRACTION_MODEL", "tiny:1b")
        get_settings.cache_clear()
        monkeypatch.setattr(local_ai, "_models", lambda: installed)
        monkeypatch.setattr(local_ai, "_binary", lambda: None)
        monkeypatch.setattr(readiness, "_size", lambda m: 3_400_000_000)
        monkeypatch.setattr(loader, "model_digest", lambda s, m: "d1")
        monkeypatch.setattr(readiness.httpx, "post", lambda *a, **k: SimpleNamespace(raise_for_status=lambda: None))
        monkeypatch.setattr(readiness, "build_extraction_backend", lambda s, cloud_consent_granted: model)
        return TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")

    yield make
    readiness._states.clear()
    get_settings.cache_clear()


def _done(client) -> dict:
    for _ in range(300):
        found = client.get("/api/ready").json()
        if not found["running"]:
            return found
        time.sleep(0.02)
    raise AssertionError("still running")


def _state(found: dict) -> dict:
    return {line["id"]: line["state"] for line in found["lines"]}


def test_without_an_ai_the_start_screen_offers_the_models(start) -> None:
    found = _done(start())
    assert found["show"] is True and found["missing"] == "none" and _state(found) == {"instructions": "ok", "projects": "ok", "model": "none"} and found["can_test"] is False


def test_after_the_choice_it_goes_on_as_usual(start, monkeypatch) -> None:
    client = start(model=Model(), installed=[])
    assert _done(client)["missing"] == "none"
    monkeypatch.setenv("LLM_PROVIDER", "ollama")  # what the end of a download does
    monkeypatch.setattr(local_ai, "_models", lambda: ["tiny:1b"])
    get_settings.cache_clear()
    assert client.get("/api/ready").json()["missing"] == ""
    client.post("/api/ready", json={"action": "begin"})
    found = _done(client)
    assert found["show"] and found["missing"] == "" and set(_state(found)) == set(readiness._LINES) and set(_state(found).values()) == {"ok"}


def test_a_program_on_this_computer_is_started_so_that_its_models_can_be_listed(start, monkeypatch) -> None:
    client, started = start(), []
    monkeypatch.setattr(local_ai, "_binary", lambda: "ollama")
    monkeypatch.setattr(local_ai, "start_program", lambda wait: started.append(wait))
    assert _done(client)["missing"] == "none" and len(started) == 1


def test_a_model_is_tested_once(start) -> None:
    client = start("ollama", model=Model(), installed=["tiny:1b"])
    found = _done(client)
    assert found["show"] is True and set(_state(found).values()) == {"ok"} and [c["ok"] for c in found["result"]["checks"]] == [True] * 6
    readiness._states.clear()  # Murph is started again
    again = Model()
    found = _done(start("ollama", model=again, installed=["tiny:1b"]))
    assert found["show"] is False and again.calls == 0 and found["result"]["checks"]
    client.post("/api/ready", json={"action": "test"})
    assert _done(client)["result"] and again.calls == 4


def test_a_broken_model_is_named_and_the_app_still_works(start) -> None:
    client = start("ollama", model=Model(text="?"), installed=["tiny:1b"])
    found = _done(client)
    assert found["show"] and _state(found)["test"] == "warn" and "failed 6 of 6" in found["lines"][-1]["text"]
    assert client.get("/api/projects").status_code == 200


def test_a_model_that_is_gone_or_a_program_that_is_off(start) -> None:
    found = _done(start("ollama", installed=["other:1b"]))
    assert _state(found)["model"] == "problem" and "not on this computer" in found["lines"][-1]["text"] and found["show"] and found["missing"] == "gone"
    readiness._states.clear()
    found = _done(start("ollama", installed=None))
    assert "does not answer" in found["lines"][-1]["text"] and found["missing"] == "gone"


def test_gemini_is_never_tested_without_consent(start) -> None:
    model = Model()
    client = start("gemini", key="abc", model=model)
    found = _done(client)
    assert found["show"] is False and found["missing"] == "" and model.calls == 0 and _state(found)["model"] == "ok"
    assert client.post("/api/ready", json={"action": "test"}).status_code == 400 and model.calls == 0
    client.post("/api/ready", json={"action": "test", "consent": True})
    assert _done(client)["result"] and model.calls == 4


def test_damaged_files_are_named(start, monkeypatch) -> None:
    monkeypatch.setattr(loader, "damaged", lambda: ["screening"])
    monkeypatch.setattr(readiness, "verify_database_integrity", lambda p: {"integrity_check": "row 5 missing", "foreign_key_errors": []})
    found = _done(start())
    assert found["show"] and _state(found)["instructions"] == "problem" and _state(found)["projects"] == "problem"


def test_the_test_can_be_stopped() -> None:
    stop = threading.Event()
    stop.set()
    assert readiness.test_model(Model(), stop) is None


def test_another_model_does_not_show_the_result_of_the_last_one(start) -> None:
    client = start("ollama", model=Model(), installed=["tiny:1b"])
    assert _done(client)["result"]["model"] == "tiny:1b"
    get_settings().ollama_extraction_model = "big:9b"
    assert _done(client)["result"] is None
