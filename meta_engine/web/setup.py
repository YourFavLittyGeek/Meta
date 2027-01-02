"""API handlers for starting a project, its protocol, searching, and duplicates."""

from __future__ import annotations

import re
import tempfile
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
from starlette.requests import Request

from meta_engine.connectors.clinicaltrials import ClinicalTrialsClient
from meta_engine.connectors.europepmc import EuropePMCClient
from meta_engine.connectors.file_importer import import_records_from_path
from meta_engine.connectors.gated import EmbaseConnector, ScopusConnector, WoSConnector
from meta_engine.connectors.more_sources import EXTRA_CLIENTS
from meta_engine.connectors.openalex import KEYLESS_PREVIEW_LIMIT, OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import translate_raw_query
from meta_engine.core import network
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.frameworks import FIELDS, FRAMEWORKS, fields_of
from meta_engine.core.logging_utils import redact_secrets
from meta_engine.core.models import (
    DATABASES,
    PICO,
    REGISTERS,
    Criteria,
    Criterion,
    Project,
    RawRecord,
    SearchMethod,
    SearchRun,
    SourceDB,
)
from meta_engine.core.services import (
    create_project_with_protocol,
    update_project_protocol,
)
from meta_engine.pipeline.deduplicator import (
    confirm_duplicate_pair,
    deduplicate_project,
    find_open_duplicate_studies,
    reject_duplicate_pair,
)
from meta_engine.web import citation_search, known, search_again, search_words
from meta_engine.web.common import require_project
from meta_engine.web.intent import suggest_setup

MAX_RECORDS = 10_000
_CLIENTS = {
    SourceDB.PUBMED: PubMedClient,
    SourceDB.OPENALEX: OpenAlexClient,
    SourceDB.EUROPEPMC: EuropePMCClient,
    SourceDB.CTGOV: ClinicalTrialsClient,
    SourceDB.SCOPUS: ScopusConnector,
    SourceDB.WOS: WoSConnector,
    SourceDB.EMBASE: EmbaseConnector,
    **EXTRA_CLIENTS,
}


def suggest(db: Database, request: Request, body: Any) -> Any:
    text = str(body.get("text") or "").strip()
    if not text:
        raise ValueError("Type what you want to work on.")
    return suggest_setup(text[:2000])


def _year(value: Any, name: str) -> int | None:
    if value in (None, ""):
        return None
    if not str(value).isdigit() or not 1800 <= int(value) <= 2200:
        raise ValueError(f"{name} must be a year, for example 2015.")
    return int(value)


def _question(body: Any, base: PICO) -> PICO:
    framework = body.get("framework")
    if framework not in FRAMEWORKS:
        raise ValueError("Choose the type of question.")
    given = body.get("elements") or {}
    names = fields_of(framework)
    start, end = _year(body.get("start_year"), "The first year"), _year(body.get("end_year"), "The last year")
    if start and end and start > end:
        raise ValueError("The first year is after the last year.")
    return base.model_copy(update={
        "framework": framework, **{n: str(given.get(n) or "").strip() for n in names}, "start_year": start, "end_year": end,
    })


def _rules(rows: Any, kind: str, used: set[str]) -> list[Criterion]:
    """Keep existing codes, because earlier decisions refer to them, and never reuse a retired one."""
    prefix = "I" if kind == "include" else "E"
    number = max((int(m[1]) for c in used if (m := re.fullmatch(rf"{prefix}(\d+)", c))), default=0)
    rules = []
    for row in rows or []:
        text, code = str(row.get("text") or "").strip(), str(row.get("code") or "")
        if not text:
            continue
        if code not in used:
            number += 1
            code = f"{prefix}{number}"
        rules.append(Criterion(code=code, kind=kind, description=text))  # type: ignore[arg-type]
    return rules


def _criteria(body: Any, used: set[str]) -> Criteria:
    return Criteria(
        inclusion=_rules(body.get("inclusion"), "include", used), exclusion=_rules(body.get("exclusion"), "exclude", used)
    )


def create_project(db: Database, request: Request, body: Any) -> Any:
    title = str(body.get("title") or "").strip()
    if not title:
        raise ValueError("Give the project a title.")
    project, _ = create_project_with_protocol(
        db, title=title, research_question=str(body.get("question") or ""), pico=_question(body, PICO()), criteria=_criteria(body, set())
    )
    return {"id": project.project_id}


