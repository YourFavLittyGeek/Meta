"""My papers: every paper of every project once, and the user's own libraries, tags and notes.

Each project is a library with the name of the project. Its papers belong to the review, so they can be copied from it but
not taken out, because PRISMA counts them. The user's own libraries hold any paper, also one that is in no project.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis.dataset import list_standalone_reports
from meta_engine.connectors.file_importer import _detect_method, read_records
from meta_engine.core.db import Database
from meta_engine.core.models import CanonicalStudy, RawRecord, Report, SearchMethod, SearchRun, SourceDB, new_id, utc_now_iso
from meta_engine.core.normalize import normalize_doi, normalize_pmid
from meta_engine.export.citations import KINDS, NO_DETAILS, WRITERS, Citation, details
from meta_engine.export.styles import STYLES, in_text
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.fulltext import keep_pdf, resolve_pdf_path
from meta_engine.web import keywords, references
from meta_engine.web.citations import file_response, study_details
from meta_engine.web.common import NotFound, require_project
from meta_engine.web.setup import read_upload
from meta_engine.web.shelf import states, visible
from meta_engine.web.starmap import _keys, _papers, _plain

MAX_NAME = 120
INSIDE = " / "  # a library inside another one is named after it


@dataclass
class _Row:
    """One paper, wherever it is."""

    view: dict[str, Any]
    about: CanonicalStudy | Report
    saved: list[str] = field(default_factory=list)  # usually one. Two when papers saved apart turn out to be the same
    details: dict[str, str] = field(default_factory=dict)
    libraries: set[str] = field(default_factory=set)
    tags: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    edited: dict[str, Any] = field(default_factory=dict)  # corrected by the user. A project keeps its record as it was found
    trashed: str = ""  # since when
    added: str = ""


EDITED, TRASHED = "_edited", "_trashed"  # kept with the details of a saved paper


def own_pdf(db: Database, paper_id: str) -> Path | None:
    """The PDF of a paper that is in no project, beside the database."""
    path = db.db_path.resolve().parent / "pdfs" / "library" / f"{paper_id}.pdf"
    return path if path.is_file() else None


def _rows(db: Database, *, trash: bool = False) -> list[_Row]:
    """Every paper once. With `trash` also the ones in the trash."""
    ids = [p.project_id for p in visible(db)]
    papers, records = _papers(db, ids)
    rows = [_Row({k: p[k] for k in ("id", "title", "year", "in", "pdf")}, s) for p, s in zip(papers, records, strict=True)]
    # A paper without DOI and with a short title is only known by the place it was saved from
    known = {k: r for r in reversed(rows) for k in (*_keys(r.about), *(f"id:{i['id']}" for i in r.view["in"]))}

    def find(about: CanonicalStudy | Report, own_id: str, source_id: str | None = None) -> _Row:
        keys = [*_keys(about), f"id:{source_id or own_id}"]
        row = next((known[k] for k in keys if k in known), None)
        if row is None:
            row = _Row({"id": own_id, "title": about.title or "Untitled", "year": about.year, "in": [], "pdf": None}, about)
            rows.append(row)
        for k in keys:
            known.setdefault(k, row)
        return row

    for pid in ids:
        for r in list_standalone_reports(db, pid):
            row = find(r, r.report_id)
            row.view["in"].append({"project": pid, "id": None, "key": r.report_id, "verdict": "added"})
            if resolve_pdf_path(db, r) is not None and not row.view["pdf"]:
                row.view["pdf"] = {"project": pid, "key": r.report_id}

    where: dict[str, set[str]] = {}
    for e in db.conn.execute("SELECT library_id, paper_id FROM library_papers"):
        where.setdefault(e["paper_id"], set()).add(e["library_id"])
    tags: dict[str, list[str]] = {}
    for e in db.conn.execute("SELECT paper_id, tag FROM paper_tags ORDER BY tag"):
        tags.setdefault(e["paper_id"], []).append(e["tag"])
    for e in db.conn.execute("SELECT * FROM saved_papers ORDER BY created_at, paper_id"):
        pid = e["paper_id"]
        row = find(CanonicalStudy(
            study_id=pid, project_id="", doi=e["doi"], pmid=e["pmid"], title=e["title"], abstract=e["abstract"], authors=json.loads(e["authors_json"]), year=e["year"], journal=e["journal"],
        ), pid, e["source_id"])
        row.saved.append(pid)
        row.libraries |= where.get(pid, set())
        for t in tags.get(pid, []):
            row.tags.setdefault(t.lower(), t)
        more = json.loads(e["details_json"])
        row.added = row.added or e["created_at"]
        row.edited |= more.pop(EDITED, None) or {}
        row.trashed = more.pop(TRASHED, "") or row.trashed
        row.details = {**more, **row.details}
        if not row.view["pdf"] and own_pdf(db, pid):
            row.view["pdf"] = {"project": "", "key": pid}
        if e["note"] and e["note"] not in row.notes:
            row.notes.append(e["note"])
    for row in rows:
        if row.edited:
            row.about = row.about.model_copy(update={k: v for k, v in row.edited.items() if k in ABOUT})
            row.view |= {"title": row.about.title or "Untitled", "year": row.about.year}
            row.details |= {k: v for k, v in row.edited.items() if k in NO_DETAILS}
    return rows if trash else [r for r in rows if r.view["in"] or not r.trashed]


ABOUT = ("title", "authors", "year", "journal", "doi", "pmid", "abstract")


def mark(db: Database, paper_id: str, key: str, value: Any) -> None:
    """Keep something with a saved paper, or take it off again."""
    row = db.conn.execute("SELECT details_json FROM saved_papers WHERE paper_id = ?", (paper_id,)).fetchone()
    more = json.loads(row["details_json"])
    more.pop(key, None)
    if value:
        more[key] = value
    db.conn.execute("UPDATE saved_papers SET details_json = ? WHERE paper_id = ?", (json.dumps(more, ensure_ascii=False), paper_id))


def _choose(rows: list[_Row], ids: Any) -> list[_Row]:
    if not isinstance(ids, list) or not ids:
        raise ValueError("Choose at least one paper.")
    by = {r.view["id"]: r for r in rows} | {s: r for r in rows for s in r.saved}
    if any(str(i) not in by for i in ids):
        raise NotFound("A chosen paper no longer exists. Reload the page.")
    return list({id(r): r for r in (by[str(i)] for i in ids)}.values())


def _fill(db: Database, rows: list[_Row]) -> None:
    """Volume, pages, kind and the rest, from the projects a paper is in."""
    for pid in {i["project"] for r in rows for i in r.view["in"] if i["id"]}:
        found = study_details(db, pid)
        for r in rows:
            for i in r.view["in"]:
                if i["project"] == pid and i["id"]:
                    r.details = {**found.get(i["id"], {}), **{k: v for k, v in r.details.items() if v}}
    for r in rows:
        r.details |= {k: v for k, v in r.edited.items() if k in NO_DETAILS}


def _citation(r: _Row) -> Citation:
    return Citation(CanonicalStudy.model_validate(r.about.model_dump() | {"project_id": ""}), NO_DETAILS | r.details)


def _save(db: Database, about: CanonicalStudy | Report, more: dict[str, str], source_id: str | None) -> str:
    pid = new_id()
    db.conn.execute(
        "INSERT INTO saved_papers (paper_id, doi, pmid, title, abstract, authors_json, year, journal, details_json, source_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (pid, about.doi, about.pmid, about.title, about.abstract, json.dumps(about.authors, ensure_ascii=False), about.year, about.journal,
         json.dumps({k: v for k, v in more.items() if v and not k.startswith('_')}, ensure_ascii=False), source_id, utc_now_iso()),
    )
    return pid


def _own(db: Database, r: _Row) -> str:
    """The saved copy of a paper, made the first time it is needed."""
    if not r.saved:
        r.saved.append(_save(db, r.about, r.details, r.view["id"] or None))
    return r.saved[0]


def _tidy(db: Database, rows: list[_Row]) -> None:
    """A copy that says nothing any more is not needed while the paper is still in a project."""
    for pid in (s for r in rows if r.view["in"] for s in r.saved if not own_pdf(db, s)):
        db.conn.execute(
            """DELETE FROM saved_papers WHERE paper_id = ? AND note = '' AND instr(details_json, '"_edited"') = 0 AND NOT EXISTS (SELECT 1 FROM library_papers l WHERE l.paper_id = saved_papers.paper_id)
               AND NOT EXISTS (SELECT 1 FROM paper_tags t WHERE t.paper_id = saved_papers.paper_id)""", (pid,))


def _library(db: Database, library_id: Any) -> str:
    row = db.conn.execute("SELECT name FROM libraries WHERE library_id = ?", (str(library_id),)).fetchone()
    if row is None:
        raise NotFound("This library no longer exists.")
    return str(row["name"])


def _name(body: Any) -> str:
    name = " ".join(str(body.get("name") or "").split())
    if not name:
        raise ValueError("Give the library a name.")
    if len(name) > MAX_NAME:
        raise ValueError(f"Use a name of at most {MAX_NAME} letters.")
    return name


def _free(db: Database, name: str, but: str = "") -> str:
    """Two libraries with one name could not be told apart."""
    if db.conn.execute("SELECT 1 FROM libraries WHERE name = ? COLLATE NOCASE AND library_id <> ?", (name, but)).fetchone():
        raise ValueError(f"You already have a library called “{name}”. Choose another name.")
    return name


def _put(db: Database, library_id: str, rows: list[_Row]) -> int:
    new = [r for r in rows if library_id not in r.libraries]
    for r in new:
        db.conn.execute("INSERT OR IGNORE INTO library_papers (library_id, paper_id) VALUES (?, ?)", (library_id, _own(db, r)))
    return len(new)


def _take(db: Database, library_id: str, rows: list[_Row]) -> None:
    for pid in (s for r in rows for s in r.saved):
        db.conn.execute("DELETE FROM library_papers WHERE library_id = ? AND paper_id = ?", (library_id, pid))


def get_references(db: Database, request: Request, body: Any) -> Any:
    rows = _rows(db, trash=True)
    archived = states(db)
    return {
        "projects": [{"id": p.project_id, "title": p.title, "archived": p.project_id in archived} for p in visible(db)],
        "libraries": [{"id": e["library_id"], "name": e["name"]} for e in db.conn.execute("SELECT library_id, name FROM libraries ORDER BY name COLLATE NOCASE")],
        "papers": [
            {**r.view, "authors": r.about.authors, "journal": r.about.journal, "doi": normalize_doi(r.about.doi), "pmid": normalize_pmid(r.about.pmid),
             "libraries": sorted(r.libraries), "tags": list(r.tags.values()), "note": "\n\n".join(r.notes),
             "added": r.added, "edited": bool(r.edited), "trashed": bool(r.trashed) and not r.view["in"]}
            for r in rows
        ],
        "searches": references.searches(db),
    }


def get_paper(db: Database, request: Request, body: Any) -> Any:
    rows = _choose(_rows(db, trash=True), [request.query_params.get("id", "")])
    _fill(db, rows)
    r = rows[0]
    project = next((i["project"] for i in r.view["in"]), None)
    d = NO_DETAILS | r.details
    return {
        "abstract": _plain(r.about.abstract), "keywords": keywords.get(db, require_project(db, project)) if project else {"include": [], "exclude": []},
        "details": {**d, "kind": KINDS[d["kind"]][4] if d["kind"] else ""}, "kind": d["kind"], "kinds": {k: v[4] for k, v in KINDS.items()}, "references": {name: style(_citation(r)) for name, style in STYLES.items()},
    }


def save_paper(db: Database, request: Request, body: Any) -> Any:
    """Save a note for one paper, or put a tag on several or take it off."""
    rows = _choose(_rows(db), body.get("ids"))
    _fill(db, rows)
    with db.transaction():
        if "note" in body:
            if len(rows) != 1:
                raise ValueError("A note belongs to one paper.")
            own = _own(db, rows[0])
            for pid in rows[0].saved:
                db.conn.execute("UPDATE saved_papers SET note = ? WHERE paper_id = ?", (str(body["note"] or "").strip() if pid == own else "", pid))
        if "tag" in body:
            tag = " ".join(str(body["tag"] or "").split())
            if not tag or len(tag) > 60:
                raise ValueError("Write a tag of 1 to 60 letters.")
            for r in rows:
                if body.get("on") is False:
                    for pid in r.saved:
                        db.conn.execute("DELETE FROM paper_tags WHERE paper_id = ? AND tag = ?", (pid, tag))
                else:
                    db.conn.execute("INSERT OR IGNORE INTO paper_tags (paper_id, tag) VALUES (?, ?)", (_own(db, r), tag))
        _tidy(db, rows)
    return {}


def cite(db: Database, request: Request, body: Any) -> Any:
    style = STYLES.get(str(body.get("style")))
    if style is None:
        raise ValueError("Request refused.")
    rows = _choose(_rows(db), body.get("ids"))
    _fill(db, rows)
    cites = [_citation(r) for r in rows]
    if body.get("in_text") is True:
        return {"text": in_text(str(body["style"]), cites)}
    return {"text": "\n".join(f"{n}. {style(c)}" if body.get("numbered") is True else style(c) for n, c in enumerate(cites, 1))}


def get_file(db: Database, request: Request, body: Any) -> Response:
    """A library, a project's library or chosen papers, as a file for a reference manager."""
    name, ask = request.path_params["format"], request.query_params
    if name not in WRITERS:
        raise ValueError("Request refused.")
    rows, title = _rows(db), "My papers"
    if ids := ask.get("ids"):
        rows = _choose(rows, ids.split(","))
    elif library := ask.get("library"):
        title = _library(db, library)
        rows = [r for r in rows if library in r.libraries]
    elif project := ask.get("project"):
        title = require_project(db, project).title
        rows = [r for r in rows if any(i["project"] == project for i in r.view["in"])]
    _fill(db, rows)
    cites = [_citation(r) for r in rows]
    for c, r in zip(cites, rows, strict=True):  # the tags and the note go along, as keywords and note
        c.details["keywords"] = "; ".join({k.lower(): k for k in (*r.tags.values(), *c.details["keywords"].split("; ")) if k}.values())
        c.details["notes"] = "; ".join(n for n in (*r.notes, c.details["notes"]) if n)
    return file_response(name, cites, title)


