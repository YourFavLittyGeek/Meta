"""The draft on screen and as a Word file. DALIL remembers the numbers of the last saved file, to tell when it is out of date."""

from __future__ import annotations

from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.core.db import Database
from meta_engine.export import manuscript
from meta_engine.export.manuscript import Line, Slot
from meta_engine.web.common import file_name, require_project
from meta_engine.web.search_report import DOCX, _docx

LOG = "draft_saved"


def _numbers(lines: list[Line]) -> dict[str, dict[str, str]]:
    return {s.key: {"name": s.source, "text": s.text} for s in manuscript.slots(lines) if s.key}


def since_saved(db: Database, pid: str, lines: list[Line]) -> dict[str, Any] | None:
    """What changed since the last file was saved. None if there is none."""
    events = db.list_audit_events(pid, entity_type=LOG)
    if not events:
        return None
    then, now = events[-1].payload["numbers"], _numbers(lines)
    changed = [
        {"name": (now.get(k) or then[k])["name"], "old": then[k]["text"] if k in then else None, "new": now[k]["text"] if k in now else None}
        for k in [*then, *(k for k in now if k not in then)] if (then.get(k) or {}).get("text") != (now.get(k) or {}).get("text")
    ]
    return {"date": events[-1].created_at, "changed": changed}


def get_draft(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    lines = manuscript.lines(db, pid)

    def part(p: Any) -> dict[str, Any]:
        return {"text": p.text, "source": p.source, "analysis": p.analysis} if isinstance(p, Slot) else {"text": p}

    return {
        "saved": since_saved(db, pid, lines),
        "lines": [
            {"style": style, "rows": [[[part(p) for p in cell] for cell in row] for row in content]} if style == "Table" else {"style": style, "parts": [part(p) for p in content]}
            for style, content in lines
        ],
    }


def get_document(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    title = require_project(db, pid).title
    lines = manuscript.lines(db, pid)
    saved = since_saved(db, pid, lines)
    if saved is None or saved["changed"]:
        db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=pid, action="saved", payload={"numbers": _numbers(lines)})
    return Response(_docx(manuscript.plain(lines)), media_type=DOCX, headers={"Content-Disposition": f'attachment; filename="draft-{file_name(title, "project")}.docx"'})
