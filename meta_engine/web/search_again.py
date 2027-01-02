"""Run a saved search once more, to bring a review up to date. Only records that the project does not have are saved, so only those are screened.

Once a month, when Murph opens, it also looks by itself. That look saves no record, so a finished review and its PRISMA numbers stay as they
are. It tells how many papers are new, and a person decides whether they come in.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from starlette.requests import Request

from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB
from meta_engine.core.normalize import normalize_doi, normalize_pmid, normalize_title
from meta_engine.web.common import require_project

LOG, LOOK = "search_again", "search_look"
EVERY, RETRY = timedelta(days=30), timedelta(days=1)
_TITLES, _MOST_KEYS = 20, 5_000


def _key(r: RawRecord) -> str | None:
    return r.external_id or r.doi or r.pmid


class _OnlyNew:
    """The database, but records of this source that are there already are counted and not saved again."""

    def __init__(self, db: Database, have: set[str | None]) -> None:
        self._db, self._have, self.known = db, have, 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._db, name)

    def insert_raw_records(self, records: list[RawRecord]) -> int:
        fresh = [r for r in records if _key(r) is None or _key(r) not in self._have]
        self.known += len(records) - len(fresh)
        self._have |= {_key(r) for r in fresh}
        return self._db.insert_raw_records(fresh)


def known(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """By run: how many of the records it found were there already, and the day of the search it repeats."""
    return {e.entity_id: e.payload for e in db.list_audit_events(pid, entity_type=LOG)}


def last_runs(runs: list[SearchRun]) -> dict[SourceDB, SearchRun]:
    return {r.source_db: r for r in sorted(runs, key=lambda r: str(r.executed_at)) if r.method == SearchMethod.API and r.query_string}


def run(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web import setup

    pid = require_project(db, request.path_params["pid"]).project_id
    source = SourceDB(body.get("source"))
    before = last_runs(db.list_search_runs(pid)).get(source)
    if before is None:
        raise ValueError("This database has not been searched yet.")
    only = _OnlyNew(db, {_key(r) for r in db.list_raw_records(pid) if r.source_db == source} - {None})
    made = setup.fetch(only, pid, source, str(before.query_string), setup.MAX_RECORDS)  # type: ignore[arg-type]
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=made.run_id, action="searched", payload={"known": only.known, "repeats": before.run_id, "before": str(before.executed_at)})
    setup.deduplicate_project(db, pid, auto_merge_fuzzy=False)
    return setup.get_search(db, request, None)


# --- Looking by itself -----------------------------------------------------------------------

_lock = threading.Lock()
_looking: dict[str, threading.Thread] = {}  # by the file of the library


def _when(text: Any) -> datetime:
    """Old entries have no time zone. They were written in UTC."""
    at = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _names(r: RawRecord) -> set[str]:
    """Everything one paper can be recognised by, also when another database has it."""
    title = normalize_title(r.title)
    found = (("doi", normalize_doi(r.doi)), ("pmid", normalize_pmid(r.pmid)), (r.source_db.value, r.external_id), ("title", title if len(title) > 20 else None))
    return {f"{kind}:{value}" for kind, value in found if value}


def last_look(db: Database, pid: str) -> dict[str, Any] | None:
    """What the newest look found. A search after it has brought the papers in, so then it says nothing."""
    events = db.list_audit_events(pid, entity_type=LOOK)
    looks = [e for e in events if e.action == "looked"]
    if not looks:
        return None
    look, after = looks[-1], [_when(r.executed_at) for r in last_runs(db.list_search_runs(pid)).values()]
    if after and max(after) > _when(look.created_at):
        return None
    aside = any(e.action == "put_aside" and e.entity_id == look.entity_id for e in events)
    return {"id": look.entity_id, "date": str(look.created_at), "count": 0 if aside else look.payload["count"], "titles": [] if aside else look.payload["titles"], "failed": look.payload["failed"]}


def due(db: Database, pid: str, now: datetime) -> list[SearchRun]:
    """The searches to repeat now: of the last month nothing, and after a failure not before the next day."""
    from meta_engine.web import planner, setup

    settings = get_settings()
    runs = [r for r in last_runs(db.list_search_runs(pid)).values() if r.source_db in setup._CLIENTS and settings.is_connector_active(r.source_db.value)]
    if not runs or planner.is_draft(db, pid) or now - max(_when(r.executed_at) for r in runs) < EVERY:
        return []
    looks = [e for e in db.list_audit_events(pid, entity_type=LOOK) if e.action == "looked"]
    if looks and now - _when(looks[-1].created_at) < (RETRY if looks[-1].payload["failed"] else EVERY):
        return []
    return runs


def look(db: Database, pid: str, runs: list[SearchRun]) -> dict[str, Any]:
    """Search in a library that exists only in memory, and compare. Nothing but a line in the log is written to the project."""
    from meta_engine.core.models import new_id
    from meta_engine.web import setup

    have: set[str] = set().union(*(_names(r) for r in db.list_raw_records(pid)))
    for e in db.list_audit_events(pid, entity_type=LOOK):
        if e.action == "put_aside":
            have |= set(e.payload["keys"])
    fresh: list[RawRecord] = []
    failed = []
    for before in runs:
        with Database(":memory:") as beside:
            beside.create_project(require_project(db, pid))
            try:
                made = setup.fetch(beside, pid, before.source_db, str(before.query_string), setup.MAX_RECORDS)
            except ValueError as exc:
                failed.append({"source": before.source_db.value, "why": str(exc)[:300]})
                continue
            if made.is_partial:
                failed.append({"source": before.source_db.value, "why": "Not every record arrived."})
            for r in beside.list_raw_records(pid):
                if not _names(r) & have:
                    fresh.append(r)
                    have |= _names(r)
    found = {
        "count": len(fresh), "titles": [(r.title or "Untitled")[:300] for r in fresh[:_TITLES]], "keys": sorted(set().union(*(_names(r) for r in fresh)))[:_MOST_KEYS],
        "sources": [r.source_db.value for r in runs], "failed": failed,
    }
    db.append_audit_event(project_id=pid, entity_type=LOOK, entity_id=new_id(), action="looked", payload=found)
    return found


def _look_everywhere(path: str) -> None:
    from meta_engine.web import autopilot

    with Database(path) as db:
        for project in db.list_projects():
            job = autopilot._jobs.get(autopilot._key(db, project.project_id))
            if job and job.running:
                continue  # the next start of Murph tries again
            try:
                if runs := due(db, project.project_id, datetime.now(timezone.utc)):
                    look(db, project.project_id, runs)
            except Exception as exc:  # nobody asked for this look, so a failure must not disturb anyone
                logging.getLogger(__name__).warning("Looking for new papers failed: %s", exc)


def get_looks(db: Database, request: Request, body: Any) -> Any:
    thread = _looking.get(str(db.db_path))
    return {"running": bool(thread and thread.is_alive())}


def start_looks(db: Database, request: Request, body: Any) -> Any:
    """The page calls this once when Murph opens."""
    from meta_engine.web.example import is_example

    if get_settings().search_monthly and not is_example(db):
        path = str(db.db_path)
        with _lock:
            old = _looking.get(path)
            now = datetime.now(timezone.utc)
            if not (old and old.is_alive()) and any(due(db, p.project_id, now) for p in db.list_projects()):
                _looking[path] = threading.Thread(target=_look_everywhere, args=(path,), daemon=True)
                _looking[path].start()
    return get_looks(db, request, None)


def put_aside(db: Database, request: Request, body: Any) -> Any:
    """Not now: these papers are not told again."""
    from meta_engine.web import setup

    pid = require_project(db, request.path_params["pid"]).project_id
    shown = last_look(db, pid)
    if shown and shown["count"]:
        keys = next(e.payload["keys"] for e in db.list_audit_events(pid, entity_type=LOOK) if e.entity_id == shown["id"] and e.action == "looked")
        db.append_audit_event(project_id=pid, entity_type=LOOK, entity_id=shown["id"], action="put_aside", payload={"keys": keys})
    return setup.get_search(db, request, None)
