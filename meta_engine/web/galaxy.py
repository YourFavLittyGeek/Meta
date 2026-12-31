"""Stats Galaxy: what is finished, tried and answered. Kept in a small file beside the library, so that every window shows the same."""

from __future__ import annotations

import json
import re
import threading
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database

_lock = threading.Lock()
# A lesson (earth/1), a laboratory (lab/neptune-meta) or a step of a pathway (path/review/3)
_LESSON = re.compile(r"[a-z]{2,20}/[1-9]\d?|lab/[a-z]{2,20}(?:-[a-z]{2,20}){1,3}|path/[a-z]{2,20}/[1-9]\d?")
_QUESTION = re.compile(rf"(?:{_LESSON.pattern})\?[a-z0-9-]{{1,30}}")
_MOST = 1000  # far more than there are lessons
_MANY = 3000  # far more than there are questions


def _read(db: Database) -> dict[str, Any]:
    try:
        kept = json.loads(_path(db).read_text("utf-8"))
        return {"done": _lessons(kept["done"]), "last": str(kept["last"]), "notes": _notes(kept.get("notes"), None)}
    except (OSError, ValueError, KeyError, TypeError):  # none yet, or damaged: the lessons can be done again
        return {"done": [], "last": "", "notes": _notes(None, None)}


def _path(db: Database) -> Any:
    return db.db_path.resolve().parent / "galaxy.json"


def _lessons(given: Any) -> list[str]:
    return sorted({x for x in given if isinstance(x, str) and _LESSON.fullmatch(x)})[:_MOST] if isinstance(given, list) else []


def _number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x < 1e14


def _notes(old: Any, new: Any) -> dict[str, Any]:
    """Puts two sets of notes together: the newer entry wins. Anything that is not a note is left out."""
    out: dict[str, Any] = {"seen": {}, "did": {}, "of": {}, "asked": {}}
    for given in (old, new):
        if not isinstance(given, dict):
            continue
        for part in ("seen", "did", "of"):
            for key, value in (given[part].items() if isinstance(given.get(part), dict) else ()):
                if _LESSON.fullmatch(key) and _number(value) and len(out[part]) < _MOST:
                    out[part][key] = max(value, out[part].get(key, 0))
        for key, t in (given["asked"].items() if isinstance(given.get("asked"), dict) else ()):
            good = isinstance(t, dict) and isinstance(t.get("ok"), bool) and all(_number(t.get(k)) for k in ("step", "due", "at"))
            if good and _QUESTION.fullmatch(key) and len(out["asked"]) < _MANY and t["at"] >= out["asked"].get(key, t)["at"]:
                out["asked"][key] = {k: t[k] for k in ("ok", "step", "due", "at")}
    return out


def get(db: Database, request: Request, body: Any) -> Any:
    return _read(db)


def save(db: Database, request: Request, body: Any) -> Any:
    """Adds finished lessons. Nothing is taken away, so two windows cannot undo each other."""
    with _lock:
        kept = _read(db)
        last = body.get("last")
        new = {"done": _lessons([*kept["done"], *_lessons(body.get("done"))]), "last": last if isinstance(last, str) and _LESSON.fullmatch(last) else kept["last"], "notes": _notes(kept["notes"], body.get("notes"))}
        if new != kept and not db.is_memory:
            fresh = _path(db).with_suffix(".new")
            fresh.write_text(json.dumps(new), "utf-8")
            fresh.replace(_path(db))
        return new
