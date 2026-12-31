"""Stats Galaxy: which lessons are finished. Kept in a small file beside the library, so that every window shows the same."""

from __future__ import annotations

import json
import re
import threading
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database

_lock = threading.Lock()
_LESSON = re.compile(r"[a-z]{2,20}/[1-9]\d?")
_MOST = 1000  # far more than there are lessons


def _read(db: Database) -> dict[str, Any]:
    try:
        kept = json.loads(_path(db).read_text("utf-8"))
        return {"done": _lessons(kept["done"]), "last": str(kept["last"])}
    except (OSError, ValueError, KeyError, TypeError):  # none yet, or damaged: the lessons can be done again
        return {"done": [], "last": ""}


def _path(db: Database) -> Any:
    return db.db_path.resolve().parent / "galaxy.json"


def _lessons(given: Any) -> list[str]:
    return sorted({x for x in given if isinstance(x, str) and _LESSON.fullmatch(x)})[:_MOST] if isinstance(given, list) else []


def get(db: Database, request: Request, body: Any) -> Any:
    return _read(db)


def save(db: Database, request: Request, body: Any) -> Any:
    """Adds finished lessons. Nothing is taken away, so two windows cannot undo each other."""
    with _lock:
        kept = _read(db)
        last = body.get("last")
        new = {"done": _lessons([*kept["done"], *_lessons(body.get("done"))]), "last": last if isinstance(last, str) and _LESSON.fullmatch(last) else kept["last"]}
        if new != kept and not db.is_memory:
            fresh = _path(db).with_suffix(".new")
            fresh.write_text(json.dumps(new), "utf-8")
            fresh.replace(_path(db))
        return new
