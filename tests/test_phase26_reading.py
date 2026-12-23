"""Reading must never look frozen: small progress answers, and Stop also works while the AI is answering."""

import json
import os
import socket
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel
from starlette.testclient import TestClient

from meta_engine.core.config import Settings
from meta_engine.pipeline import screener
from meta_engine.pipeline.screener import OllamaBackend
from meta_engine.web import autopilot
from meta_engine.web.server import create_app


class _Answer(BaseModel):
    x: str = ""


class _Slow:
    def __init__(self, seconds: float) -> None:
        self.seconds, self.cancelled = seconds, False

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        time.sleep(self.seconds)
        return "{}"

    def cancel(self) -> None:
        self.cancelled = True


def test_stop_does_not_wait_for_the_answer() -> None:
    job = autopilot.Job("read")
    ai = job.watch(_Slow(20))
    threading.Timer(0.3, job.stop.set).start()
    began = time.monotonic()
    with pytest.raises(autopilot.Stopped):
        ai.generate_json("p", _Answer)
    assert time.monotonic() - began < 3 and ai.cancelled


def test_the_bar_moves_inside_one_paper_and_never_back() -> None:
    job = autopilot.Job("read", total=1)
    ai = job.watch(_Slow(0))
    job.open_paper("s1", expected=3)
    shares = []
    for _ in range(6):  # more questions than expected
        ai.generate_json("p", _Answer)
        shares.append(job.view()["share"])
    assert shares == sorted(shares) and 0 < shares[0] < shares[2] and shares[-1] < 1
    assert job.view()["asked"] == 6


def test_an_error_of_the_ai_still_arrives() -> None:
    class Broken:
        def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
            raise ValueError("no such model")

    with pytest.raises(ValueError, match="no such model"):
        autopilot.Job("read").watch(Broken()).generate_json("p", _Answer)


def test_cancel_hangs_up_on_ollama() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        gone = threading.Event()

        def serve() -> None:
            con, _ = server.accept()
            con.settimeout(10)
            while con.recv(65536):  # never answers, and ends when the other side hangs up
                pass
            gone.set()

        threading.Thread(target=serve, daemon=True).start()
        ai = OllamaBackend(Settings(_env_file=None, ollama_base_url=f"http://127.0.0.1:{server.getsockname()[1]}"))
        threading.Timer(0.5, ai.cancel).start()
        with pytest.raises(Exception):
            ai.generate_json("p", _Answer)
        assert gone.wait(5)


def test_the_progress_answer_is_small(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    pid = client.post("/api/projects", json={"title": "T", "framework": "cocopop", "question": "q", "elements": {}, "inclusion": [], "exclusion": []}).json()["id"]
    reply = client.get(f"/api/projects/{pid}/auto/job")
    assert reply.status_code == 200 and reply.json()["running"] is False and len(reply.content) < 400
    assert client.get("/api/projects/nope/auto/job").status_code == 404


def test_the_bar_moves_while_one_answer_is_open() -> None:
    job = autopilot.Job("read", total=1)
    job.open_paper("s1", expected=2)
    job.advance(0.15)
    job.asking = time.monotonic() - 30
    early = job.view()["share"]
    job.asking = time.monotonic() - 6000
    late = job.view()["share"]
    assert 0.15 < early < late < job._after(1)


def test_stop_does_not_wait_for_a_scanned_page() -> None:
    job = autopilot.Job("read")
    threading.Timer(0.3, job.stop.set).start()
    began = time.monotonic()
    with pytest.raises(autopilot.Stopped):
        job.during(lambda: time.sleep(20))
    assert time.monotonic() - began < 3


def test_the_ai_on_this_computer_reads_a_paper_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ollama goes on from the text it knows, but only up to the first difference, and only while the context stays the same."""
    class One(BaseModel):
        age: str

    class Two(BaseModel):
        women: str

    monkeypatch.setattr(screener, "_in_memory", {})
    sent: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "{}"}})

    paper = "A long paper. " * 4000
    with httpx.Client(transport=httpx.MockTransport(answer)) as client:
        ai = screener.OllamaBackend(http_client=client)
        ai.generate_json(paper + "Age?", One)
        ai.generate_json("Only one page. Women?", Two)
        ai.generate_json(paper + "Women?", Two)
    texts = ["".join(m["content"] for m in body["messages"]) for body in sent]
    assert len(os.path.commonprefix([texts[0], texts[2]])) > len(paper)
    assert '"women"' in texts[2]
    assert len({body["options"]["num_ctx"] for body in sent}) == 1
