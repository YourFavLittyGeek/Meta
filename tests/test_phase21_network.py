"""Managed networks: the proxy reaches every part that needs it, never the local AI, and errors say what is blocked."""

from __future__ import annotations

import json
import os
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from meta_engine.core import network
from meta_engine.web import local_ai
from tests.test_phase17_desktop import FakeOllama, client, finish, ollama  # noqa: F401

PROXY = ("http_proxy", "https_proxy", "all_proxy", "no_proxy")


@pytest.fixture
def clean(monkeypatch):
    for name in list(os.environ):
        if name.lower() in PROXY:
            monkeypatch.delenv(name)
    monkeypatch.setattr(network, "_ours", {})
    monkeypatch.setattr(network, "_from_proxy_file", lambda: None)
    monkeypatch.setattr(network, "getproxies", lambda: {})
    yield monkeypatch
    for name in network._NAMES:
        os.environ.pop(name, None)


def test_the_computers_proxy_is_used_and_forgotten_on_another_network(clean) -> None:
    clean.setattr(network, "getproxies", lambda: {"https": "proxy.hospital.test:8080"})
    network.use_system_proxy(now=True)
    assert os.environ["HTTPS_PROXY"] == "http://proxy.hospital.test:8080" and "127.0.0.1" in os.environ["NO_PROXY"]
    clean.setattr(network, "getproxies", lambda: {})
    network.use_system_proxy(now=True)
    assert not any(n in os.environ for n in network._NAMES)
    clean.setattr(network, "_from_proxy_file", lambda: "http://file.test:3128")
    network.use_system_proxy(now=True)
    assert os.environ["HTTPS_PROXY"] == "http://file.test:3128"


def test_a_proxy_set_by_the_person_is_left_alone(clean) -> None:
    clean.setenv("HTTPS_PROXY", "http://mine.test:1")
    clean.setattr(network, "getproxies", lambda: {"https": "http://other.test:2"})
    network.use_system_proxy(now=True)
    assert os.environ["HTTPS_PROXY"] == "http://mine.test:1"


def test_the_local_ai_is_never_reached_through_a_proxy(client, ollama, clean) -> None:  # noqa: F811
    for name in ("HTTP_PROXY", "ALL_PROXY"):
        clean.setenv(name, "http://127.0.0.1:9")  # nothing answers there
    client.post("/api/local-ai", json={"action": "set_up", "model": "mistral:7b"})
    data = finish(client)
    assert data["job"]["error"] == "" and data["in_use"] == "mistral:7b"


def test_the_ai_program_learns_the_proxy(clean, tmp_path) -> None:
    clean.chdir(tmp_path)
    seen = {}

    class Program:
        def poll(self):
            return 1

    clean.setattr(local_ai, "_binary", lambda: tmp_path / "ollama")
    clean.setattr(local_ai, "_models", lambda: None)
    clean.setattr(local_ai, "_process", None)
    clean.setattr(local_ai.subprocess, "Popen", lambda *a, env, **k: seen.update(env) or Program())
    clean.setattr(network, "getproxies", lambda: {"https": "http://proxy.test:8080"})
    network.use_system_proxy(now=True)
    with pytest.raises(RuntimeError, match="could not start"):
        local_ai.start_program()
    assert seen["HTTPS_PROXY"] == "http://proxy.test:8080"


def test_the_proxy_can_be_typed(client, clean, tmp_path) -> None:  # noqa: F811
    from urllib.request import getproxies_environment

    clean.setattr(network, "getproxies", getproxies_environment)
    saved = client.post("/api/settings", json={"proxy_url": "proxy.example.org:8080"})
    assert saved.json()["proxy"] == {"typed": "http://proxy.example.org:8080", "in_use": "proxy.example.org:8080"}
    assert os.environ["HTTPS_PROXY"] == "http://proxy.example.org:8080"
    for bad in ("user:secret@proxy.org:1", "a b", "file:///etc", "x\nLLM_PROVIDER=ollama"):
        assert client.post("/api/settings", json={"proxy_url": bad}).status_code == 400
    assert client.post("/api/settings", json={"proxy_url": ""}).json()["proxy"] == {"typed": "", "in_use": None}


def _wrapped(cause: Exception, kind=httpx.ConnectError):
    try:
        raise kind(str(cause), request=httpx.Request("GET", "https://site.test/x")) from cause
    except httpx.HTTPError as exc:
        return exc


def test_errors_name_the_place_and_the_reason() -> None:
    import socket

    text = network.explain(_wrapped(ssl.SSLCertVerificationError("certificate verify failed")))
    assert text.startswith("This computer does not trust the certificate shown for site.test")
    assert "site.test was not found" in network.explain(_wrapped(socket.gaierror(8, "nodename")))
    assert "did not answer in time" in network.explain(httpx.ConnectTimeout("x", request=httpx.Request("GET", "https://site.test")))
    assert "probably blocks it" in network.explain(_wrapped(ConnectionResetError(54, "reset")))
    assert "sign-in" in network.explain(_wrapped(OSError("407 Proxy Authentication Required"), httpx.ProxyError))
    assert "registry.ollama.ai is blocked" not in local_ai._pull_problem("pull model manifest: file does not exist")
    assert "does not trust the certificate shown for registry.ollama.ai" in local_ai._pull_problem("Get https://registry.ollama.ai: tls: failed to verify certificate: x509: unknown authority")


def test_the_check_sees_a_filters_page_and_a_blocked_model_server(client, clean) -> None:  # noqa: F811
    class Filter(BaseHTTPRequestHandler):
        def log_message(self, *args): ...

        def do_GET(self):
            code, kind, body = 200, "application/json", b"{}"
            if "manifests" in self.path:
                body = json.dumps({"layers": [{"size": 1, "digest": "small"}, {"size": 9, "digest": "big"}]}).encode()
            elif self.path.endswith("/big"):
                code = 403
            elif "filter" in self.path:
                kind, body = "text/html", b"<h1>Blocked by policy</h1>"
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Filter)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    clean.setattr(network, "SERVICES", [("a", "A", f"{base}/fine", "a"), ("b", "B", f"{base}/filter", "b"), ("c", "C", f"{base}/v2/m/manifests/1", "c"), ("d", "D", None, "d")])
    clean.setattr(local_ai, "_URL", f"{base}/")
    found = {s["id"]: s["problem"] for s in client.post("/api/connection", json={}).json()["services"]}
    server.shutdown()
    assert found["a"] == "" and found["d"] == ""
    assert "its own page" in found["b"] and "blocked by this network (answer 403)" in found["c"]


def test_model_names(client, ollama) -> None:  # noqa: F811
    for bad in ("http://evil.test/x", "a/b", "../x", "--help", ""):
        assert client.post("/api/local-ai", json={"action": "set_up", "model": bad}).status_code == 400
