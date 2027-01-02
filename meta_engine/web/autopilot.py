"""Automatic mode: the AI does each step of a review, then stops until the reviewer has confirmed it.

    plan -> search and screen -> get PDFs -> read them -> table

Work runs in the background, one job per project. Where a project stands is always worked out
from what is saved, so closing the app loses nothing: a stopped step goes on with what is left.
AI output is stored as suggestions only. Decisions and values count once `confirm_*` records them
under the reviewer's name.
"""

from __future__ import annotations

import copy
import csv
import io
import json
import logging
import math
import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx
from pydantic import BaseModel
from starlette.requests import Request
from starlette.responses import Response

from meta_engine.connectors.open_access import OpenAccessClient
from meta_engine.connectors.query_builder import translate_raw_query
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.logging_utils import redact_secrets
from meta_engine.core.models import (
    ExtractionField,
    FieldDataType,
    RetrievalStatus,
    ScreeningEvent,
    ScreeningStage,
    ScreeningVerdict,
    SourceDB,
)
from meta_engine.core.normalize import strip_code_fences
from meta_engine.pipeline import ocr
from meta_engine.pipeline.checks import read_again
from meta_engine.pipeline.deduplicator import find_open_duplicate_studies
from meta_engine.pipeline.extractor import (
    ONE_GROUP,
    ValueState,
    _in_groups,
    build_extraction_backend,
    classify_value_state,
    extract_report_data,
    record_human_verification,
)
from meta_engine.pipeline.fulltext import add_study_pdf, decide, list_fulltext_items, record_retrieval, resolve_pdf_path
from meta_engine.pipeline.pdf_parser import ParsedDocument, PDFProcessingError, parse_pdf
from meta_engine.pipeline.results import WHOLE, Result, list_results
from meta_engine.pipeline.screener import (
    _call_with_retries,
    _is_transient_error,
    build_screening_backend,
    derive_screening_state,
    screen_abstracts,
)
from meta_engine.web import assistant, known, paper_check, practice, screen_help, setup, starmap
from meta_engine.web.common import NotFound, require_project

SOURCES = ("pubmed", "openalex", "europepmc")
MAX_PER_DATABASE = 2000
NOT_FREE = "No free PDF was found."
TYPES = {
    "text": FieldDataType.STRING, "number": FieldDataType.FLOAT, "whole number": FieldDataType.INTEGER,
    "yes or no": FieldDataType.BOOLEAN, "choice": FieldDataType.CATEGORICAL,
}


# --- Talking to the AI ---------------------------------------------------------------------------


def _ai_call(settings: Any, consent: bool, prompt: str, schema: type[BaseModel], job: Job | None = None) -> Any:
    try:
        backend = build_extraction_backend(settings, cloud_consent_granted=consent)
        if job:
            backend = job.watch(backend)
        try:
            raw = _call_with_retries(backend, prompt, schema, max_retries=2, backoff_seconds=settings.llm_retry_backoff_seconds)
        finally:
            backend.close()  # type: ignore[attr-defined]
        return schema.model_validate(json.loads(strip_code_fences(raw)))
    except Stopped:
        raise
    except Exception as exc:  # provider libraries raise many unrelated types
        if type(exc).__name__ == "ValidationError":
            raise ValueError("The AI gave an answer that could not be read. Try again.") from exc
        raise ValueError(assistant.explain(exc)) from exc


def _require_ai(consent: bool) -> Any:
    settings = get_settings()
    if not settings.llm_ready:
        raise ValueError("Set up the AI in Settings first.")
    if not settings.llm_stays_local and not consent:
        raise ValueError(f"Agree to send this to {assistant.provider_name()} first.")
    return settings


def _name(text: str) -> str:
    text = " ".join(text.replace("_", " ").split())
    return text[:1].upper() + text[1:]


def add_variables(db: Database, project_id: str, rows: Any) -> int:
    """Create the reviewer's own extraction fields, leaving out names that exist."""
    taken = {f.name.lower() for f in db.list_extraction_fields(project_id)}
    created = 0
    for row in rows if isinstance(rows, list) else []:
        name = " ".join(str(row.get("name") or "").split())[:200]
        if not name or name.lower() in taken:
            continue
        kind = TYPES.get(str(row.get("type")))
        if kind is None:
            raise ValueError(f"Choose the type of {name}.")
        options = [o.strip() for o in str(row.get("options") or "").split(",") if o.strip()]
        if kind == FieldDataType.CATEGORICAL and len(options) < 2:
            raise ValueError(f"Give {name} at least two choices, with commas between them.")
        when, who = (" ".join(str(row.get(k) or "").split())[:100] for k in ("when", "who"))
        for group in ("treatment group", "control group") if who == "each group" else (who,):
            full = f"{name}, {group.split()[0]}" if who == "each group" else name
            if full.lower() in taken:
                continue
            taken.add(full.lower())
            meaning = [str(row.get("description") or "").strip().rstrip(".")[:500], f"Time point: {when}" if when else "", f"{ONE_GROUP}{group}" if group else ""]
            db.create_extraction_field(ExtractionField(
                project_id=project_id, name=full, data_type=kind, description=". ".join(m for m in meaning if m),
                unit=str(row.get("unit") or "").strip()[:40] or None, allowed_values=options if kind == FieldDataType.CATEGORICAL else None,
            ))
            created += 1
    return created