def change_library(db: Database, request: Request, body: Any) -> Any:
    action, lid = body.get("action"), str(body.get("id") or "")
    with db.transaction():
        if action == "rename" and body.get("project") is True:  # the library of a project has the name of the project
            require_project(db, lid)
            db.rename_project(lid, _name(body))
            return {"id": lid}
        if action in ("create", "duplicate"):
            new = new_id()
            name = _free(db, _name(body))
            db.conn.execute("INSERT INTO libraries (library_id, name, created_at) VALUES (?, ?, ?)", (new, name, utc_now_iso()))
            if action == "duplicate":
                project = body.get("project") is True
                if project:
                    require_project(db, lid)
                else:
                    _library(db, lid)
                rows = [r for r in _rows(db) if (any(i["project"] == lid for i in r.view["in"]) if project else lid in r.libraries)]
                _fill(db, rows)
                _put(db, new, rows)
            return {"id": new}
        _library(db, lid)
        if action == "rename":  # the libraries inside it, "Heart / Trials", move along
            old, new_name = _library(db, lid), _free(db, _name(body), lid)
            db.conn.execute("UPDATE libraries SET name = ? WHERE library_id = ?", (new_name, lid))
            for e in db.conn.execute("SELECT library_id, name FROM libraries").fetchall():
                if e["name"].startswith(f"{old}{INSIDE}"):
                    db.conn.execute("UPDATE libraries SET name = ? WHERE library_id = ?", (_free(db, new_name + e["name"][len(old):], e["library_id"]), e["library_id"]))
        elif action == "delete":
            rows = [r for r in _rows(db) if lid in r.libraries]
            db.conn.execute("DELETE FROM libraries WHERE library_id = ?", (lid,))
            _tidy(db, rows)
        else:
            raise ValueError("Request refused.")
    return {"id": lid}


