"""Downloads and runs an AI model on this computer with Ollama, so that nothing has to be sent out or installed by hand."""

from __future__ import annotations

import atexit
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from starlette.requests import Request

from meta_engine.core import network
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.web import model_rank
from meta_engine.web.preferences import write_env

# Pinned with the checksums published for this release, so a changed file is refused
VERSION = "0.40.25"
_URL = f"https://github.com/ollama/ollama/releases/download/v{VERSION}/"
_FILES = {
    ("darwin", "any"): ("ollama-darwin.tgz", 195_338_844, "156f23311c9c6fe4c103f9f8dcbb9333856993d670991ab77205cfe23eadd988"),
    ("win32", "amd64"): ("ollama-windows-amd64.zip", 1_808_745_969, "200af8fb0c11526e1f35fff6302edd18908e571da77d30a228eeed49a73b0ec1"),
    ("win32", "arm64"): ("ollama-windows-arm64.zip", 466_513_638, "52b7b14809a96b14f982600a73dac4d23b9d53bdda49ead6018ea0fdb8570d3a"),
}
MODELS = [
    {"id": "qwen3.5:4b", "name": "Qwen 3.5, small", "bytes": 3_400_000_000, "memory": 8},
    {"id": "qwen3.5:9b", "name": "Qwen 3.5, better answers, slower", "bytes": 6_600_000_000, "memory": 16},
    {"id": "gemma4:e4b", "name": "Gemma 4 from Google, small", "bytes": 6_600_000_000, "memory": 16},
    # Trained for 4 bits, so little is lost. The large one writes faster than the medium one: it uses a part of itself for each word
    {"id": "gemma4:12b-it-qat", "name": "Gemma 4 from Google, medium", "bytes": 7_150_000_000, "memory": 24},
    {"id": "gemma4:26b-a4b-it-qat", "name": "Gemma 4 from Google, large", "bytes": 15_630_000_000, "memory": 32},
    {"id": "gemma4:31b-it-qat", "name": "Gemma 4 from Google, largest, slower", "bytes": 18_850_000_000, "memory": 36},
    {"id": "qwen3.8:27b", "name": "Qwen 3.8, large, slower", "bytes": 17_740_000_000, "memory": 36},
    # Both use a small part of themselves for each word, so they write fast for their size
    {"id": "inkling-2-mini:26b-a5b", "name": "Inkling 2 Mini from Thinking Machines, large", "bytes": 19_020_000_000, "memory": 36},
    {"id": "qwen3.6:35b-a3b", "name": "Qwen 3.6, large, fast", "bytes": 22_620_000_000, "memory": 36},
    {"id": "qwen4:35b-a3b", "name": "Qwen 4, very large", "bytes": 36_980_000_000, "memory": 64},
    {
        "id": "medgemma2:26b", "name": "MedGemma 2 from Google, trained on medical text", "bytes": 18_740_000_000, "memory": 36,
        "note": "For research, not for the diagnosis or treatment of patients.",
        "terms": "https://developers.google.com/health-ai-developer-foundations/terms",
    },
    {
        "id": "medgemma:27b", "name": "MedGemma from Google, the older one, slower", "bytes": 17_397_223_635, "memory": 36,
        "note": "For research, not for the diagnosis or treatment of patients.",
        "terms": "https://developers.google.com/health-ai-developer-foundations/terms",
    },
    # The older Qwen 3 did well on screening and extraction in arXiv 2609.05505. The large one was made to answer without thinking
    {"id": "qwen3:14b", "name": "Qwen 3, medium", "bytes": 9_276_198_077, "memory": 24},
    {"id": "qwen3:30b-instruct", "name": "Qwen 3, large, fast", "bytes": 18_556_698_692, "memory": 36},
    {"id": "llama3.1:8b", "name": "Llama 3.1 from Meta", "bytes": 5_000_000_000, "memory": 16},
    {"id": "gpt-oss:20b", "name": "gpt-oss from OpenAI, large", "bytes": 13_800_000_000, "memory": 24},
]


_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,60}(?::[A-Za-z0-9._-]{1,60})?")  # a model of Ollama's own library


class Cancelled(Exception):
    pass


class _Job:
    """The one download that can run at a time."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.step, self.done, self.total, self.error, self.model = "", 0, 0, "", ""

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()


_job = _Job()
_process: subprocess.Popen[bytes] | None = None
_process_proxy: str | None = None
_process_lock = threading.Lock()


def folder() -> Path:
    """Kept next to the settings, in the app's own folder."""
    return Path("local-ai").absolute()


