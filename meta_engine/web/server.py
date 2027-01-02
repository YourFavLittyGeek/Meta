"""Local API for the browser app. It only calls the same functions as the CLI and the Streamlit GUI."""

from __future__ import annotations

import json
import logging
import mimetypes
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from meta_engine.ai import loader as prompts
from meta_engine.analysis.appraisal import list_risk_of_bias
from meta_engine.analysis.dataset import (
    OUTCOME_ROLES,
    create_outcome_fields,
    list_standalone_reports,
)
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import OutcomeType
from meta_engine.web.methods import is_on, need_for, offered
from meta_engine.core import network
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.frameworks import FRAMEWORKS, fields_of
from meta_engine.core.models import (
    REGISTERS,
    CanonicalStudy,
    ExtractionField,
    ExtractionValueVersion,
    FieldDataType,
    RetrievalStatus,
    Reviewer,
    ReviewerRole,
    ScreeningEvent,
    ScreeningEventSource,
    ScreeningStage,
    ScreeningVerdict,
)
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.pipeline import likely, ocr
from meta_engine.pipeline.checks import check_numbers, compare_readings, second_readings
from meta_engine.pipeline.extractor import (
    ValueState,
    classify_value_state,
    extract_report_data,
    find_exact_quote,
    validate_extracted_cell,
)
from meta_engine.pipeline.fulltext import (
    add_standalone_pdf,
    add_study_pdf,
    decide,
    list_fulltext_items,
    record_retrieval,
    resolve_pdf_path,
    settle,
)
from meta_engine.pipeline.pdf_parser import (
    ParsedDocument,
    PDFProcessingError,
    parse_pdf,
)
from meta_engine.pipeline.planted import planted_orders
from meta_engine.pipeline.number_checks import about_quote, check_printed_numbers
from meta_engine.pipeline.quote_checks import check_quotes, units_elsewhere
from meta_engine.pipeline.results import (
    Result,
    add_result,
    get_result,
    list_results,
    remove_result,
)
from meta_engine.pipeline.screener import DerivedScreeningState, derive_screening_state, open_question
from meta_engine.web import (
    accuracy,
    advice,
    ai_statement,
    ask_papers,
    analysis,
    appraisal,
    assistant,
    autopilot,
    backup,
    bring,
    checklists,
    direction,
    citation_search,
    citations,
    conversations,
    conversions,
    criteria_check,
    dependencies,
    double,
    double_values,
    draft,
    drafts,
    dropbox,
    example,
    excluded_table,
    export,
    figures,
    files,
    final_check,
    from_zotero,
    further,
    galaxy,
    keywords,
    known,
    libraries,
    licences,
    local_ai,
    models,
    paper_check,
    own_check,
    paper_numbers,
    planner,
    practice,
    preferences,
    projects,
    protocol_report,
    readiness,
    ref_check,
    references,
    screen_help,
    screen_review,
    screening_test,
    search_again,
    slides,
    search_report,
    search_rounds,
    search_words,
    sentences,
    setup,
    starmap,
    study_table,
    summary,
    today,
    variables,
    visual_summary,
)
from meta_engine.web.common import NotFound, require_project

