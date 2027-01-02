"""The extracted values as files: an Excel workbook with the evidence for each value, and a plain CSV for R, SPSS or Stata."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField, FieldDataType, ScreeningVerdict
from meta_engine.core.normalize import surname
from meta_engine.pipeline.extractor import ValueState, classify_value_state
from meta_engine.pipeline.fulltext import list_fulltext_items, resolve_pdf_path
from meta_engine.pipeline.ocr import saved_pages
from meta_engine.pipeline.results import WHOLE, list_results
from meta_engine.web import conversions, double_values
from meta_engine.web.autopilot import _cell
from meta_engine.web.common import require_project

_KINDS = {
    FieldDataType.STRING: "text", FieldDataType.FLOAT: "number", FieldDataType.INTEGER: "whole number",
    FieldDataType.BOOLEAN: "yes or no", FieldDataType.CATEGORICAL: "choice", FieldDataType.LIST: "list",
}


def rows(db: Database, pid: str) -> tuple[list[ExtractionField], list[dict[str, Any]]]:
    """Every paper that was not excluded, and each further result of it, with what is known about each value."""
    fields = db.list_extraction_fields(pid)
    values = {**db.map_effective_extraction_values(pid), **db.map_result_values(pid)}
    results, calculated = list_results(db, pid), conversions.saved(db, pid)
    out = []
    for item in list_fulltext_items(db, pid):
        if item.state.effective_decision == ScreeningVerdict.EXCLUDE or not item.report:
            continue
        study, rid = item.study, item.report.report_id
        pdf = resolve_pdf_path(db, item.report)
        scans = set(saved_pages(pdf)) if pdf else set()
        author = study.authors[0] if study.authors else ""
        short = " ".join(x for x in (surname(author), str(study.year or "")) if x) or (study.title or "Untitled")[:40]
        for owner, name in [(rid, WHOLE), *((r.id, r.name) for r in results.get(rid, []))]:
            cells = []
            for f in fields:
                v = values.get((owner, f.field_id))
                state = classify_value_state(v.raw_value) if v else None
                present = state == ValueState.PRESENT
                if v is None:
                    status = "Not looked for yet"
                elif v.version_id in calculated:
                    status = f"Confirmed. {conversions.sentence(calculated[v.version_id])}"
                elif v.is_human_verified:
                    status = "Confirmed" if present else "Not reported (confirmed)"
                else:
                    status = "Suggested, not confirmed" if present else "Not found by Murph, not confirmed"
                cells.append({
                    "value": v.raw_value if v and present else None, "normal": v.normalized_value if v and present else None,
                    "sure": bool(v and v.is_human_verified), "quote": v.source_quote if v and present else None,
                    "page": v.page_number if v and present else None, "scan": bool(v and present and v.page_number in scans), "status": status,
                })
            out.append({
                "study": short, "title": study.title, "author": author, "year": study.year, "doi": study.doi, "pmid": study.pmid,
                "result": name, "key": rid, "result_id": None if owner == rid else owner, "included": item.state.effective_decision == ScreeningVerdict.INCLUDE, "cells": cells,
            })
    return fields, out


def _typed(field: ExtractionField, cell: dict[str, Any]) -> Any:
    """Numbers as numbers, so that a spreadsheet can calculate with them."""
    text = cell["normal"] if cell["normal"] is not None else cell["value"]
    if text is None:
        return None
    try:
        if field.data_type == FieldDataType.INTEGER:
            return int(text)
        if field.data_type == FieldDataType.FLOAT:
            return float(text)
    except ValueError:
        return _cell(cell["value"])
    return _cell(cell["value"] if field.data_type == FieldDataType.LIST else text)


def get_values(db: Database, request: Request, body: Any) -> Any:
    """Every value of every paper, for the table in the app. Each draft is marked as one."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    fields, papers = rows(db, pid)
    # With two people reading, nothing unconfirmed is shown, or one would see what the other entered
    two = double_values.active(db, pid)
    hidden = {"value": None, "quote": None, "page": None, "scan": False, "sure": False, "status": "Not confirmed yet"}
    return {
        "fields": [{"id": f.field_id, "name": f.name, "unit": f.unit} for f in fields],
        "rows": [{**{k: p[k] for k in ("key", "result_id", "result", "study", "title")},
                  "cells": [hidden if two and not c["sure"] else {k: c[k] for k in ("value", "quote", "page", "scan", "sure", "status")} for c in p["cells"]]} for p in papers],
    }


def column_names(fields: list[ExtractionField]) -> list[str]:
    """Names that R, SPSS and Stata accept: short, plain letters, no spaces, each one once."""
    names: list[str] = []
    for f in fields:
        plain = unicodedata.normalize("NFKD", f.name).encode("ascii", "ignore").decode()
        name = re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")[:28].strip("_") or "variable"
        name = f"v_{name}" if name[0].isdigit() else name
        base, n = name, 2
        while name in names or name in ("study", "result", "year", "doi", "pmid", "title"):
            name, n = f"{base}_{n}", n + 1
        names.append(name)
    return names