def _copy_to_project(db: Database, pid: str, rows: list[_Row], source: str) -> int:
    """Add papers to a project, where they wait for screening like any other. PRISMA counts them as from a reference library."""
    new = [r for r in rows if not any(i["project"] == pid for i in r.view["in"])]
    if not new:
        return 0
    with db.transaction():
        run = db.create_search_run(SearchRun(project_id=pid, source_db=SourceDB.LIBRARY, method=SearchMethod.COPY, query_string=f"Copied from {source}", raw_hit_count=len(new)))
        records = {}
        for r in new:
            more = {k: v for k, v in r.details.items() if v}
            records[id(r)] = RawRecord(
                run_id=run.run_id, project_id=pid, source_db=SourceDB.LIBRARY, doi=r.about.doi, pmid=r.about.pmid, title=r.about.title, abstract=r.about.abstract,
                authors=r.about.authors, year=r.about.year, journal=r.about.journal, raw_payload=more | ({"type": more["kind"]} if "kind" in more else {}),
            )
        db.insert_raw_records(list(records.values()))
    deduplicate_project(db, pid, auto_merge_fuzzy=False)
    studies = {e.raw_id: e.canonical_study_id for e in db.list_dedup_log(pid)}
    has = {sid for sid, report in db.map_study_reports(pid).items() if resolve_pdf_path(db, report)}
    for r in new:
        study = studies.get(records[id(r)].raw_id)
        pdf = r.view["pdf"]
        report = db.get_report(pdf["key"]) if pdf and pdf["project"] else None
        path = resolve_pdf_path(db, report) if report else own_pdf(db, pdf["key"]) if pdf else None
        if study and path and study not in has:
            keep_pdf(db, pid, study, path.read_bytes())
            has.add(study)
    return len(new)


