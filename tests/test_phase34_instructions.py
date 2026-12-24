"""The AI's instructions are files with a version, and each AI run is stored with the ones it was given."""

from __future__ import annotations

import io
import json

import pytest
from openpyxl import load_workbook

from meta_engine.ai import loader
from meta_engine.core.db import Database
from tests.test_phase18_autopilot import TALK, _chat, auto  # noqa: F401


def test_every_instruction_has_a_version() -> None:
    assert loader.damaged() == [], "An instruction changed. Run: python -m meta_engine.ai.loader"
    assert {p.stem for p in loader._FOLDER.glob("*.md")} == set(loader._lock())


def test_a_changed_instruction_is_noticed(monkeypatch) -> None:
    before = loader.all_versions()
    monkeypatch.setattr(loader, "_read", lambda name: "other words" if name == "screening" else (loader._FOLDER / f"{name}.md").read_text(encoding="utf-8"))
    assert loader.damaged() == ["screening"] and loader.all_versions() == before


def test_what_is_filled_in_is_not_read_as_a_gap() -> None:
    assert "{secret}" in loader.text("subgroups", outcomes="{secret}", paper="{0} {")
    with pytest.raises(KeyError):
        loader.text("subgroups", outcomes="x")


def test_each_run_keeps_its_model_and_instructions(auto, tmp_path) -> None:  # noqa: F811
    client, ai, _ = auto
    ai.talk = TALK
    pid = client.post("/api/chats", json={"text": "Prevalence of htn in Egypt", "consent": True}).json()["id"]
    _chat(client, f"/api/projects/{pid}")
    client.post(f"/api/projects/{pid}/chat", json={"skip": True, "consent": True})
    _chat(client, f"/api/projects/{pid}")
    db = Database(next(tmp_path.glob("**/*.db")))
    made = [e.payload["made_by"] for e in db.list_audit_events(pid, entity_type="plan_chat") if e.action == "replied"]
    assert [[p["name"] for p in m["prompts"]] for m in made] == [["plan_talk"], ["plan_write", "plan_results"]]
    assert all(len(p["sha256"]) == 64 and p["version"] >= 1 for m in made for p in m["prompts"]) and made[0]["model"]
    assert "sk-" not in json.dumps(made) and "key" not in json.dumps(made).lower().replace("monkey", "")
    sheet = load_workbook(io.BytesIO(client.get(f"/api/projects/{pid}/extracted.xlsx").content))["AI"]
    assert [r[0] for r in sheet.iter_rows(min_row=2, values_only=True)] == ["Planning the review", "Planning the review"]
