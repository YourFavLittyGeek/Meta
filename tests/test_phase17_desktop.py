"""Settings, plugins and the AI on this computer."""

from __future__ import annotations

import hashlib
import io
import json
import os
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from starlette.testclient import TestClient

from meta_engine.core.config import get_settings
from meta_engine.web import local_ai
from meta_engine.web.server import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    for name in list(os.environ):
        if name.upper().endswith(("_ENABLED", "_API_KEY")) or name.upper().startswith(("LLM_", "OLLAMA_", "ALLOW_CLOUD")):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(local_ai, "_job", local_ai._Job())
    get_settings.cache_clear()
    yield TestClient(create_app(tmp_path / "a.db"), base_url="http://127.0.0.1")
    get_settings.cache_clear()


def plugin(data, name):
    return next(p for p in data["plugins"] if p["id"] == name)


def test_keys_are_saved_but_never_shown(client, tmp_path):
    (tmp_path / ".env").write_text("# mine\nDB_PATH=x.db\nGEMINI_API_KEY=old\n")
    get_settings.cache_clear()
    answer = client.post("/api/settings", json={"gemini_api_key": " AIza-secret_1 ", "llm_provider": "gemini"})
    assert answer.status_code == 200 and answer.json()["ai"]["gemini_key"] is True
    assert "AIza" not in answer.text and "AIza" not in client.get("/api/settings").text
    assert (tmp_path / ".env").read_text().splitlines() == ["# mine", "DB_PATH=x.db", "GEMINI_API_KEY=AIza-secret_1", "LLM_PROVIDER=gemini"]
    assert get_settings().gemini_api_key == "AIza-secret_1"
    if os.name == "posix":
        assert (tmp_path / ".env").stat().st_mode & 0o077 == 0
    assert client.post("/api/settings", json={"gemini_api_key": ""}).json()["ai"]["gemini_key"] is False


@pytest.mark.parametrize("body", [
    {"gemini_api_key": "a\nALLOW_CLOUD_LLM=true"}, {"gemini_api_key": "a b"}, {"allow_cloud_llm": True}, {"ollama_base_url": "http://evil.test"},
    {"pubmed_enabled": "yes"}, {"llm_provider": "other"},
])
def test_only_known_settings_with_safe_values(client, tmp_path, body):
    assert client.post("/api/settings", json=body).status_code == 400
    assert not (tmp_path / ".env").exists()


def test_a_plugin_that_needs_a_key(client):
    data = client.post("/api/settings", json={"scopus_enabled": True}).json()
    assert plugin(data, "scopus")["on"] and not plugin(data, "scopus")["active"]
    data = client.post("/api/settings", json={"scopus_api_key": "k1"}).json()
    assert plugin(data, "scopus")["active"]
    assert plugin(client.post("/api/settings", json={"pubmed_enabled": False}).json(), "pubmed")["active"] is False


def test_a_setting_fixed_outside_the_app_is_reported(client, monkeypatch):
    monkeypatch.setenv("PUBMED_ENABLED", "true")
    assert "PUBMED_ENABLED" in client.post("/api/settings", json={"pubmed_enabled": False}).json()["error"]


class FakeOllama:
    def __init__(self) -> None:
        self.models: list[str] = []
        self.unloaded: list[str] = []
        self.stubborn = False
        self.fail = ""
        self.ranges: list[str | None] = []
        self.file = b""
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, body: bytes, status: int = 200):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/api/tags":
                    return self.reply(json.dumps({"models": [{"name": m} for m in outer.models]}).encode())
                start = self.headers.get("Range")
                outer.ranges.append(start)
                at = int(start.split("=")[1].rstrip("-")) if start else 0
                self.reply(outer.file[at:], 206 if start else 200)

            def do_POST(self):
                model = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"]
                if self.path == "/api/generate":
                    outer.unloaded.append(model)
                    return self.reply(b"{}")
                if outer.fail:
                    return self.reply(json.dumps({"error": outer.fail}).encode())
                outer.models.append(model)
                self.reply(b'{"status":"pulling","digest":"a","total":10,"completed":10}\n{"status":"success"}\n')

            def do_DELETE(self):
                model = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"]
                if not outer.stubborn:
                    outer.models.remove(model)
                self.reply(b"")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def ollama(client, tmp_path):
    fake = FakeOllama()
    (tmp_path / ".env").write_text(f"OLLAMA_BASE_URL={fake.url}\n")
    get_settings.cache_clear()
    yield fake
    fake.server.shutdown()


def finish(client):
    local_ai._job.thread.join(20)
    return client.get("/api/local-ai").json()


def test_an_unfinished_download_is_remembered(client, ollama, monkeypatch, tmp_path):
    ollama.fail = "dial tcp: timeout"
    client.post("/api/local-ai", json={"action": "set_up", "model": "qwen3.5:4b"})
    found = finish(client)
    assert found["job"]["error"] and found["job"]["model"] == found["unfinished"] == "qwen3.5:4b"

    seen: dict = {}

    class Program:
        def __init__(self, *a, env, **k):
            seen.update(env)

        def poll(self):
            return 1

    with monkeypatch.context() as patch:  # after a new start, Ollama must not delete the part that is here
        patch.setattr(local_ai, "_models", lambda: None)
        patch.setattr(local_ai, "_binary", lambda: tmp_path / "ollama")
        patch.setattr(local_ai, "_process", None)
        patch.setattr(local_ai.subprocess, "Popen", Program)
        with pytest.raises(RuntimeError):
            local_ai.start_program(0.1)
    assert seen["OLLAMA_NOPRUNE"] == "1"

    ollama.fail = ""
    client.post("/api/local-ai", json={"action": "set_up", "model": "qwen3.5:4b"})
    assert finish(client)["unfinished"] == "" and not (local_ai.folder() / "unfinished.txt").exists()
    ollama.fail = "pull model manifest: file does not exist"
    client.post("/api/local-ai", json={"action": "set_up", "model": "nosuch:1b"})
    assert "no model with this name" in finish(client)["job"]["error"] and client.get("/api/local-ai").json()["unfinished"] == ""