_AI_TASKS = {"screening": "Suggesting include or exclude", "extraction": "Reading values from papers", "subgroups": "Finding subgroups in papers", "plan_chat": "Planning the review", "assistant_chat": "Answering in the side panel",
              "rob_draft": "Drafting the risk of bias", "ai_review": "Reading through the review", "search_rounds": "Improving the search", "criteria_check": "Checking the criteria in full texts",
              "paper_question": "Answering questions about the papers"}


def ai_use(db: Database, pid: str) -> list[list[Any]]:
    """Which AI did what, with which instructions: one row for each combination, with how often and when."""
    found: dict[tuple[Any, ...], list[Any]] = {}
    for e in db.list_audit_events(pid):
        made_by = e.payload if e.entity_type == "ai_run" else (e.payload or {}).get("made_by")
        if not made_by or not made_by.get("prompts"):
            continue
        task = _AI_TASKS.get(e.action) or _AI_TASKS.get(e.entity_type, e.entity_type)
        told = ", ".join(f"{p['name']} {p['version']} ({p['sha256'][:12]})" for p in made_by["prompts"])
        key = (task, made_by["model"], (made_by["model_version"] or "")[:12] or None, made_by["app"], told)
        row = found.setdefault(key, [*key, 0, e.created_at[:10], ""])
        row[5] += len(made_by.get("studies") or [1])
        row[7] = e.created_at[:10]
    return list(found.values())


def workbook(db: Database, pid: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    fields, papers = rows(db, pid)
    names = column_names(fields)
    book = Workbook()
    data, proof, about = book.active, book.create_sheet("Evidence"), book.create_sheet("Variables")
    data.title = "Data"
    data.append(["Study", "Title", "Year", "DOI", "Group or time point", *(_cell(f"{f.name} ({f.unit})" if f.unit else f.name) for f in fields)])
    proof.append(["Study", "Group or time point", "Variable", "Value", "Unit", "Status", "Quote from the paper", "Page", "Read from a scan", "DOI", "Title"])
    about.append(["Variable", "Name in the CSV file", "Type", "Unit", "What to look for", "Choices"])
    for p in papers:
        if p["included"]:
            data.append([_cell(p["study"]), _cell(p["title"]), p["year"], _cell(p["doi"]), _cell(p["result"]), *(_typed(f, c) if c["sure"] else None for f, c in zip(fields, p["cells"]))])
        for f, c in zip(fields, p["cells"]):
            if c["status"] == "Not looked for yet" and p["result"] != WHOLE:
                continue
            proof.append([
                _cell(p["study"]), _cell(p["result"]), _cell(f.name), _typed(f, c), f.unit, c["status"], _cell(c["quote"]), c["page"],
                "Yes" if c["scan"] else None, _cell(p["doi"]), _cell(p["title"]),
            ])
    for f, name in zip(fields, names):
        about.append([_cell(f.name), name, _KINDS[f.data_type], f.unit, _cell(f.description), _cell(", ".join(f.allowed_values or []))])
    helped = book.create_sheet("AI")
    helped.append(["What the AI did", "Model", "Version of the model", "Version of Murph", "Instructions, with version and checksum", "Times (papers, for include or exclude)", "First", "Last"])
    for line in ai_use(db, pid):
        helped.append([_cell(v) if isinstance(v, str) else v for v in line])
    open_ones = PatternFill("solid", start_color="FFF4CC")
    for row in proof.iter_rows(min_row=2):
        if "not confirmed" in str(row[5].value) or row[5].value == "Not looked for yet":
            row[5].fill = open_ones
    for sheet, widths in ((data, [18, 44, 8, 24, 20]), (proof, [18, 20, 32, 16, 10, 28, 70, 7, 14, 24, 44]), (about, [34, 30, 14, 12, 60, 40]), (helped, [32, 28, 20, 18, 60, 22, 12, 12])):
        for n in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(n)].width = widths[n - 1] if n <= len(widths) else 18
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.freeze_panes = "B2" if sheet is data else "A2"
        sheet.auto_filter.ref = sheet.dimensions
    for row in proof.iter_rows(min_row=2, min_col=7, max_col=7):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _file(content: bytes, kind: str, name: str) -> Response:
    return Response(content, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def get_workbook(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    require_project(db, pid)
    return _file(workbook(db, pid), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "extracted-data.xlsx")


def get_statistics_file(db: Database, request: Request, body: Any) -> Response:
    """One row for each result, only confirmed values, and NA for what is missing."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    fields, papers = rows(db, pid)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["study", "result", "year", "doi", "pmid", "title", *column_names(fields)])
    na = lambda x: "NA" if x is None or x == "" else x  # noqa: E731
    for p in papers:
        if p["included"]:
            values = [_typed(f, c) if c["sure"] else None for f, c in zip(fields, p["cells"])]
            writer.writerow([na(_cell(p[k])) for k in ("study", "result", "year", "doi", "pmid", "title")] + [na(v) for v in values])
    return _file(out.getvalue().encode("utf-8"), "text/csv", "extracted-data-for-R.csv")