def _unfinished() -> str:
    """The model whose download was stopped, or was cut off when Murph closed."""
    try:
        name = (folder() / "unfinished.txt").read_text("utf-8").strip()
    except (OSError, ValueError):
        return ""
    return name if _NAME.fullmatch(name) else ""


def _remember(model: str) -> None:
    """The model that is downloaded now, or nothing when it is complete."""
    file = folder() / "unfinished.txt"
    try:
        if model:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(model, "utf-8")
        else:
            file.unlink(missing_ok=True)
    except OSError:
        pass  # only the offer to go on is lost


def _file() -> tuple[str, int, str] | None:
    machine = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "amd64"
    return _FILES.get((sys.platform, "any" if sys.platform == "darwin" else machine))


def _binary() -> Path | None:
    name = "ollama.exe" if sys.platform == "win32" else "ollama"
    own = folder() / "ollama"
    places = [own / name, own / "bin" / name]
    if found := shutil.which("ollama"):
        places.append(Path(found))
    if sys.platform == "darwin":
        places.append(Path("/Applications/Ollama.app/Contents/Resources/ollama"))
    if sys.platform == "win32" and (local := os.environ.get("LOCALAPPDATA")):
        places.append(Path(local) / "Programs" / "Ollama" / name)
    return next((p for p in places if p.is_file()), None)


def _base() -> str:
    return get_settings().ollama_base_url.rstrip("/")


def _is_local() -> bool:
    return (urlparse(_base()).hostname or "") in ("localhost", "127.0.0.1", "::1")


def _models() -> list[str] | None:
    """Models that are ready to use, or None when Ollama is not running."""
    try:
        response = httpx.get(f"{_base()}/api/tags", timeout=2.0, trust_env=not _is_local())
        response.raise_for_status()
        return [str(m["name"]) for m in response.json().get("models") or []]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


def memory_gb() -> int | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"v{i}", ctypes.c_ulonglong) for i in range(7)]

            status = Status()
            status.length = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            total = status.v0
        else:
            total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        return round(total / 2**30) or None
    except (AttributeError, OSError, ValueError):
        return None


def _download(url: str, target: Path, size: int, sha256: str) -> None:
    """Download with a checksum. A stopped download goes on where it was."""
    part = target.with_name(target.name + ".part")
    digest, have = hashlib.sha256(), part.stat().st_size if part.is_file() else 0
    if have > size:
        part.unlink()
        have = 0
    if have:
        with part.open("rb") as file:
            while block := file.read(1 << 20):
                digest.update(block)
    if have < size:
        with httpx.stream("GET", url, headers={"Range": f"bytes={have}-"} if have else {}, follow_redirects=True, timeout=60.0) as response:
            response.raise_for_status()
            if have and response.status_code != 206:
                have, digest = 0, hashlib.sha256()
            with part.open("ab" if have else "wb") as file:
                for block in response.iter_bytes(1 << 20):
                    if _job.stop.is_set():
                        raise Cancelled
                    file.write(block)
                    digest.update(block)
                    have += len(block)
                    _job.done = have
    if digest.hexdigest() != sha256:
        part.unlink()
        raise RuntimeError("The download was damaged. Try again.")
    os.replace(part, target)


def _install_program() -> None:
    wanted = _file()
    if wanted is None:
        raise RuntimeError("Murph can install the local AI on macOS and Windows only. Install Ollama from ollama.com, start it, and try again.")
    name, size, sha256 = wanted
    root = folder()
    root.mkdir(parents=True, exist_ok=True)
    _job.step, _job.done, _job.total = "Downloading the AI program", 0, size
    archive, fresh, final = root / name, root / "ollama-new", root / "ollama"
    _download(_URL + name, archive, size, sha256)
    _job.step, _job.total = "Unpacking", 0
    shutil.rmtree(fresh, ignore_errors=True)
    if name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extractall(fresh)
    else:
        with tarfile.open(archive) as t:
            t.extractall(fresh, filter="data")
    shutil.rmtree(final, ignore_errors=True)
    os.replace(fresh, final)
    archive.unlink()


