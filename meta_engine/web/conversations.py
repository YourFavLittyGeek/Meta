"""Every conversation with the AI, kept from the first message on: the planning of a project, and what was asked about it later.

They are events of the project on this computer. Removing one hides it, and it goes for good with its project.
"""

from __future__ import annotations

from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.core.models import new_id
from meta_engine.web.common import NotFound, require_project
from meta_engine.web.shelf import visible

LOG = "assistant_chat"
_STATES = ("done", "dismissed")


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= 90 else text[:88].rsplit(" ", 1)[0] + "…"


def keep(db: Database, pid: str, chat: Any, question: str, reply: str, actions: list[dict[str, Any]], made_by: dict[str, Any] | None = None) -> str:
    """Save one question with its answer. Returns the conversation it belongs to, a new one when none is open."""
    cid = str(chat) if chat and chat in _chats(db, pid) else new_id()
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=cid, action="answered", payload={"text": question, "reply": reply, "actions": actions, "made_by": made_by})
    return cid


def _chats(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """The conversations of a project. The one used last comes last, also when the clock gives two of them the same time."""
    found: dict[str, dict[str, Any]] = {}
    for e in db.list_audit_events(pid, entity_type=LOG):
        p = e.payload
        if e.action == "answered":
            c = found.setdefault(e.entity_id, {"title": _short(p["text"]), "turns": [], "started": e.created_at})
            c["turns"] += [{"role": "user", "text": p["text"]}, {"role": "assistant", "text": p["reply"], "actions": [dict(a) for a in p.get("actions") or []]}]
        elif (c := found.get(e.entity_id)) is None:  # type: ignore[assignment]
            continue
        elif e.action == "noted":
            turn = c["turns"][p["turn"]] if 0 <= p["turn"] < len(c["turns"]) else {}
            if p["index"] < len(turn.get("actions") or []):
                turn["actions"][p["index"]]["state"] = p["state"]
            if p.get("text"):
                c["turns"].append({"role": "event", "text": p["text"]})
        elif e.action == "renamed":
            c["title"] = p["title"]
        elif e.action == "removed":
            del found[e.entity_id]
            continue
        c["last"] = e.created_at
        found[e.entity_id] = found.pop(e.entity_id)
    return found


def _row(pid: str, title: str, cid: str, c: dict[str, Any]) -> dict[str, Any]:
    return {"project": pid, "project_title": title, "kind": "assistant", "id": cid, "title": c["title"], "last": c["last"], "messages": sum(1 for t in c["turns"] if t["role"] == "user")}


def _planning(db: Database, pid: str, title: str) -> list[dict[str, Any]]:
    from meta_engine.web import planner  # it imports the assistant, which imports this

    events = db.list_audit_events(pid, entity_type=planner.LOG)
    said = [e for e in events if e.action == "said"]
    if not said:
        return []
    return [{"project": pid, "project_title": title, "kind": "planning", "id": "", "title": _short(str(said[0].payload.get("text") or title)), "last": events[-1].created_at, "messages": len(said)}]


def get_list(db: Database, request: Request, body: Any) -> Any:
    """The conversations of one project, the latest first."""
    project = require_project(db, request.path_params["pid"])
    pid = project.project_id
    rows = [_row(pid, project.title, cid, c) for cid, c in reversed(_chats(db, pid).items())] + _planning(db, pid, project.title)
    return sorted(rows, key=lambda r: r["last"], reverse=True)


def get_all(db: Database, request: Request, body: Any) -> Any:
    rows = [r for p in visible(db) for r in ([_row(p.project_id, p.title, cid, c) for cid, c in reversed(_chats(db, p.project_id).items())] + _planning(db, p.project_id, p.title))]
    return sorted(rows, key=lambda r: r["last"], reverse=True)


def get_one(db: Database, request: Request, body: Any) -> Any:
    pid, cid = request.path_params["pid"], request.path_params["cid"]
    require_project(db, pid)
    chat = _chats(db, pid).get(cid)
    if chat is None:
        raise NotFound("This conversation no longer exists.")
    return {"id": cid, "title": chat["title"], "turns": chat["turns"]}


def note(db: Database, request: Request, body: Any) -> Any:
    """What became of a suggestion, a new name for the conversation, or taking it off the list."""
    pid, cid = request.path_params["pid"], request.path_params["cid"]
    require_project(db, pid)
    if cid not in _chats(db, pid):
        raise NotFound("This conversation no longer exists.")
    if body.get("remove") is True:
        action, payload = "removed", {}
    elif isinstance(body.get("title"), str) and body["title"].strip():
        action, payload = "renamed", {"title": _short(body["title"])}
    elif body.get("state") in _STATES and isinstance(body.get("turn"), int) and isinstance(body.get("index"), int) and body["index"] >= 0:
        action, payload = "noted", {"turn": body["turn"], "index": body["index"], "state": body["state"], "text": str(body.get("text") or "")[:1000]}
    else:
        raise ValueError("Request refused.")
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=cid, action=action, payload=payload)
    return {}
