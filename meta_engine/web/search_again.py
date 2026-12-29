"""Run a saved search once more, to bring a review up to date. Only records that the project does not have are saved, so only those are screened."""

from __future__ import annotations

from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB
from meta_engine.web.common import require_project

LOG = "search_again"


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
