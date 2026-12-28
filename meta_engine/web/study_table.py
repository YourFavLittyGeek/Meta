"""The table of included studies, as a Word file: one row for each study and only values that a reviewer confirmed."""

from __future__ import annotations

from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.core.db import Database
from meta_engine.pipeline.results import WHOLE
from meta_engine.web import export
from meta_engine.web.common import NotFound, file_name, require_project
from meta_engine.web.protocol_report import Line, split_fields
from meta_engine.web.search_report import DOCX, _docx

_COLUMNS = 6  # for each table, besides the study. More would not fit on a page
OPEN, NONE = "Not confirmed yet", "NR"


def _cell(sure: list[tuple[str, dict[str, Any]]], unit: str | None, begun: bool) -> str:
    """Values of groups are named when they differ from each other."""
    said = [(name, c["value"]) for name, c in sure if c["value"] is not None]
    if not said:
        return NONE if sure and not begun else OPEN
    end = f" {unit}" if unit else ""
    if len({v for _, v in said}) == 1:
        return f"{said[0][1]}{end}"
    return "\n".join(f"{v}{end}" if name == WHOLE else f"{name}: {v}{end}" for name, v in said)


def lines(db: Database, pid: str) -> list[Line]:
    project = require_project(db, pid)
    fields, rows = export.rows(db, pid)
    _, describing = split_fields(fields)
    papers: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for r in rows:
        if r["included"]:
            papers.setdefault((r["study"], r["title"], r["doi"], r["pmid"]), []).append(r)
    if not papers or not describing:
        raise NotFound("There is no included study with a variable that describes it yet.")
    at = {f.field_id: i for i, f in enumerate(fields)}
    order = sorted(papers, key=lambda k: (str(k[0]).lower(), str(k[1])))
    # Two papers of one author and year need a letter, as in a list of references
    same = [k[0] for k in order]
    name = {k: f"{k[0]}{chr(97 + same[:i].count(k[0]))}" if same.count(k[0]) > 1 and same.count(k[0]) < 27 else k[0] for i, k in enumerate(order)}
    table, open_ = {}, 0
    for k in order:
        for f in describing:
            cells = [(r["result"], r["cells"][at[f.field_id]]) for r in papers[k]]
            text = _cell([(n, c) for n, c in cells if c["sure"]], f.unit, any(not c["sure"] and c["value"] is not None for _, c in cells))
            open_ += text == OPEN
            table[k, f.field_id] = text
    out: list[Line] = [("Title", "Characteristics of included studies"), ("Normal", f"{project.title}. {len(order)} {'study' if len(order) == 1 else 'studies'}.")]
    if open_:
        out.append(("Normal", f"{open_} {'value is' if open_ == 1 else 'values are'} not confirmed by a reviewer yet. Confirm {'it' if open_ == 1 else 'them'} in DALIL and save this file again."))
    for i in range(0, len(describing), _COLUMNS):
        part = describing[i : i + _COLUMNS]
        if i:
            out.append(("Heading2", "Continued"))
        out.append(("Table", [["Study", *(f.name for f in part)], *([name[k], *(table[k, f.field_id] for f in part)] for k in order)]))
    out += [("Normal", "NR: not reported, confirmed by a reviewer."), ("Heading1", "The studies")]
    out += [("Normal", f"{name[k]}. {k[1] or 'Untitled'}{'' if str(k[1]).endswith(('.', '?')) else '.'}{f' doi:{k[2]}' if k[2] else f' PMID {k[3]}' if k[3] else ''}") for k in order]
    return out


def ready(db: Database, pid: str) -> bool:
    try:
        return bool(lines(db, pid))
    except NotFound:
        return False


def get_table(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    return Response(_docx(lines(db, pid), wide=True), media_type=DOCX, headers={
        "Content-Disposition": f'attachment; filename="included-studies-{file_name(require_project(db, pid).title, "project")}.docx"'})