def change_papers(db: Database, request: Request, body: Any) -> Any:
    """Copy or move papers to a library, take them out of one, or trash, restore and delete papers that are in no project."""
    action, source, target = body.get("action"), body.get("from"), body.get("to")
    rows = _choose(_rows(db, trash=True), body.get("ids"))
    _fill(db, rows)
    if action in ("copy", "move"):
        if action == "move" and not source:
            raise ValueError("Papers can be copied from a project but not moved out of it, because PRISMA counts them.")
        if source and source == target:
            raise ValueError("Choose another library.")
        origin = _library(db, source) if source else "My papers"
        with db.transaction():
            if body.get("to_project") is True:
                require_project(db, str(target))
                added = _copy_to_project(db, str(target), rows, origin)
            else:
                _library(db, target)
                added = _put(db, str(target), rows)
            if action == "move":
                _take(db, str(source), rows)
        return {"added": added, "already": len(rows) - added}
    with db.transaction():
        if action == "remove":
            _library(db, source)
            _take(db, str(source), rows)
            _tidy(db, rows)
        elif action in ("trash", "restore", "delete"):
            if action != "restore" and any(r.view["in"] for r in rows):
                raise ValueError("A paper that is in a project cannot be deleted here, because PRISMA counts it.")
            for pid in (s for r in rows for s in r.saved):
                if action == "delete":
                    db.conn.execute("DELETE FROM saved_papers WHERE paper_id = ?", (pid,))
                else:
                    mark(db, pid, TRASHED, utc_now_iso() if action == "trash" else "")
        else:
            raise ValueError("Request refused.")
    if action == "delete":  # after the database agreed
        for pid in (s for r in rows for s in r.saved):
            if path := own_pdf(db, pid):
                path.unlink(missing_ok=True)
    return {}


