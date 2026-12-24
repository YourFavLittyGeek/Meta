"""Archive, trash, restore and delete a project. What was done is kept as events, so nothing in the database changes shape."""

from __future__ import annotations

import shutil
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.web import autopilot
from meta_engine.web.common import require_project
from meta_engine.web.shelf import STATE, states

def get_projects(db: Database, request: Request, body: Any) -> Any:
    """The projects in use. With ?all=1 also the archive and the trash."""
    everything, known = request.query_params.get("all") == "1", states(db)
    rows = []
    for p in db.list_projects():
        state, since = known.get(p.project_id, ("active", p.created_at))
        if state == "active" or everything:
            rows.append({"id": p.project_id, "title": p.title, "question": p.research_question} | ({"state": state, "since": since} if everything else {}))
    return rows


def change(db: Database, request: Request, body: Any) -> Any:
    pid, action = request.path_params["pid"], body.get("action")
    project = require_project(db, pid)
    state = states(db).get(pid, ("active", ""))[0]
    if action == "rename":
        name = " ".join(str(body.get("name") or "").split())[:200]
        if not name:
            raise ValueError("Give the project a name.")
        with db.transaction():
            db.rename_project(pid, name)
            db.append_audit_event(project_id=pid, entity_type="project_name", entity_id=pid, action="renamed", payload={"title": name})
        return {}
    allowed = {"archive": ("active", "archived"), "unarchive": ("archived", "unarchived"), "trash": ("active archived", "trashed"), "restore": ("trashed", "restored")}
    if action in allowed:
        before, event = allowed[action]
        if state not in before.split():
            raise ValueError("The project was already changed. Reload the page.")
        if action in ("archive", "trash"):
            _stop(db, pid)
        db.append_audit_event(project_id=pid, entity_type=STATE, entity_id=pid, action=event)
        return {}
    if action != "delete":
        raise ValueError("Request refused.")
    if state != "trashed":
        raise ValueError("Move the project to the trash first.")
    if body.get("name") != project.title:
        raise ValueError("The name does not match, so nothing was deleted.")
    _stop(db, pid)
    job = autopilot._jobs.get(autopilot._key(db, pid))
    if job and job.thread:
        job.thread.join(3)
    if job and job.running:
        raise ValueError("DALIL is still finishing its last step in this project. Try again in a moment.")
    db.delete_project(pid)
    folder = db.db_path.resolve().parent / "pdfs"
    if not db.is_memory and (own := folder / pid).is_dir() and own.resolve().parent == folder.resolve():
        shutil.rmtree(own, ignore_errors=True)
    return {}


def _stop(db: Database, pid: str) -> None:
    if (job := autopilot._jobs.get(autopilot._key(db, pid))) and job.running:
        job.stop.set()