def start_program(wait: float = 60.0) -> None:
    """Start Ollama unless it is already running, and wait until it answers."""
    global _process, _process_proxy
    with _process_lock:
        if _models() is not None:
            return
        if not _is_local():
            raise RuntimeError(f"The AI at {_base()} does not answer.")
        binary = _binary()
        if binary is None:
            raise RuntimeError("The AI program is not installed.")
        if _process is None or _process.poll() is not None:
            address = urlparse(_base())
            _process_proxy = network.proxy_in_use()
            # Without its cloud, Ollama cannot send a paper to a model on another computer
            env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{address.port or 11434}", "OLLAMA_NO_CLOUD": "1"}
            if _unfinished():
                env["OLLAMA_NOPRUNE"] = "1"  # else it deletes the finished part of a download when it starts
            log = folder()
            log.mkdir(parents=True, exist_ok=True)
            with (log / "ollama.log").open("wb") as output:
                _process = subprocess.Popen(  # noqa: S603
                    [str(binary), "serve"], env=env, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                    **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}),
                )
        end = time.monotonic() + wait
        while time.monotonic() < end:
            if _models() is not None:
                return
            if _process.poll() is not None:
                break
            time.sleep(0.3)
        code = _process.poll()
        raise RuntimeError(
            "The local AI could not start. "
            + ("Security software on this computer stopped it. Ask your IT team to allow Ollama." if code in (-9, 126) else f"Its last message: {_last_words()}")
        )


def _last_words() -> str:
    try:
        lines = [line for line in (folder() / "ollama.log").read_text("utf-8", errors="replace").splitlines() if line.strip()]
    except OSError:
        lines = []
    return lines[-1][:300] if lines else "none"


def stop_program() -> None:
    """Stop Ollama, but only when Murph started it. Its helpers hold the model in memory, so they go too."""
    global _process
    process, _process = _process, None
    if process is None or process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)  # noqa: S603, S607
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(10)
        except ProcessLookupError:
            pass
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)


atexit.register(stop_program)


def _pull(model: str) -> None:
    """Ollama checks each part of the model, and goes on after a stopped download."""
    expected = next((int(str(m["bytes"])) for m in MODELS if m["id"] == model), 0)  # Ollama names the parts one at a time
    _job.step, _job.done, _job.total = "Downloading the AI model", 0, expected
    parts: dict[str, tuple[int, int]] = {}
    with httpx.stream("POST", f"{_base()}/api/pull", json={"model": model}, timeout=httpx.Timeout(30.0, read=300.0), trust_env=not _is_local()) as response:
        if response.status_code >= 400:
            raise RuntimeError("Ollama refused to download the model.")
        finished = False
        for line in response.iter_lines():
            if _job.stop.is_set():
                raise Cancelled
            if not line.strip():
                continue
            news = json.loads(line)
            if news.get("error"):
                raise RuntimeError(_pull_problem(str(news["error"])))
            if news.get("digest") and news.get("total"):
                parts[news["digest"]] = (int(news.get("completed") or 0), int(news["total"]))
                _job.done, _job.total = sum(d for d, _ in parts.values()), max(expected, sum(t for _, t in parts.values()))
            finished = news.get("status") == "success"
        if not finished:
            raise RuntimeError("The download stopped early. Try again.")


def _pull_problem(text: str) -> str:
    if "file does not exist" in text or "not found" in text:
        _remember("")  # there is nothing to go on with
        return "Ollama has no model with this name. Look it up on ollama.com/library."
    low = text.lower()
    if any(sign in low for sign in ("dial tcp", "tls", "x509", "timeout", "proxy", "connection", "eof", "403", "407", "no such host")):
        return f"The model could not be downloaded. {network.explain(RuntimeError(text), 'registry.ollama.ai')}"
    return f"The model could not be downloaded: {text}"


def _full_name(model: str) -> str:
    return model if ":" in model else f"{model}:latest"


def _remove(model: str) -> None:
    """Delete the files of a model for good. Ollama keeps only the parts that another model also uses."""
    if not _is_local():
        raise ValueError("The AI runs on another computer. Remove its models there.")
    try:
        start_program()  # only Ollama knows which files belong to the model
    except (RuntimeError, OSError) as exc:
        raise ValueError(f"The model was not removed. {exc}") from exc
    if model not in (_models() or []):
        raise ValueError("This model is not on this computer.")
    try:
        # Out of memory first: Windows cannot delete a file that is in use
        httpx.post(f"{_base()}/api/generate", json={"model": model, "keep_alive": 0}, timeout=30.0, trust_env=False)
        httpx.request("DELETE", f"{_base()}/api/delete", json={"model": model}, timeout=60.0, trust_env=False).raise_for_status()
    except httpx.HTTPError as exc:
        raise ValueError("The model could not be removed. Try again, or restart Murph first.") from exc
    left = _models()
    if left is None or model in left:
        raise ValueError("Ollama did not confirm that the model is gone. Look at the list again.")


def _choose(model: str) -> None:
    write_env({"llm_provider": "ollama", "ollama_screening_model": model, "ollama_extraction_model": model})


