"""The table of full texts that were excluded, each with its reason, as a Word file. Cochrane and AMSTAR 2 ask for it."""

from __future__ import annotations

from typing import Any, NamedTuple

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.core.db import Database
from meta_engine.core.models import RetrievalStatus, ScreeningVerdict
from meta_engine.core.normalize import surname
from meta_engine.pipeline.fulltext import list_fulltext_items
from meta_engine.web.common import NotFound, file_name, require_project
from meta_engine.web.protocol_report import Line
from meta_engine.web.search_report import DOCX, _BLANK, _docx


class Excluded(NamedTuple):
    name: str
    paper: str
    reason: str


def _name(study: Any) -> str:
    return " ".join(x for x in (surname(study.authors[0]) if study.authors else "", str(study.year or "")) if x) or (study.title or "Untitled")[:40]


def _paper(study: Any) -> str:
    title = study.title or "Untitled"
    link = f"doi:{study.doi}" if study.doi else f"PMID {study.pmid}" if study.pmid else ""
    return " ".join(x for x in (title if title.endswith((".", "?", "!")) else f"{title}.", f"{study.journal}." if study.journal else "", link) if x)


def excluded(db: Database, pid: str) -> tuple[list[Excluded], int]:
    """The excluded full texts by name, and how many of them have no reason."""
    why = {c.code: c.description for c in require_project(db, pid).criteria.exclusion}
    rows, unclear = [], 0
    for item in list_fulltext_items(db, pid):
        if item.state.effective_decision != ScreeningVerdict.EXCLUDE or item.state.has_disagreement:
            continue
        code = item.state.effective_rule_code
        # A reason that was deleted from the protocol later has only its code left
        reason = why.get(code or "", f"Reason {code}, no longer in the protocol: {_BLANK}" if code else _BLANK)
        unclear += _BLANK in reason
        rows.append(Excluded(_name(item.study), _paper(item.study), reason))
    return sorted(rows, key=lambda r: (r.name.lower(), r.paper.lower())), unclear


def lines(db: Database, pid: str) -> list[Line]:
    project = require_project(db, pid)
    rows, unclear = excluded(db, pid)
    lost = sorted(((_name(i.study), _paper(i.study)) for i in list_fulltext_items(db, pid) if i.retrieval == RetrievalStatus.NOT_RETRIEVED and i.state.effective_decision is None), key=lambda r: r[0].lower())
    if not rows and not lost:
        raise NotFound("No full text has been excluded yet.")
    out: list[Line] = [("Title", "Excluded full texts"), ("Normal", f"{project.title}. {len(rows)} excluded after reading the full text.")]
    if unclear:
        out.append(("Normal", f"{unclear} {'has' if unclear == 1 else 'have'} no reason yet. Choose one on the Full text page of Murph and save this file again."))
    if rows:
        out.append(("Table", [["Study", "Paper", "Reason"], *(list(r) for r in rows)]))
    if lost:
        out += [("Heading1", "Not retrieved"), ("Normal", "These papers passed screening, but their full text could not be found. They were not judged."), ("Table", [["Study", "Paper"], *(list(r) for r in lost)])]
    return out


def ready(db: Database, pid: str) -> bool:
    try:
        return bool(lines(db, pid))
    except NotFound:
        return False


def get_table(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    return Response(_docx(lines(db, pid), wide=True), media_type=DOCX, headers={
        "Content-Disposition": f'attachment; filename="excluded-full-texts-{file_name(require_project(db, pid).title, "project")}.docx"'})