def get_protocol(db: Database, request: Request, body: Any) -> Any:
    project = require_project(db, request.path_params["pid"])
    pico = project.pico
    return {
        "question": project.research_question,
        "framework": pico.framework,
        "elements": {n: getattr(pico, n) for n in FIELDS},
        "start_year": pico.start_year,
        "end_year": pico.end_year,
        "inclusion": [{"code": c.code, "text": c.description} for c in project.criteria.inclusion],
        "exclusion": [{"code": c.code, "text": c.description} for c in project.criteria.exclusion],
        "versions": [
            {"number": v.version_number, "date": v.created_at, "note": v.amendment_note}
            for v in reversed(db.list_protocol_versions(project.project_id))
        ],
    }


def save_protocol(db: Database, request: Request, body: Any) -> Any:
    project = require_project(db, request.path_params["pid"])
    note = str(body.get("note") or "").strip()
    if not note:
        raise ValueError("Say why the protocol changes. The reason is kept with the new version.")
    used = {
        c.code for v in db.list_protocol_versions(project.project_id) for c in (*v.criteria.inclusion, *v.criteria.exclusion)
    }
    update_project_protocol(
        db, project.project_id, research_question=str(body.get("question") or ""),
        pico=_question(body, project.pico), criteria=_criteria(body, used), amendment_note=note,
    )
    return get_protocol(db, request, None)


def _pending_pairs(db: Database, project: Project) -> dict[str, Any]:
    def view(record: RawRecord) -> dict[str, Any]:
        return {
            "id": record.raw_id, "title": record.title, "authors": record.authors, "year": record.year,
            "journal": record.journal, "doi": record.doi, "source": record.source_db.value,
        }

    pairs, total = find_open_duplicate_studies(db, project.project_id)
    return {"total": total, "pairs": [{"score": round(score), "a": view(a), "b": view(b)} for score, a, b in pairs]}


def _in_place(pico: PICO, source: SourceDB, query: str) -> str | None:
    """The search limited to papers naming the place. It finds fewer papers, so it is offered as a choice."""
    places = [p.replace('"', "").strip() for p in pico.context.split(",") if p.strip()] if "context" in fields_of(pico.framework) else []
    if not places or not query or source not in (SourceDB.PUBMED, SourceDB.OPENALEX):
        return None
    # Authors' addresses often name the country when the abstract does not
    words = [f'"{p}"{tag}' for p in places for tag in (("[tiab]", "[ad]") if source == SourceDB.PUBMED else ("",))]
    return f"({' OR '.join(words)}) AND {query}"


def get_search(db: Database, request: Request, body: Any) -> Any:
    project = require_project(db, request.path_params["pid"])
    active = get_settings().active_api_connectors()
    runs = db.list_search_runs(project.project_id)
    records = db.list_raw_records(project.project_id)
    saved, again = Counter(r.run_id for r in records), search_again.known(db, project.project_id)
    had = {i: int(p["known"]) for i, p in again.items()}  # by run, the records that were not saved a second time
    # Records from the original app may still be waiting for the exact-match step
    if len(records) > len(db.list_dedup_log(project.project_id)):
        deduplicate_project(db, project.project_id, auto_merge_fuzzy=False)
    return {
        "words": search_words.view(db, project),
        "look": search_again.last_look(db, project.project_id),
        "place": project.pico.context if "context" in fields_of(project.pico.framework) else "",
        "sources": [
            {
                "id": s.value,
                "online": bool(active.get(s.value)),
                "cap": KEYLESS_PREVIEW_LIMIT if s == SourceDB.OPENALEX and not (get_settings().openalex_api_key or "").strip() else None,
                "query": (query := search_words.suggested(db, project, s)),
                "in_place": _in_place(project.pico, s, query),
                "last_query": next((r.query_string for r in reversed(runs) if r.source_db == s and r.method == SearchMethod.API), None),
            }
            for s in (*DATABASES, *REGISTERS)
        ],
        "runs": [
            {
                "id": r.run_id, "source": r.source_db.value, "date": r.executed_at, "query": r.query_string, "citations": r.method == SearchMethod.CITATIONS,
                "file": r.source_filename, "found": r.raw_hit_count, "searched": (r.started_at or "")[:10] if r.source_filename else "",
                "saved": saved[r.run_id], "known": had.get(r.run_id),
                "partial": bool(r.is_partial) or saved[r.run_id] + had.get(r.run_id, 0) < r.raw_hit_count or r.status.value in ("failed", "partial", "running"), "error": r.error_details,
            }
            for r in reversed(runs)
        ],
        "cite": bool(citation_search._seeds(db, project.project_id)[0]),
        "again": [s.value for s in search_again.last_runs(runs) if active.get(s.value)],
        "studies": len(db.list_canonical_studies(project.project_id)),
        "records": len(records),
        "duplicates": _pending_pairs(db, project),
        "known": known.saved(db, project.project_id, records),
    }