STATIC = Path(__file__).parent / "static"
MAX_PDF_BYTES = 200 * 1024 * 1024
_NUMERIC = {FieldDataType.INTEGER, FieldDataType.FLOAT}
_CSP = (
    "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' blob: data:; font-src 'self' blob: data:; worker-src 'self' blob:; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)

# Windows can map these wrongly in its registry, and browsers then refuse to run the scripts
for _type, _ext in (("text/javascript", ".js"), ("text/javascript", ".mjs"), ("application/wasm", ".wasm")):
    mimetypes.add_type(_type, _ext)


@lru_cache(maxsize=20)
def _parsed(path: str, scans_read: float) -> ParsedDocument:
    return parse_pdf(path)


def _parse(path: str) -> ParsedDocument:
    """Stored PDFs never change (their name includes a content hash), so parsing once is enough, and again after its scans were read."""
    saved = ocr.saved_file(path)
    return _parsed(path, saved.stat().st_mtime if saved.is_file() else 0.0)


def _papers(db: Database, project_id: str) -> list[dict[str, Any]]:
    """Papers to extract from: selected studies that were not excluded, then papers added directly."""
    papers = []
    for item in list_fulltext_items(db, project_id):
        if item.state.effective_decision == ScreeningVerdict.EXCLUDE:
            continue
        report = item.report
        papers.append({
            "key": report.report_id if report else f"study-{item.study.study_id}",
            "study_id": item.study.study_id,
            "title": item.study.title,
            "year": item.study.year,
            "retrieval": item.retrieval.value,
            "has_pdf": bool(report and resolve_pdf_path(db, report)),
            "from_search": True,
        })
    for report in list_standalone_reports(db, project_id):
        papers.append({
            "key": report.report_id, "study_id": None, "title": report.title, "year": report.year,
            "retrieval": report.retrieval_status.value, "has_pdf": resolve_pdf_path(db, report) is not None, "from_search": False,
        })
    return papers


def _report_pdf(db: Database, project_id: str, report_id: str) -> Path:
    report = db.get_report(report_id)
    if report is None or report.project_id != project_id:
        raise NotFound("This paper is not in the project.")
    path = resolve_pdf_path(db, report)
    if path is None:
        raise NotFound("No PDF is stored for this paper.")
    return path


def _stages(db: Database, project_id: str, papers: list[dict[str, Any]], n_fields: int) -> list[dict[str, Any]]:
    """The eight stages in order. `locked` says why a stage cannot be opened yet, or is None.

    A stage opens when the ones before it are done. It never closes again on work that is already in it, so a new
    search or a new variable does not hide what was saved. Stages a project has no use for hold nothing up.
    """
    counts = compute_prisma_counts(db, project_id)
    runs = db.list_search_runs(project_id)
    protocol = db.get_latest_protocol_version(project_id)
    analyses = len(list_analysis_history(db, project_id)) + len(accuracy.runs(db, project_id)) + len(models.runs(db, project_id))
    draft, goal = planner.is_draft(db, project_id), planner.goal(db, project_id)
    auto = autopilot.is_automatic(db, project_id)
    records = counts.records_remaining_for_screening
    # Papers that could not be obtained have nothing to extract or judge
    papers = [p for p in papers if p["retrieval"] != "not_retrieved"]
    with_pdf = [p for p in papers if p["has_pdf"]]
    judged = appraisal.count_judged(papers, list_risk_of_bias(db, project_id))
    verified = sum(1 for p in with_pdf if n_fields and p["verified"] == n_fields)

    searched = bool(runs or db.list_canonical_studies(project_id))  # a PDF of your own is counted as a record too
    own_numbers = not searched and not papers and (goal == "analysis" or analyses > 0)
    own_papers = not searched and not own_numbers and (goal == "extraction" or bool(papers))

    found = counts.reports_sought
    if auto:  # here the decision on a paper comes with its values, so this stage is about getting the PDFs
        chosen = [p for p in papers if p["from_search"]]
        texts, texts_info = found - sum(1 for p in chosen if not p["has_pdf"]), "PDFs"
    else:
        texts, texts_info = counts.fulltext_assessed + counts.reports_not_retrieved, "papers"
    texts_done = 0 < found <= texts
    in_print = texts_done and bool(papers) and not with_pdf  # every paper was read outside the app

    def row(name: str, count: int, total: int, what: str, started: bool, unused: str = "") -> dict[str, Any]:
        info = unused or (f"{count} of {total} {what}" if total else "Not started")
        return {"name": name, "info": info, "done": 0 < total <= count, "started": started, "unused": bool(unused)}

    no_search = "Your own papers" if own_papers else "Your own numbers" if own_numbers else ""
    no_papers = "Your own numbers" if own_numbers else ""
    read = auto and bool(autopilot._read(db, project_id) & {p["key"] for p in with_pdf})
    stages = [
        {"name": "Protocol", "info": f"Version {protocol.version_number}" if protocol else "Not saved", "done": bool(protocol) and not draft, "started": True, "unused": False},
        {"name": "Search", "info": no_search or (f"{counts.identified_total} records" if runs else "Not started"), "done": counts.identified_total > 0, "started": searched, "unused": bool(no_search)},
        row("Screening", counts.screened, records, "records", counts.screened > 0, no_search),
        row("Full text", texts, found, texts_info, counts.reports_retrieved + counts.reports_not_retrieved > 0, no_search),
        row("Extraction", verified, len(with_pdf), "papers", read or any(p["verified"] for p in papers), no_papers),
        row("Risk of bias", judged, len(papers), "papers", judged > 0, no_papers),
        {"name": "Analysis", "info": f"{analyses} saved" if analyses else "Not started", "done": analyses > 0, "started": analyses > 0, "unused": False},
        {"name": "PRISMA", "info": no_search or "Diagram", "done": False, "started": False, "unused": bool(no_search)},
    ]
    if in_print:
        stages[4] |= {"info": "No PDFs to read", "done": True}
    waits_for = None
    for stage in stages:
        if stage["unused"]:
            stage["locked"] = None if stage["name"] == "Search" else "Not needed for this project"
        else:
            stage["locked"] = f"Finish {waits_for} first" if waits_for and not stage["started"] else None
        # A review without a meta-analysis still has a PRISMA diagram
        if not waits_for and not stage["done"] and not stage["unused"] and stage["name"] != "Analysis":
            waits_for = stage["name"]
    stages[-1]["done"] = not stages[-1]["locked"] and not no_search
    again = dependencies.stages_to_check(db, project_id)
    if analyses and (old := dependencies.outdated_now(db, project_id)[1] | accuracy.outdated_now(db, project_id)):
        again["Analysis"] = f"{len(old)} saved {'result is' if len(old) == 1 else 'results are'} out of date."
    return [{k: v for k, v in s.items() if k != "started"} | {"again": again.get(s["name"])} for s in stages]


def get_project(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    project = require_project(db, pid)
    fields = db.list_extraction_fields(pid)
    field_ids = {f.field_id for f in fields}
    papers = _papers(db, pid)
    verified: dict[str, int] = {}
    for (report_id, field_id), value in db.map_effective_extraction_values(pid).items():
        if value.is_human_verified and field_id in field_ids:
            verified[report_id] = verified.get(report_id, 0) + 1
    double, entered = db.double_screening(pid), {}
    if double and double["values"]:
        for (report_id, field_id), people in db.who_entered_values(pid, double["since"]).items():
            for r in people if field_id in field_ids else ():
                entered.setdefault(report_id, {}).setdefault(r, set()).add(field_id)
    sure = {k for k, v in db.map_effective_extraction_values(pid).items() if v.is_human_verified} if entered else set()
    for paper in papers:
        paper["verified"] = verified.get(paper["key"], 0)
        # How many values each of the two people is done with, also those that wait for the other one
        paper["entered"] = {r: paper["verified"] + sum((paper["key"], f) not in sure for f in ids) for r, ids in entered.get(paper["key"], {}).items()}
    settings = get_settings()
    return {
        "id": pid,
        "title": project.title,
        "draft": planner.is_draft(db, pid),
        "planned": bool(db.list_audit_events(pid, entity_type=planner.LOG)),
        "automatic": autopilot.is_automatic(db, pid),
        "has_records": bool(db.list_search_runs(pid)),
        "framework": project.pico.framework_name,
        "keywords": keywords.get(db, project),
        "criteria": {
            "inclusion": [{"code": c.code, "text": c.description} for c in project.criteria.inclusion],
            "exclusion": [{"code": c.code, "text": c.description} for c in project.criteria.exclusion],
        },
        "elements": [{"name": e["label"], "letter": e["letter"], "value": getattr(project.pico, e["field"])} for e in FRAMEWORKS[project.pico.framework]["elements"]],
        "stages": _stages(db, pid, papers, len(fields)),
        "papers": papers,
        "field_count": len(fields),
        "reviewers": [{"id": r.reviewer_id, "name": r.display_name} for r in db.list_reviewers(pid) if not r.is_ai],
        "double": double["reviewers"] if double else None,
        "double_values": bool(double and double["values"]),
        "outcome_types": [{"id": o.value, "labels": [label for label, _ in roles.values()]} for o, roles in OUTCOME_ROLES.items() if offered(o)],
        "ai": {"local": settings.llm_stays_local, "ready": settings.llm_ready, "name": assistant.provider_name()},
    }


def _field_view(field: ExtractionField, history: list[ExtractionValueVersion], doc: ParsedDocument) -> dict[str, Any]:
    verified = [v for v in history if v.is_human_verified]
    value = verified[-1] if verified else (history[-1] if history else None)
    note = ""
    if value is None or not (value.raw_value or "").strip():
        status = "empty"
    elif value.is_human_verified:
        status = "verified"
        later = [v for v in history if not v.is_human_verified and v.version_number > value.version_number]
        if later and later[-1].normalized_value not in (None, value.normalized_value):
            note = f"Murph later proposed {later[-1].raw_value} (page {later[-1].page_number})."
    else:
        check = validate_extracted_cell(
            field, raw_value=value.raw_value, source_quote=value.source_quote, page_number=value.page_number, parsed_doc=doc
        )
        if check.value_state != ValueState.PRESENT:
            status, note = "check", "Murph did not find this in the paper."
        elif validate_extracted_cell(field, raw_value=value.raw_value, source_quote=value.source_quote, page_number=value.page_number).normalized_value is None:
            status, note = "problem", "This must be a number and nothing else." if field.data_type in _NUMERIC else "This value is not the right type for the field."
        elif not (check.quote_verified and check.page_verified):
            status, note = "problem", "The quote is not on that page word for word."
        elif check.value_in_quote is False:
            status, note = "problem", f"{value.raw_value} does not appear in the quote."
        else:
            status, note = "check", "The quote is on that page. Check that it means what the field asks."
    outcome, _, label = field.name.rpartition(": ")
    return {
        "id": field.field_id, "name": field.name, "outcome": outcome, "label": label, "type": field.data_type.value,
        "unit": field.unit, "description": field.description, "options": field.allowed_values,
        "value": value.raw_value if value else None, "quote": value.source_quote if value else None,
        "page": value.page_number if value else None, "status": status, "note": note,
    }


def _views(
    db: Database, pid: str, rid: str, result: Result | None, doc: ParsedDocument, reviewer: str = ""
) -> list[tuple[ExtractionField, list[ExtractionValueVersion], dict[str, Any]]]:
    """The fields of one result of a paper, each with whatever does not fit about its value in `checks`."""
    fields = db.list_extraction_fields(pid)
    values, others = db.map_effective_extraction_values(pid), db.map_result_values(pid)
    mine = {f: v for (owner, f), v in (others if result else values).items() if owner == (result.id if result else rid)}
    parts = [] if result else [
        {f: v for (owner, f), v in others.items() if owner == r.id} for r in list_results(db, pid).get(rid, []) if r.separate
    ]
    sums = check_numbers(fields, mine, result=result, parts=parts)
    printed = check_printed_numbers(doc)
    fits = check_quotes(fields, mine, doc, units_elsewhere(fields, values, rid))
    second = second_readings(db, pid).get(result.id if result else rid)
    calculated, stood = conversions.saved(db, pid), bring.cells(db, pid)
    two = double_values.active(db, pid)
    both, names = (double_values.entries(db, pid), _names(db, pid)) if two else ({}, {})
    rows = []
    for f in fields:
        history = db.list_extraction_value_history(pid, f.field_id, report_id=rid, research_study_id=result.id if result else None)
        view = _field_view(f, history, doc)
        agrees, difference = compare_readings(mine.get(f.field_id), (second or {}).get(f.field_id))
        view["checks"] = [*([difference] if difference else []), *sums.get(f.field_id, []), *fits.get(f.field_id, [])]
        if (now := mine.get(f.field_id)) and not now.is_human_verified:
            view["checks"] += [f"The numbers in this passage do not fit together. {x}" for x in about_quote(printed, now.source_quote, now.page_number)]
        group = conversions.group_of(f, fields)
        people = mine.get(group["N"].field_id) if group else None
        view["convertible"] = {"n": people.raw_value if people and people.normalized_value is not None else ""} if group else None
        # What a click in a figure can give: the mean and SD of one group, or a hazard ratio with its interval
        view["figure"] = "group" if group else "curves" if figures.hazard_group(f, fields) else None
        if (now := mine.get(f.field_id)) and (made := calculated.get(now.version_id)):
            view["note"] = conversions.sentence(made)
            view["checks"] = [c for c in view["checks"] if "gives a median" not in c and c not in fits.get(f.field_id, [])]  # its quote holds what it was calculated from
            if people and people.normalized_value is not None and float(people.normalized_value) != made["n"]:
                view["checks"].append(f"This was calculated for {made['n']} people, but N is {people.raw_value} now. Calculate it again.")
        if view["status"] == "check" and view["page"] in doc.ocr_needed_pages and classify_value_state(view["value"]) == ValueState.PRESENT:
            lost = " A decimal point seems to be missing." if re.search(r"\b0\d{2,}\b", view["value"]) else ""
            view["checks"].append(f"Read from a scanned page. Compare it with the picture of the page.{lost}")
        view["read_twice"] = agrees == "same"
        view["read_once"] = agrees == "once"
        view["opinions"] = []
        if two and view["status"] != "verified":
            double_values.shown(view, both.get((result.id if result else rid, f.field_id), {}), names, reviewer)
        if history and view["status"] == "verified" and (cell := next((stood.get(v.version_id) for v in sorted(history, key=lambda v: -v.version_number) if v.is_human_verified), None)):
            view["note"] = f"From {cell}. Entered outside Murph, confirmed by you. Add the quote to trace it to the paper."
        rows.append((f, history, view))
    return rows


def get_paper(db: Database, request: Request, body: Any) -> Any:
    pid, rid = request.path_params["pid"], request.path_params["rid"]
    require_project(db, pid)
    doc = _parse(str(_report_pdf(db, pid, rid)))
    result = _result(db, request)
    return {
        "result": result.id if result else None,
        "results": [{"id": r.id, "name": r.name, "separate": r.separate} for r in list_results(db, pid).get(rid, [])],
        "pages": doc.total_pages,
        "scanned_pages": doc.ocr_needed_pages,
        "orders": planted_orders(doc.full_markdown()),
        "odd_numbers": check_printed_numbers(doc),
        "fields": [view for _, _, view in _views(db, pid, rid, result, doc, request.query_params.get("reviewer", ""))],
    }


def _result(db: Database, request: Request) -> Result | None:
    """The result of the paper that the page is showing. None is the whole study."""
    return get_result(db, request.path_params["pid"], request.path_params["rid"], request.query_params.get("result"))


def add_paper_result(db: Database, request: Request, body: Any) -> Any:
    pid, rid = request.path_params["pid"], request.path_params["rid"]
    _report_pdf(db, pid, rid)  # the paper has to be in this project
    if body.get("remove"):
        remove_result(db, pid, rid, str(body["remove"]))
        return {"id": None}
    return {"id": add_result(db, pid, rid, str(body.get("name") or ""), body.get("separate") is True).id}


class _Group(BaseModel):
    name: str = Field(description="Short, for example: Men, Rural residents, 12 months")
    different_people: bool = Field(description="True for a group of its own, such as men. False for the same people at another time or measured in another way.")
    source_quote: str = Field(description="One unbroken passage that gives a result for it, copied exactly.")
    page_number: int = Field(ge=1)


class _Groups(BaseModel):
    groups: list[_Group]


def find_paper_results(db: Database, request: Request, body: Any) -> Any:
    """Ask the AI which other results the paper gives. Only those with a quote that is really there are offered."""
    pid, rid = request.path_params["pid"], request.path_params["rid"]
    doc = _parse(str(_report_pdf(db, pid, rid)))
    outcomes = dict.fromkeys(f.name.rpartition(": ")[0] for f in db.list_extraction_fields(pid) if ": " in f.name)
    if not outcomes:
        raise ValueError("Add an outcome first.")
    prompt = prompts.text("subgroups", outcomes="; ".join(outcomes), paper=doc.full_markdown())
    consent = body.get("consent") is True
    settings = autopilot._require_ai(consent)
    answer = autopilot._ai_call(settings, consent, prompt, _Groups)
    db.append_audit_event(project_id=pid, entity_type="ai_run", entity_id=rid, action="subgroups", payload=prompts.made_by(settings, "subgroups"))
    taken = {r.name.lower() for r in list_results(db, pid).get(rid, [])}
    found = []
    for g in answer.groups[:12]:
        name = " ".join(g.name.split())[:120]
        quote = find_exact_quote(doc.page_text(g.page_number) or "", g.source_quote) if len(g.source_quote.strip()) > 8 else None
        if name and name.lower() not in taken and quote and re.search(r"\d", quote):  # a result has a number
            taken.add(name.lower())
            found.append({"name": name, "separate": g.different_people, "quote": quote, "page": g.page_number})
    return {"groups": found}


def get_pdf(db: Database, request: Request, body: Any) -> Response:
    path = _report_pdf(db, request.path_params["pid"], request.path_params["rid"])
    return FileResponse(path, media_type="application/pdf")


def grounded(doc: ParsedDocument, body: Any) -> tuple[str, int, ParsedDocument | None]:
    """The quote as it stands on its page, the page, and the document unless that page is a scan that only the reviewer can read."""
    quote, page = str(body.get("quote") or "").strip(), body.get("page")
    if len(re.sub(r"\W", "", quote)) < 3:
        raise ValueError("Select the sentence in the PDF that shows this value, then use it as the quote.")
    if not isinstance(page, int) or not 1 <= page <= doc.total_pages:
        raise ValueError(f"Enter a page from 1 to {doc.total_pages}.")
    exact = find_exact_quote(doc.page_text(page) or "", quote)
    if exact is not None:
        return exact, page, doc
    if page not in doc.ocr_needed_pages:
        raise ValueError(f"This quote is not on page {page}. Select it in the PDF, or copy it exactly.")
    if body.get("read_from_scan") is not True:
        raise ValueError("This page is a scan, so the quote cannot be checked. Confirm that you read it on the page.")
    return quote, page, None


def verify(db: Database, request: Request, body: Any) -> Any:
    pid, rid = request.path_params["pid"], request.path_params["rid"]
    doc: ParsedDocument | None = _parse(str(_report_pdf(db, pid, rid)))
    result = _result(db, request)
    value = str(body.get("value") or "").strip()
    quote, page = str(body.get("quote") or "").strip(), body.get("page")
    if not value:
        raise ValueError("Enter the value, or choose Not reported.")
    if value != "not reported":
        quote, page, doc = grounded(doc, body)  # type: ignore[arg-type]
    double_values.save(
        db, pid, str(body.get("field_id")), str(body.get("reviewer_id")), report_id=rid, research_study_id=result.id if result else None, raw_value=value,
        source_quote=quote or None, page_number=page if quote else None, parsed_doc=doc,
    )
    return get_paper(db, request, None)


def propose(db: Database, request: Request, body: Any) -> Any:
    pid, rid = request.path_params["pid"], request.path_params["rid"]
    doc = autopilot.read_with_scans(str(_report_pdf(db, pid, rid)))
    settings = get_settings()
    consent = body.get("consent") is True
    try:
        result = _result(db, request)
        extract_report_data(
            db, pid, rid, doc, research_study_id=result.id if result else None, focus=result.name if result else None,
            settings=settings, cloud_consent_granted=consent,
        )
    except Exception as exc:  # provider libraries raise many unrelated types
        raise ValueError(f"Murph could not propose values. {assistant.explain(exc)}") from exc
    try:
        autopilot.second_reading(db, pid, rid, doc, settings, consent, result)
    except Exception:  # the first reading is saved; the page shows that these numbers were read once
        logging.getLogger(__name__).warning("The second reading failed.", exc_info=False)
    return get_paper(db, request, None)


def _names(db: Database, pid: str) -> dict[str, str]:
    return {r.reviewer_id: r.display_name for r in db.list_reviewers(pid)}


def _record_view(study: CanonicalStudy, state: DerivedScreeningState, names: dict[str, str]) -> dict[str, Any]:
    """A study with its human decision. AI proposals are kept apart, as they never count as decisions."""
    human = state.adjudication_event or (list(state.human_events_by_reviewer.values()) or [None])[-1]
    ai = state.ai_event
    return {
        "id": study.study_id, "title": study.title, "authors": study.authors, "year": study.year, "journal": study.journal,
        "doi": study.doi, "pmid": study.pmid, "abstract": study.abstract,
        "decision": "conflict" if state.has_disagreement else (human.decision.value if human else None),
        "reason": human.rule_code if human else None,
        "note": human.rationale if human else None,
        "final": state.adjudication_event is not None,
        "opinions": [
            {"reviewer": names.get(e.reviewer_id or "", "A reviewer"), "decision": e.decision.value, "reason": e.rule_code, "note": e.rationale}
            for e in state.human_events_by_reviewer.values()
        ] if state.has_disagreement or state.adjudication_event else [],
        "ai": {"decision": ai.decision.value, "reason": ai.rule_code, "quote": ai.evidence_quote, "why": ai.rationale} if ai else None,
    }


def get_screening(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    events: dict[str, list[ScreeningEvent]] = {}
    for event in db.list_screening_events(pid, stage=ScreeningStage.ABSTRACT):
        if event.study_id:
            events.setdefault(event.study_id, []).append(event)
    studies = db.list_canonical_studies(pid)
    mark, names, mine = paper_check.marks(db, pid, studies), _names(db, pid), double.decided_by(db, pid, ScreeningStage.ABSTRACT, request.query_params.get("reviewer"))
    registered = _registrations(db, pid, studies)
    return [mark(_record_view(s, derive_screening_state(events.get(s.study_id, [])), names) | {"mine": s.study_id in mine, "trial": registered.get(s.study_id)}) for s in studies]


def _registrations(db: Database, pid: str, studies: list[CanonicalStudy]) -> dict[str, dict[str, Any]]:
    """What a register says about a trial: its page, how far it is, and whether results are posted there."""
    if not any(r.value in s.sources for s in studies for r in REGISTERS):
        return {}
    study_of = {e.raw_id: e.canonical_study_id for e in db.list_dedup_log(pid)}
    return {
        study_of[r.raw_id]: {"id": r.external_id, "url": r.raw_payload.get("url"), "status": r.raw_payload.get("status") or "", "results": bool(r.raw_payload.get("results"))}
        for r in db.list_raw_records(pid) if r.source_db in REGISTERS and r.raw_id in study_of
    }


def get_order(db: Database, request: Request, body: Any) -> Any:
    """The papers, those most like the included ones first. It learns only from what this reviewer may see: with two of them, from their own decisions."""
    pid = request.path_params["pid"]
    project = require_project(db, pid)
    reviewer, two = request.query_params.get("reviewer"), db.double_screening(pid)
    chosen: dict[str, str] = {}
    for e in db.list_screening_events(pid, stage=ScreeningStage.ABSTRACT, include_waiting=bool(two)):
        if e.study_id and e.source_type != ScreeningEventSource.AI_PROPOSAL and (not two or e.reviewer_id == reviewer):
            chosen[e.study_id] = e.decision.value
    words = " ".join([*(str(getattr(project.pico, f) or "") for f in fields_of(project.pico.framework)), *(c.description for c in project.criteria.inclusion), *keywords.get(db, project)["include"]])
    papers = [(s.study_id, s.title, s.abstract or "") for s in db.list_canonical_studies(pid)]
    return {
        "ids": likely.order(papers, words, {i for i, d in chosen.items() if d != "exclude"}, {i for i, d in chosen.items() if d == "exclude"}),
        "learned": len(chosen),
    }


def get_fulltext(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    read, failed = autopilot.reading(db, pid)
    items = list_fulltext_items(db, pid)
    looked = criteria_check.saved(db, pid)
    asked: dict[str, str] = {}  # what the suggestion for the abstract left open
    if not db.double_screening(pid):
        for e in db.list_screening_events(pid, stage=ScreeningStage.ABSTRACT):
            if e.study_id and e.source_type == ScreeningEventSource.AI_PROPOSAL:
                asked[e.study_id] = open_question(e.rationale)
    registered = _registrations(db, pid, [i.study for i in items])
    mark, names, mine = paper_check.marks(db, pid, [i.study for i in items]), _names(db, pid), double.decided_by(db, pid, ScreeningStage.FULLTEXT, request.query_params.get("reviewer"))
    return [
        mark(_record_view(item.study, item.state, names))
        | {
            "mine": item.study.study_id in mine,
            "report": item.report.report_id if item.report else None,
            "has_pdf": bool(item.report and resolve_pdf_path(db, item.report)),
            "retrieval": item.retrieval.value,
            "retrieval_reason": item.report.retrieval_reason if item.report else None,
            "trial": registered.get(item.study.study_id),
            "read": bool(item.report and item.report.report_id in read),
            "failed": failed.get(item.report.report_id) if item.report else None,
            "to_settle": asked.get(item.study.study_id, ""),
            "checked": {**d, "old": d["old"] or d["file"] != item.report.pdf_path} if item.report and (d := looked.get(item.study.study_id)) else None,
        }
        for item in items
    ]


def save_decision(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    study_id = str(body.get("study_id"))
    stage = ScreeningStage(body.get("stage"))
    decision = ScreeningVerdict(body.get("decision"))
    reason = str(body.get("reason") or "").strip()
    if stage == ScreeningStage.FULLTEXT and decision == ScreeningVerdict.EXCLUDE and not reason:
        raise ValueError("Choose why this paper is excluded. PRISMA reports the reasons.")
    state = (settle if body.get("settle") is True else decide)(
        db, pid, str(body.get("reviewer_id")), stage, decision, study_id,
        rule_code=reason or None, rationale=str(body.get("note") or "").strip() or None,
    )
    study = db.get_canonical_study(study_id)
    assert study is not None  # decide() refuses unknown studies
    return _record_view(study, state, _names(db, pid)) | {"mine": True}


def save_retrieval(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    record_retrieval(db, pid, str(body.get("study_id")), RetrievalStatus(body.get("status")), reason=str(body.get("reason") or ""))
    return {}


def add_fields(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    if "variables" in body:
        return {"created": autopilot.add_variables(db, pid, body["variables"])}
    need_for(kind := OutcomeType(body.get("outcome_type")))
    created = create_outcome_fields(db, pid, str(body.get("outcome") or ""), kind, designs=is_on("designs"))
    return {"created": len(created)}


def add_reviewer(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("Enter your name.")
    reviewer = db.create_reviewer(Reviewer(project_id=pid, display_name=name, role=ReviewerRole.REVIEWER_A))
    return {"id": reviewer.reviewer_id, "name": reviewer.display_name}


def upload_pdf(db: Database, request: Request, body: bytes) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    study_id = request.query_params.get("study_id")
    if study_id:
        report = add_study_pdf(db, pid, study_id, body)
    else:
        report = add_standalone_pdf(db, pid, request.query_params.get("title", ""), body)
    return {"key": report.report_id}


def _is_refused(request: Request, content_type: str) -> bool:
    """Other websites cannot send these content types here without permission, which is never given."""
    origin = request.headers.get("origin")
    return request.headers.get("content-type", "").split(";")[0] != content_type or bool(origin and urlsplit(origin).netloc != request.headers.get("host"))


def _receive_backup(db_path: str) -> Any:
    """A backup can be far larger than the memory, so it goes straight to the disk."""

    def ready(size: int) -> Path:
        with Database(example.shown(db_path)) as db:
            return backup.new_file(db, size)

    def look(path: Path) -> Any:
        with Database(example.shown(db_path)) as db:
            return backup.look(db, path)

    async def endpoint(request: Request) -> Response:
        if _is_refused(request, "application/octet-stream"):
            return JSONResponse({"error": "Request refused."}, status_code=403)
        path = None
        try:
            path = await run_in_threadpool(ready, int(request.headers.get("content-length") or 0))
            with path.open("wb") as out:
                async for part in request.stream():
                    out.write(part)
            return JSONResponse(await run_in_threadpool(look, path))
        except ValueError as exc:
            if path:
                path.unlink(missing_ok=True)
            return JSONResponse({"error": str(exc)}, status_code=400)
        except BaseException:  # the window was closed in between
            if path:
                path.unlink(missing_ok=True)
            raise

    return endpoint


def _endpoint(db_path: str, handler: Any, content_type: str = "application/json") -> Any:
    def call(request: Request, body: Any) -> Response:
        if request.method == "POST":
            network.use_system_proxy()  # a laptop changes networks while the app is open
        with Database(example.shown(db_path)) as db:
            result = handler(db, request, body)
        return result if isinstance(result, Response) else JSONResponse(result)

    async def endpoint(request: Request) -> Response:
        try:
            body: Any = None
            if request.method == "POST":
                if _is_refused(request, content_type):
                    return JSONResponse({"error": "Request refused."}, status_code=403)
                if int(request.headers.get("content-length") or 0) > MAX_PDF_BYTES:
                    raise ValueError("This file is larger than 200 MB.")
                raw = await request.body()
                body = json.loads(raw) if content_type == "application/json" else raw
                if content_type == "application/json" and not isinstance(body, dict):
                    raise ValueError("Request refused.")
            return await run_in_threadpool(call, request, body)
        except NotFound as exc:
            return JSONResponse({"error": str(exc)}, status_code=404)
        except (ValueError, PDFProcessingError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    return endpoint


class _Static(StaticFiles):
    async def get_response(self, path: str, scope: Any) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Content-Security-Policy"] = _CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not path.startswith("assets/"):
            response.headers["Cache-Control"] = "no-cache"  # so an update shows without a forced refresh
        return response


def create_app(db_path: str | Path) -> Starlette:
    path = str(db_path)
    # Made ready here, because the page sends several requests at once and they would lock each other out of a new file
    Database(path).close()
    p = "/api/projects/{pid}"

    def route(url: str, handler: Any, method: str = "GET", content_type: str = "application/json") -> Route:
        return Route(url, _endpoint(path, handler, content_type), methods=[method])

    return Starlette(
        routes=[
            route("/api/projects", projects.get_projects),
            route("/api/projects", setup.create_project, "POST"),
            route("/api/suggest", setup.suggest, "POST"),
            route("/api/settings", preferences.get_preferences),
            route("/api/galaxy", galaxy.get),
            route("/api/galaxy", galaxy.save, "POST"),
            route("/api/settings", preferences.save_preferences, "POST"),
            route("/api/example", lambda db, request, body: example.change(db, path, body), "POST"),
            route("/api/local-ai", local_ai.get_status),
            route("/api/local-ai", local_ai.change, "POST"),
            route("/api/ready", readiness.get),
            route("/api/ready", readiness.change, "POST"),
            route("/api/screening-test", screening_test.get),
            route("/api/screening-test", screening_test.change, "POST"),
            Route("/api/backups", _receive_backup(path), methods=["POST"]),
            route("/api/backups/{key}", backup.restore, "POST"),
            route(p + "/backup.murph", backup.get_backup),
            route("/api/connection", local_ai.check_connection, "POST"),
            route("/api/chats", planner.start, "POST"),
            route("/api/imports", bring.start, "POST"),
            route("/api/imports/{bid}", bring.get),
            route("/api/imports/{bid}", bring.change, "POST"),
            route("/api/imports/{bid}/file", bring.add_file, "POST", "application/octet-stream"),
            route("/api/imports/{bid}/zotero", bring.add_zotero, "POST"),
            route("/api/imports/{bid}/say", bring.say, "POST"),
            route("/api/imports/{bid}/look-up", bring.look_up, "POST"),
            route("/api/imports/{bid}/confirm", bring.confirm, "POST"),
            route(p + "/brought", bring.result),
            route(p + "/brought/numbers", bring.save_numbers, "POST"),
            route(p + "/brought/undo", bring.undo, "POST"),
            route(p + "/brought/compare", bring.compare),
            route("/api/library", starmap.get_library),
            route("/api/library/citations", starmap.find_citations, "POST"),
            route("/api/library/paper", starmap.get_paper),
            route("/api/library/add", starmap.add_missed, "POST"),
            route("/api/references", libraries.get_references),
            route("/api/references/paper", libraries.get_paper),
            route("/api/references/paper", libraries.save_paper, "POST"),
            route("/api/references/add", references.add, "POST"),
            route("/api/references/edit", references.edit, "POST"),
            route("/api/references/duplicates", references.duplicates),
            route("/api/references/merge", references.merge, "POST"),
            route("/api/references/searches", references.change_searches, "POST"),
            route("/api/references/own-pdf", references.add_own_pdf, "POST", "application/pdf"),
            route("/api/references/own-pdf/{key}", references.get_own_pdf),
            route("/api/references/find-pdf", references.find_pdf, "POST"),
            route("/api/references/take-download", references.take_download, "POST"),
            route("/api/references/pdfs", references.get_pdfs),
            route("/api/references/cite", libraries.cite, "POST"),
            route("/api/references/export/{format}", libraries.get_file),
            route("/api/libraries", libraries.change_library, "POST"),
            route("/api/libraries/papers", libraries.change_papers, "POST"),
            route("/api/libraries/import", libraries.import_file, "POST", "application/octet-stream"),
            route("/api/references/pdf", starmap.add_pdf, "POST", "application/pdf"),
            route(p, get_project),
            route(p + "/state", projects.change, "POST"),
            route("/api/conversations", conversations.get_all),
            route(p + "/conversations", conversations.get_list),
            route(p + "/conversations/{cid}", conversations.get_one),
            route(p + "/conversations/{cid}", conversations.note, "POST"),
            route(p + "/chat", planner.get),
            route(p + "/chat", planner.send, "POST"),
            route(p + "/chat/confirm", planner.confirm, "POST"),
            route(p + "/keywords", keywords.change, "POST"),
            route(p + "/citations", citations.get_counts),
            route(p + "/citations/{format}", citations.get_file),
            route(p + "/auto", autopilot.get_state),
            route(p + "/auto/job", autopilot.get_job),
            route(p + "/auto/run", autopilot.run, "POST"),
            route(p + "/auto/stop", autopilot.stop, "POST"),
            route(p + "/auto/screening", autopilot.confirm_screening, "POST"),
            route(p + "/auto/check", screen_help.change_check, "POST"),
            route(p + "/auto/practice", practice.change_abstracts, "POST"),
            route(p + "/auto/practice-papers", practice.change_papers, "POST"),
            route(p + "/known-papers", known.check, "POST"),
            route(p + "/auto/table", autopilot.get_table),
            route(p + "/auto/table.csv", autopilot.get_table_file),
            route(p + "/missed", starmap.get_missed),
            route(p + "/values", export.get_values),
            route(p + "/extracted.xlsx", export.get_workbook),
            route(p + "/extracted.csv", export.get_statistics_file),
            route(p + "/auto/papers/{rid}", autopilot.get_values),
            route(p + "/auto/papers/{rid}", autopilot.confirm_values, "POST"),
            route(p + "/assistant", assistant.ask, "POST"),
            route(p + "/assistant/apply", assistant.apply, "POST"),
            route(p + "/protocol", setup.get_protocol),
            route(p + "/protocol", setup.save_protocol, "POST"),
            route(p + "/search", setup.get_search),
            route(p + "/search", setup.run_search, "POST"),
            route(p + "/search-report.docx", search_report.get_report),
            route(p + "/search-words", search_words.change, "POST"),
            route(p + "/import", setup.import_file, "POST", "application/octet-stream"),
            route(p + "/search/runs/{rid}", setup.edit_run, "POST"),
            route("/api/zotero", from_zotero.get_collections),
            route(p + "/zotero", from_zotero.bring_papers, "POST"),
            route(p + "/zotero/pdf", from_zotero.bring_pdf, "POST"),
            route(p + "/duplicates", setup.settle_pair, "POST"),
            route(p + "/analysis", analysis.get_analysis),
            route(p + "/analysis", analysis.run_analysis, "POST"),
            route(p + "/analysis/check", analysis.check_analysis, "POST"),
            route(p + "/dataset", analysis.get_dataset),
            route(p + "/risk-of-bias", appraisal.get_rob),
            route(p + "/risk-of-bias", appraisal.save_rob, "POST"),
            route(p + "/risk-of-bias/suggest", appraisal.suggest_rob, "POST"),
            route(p + "/final-check", final_check.get),
            route(p + "/same-people", analysis.settle_trial, "POST"),
            route(p + "/still-fits", dependencies.still_fits, "POST"),
            route(p + "/final-check/papers", paper_check.check, "POST"),
            route(p + "/files", files.get_files),
            route(p + "/files.zip", files.get_zip),
            route("/api/pictures", files.keep_picture, "POST", "image/png"),
            route("/api/pictures/{key}/{name}", files.get_picture),
            route(p + "/risk-of-bias.xlsx", files.get_rob_table),
            route(p + "/risk-of-bias/{tool}.svg", appraisal.get_rob_figure),
            route(p + "/draft", draft.get_draft),
            route(p + "/draft.docx", draft.get_document),
            route(p + "/summary", summary.get_summary),
            route(p + "/summary.xlsx", summary.get_summary_file),
            route(p + "/summary.docx", summary.get_document),
            route(p + "/models", models.get_forms),
            route(p + "/models", models.run, "POST"),
            route(p + "/models/rows", models.get_rows),
            route(p + "/models/{aid}", models.get),
            route(p + "/models/{aid}/{name}", models.get_file),
            route(p + "/accuracy/{aid}", accuracy.get),
            route(p + "/accuracy/{aid}/{name}", accuracy.get_file),
            route(p + "/analysis/{aid}/further", further.get_further),
            route(p + "/analysis/{aid}/further.xlsx", further.get_file),
            route(p + "/analysis/{aid}/contour.svg", further.get_contour),
            route(p + "/analysis/{aid}/cumulative.svg", further.get_cumulative_plot),
            route(p + "/analysis/{aid}/influence.svg", further.get_influence_plot),
            route(p + "/analysis/{aid}/tsa", further.get_tsa),
            route(p + "/analysis/{aid}/fragility", further.get_fragility),
            route(p + "/analysis/{aid}/tsa.svg", further.get_tsa_plot),
            route(p + "/analysis/{aid}/tsa.R", further.get_tsa_plot),
            route(p + "/analysis/{aid}/bayes", further.get_bayes),
            route(p + "/analysis/{aid}/bayes.svg", further.get_bayes_file),
            route(p + "/analysis/{aid}/bayes.R", further.get_bayes_file),
            route(p + "/analysis/{aid}/rve", further.get_rve),
            route(p + "/analysis/{aid}/rve.R", further.get_rve_code),
            route(p + "/analysis/{aid}/gosh", further.get_gosh),
            route(p + "/analysis/{aid}/gosh.svg", further.get_gosh_file),
            route(p + "/analysis/{aid}/gosh.R", further.get_gosh_file),
            route(p + "/analysis/{aid}/regression", further.run_regression, "POST"),
            route(p + "/analysis/{aid}/regression/{run}/bubble.svg", further.get_bubble),
            route(p + "/analysis/{aid}/baseline", summary.set_baseline, "POST"),
            route(p + "/analysis/{aid}/direction", direction.set_direction, "POST"),
            route(p + "/analysis/{aid}/grade", appraisal.rate, "POST"),
            route(p + "/analysis/{aid}", analysis.get_result),
            route(p + "/analysis/{aid}/{name}", analysis.get_result_file),
            route(p + "/prisma.svg", analysis.get_prisma),
            route(p + "/fields", variables.get_list),
            route(p + "/fields", add_fields, "POST"),
            route(p + "/fields/{fid}", variables.change, "POST"),
            route(p + "/reviewers", add_reviewer, "POST"),
            route(p + "/protocol.docx", protocol_report.get_report),
            route(p + "/visual-summary.svg", visual_summary.get_file),
            route(p + "/slides.pptx", slides.get_file),
            route(p + "/ask-papers", ask_papers.get_questions),
            route(p + "/ask-papers", ask_papers.start, "POST"),
            route(p + "/ask-papers/{qid}/remove", ask_papers.remove, "POST"),
            route(p + "/included-studies.docx", study_table.get_table),
            route(p + "/excluded-studies.docx", excluded_table.get_table),
            route(p + "/prisma-checklist.docx", checklists.get_prisma_file),
            route(p + "/advice", advice.get),
            route(p + "/advice", advice.say, "POST"),
            route(p + "/ai-mode", advice.change_mode, "POST"),
            route(p + "/prepare", autopilot.prepare, "POST"),
            route(p + "/doubts", screen_review.get_doubts),
            route(p + "/doubts", screen_review.confirm, "POST"),
            route(p + "/own-check", own_check.get),
            route(p + "/own-check", own_check.change, "POST"),
            route(p + "/screening-score", screen_review.get_score),
            route(p + "/weights", criteria_check.get_weights),
            route(p + "/weights", criteria_check.set_weight, "POST"),
            route(p + "/fulltext/criteria", criteria_check.start, "POST"),
            route(p + "/risk-of-bias/draft", drafts.start_bias, "POST"),
            route(p + "/review", drafts.get_review),
            route(p + "/prisma-checklist", sentences.get),
            route(p + "/prisma-checklist", sentences.save, "POST"),
            route(p + "/amstar", checklists.get_amstar),
            route(p + "/amstar", checklists.save_amstar, "POST"),
            route(p + "/amstar-2.docx", checklists.get_amstar_file),
            route(p + "/review.rm5", files.get_revman),
            route(p + "/use-of-ai.docx", ai_statement.get_file),
            route(p + "/double", double.get),
            route(p + "/double", double.change, "POST"),
            route(p + "/reviewers.xlsx", double.get_table),
            route(p + "/pdfs", upload_pdf, "POST", "application/pdf"),
            route(p + "/pdfs/match", dropbox.match, "POST", "application/pdf"),
            route(p + "/today", today.get_today),
            route(p + "/search/again", search_again.run, "POST"),
            route(p + "/search/look/aside", search_again.put_aside, "POST"),
            route("/api/search-looks", search_again.get_looks),
            route("/api/search-looks", search_again.start_looks, "POST"),
            route(p + "/search/step", search_rounds.step, "POST"),
            route(p + "/numbers", paper_numbers.get),
            route(p + "/numbers", paper_numbers.look_up, "POST"),
            route("/api/reference-check/read", ref_check.read_text, "POST"),
            route("/api/reference-check/file", ref_check.read_file, "POST", "application/octet-stream"),
            route("/api/reference-check", ref_check.check, "POST"),
            route("/api/reference-check/keep", ref_check.keep, "POST"),
            route(p + "/search/citations", citation_search.look),
            route(p + "/search/citations", citation_search.run, "POST"),
            route(p + "/screening", get_screening),
            route(p + "/screening/order", get_order),
            route(p + "/fulltext", get_fulltext),
            route(p + "/decisions", save_decision, "POST"),
            route(p + "/retrieval", save_retrieval, "POST"),
            route(p + "/papers/{rid}", get_paper),
            route(p + "/papers/{rid}/pdf", get_pdf),
            route(p + "/papers/{rid}/results", add_paper_result, "POST"),
            route(p + "/papers/{rid}/results/find", find_paper_results, "POST"),
            route(p + "/papers/{rid}/verify", verify, "POST"),
            route(p + "/papers/{rid}/convert", conversions.convert, "POST"),
            route(p + "/papers/{rid}/figure", figures.read, "POST"),
            route(p + "/papers/{rid}/propose", propose, "POST"),
            Route("/licences.txt", lambda _: Response(licences.full_text(), media_type="text/plain; charset=utf-8")),
            Mount("/", _Static(directory=STATIC, html=True, check_dir=False)),
        ],
        # Stops other websites from reaching this server through a domain name they control
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])],
    )


def serve(db_path: str | Path, port: int = 8600, *, open_browser: bool = True) -> None:
    import signal
    import sys
    import threading
    import webbrowser

    import uvicorn

    url = f"http://127.0.0.1:{port}"
    # Ends in the normal way, so that the local AI is stopped too
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    network.prepare()
    local_ai.start_if_chosen()
    print(f"Murph is running at {url}. Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(create_app(db_path), host="127.0.0.1", port=port, log_level="warning")
