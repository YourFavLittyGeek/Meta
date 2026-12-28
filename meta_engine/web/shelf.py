"""Which projects are in use, in the archive or in the trash."""

from __future__ import annotations

from meta_engine.core.db import Database
from meta_engine.core.models import Project

STATE = "project_state"
_AFTER = {"archived": "archived", "unarchived": "active", "trashed": "trashed", "restored": "active", "removed": "trashed"}


def states(db: Database) -> dict[str, tuple[str, str]]:
    """Projects that are archived or in the trash, and since when. A draft removed in the chat is in the trash too."""
    rows = db.conn.execute(
        "SELECT project_id, action, created_at FROM audit_events WHERE entity_type = ? OR (entity_type = ? AND action = 'removed') ORDER BY event_id", (STATE, "plan_chat"),
    )
    last = {r["project_id"]: (_AFTER.get(r["action"], "active"), r["created_at"]) for r in rows}
    return {pid: s for pid, s in last.items() if s[0] != "active"}


def in_trash(db: Database) -> set[str]:
    return {pid for pid, (state, _) in states(db).items() if state == "trashed"}


def visible(db: Database) -> list[Project]:
    """Every project that is not in the trash."""
    gone = in_trash(db)
    return [p for p in db.list_projects() if p.project_id not in gone]
