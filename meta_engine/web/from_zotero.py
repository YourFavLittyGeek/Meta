"""Bring a collection of the Zotero on this computer into a project: first the papers, then their PDFs, one at a time."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from starlette.requests import Request

from meta_engine.connectors.zotero import Zotero, key, library, record
from meta_engine.core.db import Database
from meta_engine.core.models import CanonicalStudy, SearchMethod, SearchRun, SourceDB
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.fulltext import keep_pdf, resolve_pdf_path
from meta_engine.web import dropbox, setup
from meta_engine.web.common import require_project

_MOST_BYTES = 200 * 1024 * 1024
_MOST_FILES = 20
_EXTRA_FILE = re.compile(r"suppl|appendi|(?<![a-z])(?:si|esm|s\d)(?![a-z])", re.I)


def get_collections(db: Database, request: Request, body: Any) -> Any:
    with Zotero() as z:
        return {"collections": z.collections()}


def _with_pdf(db: Database, pid: str) -> set[str]:
    return {sid for sid, report in db.map_study_reports(pid).items() if resolve_pdf_path(db, report)}


def bring_papers(db: Database, request: Request, body: Any) -> Any:
    """Papers that came from Zotero before are not added again, so PRISMA does not count them twice."""
    pid = require_project(db, request.path_params["pid"]).project_id
    lib, collection = library(body.get("library")), key(body["key"]) if body.get("key") else ""
    with Zotero() as z:
        path = next((c["path"] for c in z.collections() if (c["library"], c["key"]) == (lib, collection)), None)
        if path is None:
            raise ValueError("This collection is no longer in Zotero. Choose it again.")
        papers, pdfs, alone = z.papers(lib, collection)
    if not papers:
        raise ValueError("There are no papers in this collection." + (" It has PDFs without details of the paper. In Zotero, right-click them and choose “Retrieve Metadata”." if alone else ""))
    names = {f"{lib}/{p['key']}": p["key"] for p in papers}
    known = {r.raw_payload.get("zotero") for r in db.list_raw_records(pid)}
    new = [p for p in papers if f"{lib}/{p['key']}" not in known]
    if new:
        with db.transaction():
            run = db.create_search_run(SearchRun(project_id=pid, source_db=SourceDB.LIBRARY, method=SearchMethod.COPY, source_filename=f"Zotero: {path}", raw_hit_count=len(new)))
            db.insert_raw_records([record(p, lib, run.run_id, pid) for p in new])
        deduplicate_project(db, pid, auto_merge_fuzzy=False)
    study_of = {e.raw_id: e.canonical_study_id for e in db.list_dedup_log(pid)}
    has = _with_pdf(db, pid)
    files: dict[str, list[str]] = {}
    for r in db.list_raw_records(pid):
        item, study = names.get(str(r.raw_payload.get("zotero"))), study_of.get(r.raw_id)
        if item and study and study not in has and pdfs.get(item):
            files.setdefault(study, []).extend(pdfs[item])
    return {
        "search": setup.get_search(db, request, None), "added": len(new), "already": len(papers) - len(new), "alone": alone,
        "pdfs": [{"id": study, "files": found[:_MOST_FILES]} for study, found in files.items()],
    }


def _best(study: CanonicalStudy, paths: list[Path]) -> Path:
    """Zotero can hold a supplement beside the paper. The paper has the title on its first page."""
    if len(paths) == 1:
        return paths[0]
    plain = [p for p in paths if not _EXTRA_FILE.search(p.stem)] or paths
    for path in plain:
        try:
            text, _ = dropbox._front(path.read_bytes())
        except (ValueError, OSError):
            continue
        if dropbox._likeness(study.title, dropbox._letters(text)) >= dropbox.CLOSE and not text.lstrip().lower().startswith(("suppl", "appendix", "online suppl")):
            return path
    return plain[0]


def bring_pdf(db: Database, request: Request, body: Any) -> Any:
    """The PDF of one paper. Murph keeps a copy, and the file of Zotero stays as it is."""
    pid = require_project(db, request.path_params["pid"]).project_id
    lib, files = library(body.get("library")), body.get("files")
    if not isinstance(files, list) or not 0 < len(files) <= _MOST_FILES:
        raise ValueError("Request refused.")
    study = db.get_canonical_study(str(body.get("id")))
    if study is None or study.project_id != pid:
        raise ValueError("This paper is not in the project.")
    if study.study_id in _with_pdf(db, pid):
        return {"state": "has"}
    with Zotero() as z:
        paths = [p for f in files if (p := z.pdf_path(lib, key(f)))]
    paths = [p for p in paths if p.stat().st_size <= _MOST_BYTES]
    if not paths:
        return {"state": "missing"}
    try:
        content = _best(study, paths).read_bytes()
    except OSError as exc:
        raise ValueError("The computer does not let Murph read this file.") from exc
    keep_pdf(db, pid, study.study_id, content)
    return {"state": "added"}