def is_automatic(db: Database, project_id: str) -> bool:
    return any(e.entity_type == "autopilot" for e in db.list_audit_events(project_id))


# --- Background work -----------------------------------------------------------------------------


class Stopped(Exception):
    pass


@dataclass
class Job:
    kind: str
    step: str = ""
    done: int = 0
    total: int = 0
    error: str = ""
    failed: dict[str, str] = field(default_factory=dict)  # paper key -> why it could not be read
    began: float = field(default_factory=time.monotonic)
    paper: str = ""  # study id of the paper being read
    paper_began: float = 0.0
    asked: int = 0  # questions answered for this paper
    expected: int = 0
    asking: float = 0.0  # when the question that is open now was asked
    share: float = 0.0  # how much of this paper is done, 0 to 1. It never goes back
    stop: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def show(self, step: str, done: int = 0, total: int = 0) -> None:
        if self.stop.is_set():
            raise Stopped
        self.step, self.done, self.total = step, done, total

    def open_paper(self, study_id: str, expected: int = 0) -> None:
        self.paper, self.paper_began, self.asked, self.expected, self.share = study_id, time.monotonic(), 0, expected, 0.0

    def advance(self, share: float) -> None:
        self.share = max(self.share, min(share, 0.97))

    def during(self, work: Callable[[], Any], cancel: Callable[[], None] | None = None) -> Any:
        """Runs work that cannot be interrupted beside this thread, so that Stop does not have to wait for it."""
        result: dict[str, Any] = {}
        ended = threading.Event()

        def run() -> None:
            try:
                result["value"] = work()
            except BaseException as exc:  # raised again below, in the thread that waits
                result["error"] = exc
            ended.set()

        if self.stop.is_set():
            raise Stopped
        threading.Thread(target=run, daemon=True).start()
        while not ended.wait(0.2):
            if self.stop.is_set():
                if cancel:
                    cancel()
                raise Stopped
        if "error" in result:
            raise result["error"]
        return result["value"]

    def _after(self, answers: int) -> float:
        return min(0.97, 0.15 + 0.85 * answers / max(self.expected, answers + 1))

    def watch(self, backend: Any) -> Any:
        """The same AI, but Stop works while it is still answering, which can take minutes, and its answers are counted."""
        watched = copy.copy(backend)
        ask = watched.generate_json

        def generate_json(prompt: str, schema: type[BaseModel]) -> str:
            self.asking = time.monotonic()
            try:
                answer = self.during(lambda: ask(prompt, schema), getattr(watched, "cancel", None))
            finally:
                self.asking = 0.0
            self.asked += 1
            self.advance(self._after(self.asked))
            return str(answer)

        watched.generate_json = generate_json
        return watched

    def view(self) -> dict[str, Any]:
        now, left, share = time.monotonic(), None, self.share
        if (asking := self.asking) and share:
            # Nobody knows how long an answer takes, so the bar slows down before the next step, and never reaches it
            share += 0.8 * max(0.0, self._after(self.asked + 1) - share) * (1 - math.exp(-(now - asking) / 90))
        if self.kind in ("read", "read_new", "practice_read", "fill", "bias", "prepare", "criteria") and self.running and self.done:
            pace = (self.paper_began - self.began) / self.done
            left = max(0, round(pace * (self.total - self.done) - (now - self.paper_began)))
        return {
            "running": self.running, "kind": self.kind, "step": self.step, "done": self.done, "total": self.total, "error": self.error,
            "paper": self.paper if self.running else "", "asked": self.asked, "share": round(share, 3),
            "seconds": round(now - self.paper_began) if self.paper_began else 0, "left": left, "failed": len(self.failed),
        }

    def wait(self, seconds: float) -> None:
        if self.stop.wait(seconds):
            raise Stopped


