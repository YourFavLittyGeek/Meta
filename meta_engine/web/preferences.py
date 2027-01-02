"""Settings page: the AI, database keys and where data is kept. Saved in the .env file that the rest of Murph reads."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any

from starlette.requests import Request

from meta_engine import __version__
from meta_engine.analysis.forest_table import STYLES
from meta_engine.core import network
from meta_engine.core.config import EXTRA_CONNECTORS, get_settings
from meta_engine.core.db import Database
from meta_engine.web.methods import METHODS, setting

ENV_FILE = Path(".env")  # the same file as in Settings.model_config
_PLUGINS = ("pubmed", "openalex", "europepmc", "clinicaltrials", "scopus", "wos", "embase", *EXTRA_CONNECTORS)
_KEYLESS = ("europepmc", "clinicaltrials", *EXTRA_CONNECTORS)
_KEYS = {"gemini_api_key", *(f"{p}_api_key" for p in _PLUGINS if p not in _KEYLESS)}
# Where full texts are looked for: what each one needs, and whether it cannot work without that
FULLTEXT: dict[str, tuple[str, bool]] = {
    "unpaywall": ("email", True), "semanticscholar": ("key", False), "core": ("key", True), "crossref": ("", False), "preprints": ("", False),
    "elsevier": ("key", True), "wiley": ("key", True),
}
_KEYS |= {f"{n}_api_key" for n, (what, _) in FULLTEXT.items() if what == "key"}
_PROXY = re.compile(r"(?:https?://)?[A-Za-z0-9.-]+(?::\d{1,5})?/?")
_SWITCHES = {f"{p}_enabled" for p in (*_PLUGINS, *FULLTEXT)} | {setting(m) for m in METHODS} | {"fulltext_auto", "screen_twice", "search_monthly"}
_NEEDS_KEY = {"scopus", "wos", "embase"}


def write_env(changes: dict[str, str]) -> None:
    """Change some lines of the .env file and keep the rest, comments included."""
    for name in changes:
        if name.upper() in os.environ or name in os.environ:
            raise ValueError(f"{name.upper()} is set outside Murph, on this computer. Change it there.")
    lines = ENV_FILE.read_text("utf-8").splitlines() if ENV_FILE.is_file() else []
    left = {name.upper(): value for name, value in changes.items()}
    kept = []
    for line in lines:
        name = line.split("=", 1)[0].strip().upper()
        if "=" in line and name in {n.upper() for n in changes}:
            if name in left:
                kept.append(f"{name}={left.pop(name)}")
        else:
            kept.append(line)
    kept += [f"{name}={value}" for name, value in left.items()]
    # Written beside the old file and swapped in, so a crash cannot leave half a file. mkstemp makes it readable only by this user.
    handle, temporary = tempfile.mkstemp(dir=ENV_FILE.absolute().parent, prefix=".env-")
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write("\n".join(kept) + "\n")
    os.replace(temporary, ENV_FILE)
    get_settings.cache_clear()


def get_preferences(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.example import is_example  # it uses most of the other modules

    s = get_settings()
    active = s.active_api_connectors()
    return {
        "version": __version__,
        "folder": str(db.db_path.resolve().parent),
        # Keys never go back to the page, only whether there is one
        "ai": {"provider": s.llm_provider, "gemini_key": bool((s.gemini_api_key or "").strip()), "model": s.ollama_screening_model, "ready": s.llm_ready, "local": s.llm_stays_local},
        "proxy": {"typed": s.proxy_url or "", "in_use": network.proxy_in_use()},
        "plugins": [
            {
                "id": p, "on": bool(getattr(s, f"{p}_enabled")), "active": active[p], "needs_key": p in _NEEDS_KEY, "takes_key": p not in _KEYLESS,
                "has_key": bool((getattr(s, f"{p}_api_key", None) or "").strip()),
            }
            for p in _PLUGINS
        ],
        "fulltext": [
            {"id": n, "on": bool(getattr(s, f"{n}_enabled")), "takes": what, "needs": needs, "has": bool(what and secret(s, n))}
            for n, (what, needs) in FULLTEXT.items()
        ],
        "methods": [{"id": m, "on": bool(getattr(s, setting(m))), "name": name, "about": about} for m, (name, about) in METHODS.items()],
        "library_link": s.library_link or "",
        "fulltext_auto": s.fulltext_auto,
        "screen_twice": s.screen_twice,
        "search_monthly": s.search_monthly,
        "example": is_example(db),
    }


def secret(s: Any, name: str) -> str:
    """The key, or for Unpaywall the email, of a full-text service."""
    return str(getattr(s, "unpaywall_email" if name == "unpaywall" else f"{name}_api_key", None) or "").strip()


def save_preferences(db: Database, request: Request, body: Any) -> Any:
    changes: dict[str, str] = {}
    for name, value in body.items():
        if name in _KEYS and isinstance(value, str):
            value = value.strip()
            if not re.fullmatch(r"[\w.:/+=@~-]{0,500}", value, re.ASCII):
                raise ValueError("This does not look like a key. Copy it again, without spaces.")
            changes[name] = value
        elif name in _SWITCHES and isinstance(value, bool):
            changes[name] = str(value).lower()
        elif name == "unpaywall_email" and isinstance(value, str):
            value = value.strip()
            if value and not re.fullmatch(r"[\w.+-]{1,64}@[\w-]+(\.[\w-]+)+", value, re.ASCII):
                raise ValueError("This does not look like an email address.")
            changes[name] = value
        elif name == "library_link" and isinstance(value, str):
            value = value.strip()
            if value and not re.fullmatch(r"https://[\w.-]+(?::\d+)?/[^\s\"'`<>\\$#]{0,400}", value, re.ASCII) or value and value.count("{doi}") != 1:
                raise ValueError("Paste a link that starts with https:// and has {doi} once, where the DOI of the paper goes.")
            changes[name] = value
        elif name == "proxy_url" and isinstance(value, str):
            value = value.strip()
            if value and not _PROXY.fullmatch(value):
                raise ValueError("Type the proxy like this: proxy.example.org:8080")
            changes[name] = value if "://" in value or not value else f"http://{value}"
        elif name == "forest_style" and value in STYLES:
            changes[name] = value
        elif name == "llm_provider" and value in ("gemini", "ollama"):
            changes[name] = value
        else:
            raise ValueError("This setting cannot be changed here.")
    if changes:
        write_env(changes)
    if "proxy_url" in changes:
        network.use_system_proxy(now=True)
    return get_preferences(db, request, None)
