"""Save a whole project as one file, and put it back."""

from __future__ import annotations

import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import FileResponse, Response

from meta_engine.core import project_file, project_merge
from meta_engine.core.db import Database
from meta_engine.core.models import utc_now_iso
from meta_engine.pipeline import fulltext
from meta_engine.web import autopilot, double_values
from meta_engine.web.common import NotFound, file_name, require_project
from meta_engine.web.shelf import STATE, states

_KEEP_WAITING = 24 * 3600  # seconds that a chosen file waits for the answer


def _folder(db: Database) -> Path:
    if db.is_memory:
        raise ValueError("A project in memory cannot be saved.")
    folder = db.db_path.resolve().parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    for old in [*folder.glob("waiting-*"), *folder.glob("sending-*")]:
        if time.time() - old.stat().st_mtime > _KEEP_WAITING:
            old.unlink(missing_ok=True)
    return folder


def get_backup(db: Database, request: Request, body: Any) -> Response:
    project = require_project(db, request.path_params["pid"])
    path = _folder(db) / f"sending-{uuid.uuid4().hex}"
    project_file.save(db, project.project_id, path)
    name = f"{file_name(project.title, 'project')}-{utc_now_iso()[:10]}{project_file.ENDING}"
    return FileResponse(path, media_type="application/octet-stream", filename=name, background=BackgroundTask(path.unlink, missing_ok=True))


def new_file(db: Database, size: int) -> Path:
    """Where a file that is being uploaded waits."""
    folder = _folder(db)
    if shutil.disk_usage(folder).free < size + 100_000_000:
        raise ValueError("There is not enough free space on this computer for this file.")
    return folder / f"waiting-{uuid.uuid4().hex}"


def _waiting(db: Database, key: str) -> Path:
    path = _folder(db) / f"waiting-{key}"
    if not re.fullmatch(r"[0-9a-f]{32}", key) or not path.is_file():
        raise NotFound("Choose the backup file again.")
    return path


def look(db: Database, path: Path) -> Any:
    """What is in the file, and whether the project is already here."""
    try:
        about = project_file.look(path, thorough=True)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    pid = about["project_id"]
    here = db.get_project(pid)
    come, why = None, ""
    if here:
        now = _folder(db) / f"sending-{uuid.uuid4().hex}"
        try:
            project_file.save(db, pid, now)
            come = project_merge.combine(now, path, None)
        except ValueError as exc:
            why = str(exc)
        finally:
            now.unlink(missing_ok=True)
    count = lambda t: about["tables"].get(t, {}).get("rows", 0)  # noqa: E731
    return {
        "id": path.name.removeprefix("waiting-"), "title": about["title"], "made": about["made"], "app": about["app"],
        "papers": count("canonical_studies"), "decisions": count("screening_events"), "values": count("extraction_value_versions"),
        "pdfs": sum(f.endswith(".pdf") for f in about["files"]), "missing": len(about["missing_pdfs"]),
        "here": {"title": here.title, "changed": db.last_audit_time(pid) or here.created_at} if here else None,
        "merge": {k: come[k] for k in ("papers", "decisions", "values", "judgements", "history", "both")} if come else None, "why": why,
    }


def restore(db: Database, request: Request, body: Any) -> Any:
    path = _waiting(db, request.path_params["key"])
    if body.get("cancel") is True:
        path.unlink(missing_ok=True)
        return {}
    merge = body.get("merge") is True
    replace = body.get("replace") is True or merge
    pid = project_file.look(path)["project_id"]
    kept = None
    if db.get_project(pid) is not None:
        if not replace:
            raise ValueError("This project is already here. Choose to merge the two, or to replace it.")
        job = autopilot._jobs.get(autopilot._key(db, pid))
        if job and job.running:
            job.stop.set()
            if job.thread:
                job.thread.join(3)
            if job.running:
                raise ValueError("Murph is still finishing its last step in this project. Try again in a moment.")
        kept = _folder(db) / f"{file_name(db.get_project(pid).title, 'project')}-before-{utc_now_iso()[:19].replace(':', '')}{project_file.ENDING}"  # type: ignore[union-attr]
        project_file.save(db, pid, kept)  # the project as it is now is never lost
        if merge:
            together = _folder(db) / f"sending-{uuid.uuid4().hex}"
            try:
                came = project_merge.combine(kept, path, together)
                project_file.restore(db, together, replace=True)
            except BaseException:
                kept.unlink(missing_ok=True)
                raise
            finally:
                together.unlink(missing_ok=True)
            return _merged(db, pid, path, kept, came)
    elif merge:
        raise ValueError("This project is not here yet, so there is nothing to merge it with. Restore it.")
    about = project_file.restore(db, path, replace=replace)
    if pid in states(db):  # it was in the archive or the trash when it was saved
        db.append_audit_event(project_id=pid, entity_type=STATE, entity_id=pid, action="restored")
    db.append_audit_event(project_id=pid, entity_type="project_backup", entity_id=pid, action="restored", payload={"made": about["made"], "app": about["app"], "before": kept.name if kept else None})
    path.unlink(missing_ok=True)
    return {"id": pid, "kept": str(kept) if kept else None}


def _merged(db: Database, pid: str, path: Path, kept: Path, came: dict[str, Any]) -> Any:
    """What the page of a decision or value would have done, for everything that came in."""
    try:
        with db.transaction():
            open_ones = fulltext.bring_up_to_date(db, pid, came["studies"])
            differ = double_values.confirm_alike(db, pid)
            payload = {k: came[k] for k in ("papers", "decisions", "values", "judgements", "both")} | {"before": kept.name}
            if came["rows"]:
                db.append_audit_event(project_id=pid, entity_type="project_merge", entity_id=pid, action="merged", payload=payload)
    except BaseException:
        project_file.restore(db, kept, replace=True)
        raise
    path.unlink(missing_ok=True)
    return {"id": pid, "kept": str(kept), "merged": payload | {"disagree": open_ones, "differ": differ}}