def _set_up(model: str) -> None:
    try:
        network.use_system_proxy(now=True)
        if _process is not None and _process_proxy != network.proxy_in_use():
            stop_program()  # it only reads the proxy when it starts
        ready = _models()
        if ready is None:
            if not _is_local():
                raise RuntimeError(f"The AI at {_base()} does not answer.")
            if _binary() is None:
                _install_program()
            _job.step, _job.total = "Starting the local AI", 0
            start_program()
            ready = _models() or []
        if model not in ready:
            _pull(model)
        _choose(model)
        _remember("")
    except Cancelled:
        pass
    except httpx.HTTPError as exc:
        _job.error = f"The download stopped. {network.explain(exc)} Trying again goes on where it was."
    except OSError as exc:
        full = getattr(exc, "errno", None) == 28 or getattr(exc, "winerror", None) == 112
        _job.error = "The disk is full." if full else f"The local AI could not be set up: {exc}"
    except Exception as exc:  # shown on the page, since nobody sees a thread fail
        _job.error = str(exc)
    finally:
        _job.step = ""


def start_if_chosen() -> None:
    """At launch: bring the local AI back when it is the one in use and Murph can start it."""
    settings = get_settings()
    if settings.llm_provider != "ollama" or not _is_local() or _binary() is None:
        return

    def go() -> None:
        try:
            start_program()
        except (RuntimeError, OSError) as exc:
            _job.error = str(exc)

    threading.Thread(target=go, daemon=True).start()


def get_status(db: Database, request: Request, body: Any) -> Any:
    ready, wanted, memory = _models(), _file(), memory_gb()
    settings, free, found = get_settings(), shutil.disk_usage(folder().parent).free, model_rank.device()
    models = model_rank.rank(MODELS, memory, free, ready or [], found)
    return {
        "running": ready is not None,
        "program": _binary() is not None,
        "program_bytes": 0 if ready is not None or _binary() else (wanted[1] if wanted else None),
        "can_install": wanted is not None or ready is not None or _binary() is not None,
        "installed": ready or [],
        "in_use": settings.ollama_screening_model if settings.llm_provider == "ollama" else None,
        "models": models,
        "recommended": model_rank.suggested(models, str(MODELS[1 if (memory or 0) >= 16 and found["chip"] else 0]["id"])),
        "scores_from": model_rank.SOURCE,
        "device": found,
        "memory_gb": memory,
        "free_bytes": free,
        "job": {"running": _job.running, "step": _job.step, "done": _job.done, "total": _job.total, "error": _job.error, "model": _job.model},
        "unfinished": _unfinished(),
    }


def check_connection(db: Database, request: Request, body: Any) -> Any:
    wanted = _file() or _FILES[("darwin", "any")]
    return {"services": network.check(_URL + wanted[0]), "proxy": network.proxy_in_use()}


def change(db: Database, request: Request, body: Any) -> Any:
    action, model = body.get("action"), str(body.get("model") or "")
    if action == "cancel":
        _job.stop.set()
        if _job.thread:
            _job.thread.join(5)
        return get_status(db, request, None)
    with _job.lock:
        if _job.running:
            raise ValueError("A download is already running.")
        _job.error = ""
        known = {m["id"]: m for m in MODELS}
        if action == "set_up":
            ready = _models() or []
            if model not in known and model not in ready and not _NAME.fullmatch(model):
                raise ValueError("Type a model name as on ollama.com/library, for example mistral:7b.")
            if model not in ready:
                status = get_status(db, request, None)
                # The program is needed twice for a moment: packed and unpacked
                needed = (known[model]["bytes"] if model in known else 0) + 3 * (status["program_bytes"] or 0)
                if status["free_bytes"] < needed:
                    raise ValueError(f"This needs {needed / 1e9:.0f} GB of free disk space, and {status['free_bytes'] / 1e9:.0f} GB is free.")
                _remember(model)
            _job.stop.clear()
            _job.model = model
            _job.step, _job.done, _job.total = "Starting", 0, 0
            _job.thread = threading.Thread(target=_set_up, args=(model,), daemon=True)
            _job.thread.start()
        elif action == "start":
            try:
                start_program()
            except (RuntimeError, OSError) as exc:
                raise ValueError(str(exc)) from exc
        elif action == "remove":
            _remove(model)
            if get_settings().llm_provider == "ollama" and _full_name(get_settings().ollama_screening_model) == _full_name(model):
                write_env({"llm_provider": "gemini"})
        else:
            raise ValueError("Request refused.")
    return get_status(db, request, None)