_jobs: dict[tuple[str, str], Job] = {}
_lock = threading.Lock()


def _key(db: Database, pid: str) -> tuple[str, str]:
    return str(db.db_path.resolve()), pid


def _start(db: Database, pid: str, kind: str, work: Callable[[Database, Job], None]) -> None:
    key = _key(db, pid)

    def run() -> None:
        try:
            with Database(key[0]) as own:
                work(own, job)
        except Stopped:
            pass
        except Exception as exc:  # shown on the page, since nobody sees a thread fail
            job.error = str(exc) if type(exc) is ValueError else assistant.explain(exc)

    with _lock:
        old = _jobs.get(key)
        if old and old.running:
            raise ValueError("Murph is still working on this project.")
        job = Job(kind, thread=threading.Thread(target=run, daemon=True))
        _jobs[key] = job
        job.thread.start()  # type: ignore[union-attr]


def stop(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    job = _jobs.get(_key(db, pid))
    if job:
        job.stop.set()
        if job.thread:
            job.thread.join(1.5)  # so that the page shows at once that it ended
    return get_state(db, request, None)


def get_job(db: Database, request: Request, body: Any) -> Any:
    """Only the progress. The page asks for it every second, so it stays small."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    job = _jobs.get(_key(db, pid))
    return (job or Job("")).view()


def _screen(db: Database, job: Job, pid: str, consent: bool, only: set[str] | None = None, rescreen: bool = False) -> None:
    settings = _require_ai(consent)
    events = _events(db, pid)
    left = len(only or ()) if rescreen else assistant._unscreened(db, pid) if only is None else len(only - set(events))
    if not left:
        return
    job.show("Reading the abstracts", 0, left)
    backend = build_screening_backend(settings, cloud_consent_granted=consent)
    try:
        screen_abstracts(
            db, pid, backend=job.watch(backend), settings=settings, only=only, rescreen=rescreen, cloud_consent_granted=consent,
            twice=settings.screen_twice, examples=screen_help.examples(db, pid, events)[0],
            max_retries=4, backoff_seconds=6.0,
            sleep_fn=job.wait, progress_callback=lambda _b, _t, done: job.show("Reading the abstracts", done, left),
        )
    finally:
        backend.close()  # type: ignore[attr-defined]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{4,}", text.lower()))


def _is_this_paper(title: str, doc: ParsedDocument, unreadable: bool = True) -> bool:
    """Guards against a wrong link: most words of the title must be on the first pages. Scans cannot be checked, so `unreadable` decides."""
    wanted = _words(title)
    text = " ".join(doc.page_text(n) or "" for n in range(1, min(doc.total_pages, 3) + 1)).lower()
    if not wanted or len(text) < 200:
        return unreadable
    squeezed = re.sub(r"[\W\d_]+", "", text)  # words broken at a line end still count
    return sum(w in squeezed for w in wanted) >= 0.6 * len(wanted)


def _usable(title: str, content: bytes, unreadable: bool = True) -> bool:
    """Checked before it is stored, so a wrong or damaged file never becomes part of the project. With `unreadable` off, a scan is refused too."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "paper.pdf"
        path.write_bytes(content)
        try:
            doc = parse_pdf(path)
            return _is_this_paper(title, doc) if unreadable else _is_this_paper(title, doc, False)
        except (ValueError, PDFProcessingError):
            return False


def _finder(db: Database) -> Any:
    """Who knows free PDFs. The made-up papers of the example library are known to nobody else."""
    from meta_engine.web import example  # that module uses this one

    return example.Finder(db) if example.is_example(db) else OpenAccessClient()


def _get_pdfs(db: Database, job: Job, pid: str, again: bool = False) -> None:
    """`again`: also the papers that had no free PDF the last time."""
    wanted = {RetrievalStatus.NOT_SOUGHT, RetrievalStatus.SOUGHT} if again else {RetrievalStatus.NOT_SOUGHT}
    todo = [i for i in _chosen(db, pid) if not _has_pdf(db, i) and i.retrieval in wanted]
    client = _finder(db)
    offline = 0
    try:
        for n, item in enumerate(todo):
            job.show("Looking for free PDFs", n, len(todo))
            study = item.study
            job.open_paper(study.study_id)
            try:
                found = next((c for c in client.pdfs(study.doi, study.pmid) if _usable(study.title, c)), None)
                if found:
                    add_study_pdf(db, pid, study.study_id, found)
                else:
                    record_retrieval(db, pid, study.study_id, RetrievalStatus.SOUGHT, reason=NOT_FREE)
            except httpx.HTTPError:
                offline += 1  # stays unsought, so it is tried again next time
                if offline >= 3:
                    raise ValueError("The PDF search stopped: the services could not be reached. Check your internet connection and try again.") from None
            job.show("Looking for free PDFs", n + 1, len(todo))
    finally:
        client.close()
    job.show("Looking for papers the search missed", 0, 1)
    try:
        starmap.look_up(db, [pid])
    except ValueError:
        pass  # only an extra: the map offers it again


def _read_papers(db: Database, job: Job, pid: str, consent: bool, twice: bool = True, only: list[str] | None = None, new: bool = False, first: int | None = None, then: Callable[[str, ParsedDocument, int, int], None] | None = None) -> None:
    """`then`: more to ask about each paper, right after it was read. `only`: these papers. `new`: papers that were read before, for the variables that got no answer then."""
    from meta_engine.web.server import _parse

    settings = _require_ai(consent)
    read = _read(db, pid)
    todo = [
        i for i in _chosen(db, pid)
        if _has_pdf(db, i) and (i.report.report_id in only if only is not None else (i.report.report_id in read) == new)  # type: ignore[union-attr]
    ]
    open_fields = _unanswered(db, pid)
    if new:
        todo = [i for i in todo if open_fields(i.report.report_id)]  # type: ignore[union-attr]
    todo = todo[:first]
    for n, item in enumerate(todo):
        job.show("Reading the papers", n, len(todo))
        report = item.report
        assert report is not None
        wanted = open_fields(report.report_id) if new else None
        done = False
        fields = [f for f in db.list_extraction_fields(pid) if wanted is None or f.field_id in wanted]
        # A long paper is asked about twice: as a whole, then more closely for what was not found
        job.open_paper(item.study.study_id, 2 * len(_in_groups(fields)) + (len(_in_groups(fields)) if twice else 0))
        for attempt in range(4):
            try:
                doc = read_with_scans(str(resolve_pdf_path(db, report)), job)
                if not any(p.markdown.strip() for p in doc.pages):
                    raise ValueError("This PDF is a scan and no text could be read from it. Fill in its values by hand.")
                job.show("Reading the papers", n, len(todo))
                job.advance(0.15)
                if not done:
                    backend = job.watch(build_extraction_backend(settings, cloud_consent_granted=consent))
                    try:
                        extract_report_data(db, pid, report.report_id, doc, only=wanted, backend=backend, settings=settings, cloud_consent_granted=consent)
                    finally:
                        backend.close()
                    done = True
                if twice:
                    job.show("Checking the values a second time", n, len(todo))
                    second_reading(db, pid, report.report_id, doc, settings, consent, only=wanted, job=job)
                if then:
                    then(report.report_id, doc, n, len(todo))
                break
            except Stopped:
                raise
            except Exception as exc:  # provider libraries raise many unrelated types
                if _is_transient_error(exc) and attempt < 3 and not isinstance(exc, httpx.ConnectError):
                    job.wait(15.0 * (attempt + 1))  # free plans allow only some requests a minute
                    continue
                why = str(exc) if type(exc) is ValueError else assistant.explain(exc)
                if _is_transient_error(exc) or "refused the key" in why:
                    raise ValueError(why) from exc  # the next papers would fail too
                if not done:  # without the second reading the values are still there to check
                    job.failed[report.report_id] = redact_secrets(why)[:300]
                break
        job.show("Reading the papers", n + 1, len(todo))


def _show_scan(job: Job, page: int, pages: int) -> None:
    """The count of papers stays, and the page is part of the step."""
    job.show(f"Reading scanned page {page + 1} of {pages}", job.done, job.total)
    job.advance(0.15 * page / pages)


def read_with_scans(path: str, job: Job | None = None) -> ParsedDocument:
    """The text of a PDF, after its scanned pages have been read on this computer."""
    from meta_engine.web.server import _parse

    doc = _parse(path)
    if doc.ocr_needed_pages and ocr.installed():
        try:
            if job:
                job.during(lambda: ocr.read_scans(path, doc.ocr_needed_pages, lambda n, total: _show_scan(job, n, total)))
            else:
                ocr.read_scans(path, doc.ocr_needed_pages)
        except Stopped:
            raise
        except Exception as exc:  # old computers and damaged pages raise many unrelated types; the other pages still count
            logging.getLogger(__name__).warning("Scanned pages could not be read: %s", exc)
        doc = _parse(path)
    return doc


def second_reading(db: Database, pid: str, rid: str, doc: ParsedDocument, settings: Any, consent: bool, result: Result | None = None, only: set[str] | None = None, job: Job | None = None) -> None:
    backend = build_extraction_backend(settings, cloud_consent_granted=consent)
    if job:
        backend = job.watch(backend)
    try:
        read_again(db, pid, rid, doc, backend, result, only)
    finally:
        backend.close()  # type: ignore[attr-defined]


# --- What is saved so far ------------------------------------------------------------------------


def _chosen(db: Database, pid: str) -> list[Any]:
    """Papers that passed abstract screening and were neither excluded nor given up on."""
    return [
        i for i in list_fulltext_items(db, pid)
        if i.state.effective_decision != ScreeningVerdict.EXCLUDE and i.retrieval != RetrievalStatus.NOT_RETRIEVED
    ]


def _has_pdf(db: Database, item: Any) -> bool:
    return bool(item.report and resolve_pdf_path(db, item.report))


def _read(db: Database, pid: str) -> set[str]:
    return {r.report_id for r in db.list_extraction_runs(pid) if r.status == "completed" and r.report_id and not r.research_study_id}


def reading(db: Database, pid: str) -> tuple[set[str], dict[str, str]]:
    """Papers Murph has read, and why it could not read others."""
    job = _jobs.get(_key(db, pid))
    return _read(db, pid), dict(job.failed) if job else {}


def _unanswered(db: Database, pid: str) -> Any:
    """For a paper, the variables that nobody has looked for in it, such as ones added after it was read."""
    fields, values = db.list_extraction_fields(pid), db.map_effective_extraction_values(pid)
    return lambda rid: {f.field_id for f in fields if (rid, f.field_id) not in values}


def read_without_new(db: Database, pid: str) -> int:
    """How many papers were read before the newest variables were there."""
    read, open_fields = _read(db, pid), _unanswered(db, pid)
    return sum(1 for i in _chosen(db, pid) if i.report and i.report.report_id in read and _has_pdf(db, i) and open_fields(i.report.report_id))


def _events(db: Database, pid: str) -> dict[str, list[ScreeningEvent]]:
    events: dict[str, list[ScreeningEvent]] = {}
    for event in db.list_screening_events(pid, stage=ScreeningStage.ABSTRACT):
        if event.study_id:
            events.setdefault(event.study_id, []).append(event)
    return events


def get_state(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.server import _names, _record_view

    pid = request.path_params["pid"]
    require_project(db, pid)
    job = _jobs.get(_key(db, pid))
    running = bool(job and job.running)  # before the data, or a job ending in between would leave the page with old data
    events = _events(db, pid)
    studies = db.list_canonical_studies(pid)
    mark = paper_check.marks(db, pid, studies)
    names = _names(db, pid)
    records = [mark(_record_view(s, derive_screening_state(events.get(s.study_id, [])), names)) for s in studies]
    fields = db.list_extraction_fields(pid)
    values = db.map_effective_extraction_values(pid)
    read = _read(db, pid)
    failed = job.failed if job else {}
    open_fields = _unanswered(db, pid)
    papers = []
    for item in list_fulltext_items(db, pid):
        key = item.report.report_id if item.report else None
        checked = sum(1 for f in fields if (v := values.get((key, f.field_id))) and v.is_human_verified) if key else 0
        decision = item.state.effective_decision
        papers.append({
            "id": item.study.study_id, "key": key, "title": item.study.title, "year": item.study.year,
            "doi": item.study.doi, "pmid": item.study.pmid, "has_pdf": _has_pdf(db, item), "retrieval": item.retrieval.value,
            "read": key in read, "new_fields": len(open_fields(key)) if key in read else 0, "failed": failed.get(key or ""), "verified": checked, "decision": decision.value if decision else None,
        })
    undecided = [r for r in records if r["decision"] is None]
    active = [p for p in papers if p["decision"] != "exclude" and p["retrieval"] != "not_retrieved"]
    unfinished = [p for p in active if p["has_pdf"] and p["read"] and (p["verified"] < len(fields) or p["decision"] != "include")]
    paper_practice = practice.papers(db, pid, active, len(fields), running)
    if not db.list_search_runs(pid) and not records:
        step = "search"
    elif undecided or not papers:
        step = "screen"
    elif paper_practice["status"] in ("fill", "ready", "compare"):
        step = "papers"
    elif unfinished:
        step = "values"
    elif any(not p["has_pdf"] or not p["read"] for p in active):
        step = "papers"
    else:
        step = "table"
    redo = screen_help.again(db, pid, events) if step == "screen" and not running else {"old": [], "corrections": 0, "ids": []}
    return {
        "step": step,
        "records": records,
        # Slow for large searches, so not while the page is asking every second
        "duplicates": find_open_duplicate_studies(db, pid)[1] if records and not running and step != "table" else 0,
        "waiting": sum(1 for r in undecided if r["ai"] is None),
        "papers": papers,
        "again": {k: len(v) if isinstance(v, list) else v for k, v in redo.items()},
        "check": screen_help.check(db, pid, events) if step == "screen" else None,
        "practice": practice.abstracts(db, pid, events, running),
        "paper_practice": paper_practice,
        "known_missing": known.saved(db, pid)["missing"] if step in ("screen", "papers") and not running else [],
        "field_count": len(fields),
        "job": (job or Job("")).view() | {"running": running},
    }


# --- Steps the reviewer starts or confirms -------------------------------------------------------


def run(db: Database, request: Request, body: Any) -> Any:
    """Start the work of one step in the background."""
    pid, what, consent = request.path_params["pid"], body.get("what"), body.get("consent") is True
    require_project(db, pid)
    if what == "search":
        _require_ai(consent)
        searches = []
        for row in body.get("searches") or []:
            source, limit = str(row.get("source")), row.get("limit")
            if source not in SOURCES:
                raise ValueError("This database cannot be searched from here.")
            if not isinstance(limit, int) or not 1 <= limit <= MAX_PER_DATABASE:
                raise ValueError(f"The most papers to get must be from 1 to {MAX_PER_DATABASE:,}.")
            checked = translate_raw_query(str(row.get("query") or ""), SourceDB(source))
            if not checked.translated_query or not checked.is_valid:
                raise ValueError(f"The {assistant.SOURCES[source]} search is empty or has a mistake: {'; '.join(checked.errors)}")
            searches.append({"source": source, "query": checked.translated_query, "limit": limit})
        if not searches:
            raise ValueError("Choose at least one database.")

        def work(own: Database, job: Job) -> None:
            for n, search in enumerate(searches):
                job.show(f"Searching {assistant.SOURCES[search['source']]}", n, len(searches))
                setup.run_search(own, request, search)
            if body.get("practice") is not True or not practice.wanted(own, pid, _events(own, pid)):
                _screen(own, job, pid, consent)

        _start(db, pid, what, work)
    elif what == "screen":
        _require_ai(consent)
        _start(db, pid, what, lambda own, job: _screen(own, job, pid, consent))
    elif what == "screen_again":
        _require_ai(consent)
        some = set(screen_help.again(db, pid, _events(db, pid))["ids"])
        if not some:
            raise ValueError("All suggestions are up to date.")
        _start(db, pid, what, lambda own, job: _screen(own, job, pid, consent, some, rescreen=True))
    elif what == "practice":
        _require_ai(consent)
        only = practice.open_ids(db, pid)
        _start(db, pid, what, lambda own, job: _screen(own, job, pid, consent, only))
    elif what == "practice_read":
        _require_ai(consent)
        chosen = practice.paper_ids(db, pid)
        _start(db, pid, what, lambda own, job: _read_papers(own, job, pid, consent, False, chosen))
    elif what == "pdfs":
        _start(db, pid, what, lambda own, job: _get_pdfs(own, job, pid, body.get("again") is True))
    elif what == "read":
        _require_ai(consent)
        _start(db, pid, what, lambda own, job: _read_papers(own, job, pid, consent, body.get("twice") is not False, first=1 if body.get("one") is True else None))
    elif what == "read_new":
        _require_ai(consent)
        _start(db, pid, what, lambda own, job: _read_papers(own, job, pid, consent, body.get("twice") is not False, new=True))
    elif what in ("fill", "bias", "prepare"):
        _require_ai(consent)
        work, some = _preparing(db, pid, what, consent)
        if not some:
            raise ValueError("There is nothing left to prepare.")
        _start(db, pid, what, work)
    elif what == "review":
        from meta_engine.web import drafts

        settings = _require_ai(consent)

        def think(own: Database, job: Job) -> None:
            job.show("Reading through the review")
            drafts.write_review(own, request, consent, lambda prompt, schema: _ai_call(settings, consent, prompt, schema, job), settings)

        _start(db, pid, what, think)
    else:
        raise ValueError("Request refused.")
    return get_state(db, request, None)


def _preparing(db: Database, pid: str, what: str, consent: bool, skip: set[str] = frozenset()) -> tuple[Callable[[Database, Job], None], set[str]]:  # type: ignore[assignment]
    """Read papers and draft judgements that nobody has begun with, and which papers that is about. `skip`: tried before."""
    from meta_engine.web import appraisal, drafts

    fields, values, read = db.list_extraction_fields(pid), db.map_effective_extraction_values(pid), _read(db, pid)
    done = {rid for rid in read | {str(i.report.report_id) for i in _chosen(db, pid) if i.report} if all((v := values.get((rid, f.field_id))) and v.is_human_verified for f in fields)}
    fill = [
        i.report.report_id for i in _chosen(db, pid) if what != "bias" and fields and _has_pdf(db, i)
        and i.report.report_id not in read | done and f"fill {i.report.report_id}" not in skip  # type: ignore[union-attr]
    ]
    bias = [p for p in drafts.undrafted(db, pid) if what != "fill" and f"bias {p['key']}" not in skip]
    tool = appraisal.default_tool(db, require_project(db, pid))

    def work(own: Database, job: Job) -> None:
        left = {p["key"]: p for p in bias}

        def judge(key: str, doc: ParsedDocument, n: int, total: int) -> None:
            if paper := left.pop(key, None):
                job.show("Drafting the risk of bias", n, total)
                drafts.draft_paper(own, job, pid, consent, paper, tool, doc)

        if fill:
            _read_papers(own, job, pid, consent, only=fill, then=judge)
        if left:
            drafts.draft_papers(own, job, pid, consent, list(left.values()), tool)

    return work, {f"fill {k}" for k in fill} | {f"bias {p['key']}" for p in bias}


_tried: dict[tuple[str, str], set[str]] = {}


def prepare(db: Database, request: Request, body: Any) -> Any:
    """In the mode “Work with me”: start on what can be prepared. Each paper is tried once while Murph is open, so a failure does not repeat itself."""
    from meta_engine.web import advice

    pid, key = request.path_params["pid"], _key(db, request.path_params["pid"])
    require_project(db, pid)
    job = _jobs.get(key)
    if advice.mode(db, pid) != "work" or not get_settings().llm_ready or db.double_screening(pid) or (job and job.running) or (job and job.error and body.get("again") is not True):
        return {"started": False}
    skip = set() if body.get("again") is True else _tried.setdefault(key, set())
    # In automatic mode the page of each step reads the papers, after the practice
    work, some = _preparing(db, pid, "bias" if is_automatic(db, pid) else "prepare", True, skip)
    if some:
        _tried[key] = _tried.get(key, set()) | some
        _start(db, pid, "prepare", work)
    return {"started": bool(some)}


def confirm_screening(db: Database, request: Request, body: Any) -> Any:
    """Record the decisions the reviewer saw and confirmed, all or nothing, then look for the PDFs and, if asked, read them."""
    pid, reviewer = request.path_params["pid"], str(body.get("reviewer_id") or "")
    project = require_project(db, pid)
    codes = {c.code for c in project.criteria.exclusion}
    events = _events(db, pid)
    rows = body.get("decisions")
    if not isinstance(rows, list) or not rows:
        raise ValueError("There is nothing to confirm.")
    if db.double_screening(pid):
        raise ValueError("Two reviewers decide independently in this project. Do it on the Screening page, one by one.")
    ahead = body.get("read") is True
    consent = body.get("consent") is True
    if ahead:
        _require_ai(consent)
    with db.transaction():
        for row in rows:
            study_id, decision = str(row.get("id")), ScreeningVerdict(row.get("decision"))
            state = derive_screening_state(events.get(study_id, []))
            if state.human_events_by_reviewer or state.adjudication_event:
                continue  # decided on the screening page in the meantime
            ai = state.ai_event
            same = ai is not None and ai.decision == decision
            reason = ai.rule_code if same and decision == ScreeningVerdict.EXCLUDE and ai.rule_code in codes else None  # type: ignore[union-attr]
            decide(
                db, pid, reviewer, ScreeningStage.ABSTRACT, decision, study_id, rule_code=reason,
                rationale="Confirmed Murph's suggestion" if same else "Changed from Murph's suggestion" if ai else None,
            )
    def work(own: Database, job: Job) -> None:
        _get_pdfs(own, job, pid)
        if ahead and own.list_extraction_fields(pid) and not practice.is_open(own, pid):
            _read_papers(own, job, pid, consent)

    try:
        _start(db, pid, "pdfs", work)
    except ValueError:
        pass  # another step is running; the page offers this one again
    return get_state(db, request, None)


def _paper_fields(db: Database, pid: str, rid: str) -> tuple[ParsedDocument, list[tuple[ExtractionField, Any, dict[str, Any]]]]:
    from meta_engine.web.server import _parse, _report_pdf, _views

    doc = _parse(str(_report_pdf(db, pid, rid)))
    rows = []
    for f, history, view in _views(db, pid, rid, None, doc):
        value = next((v for v in reversed(history) if v.is_human_verified), history[-1] if history else None)
        found = value is not None and classify_value_state(value.raw_value) == ValueState.PRESENT
        # A field that was never looked for must not be confirmed as absent from the paper
        view["ready"] = "" if view["status"] in ("verified", "problem") or value is None else "value" if found else "absent"
        rows.append((f, value, view))
    return doc, rows


def get_values(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    rid = request.path_params["rid"]
    return {
        "fields": [view for _, _, view in _paper_fields(db, pid, rid)[1]],
        "results": [r.name for r in list_results(db, pid).get(rid, [])],
    }


def confirm_values(db: Database, request: Request, body: Any) -> Any:
    """Verify the values of one paper that passed the quote check and that the reviewer saw. Problems stay open."""
    pid, rid, reviewer = request.path_params["pid"], request.path_params["rid"], str(body.get("reviewer_id") or "")
    require_project(db, pid)
    seen, checked = body.get("seen"), body.get("checked") or []
    if not isinstance(seen, dict):
        raise ValueError("Request refused.")
    if (double := db.double_screening(pid)) and double["values"]:
        raise ValueError("Two people read the values independently in this project. Do it on the Extraction page.")
    doc, rows = _paper_fields(db, pid, rid)
    study = next((i for i in list_fulltext_items(db, pid) if i.report and i.report.report_id == rid), None)
    if study is None:
        raise NotFound("This paper is not in the review.")
    with db.transaction():
        for f, value, view in rows:
            if not view["ready"] or f.field_id not in seen:
                continue
            if view["checks"] and f.field_id not in checked:
                continue  # something does not fit, and the reviewer has not said that they looked
            if seen[f.field_id] != view["value"]:
                raise ValueError("The values have changed since this page was loaded. Look at them again.")
            absent = view["ready"] == "absent"
            record_human_verification(
                db, pid, f.field_id, reviewer, report_id=rid, raw_value="not reported" if absent else value.raw_value,
                source_quote=None if absent else value.source_quote, page_number=None if absent else value.page_number, parsed_doc=doc,
            )
        if study.state.effective_decision != ScreeningVerdict.INCLUDE:
            decide(db, pid, reviewer, ScreeningStage.FULLTEXT, ScreeningVerdict.INCLUDE, study.study.study_id)
    return get_values(db, request, None)


def _table(db: Database, pid: str) -> tuple[list[str], list[dict[str, Any]]]:
    """One row for each paper, and one more for each further result of it."""
    fields = db.list_extraction_fields(pid)
    values = {**db.map_effective_extraction_values(pid), **db.map_result_values(pid)}  # ids never clash
    results = list_results(db, pid)
    rows = []
    for item in list_fulltext_items(db, pid):
        if item.state.effective_decision != ScreeningVerdict.INCLUDE or not item.report:
            continue
        study = item.study
        rid, author = item.report.report_id, study.authors[0] if study.authors else ""
        for owner, name in [(rid, WHOLE), *((r.id, r.name) for r in results.get(rid, []))]:
            cells = []
            for f in fields:
                v = values.get((owner, f.field_id))
                cells.append({"value": v.raw_value, "quote": v.source_quote, "page": v.page_number} if v and v.is_human_verified else None)
            rows.append({
                "key": rid, "result": None if owner == rid else owner, "name": name, "title": study.title, "author": author,
                "year": study.year, "doi": study.doi, "cells": cells,
            })
    return [f"{f.name} ({f.unit})" if f.unit else f.name for f in fields], rows


def get_table(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    names, rows = _table(db, pid)
    return {"fields": names, "rows": rows}


def _cell(text: Any) -> Any:
    # Text from a paper must not run as a formula when a spreadsheet opens the file
    return f"'{text}" if isinstance(text, str) and text.startswith(("=", "+", "-", "@", "\t", "\r")) and not re.fullmatch(r"[+-]?[\d.,]+%?", text) else text


def get_table_file(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    require_project(db, pid)
    names, rows = _table(db, pid)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Title", "First author", "Year", "DOI", "Result", *(_cell(h) for n in names for h in (n, f"{n}: quote", f"{n}: page"))])
    for r in rows:
        cells = [x for c in r["cells"] for x in ((c["value"], c["quote"], c["page"]) if c else ("", "", ""))]
        writer.writerow([_cell(x) for x in (r["title"], r["author"], r["year"], r["doi"], r["name"], *cells)])
    return Response(
        ("\ufeff" + out.getvalue()).encode("utf-8"), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="extracted-values.csv"'}
    )
