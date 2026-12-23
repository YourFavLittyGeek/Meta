"""Send the studies of a project to Zotero, EndNote, Mendeley or a spreadsheet."""

from __future__ import annotations

import re
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningEvent, ScreeningStage, ScreeningVerdict
from meta_engine.export.citations import FORMATS, NO_DETAILS, WRITERS, Citation, details
from meta_engine.pipeline.fulltext import list_fulltext_items
from meta_engine.pipeline.screener import derive_screening_state
from meta_engine.web.common import require_project

_WORDS = {"include": "Included", "exclude": "Excluded", "uncertain": "Unsure"}


def _choose(db: Database, pid: str) -> dict[str, list[tuple[Any, str, str]]]:
    """The studies of each set, with the last decision and its reason."""
    rules = {c.code: c.description for c in require_project(db, pid).criteria.exclusion}
    events: dict[str, list[ScreeningEvent]] = {}
    for event in db.list_screening_events(pid, stage=ScreeningStage.ABSTRACT):
        if event.study_id:
            events.setdefault(event.study_id, []).append(event)

    def decided(state: Any) -> Any:
        """Only what a person decided. An AI suggestion is not a decision."""
        return state.effective_decision if state.human_events_by_reviewer or state.adjudication_event else None

    def row(study: Any, state: Any, stage: str) -> tuple[Any, str, str]:
        decision, code = decided(state), state.effective_rule_code or ""
        text = f"{_WORDS[decision.value]} {stage}" if decision else "Not decided"
        return study, text, rules.get(code, code) if decision == ScreeningVerdict.EXCLUDE else ""

    everything = {s.study_id: row(s, derive_screening_state(events.get(s.study_id, [])), "from the abstract") for s in db.list_canonical_studies(pid)}
    final, passed = [], []
    for item in list_fulltext_items(db, pid):
        if decided(item.state):
            everything[item.study.study_id] = row(item.study, item.state, "from the full text")
        now = everything.get(item.study.study_id) or row(item.study, item.state, "from the full text")
        passed.append(now)
        if decided(item.state) == ScreeningVerdict.INCLUDE:
            final.append(now)
    return {"final": final, "screened": passed, "all": list(everything.values())}


def study_details(db: Database, pid: str) -> dict[str, dict[str, str]]:
    """Volume, pages, kind and the rest of every study of a project."""
    raw = {r.raw_id: r.raw_payload for r in db.list_raw_records(pid)}
    found: dict[str, dict[str, str]] = {}
    for link in db.list_dedup_log(pid):  # the same study may come from several databases, and one of them knows the pages
        known = found.setdefault(link.canonical_study_id, {})
        for key, value in details(raw.get(link.raw_id) or {}).items():
            if value and (key not in known or (key == "kind" and known[key] == "manuscript")):  # a preprint that was published since
                known[key] = value
    return found


def file_response(name: str, rows: list[Citation], title: str) -> Response:
    ending, kind = FORMATS[name]
    title = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:80] or "papers"
    return Response(WRITERS[name](rows), media_type=f"{kind}; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{title}.{ending}"'})


def get_counts(db: Database, request: Request, body: Any) -> Any:
    return {name: len(rows) for name, rows in _choose(db, request.path_params["pid"]).items()}


def get_file(db: Database, request: Request, body: Any) -> Response:
    pid, name, chosen = request.path_params["pid"], request.path_params["format"], request.query_params.get("set", "final")
    if name not in WRITERS or chosen not in ("final", "screened", "all"):
        raise ValueError("Request refused.")
    project = require_project(db, pid)
    found = study_details(db, pid)
    rows = [Citation(s, NO_DETAILS | found.get(s.study_id, {}), decision, reason) for s, decision, reason in _choose(db, pid)[chosen]]
    return file_response(name, rows, f"{project.title[:60] or 'studies'} {chosen}")