def add_records(db: Database, lid: str, records: list[RawRecord]) -> tuple[list[str], int]:
    """Save papers, in one of the user's libraries when one is given. Returns their ids, and how many were new there."""
    known = {k: r for r in _rows(db, trash=True) for k in _keys(r.about)}
    ids, added = [], 0
    with db.transaction():
        for rec in records:
            about = CanonicalStudy(project_id="", doi=normalize_doi(rec.doi), pmid=normalize_pmid(rec.pmid), title=rec.title, abstract=rec.abstract, authors=rec.authors, year=rec.year, journal=rec.journal)
            row = next((known[k] for k in _keys(about) if k in known), None)
            fresh = row is None
            if row is None:
                row = _Row({"id": "", "in": [], "pdf": None}, about, details=details(rec.raw_payload))
            known |= {k: row for k in _keys(about) if k not in known}
            if row.trashed and not row.view["in"]:  # added again, so it is wanted again
                for pid in row.saved:
                    mark(db, pid, TRASHED, "")
                row.trashed, fresh = "", True
            if lid:
                new = _put(db, lid, [row])
                row.libraries.add(lid)
                added += new or fresh
            else:
                _own(db, row)
                added += fresh
            ids.append(row.view["id"] or row.saved[0])
    return ids, added


def import_file(db: Database, request: Request, body: bytes) -> Any:
    """Read a reference file into one of the user's libraries, or only into My papers. No project changes."""
    lid = request.query_params.get("library", "")
    if lid:
        _library(db, lid)
    records = read_upload(
        request.query_params.get("name", ""), body,
        lambda path: read_records(path, _detect_method(path.name), run_id="", project_id="", source_db=SourceDB.LIBRARY),
    )
    records = [r for r in records if r.title or r.doi or r.pmid]
    _, added = add_records(db, lid, records)
    return {"added": added, "already": len(records) - added}