def run_search(db: Database, request: Request, body: Any) -> Any:
    project = require_project(db, request.path_params["pid"])
    source = SourceDB(body.get("source"))
    checked = translate_raw_query(str(body.get("query") or ""), source)
    if not checked.translated_query:
        raise ValueError("The search is empty. Fill in the question first, or type a search.")
    if not checked.is_valid:
        raise ValueError(f"The search has a mistake: {'; '.join(checked.errors)}")
    limit = body.get("limit")
    if not isinstance(limit, int) or not 1 <= limit <= MAX_RECORDS:
        raise ValueError(f"The most records to fetch must be from 1 to {MAX_RECORDS}.")
    fetch(db, project.project_id, source, checked.translated_query, limit)
    deduplicate_project(db, project.project_id, auto_merge_fuzzy=False)
    return get_search(db, request, None)


def fetch(db: Database, pid: str, source: SourceDB, query: str, limit: int) -> SearchRun:
    if source not in _CLIENTS:
        raise ValueError("This source cannot be searched from here. Import its results from a file.")
    try:
        with _CLIENTS[source](settings=get_settings()) as client:
            run, _ = client.fetch_and_store(db, pid, query, max_records=limit)
            return run
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"The database refused the search (error {exc.response.status_code}). Check the search, or try again later.") from exc
    except httpx.HTTPError as exc:
        raise ValueError(f"The database could not be reached. {network.explain(exc)}") from exc
    except (RuntimeError, OSError) as exc:
        raise ValueError(f"The search failed: {redact_secrets(str(exc))}") from exc


def read_upload(name: str, body: bytes, read: Callable[[Path], list[Any]]) -> list[Any]:
    """Read an uploaded reference file with `read`, and say in plain words what is wrong with it."""
    name = Path(name.replace("\\", "/")).name
    if Path(name).suffix.lower() not in (".ris", ".txt", ".nbib", ".bib", ".xml", ".enw", ".csv", ".xlsx", ".xls"):
        raise ValueError("Choose a RIS, BibTeX, EndNote, NBIB, plain text, CSV or Excel file.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / name
        path.write_bytes(body)
        try:
            if not (records := read(path)):
                raise ValueError("No records were found in this file.")
            return records
        except ValueError:
            raise
        except Exception as exc:  # the readers raise many unrelated types on damaged files
            raise ValueError(f"This file could not be read: {exc}") from exc


def import_file(db: Database, request: Request, body: bytes) -> Any:
    project = require_project(db, request.path_params["pid"])
    source = SourceDB(request.query_params.get("source"))
    made: list[str] = []

    def read(path: Path) -> list[Any]:
        run, records = import_records_from_path(db, project.project_id, path, source)
        made.append(run.run_id)
        return records

    with db.transaction():  # a file without records must not be logged as a search
        read_upload(request.query_params.get("name", ""), body, read)
    deduplicate_project(db, project.project_id, auto_merge_fuzzy=False)
    return get_search(db, request, None) | {"imported": made[-1]}


def edit_run(db: Database, request: Request, body: Any) -> Any:
    """The search behind an imported file, as it was typed on the database's own site, and the day it was run there. PRISMA-S asks for both."""
    project = require_project(db, request.path_params["pid"])
    run = next((r for r in db.list_search_runs(project.project_id) if r.run_id == request.path_params["rid"]), None)
    if run is None:
        raise ValueError("This search is not in the project.")
    if run.method in (SearchMethod.API, SearchMethod.CITATIONS):
        raise ValueError("Murph ran this search itself, so its words cannot be changed.")
    query = str(body.get("query") or "").strip()[:20_000] or None
    day = str(body.get("date") or "").strip()[:10] or None
    if day:
        try:
            if not re.fullmatch(r"(?:19|20)\d\d-\d\d-\d\d", day) or date.fromisoformat(day) > date.today() + timedelta(days=1):
                raise ValueError
        except ValueError:
            raise ValueError("Give the date of the search as a day that has passed, such as 2026-12-30.") from None
    with db.transaction():
        db.update_search_run_text(run.run_id, query_string=query, searched_on=day)
    return get_search(db, request, None)


def settle_pair(db: Database, request: Request, body: Any) -> Any:
    project = require_project(db, request.path_params["pid"])
    same = body.get("same")
    if not isinstance(same, bool):
        raise ValueError("Say whether these are the same study.")
    settle = confirm_duplicate_pair if same else reject_duplicate_pair
    settle(db, project.project_id, str(body.get("a")), str(body.get("b")), reason="Checked by hand")
    return {}