def test_download_and_use_a_model(client, ollama):
    assert client.get("/api/local-ai").json()["in_use"] is None
    assert client.post("/api/local-ai", json={"action": "set_up", "model": "qwen3.5:4b"}).status_code == 200
    data = finish(client)
    assert data["job"]["error"] == "" and data["in_use"] == "qwen3.5:4b" and data["installed"] == ["qwen3.5:4b"]
    assert get_settings().llm_stays_local and get_settings().ollama_extraction_model == "qwen3.5:4b"


def test_a_failed_download_changes_nothing(client, ollama):
    ollama.fail = "no such model"
    client.post("/api/local-ai", json={"action": "set_up", "model": "qwen3.5:4b"})
    data = finish(client)
    assert "no such model" in data["job"]["error"] and data["in_use"] is None and not data["job"]["running"]


def test_only_listed_models(client, ollama):
    assert client.post("/api/local-ai", json={"action": "set_up", "model": "someone/else"}).status_code == 400
    assert client.post("/api/local-ai", json={"action": "remove", "model": "llama3.1:latest"}).status_code == 400


def test_any_installed_model_can_be_deleted_for_good(client, ollama):
    remove = lambda m: client.post("/api/local-ai", json={"action": "remove", "model": m})  # noqa: E731
    ollama.models = ["medgemma2:26b", "mistral:7b", "own:latest"]
    client.post("/api/local-ai", json={"action": "set_up", "model": "medgemma2:26b"})
    assert finish(client)["in_use"] == "medgemma2:26b"
    data = remove("mistral:7b").json()  # not on Murph's list, and not in use
    assert data["installed"] == ["medgemma2:26b", "own:latest"] and data["in_use"] == "medgemma2:26b"
    data = remove("medgemma2:26b").json()
    assert data["installed"] == ["own:latest"] and data["in_use"] is None
    assert ollama.unloaded == ["mistral:7b", "medgemma2:26b"]
    assert "not on this computer" in remove("medgemma2:26b").json()["error"]


def test_a_model_that_is_still_there_is_not_reported_as_deleted(client, ollama):
    ollama.models, ollama.stubborn = ["medgemma2:26b"], True
    client.post("/api/local-ai", json={"action": "set_up", "model": "medgemma2:26b"})
    finish(client)
    answer = client.post("/api/local-ai", json={"action": "remove", "model": "medgemma2:26b"})
    assert answer.status_code == 400 and "did not confirm" in answer.json()["error"]
    assert client.get("/api/local-ai").json()["in_use"] == "medgemma2:26b"


def test_models_of_another_computer_are_not_deleted(client, ollama, monkeypatch):
    ollama.models = ["qwen3.5:4b"]
    monkeypatch.setattr(local_ai, "_is_local", lambda: False)
    assert "another computer" in client.post("/api/local-ai", json={"action": "remove", "model": "qwen3.5:4b"}).json()["error"]
    assert ollama.models == ["qwen3.5:4b"]


def archive() -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as t:
        info = tarfile.TarInfo("ollama")
        info.size, info.mode = 4, 0o755
        t.addfile(info, io.BytesIO(b"prog"))
    return out.getvalue()


def test_the_program_is_checked_and_a_download_goes_on(client, ollama, tmp_path, monkeypatch):
    ollama.file = archive()
    good = hashlib.sha256(ollama.file).hexdigest()
    monkeypatch.setattr(local_ai, "_URL", f"{ollama.url}/")
    monkeypatch.setattr(local_ai, "_file", lambda: ("p.tgz", len(ollama.file), "0" * 64))
    with pytest.raises(RuntimeError, match="damaged"):
        local_ai._install_program()
    assert not (tmp_path / "local-ai" / "ollama").exists()
    monkeypatch.setattr(local_ai, "_file", lambda: ("p.tgz", len(ollama.file), good))
    (tmp_path / "local-ai" / "p.tgz.part").write_bytes(ollama.file[:20])
    local_ai._install_program()
    assert ollama.ranges == [None, "bytes=20-"]
    assert (tmp_path / "local-ai" / "ollama" / "ollama").read_bytes() == b"prog"
    assert [p.name for p in (tmp_path / "local-ai").iterdir()] == ["ollama"]


def test_the_window_fits_a_small_screen():
    from types import SimpleNamespace as Screen

    from meta_engine.desktop import _fit

    assert _fit([Screen(width=1366, height=768)]) == (1326, 658)
    assert _fit([Screen(width=2560, height=1440)]) == _fit([]) == (1360, 880)


def test_projects_from_before_the_new_name_are_kept(tmp_path, monkeypatch):
    from meta_engine import desktop

    monkeypatch.setattr(desktop.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    new = desktop.data_folder()
    assert new.name == "Murph"
    old = new.with_name("META")
    old.mkdir(parents=True)
    assert desktop.data_folder() == new
    dalil = new.with_name("DALIL")
    dalil.mkdir()
    (dalil / "meta_engine.db").write_bytes(b"x")
    assert desktop.data_folder() == dalil
    (old / "meta_engine.db").write_bytes(b"x")
    assert desktop.data_folder() == old
