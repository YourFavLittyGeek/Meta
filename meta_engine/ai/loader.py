"""The instructions for the AI, kept as files with a version, so that every suggestion can be traced to the words that led to it.

`prompts.lock.json` holds the version and the checksum of each file. After a change, run
`python -m meta_engine.ai.loader`, which raises the version. A test fails until that is done.
"""

from __future__ import annotations

import hashlib
import json
import time
from functools import cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import httpx

_FOLDER = Path(__file__).parent / "prompts"
_LOCK = Path(__file__).parent / "prompts.lock.json"
_digests: dict[tuple[str, str], tuple[float, str | None]] = {}


@cache
def _read(name: str) -> str:
    return (_FOLDER / f"{name}.md").read_text(encoding="utf-8")  # line ends are the same on every system


def text(name: str, **parts: object) -> str:
    """The instruction, with its gaps filled. What is filled in is never read as a gap itself."""
    return _read(name).format(**parts) if parts else _read(name)


@cache
def _lock() -> dict[str, dict[str, Any]]:
    return dict(json.loads(_LOCK.read_text(encoding="utf-8")))


def _checksum(name: str) -> str:
    return hashlib.sha256(_read(name).encode()).hexdigest()


def damaged() -> list[str]:
    """Instructions that are missing or are not the ones this version was tested with."""
    bad = []
    for name, known in _lock().items():
        try:
            if _checksum(name) != known["sha256"]:
                bad.append(name)
        except (OSError, UnicodeDecodeError):
            bad.append(name)
    return bad


def all_versions() -> str:
    """Changes whenever any instruction does."""
    return hashlib.sha256(json.dumps(_lock(), sort_keys=True).encode()).hexdigest()[:16]


@cache
def app_version() -> str:
    try:
        return version("meta-engine")
    except PackageNotFoundError:
        return "unknown"


def model_digest(settings: Any, model: str) -> str | None:
    """The checksum of the files of a model in Ollama: the name alone can mean other files after an update."""
    key = (settings.ollama_base_url, model)
    if key in _digests and time.monotonic() - _digests[key][0] < 60:
        return _digests[key][1]
    found = None
    try:
        response = httpx.get(f"{key[0].rstrip('/')}/api/tags", timeout=2.0, trust_env=not settings.llm_stays_local)
        response.raise_for_status()
        known = {str(m["name"]): str(m["digest"]) for m in response.json().get("models") or []}
        found = known.get(key[1]) or known.get(f"{key[1]}:latest")
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass
    _digests[key] = (time.monotonic(), found)
    return found


def prompts_used(*names: str) -> list[dict[str, Any]]:
    return [{"name": n, "version": _lock()[n]["version"], "sha256": _checksum(n)} for n in names]


def made_by(settings: Any, *names: str, screening: bool = False) -> dict[str, Any]:
    """Which model, with which files, was given which instructions. Stored with what it answered."""
    local = settings.llm_provider == "ollama"
    model = str(getattr(settings, f"{settings.llm_provider}_{'screening' if screening else 'extraction'}_model", "unknown"))
    return {
        "provider": settings.llm_provider, "model": model, "model_version": model_digest(settings, model) if local else None, "app": app_version(),
        "prompts": prompts_used(*names),
    }


def _write_lock() -> None:
    old = json.loads(_LOCK.read_text(encoding="utf-8")) if _LOCK.exists() else {}
    new = {}
    for path in sorted(_FOLDER.glob("*.md")):
        now, before = _checksum(path.stem), old.get(path.stem)
        new[path.stem] = before if before and before["sha256"] == now else {"version": before["version"] + 1 if before else 1, "sha256": now}
        if new[path.stem] != before:
            print(f"{path.stem}: version {new[path.stem]['version']}")
    _LOCK.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    _write_lock()
