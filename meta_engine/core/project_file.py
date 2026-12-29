"""One project in one file: all its rows, its PDFs and the text read from scans, with a checksum for each part.

The file is a ZIP that ends in .murph. Backups from before the new name end in .dalil and hold the same. It may come from anyone, so nothing in it is trusted before it is checked.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import zipfile
import zlib
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Any

from meta_engine import __version__
from meta_engine.core.db import Database
from meta_engine.core.models import utc_now_iso

FORMAT = 1
ENDING = ".murph"
_ROWS_LIMIT = 2_000_000_000  # bytes of database rows, far above any real review
_PID = re.compile(r"[0-9A-Za-z_-]{6,64}")
_PDF = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]{0,150}\.pdf(?:\.ocr\.json)?")
# The place in a list that all projects of a computer share. It gets a new number elsewhere, in the same order
_NUMBERED = {"audit_events": "event_id", "dedup_log": "id"}
_BAD = "This is not a backup that Murph can read, or it is damaged. Nothing was changed."


class BadBackup(ValueError):
    pass


def _tables(conn: sqlite3.Connection) -> list[str]:
    """The tables with rows of a project, each one after those that it refers to."""
    names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    own = [n for n in names if n == "extracted_values" or any(c[1] == "project_id" for c in conn.execute(f'PRAGMA table_info("{n}")'))]
    needs = {n: {r[2] for r in conn.execute(f'PRAGMA foreign_key_list("{n}")')} & set(own) - {n} for n in own}
    order: list[str] = []
    while len(order) < len(own):
        order += [n for n in own if n not in order and needs[n] <= set(order)][:1] or [n for n in own if n not in order][:1]
    return order


def _read(conn: sqlite3.Connection, table: str, pid: str) -> tuple[list[str], list[list[Any]]]:
    columns = [c[1] for c in conn.execute(f'PRAGMA table_info("{table}")') if c[1] != _NUMBERED.get(table)]
    where = "field_id IN (SELECT field_id FROM extraction_fields WHERE project_id = ?)" if table == "extracted_values" else "project_id = ?"
    names = ", ".join(f'"{c}"' for c in columns)
    return columns, [list(r) for r in conn.execute(f'SELECT {names} FROM "{table}" WHERE {where} ORDER BY rowid', (pid,))]


def _digest(columns: list[str], rows: Iterable[list[Any]]) -> str:
    h = hashlib.sha256(json.dumps(columns).encode())
    for row in rows:
        h.update(json.dumps(row, ensure_ascii=False).encode("utf-8", "surrogatepass") + b"\n")
    return h.hexdigest()


def _file_digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _folder(db: Database) -> Path:
    return db.db_path.resolve().parent


def save(db: Database, pid: str, target: Path) -> dict[str, Any]:
    """Write the backup and return its description. An unfinished file is never left at `target`."""
    if db.is_memory:
        raise ValueError("A project in memory cannot be saved.")
    root = _folder(db)
    with db.transaction() as conn:  # one moment in time, whatever else is being saved
        rows = {t: _read(conn, t, pid) for t in _tables(conn)}
        version = db.schema_version()
    if not rows["projects"][1]:
        raise ValueError("This project no longer exists.")
    files: dict[str, Path] = {}
    missing = []
    for table in ("reports", "canonical_studies"):
        columns, found = rows[table]
        at = columns.index("pdf_path")
        for row in found:
            if not row[at]:
                continue
            path = Path(row[at])
            full = path if path.is_absolute() else root / path
            if not full.is_file():
                missing.append(full.name)
                row[at] = f"pdfs/{pid}/{hashlib.sha256(str(row[at]).encode()).hexdigest()[:24]}.pdf" if not re.fullmatch(rf"pdfs/{re.escape(pid)}/{_PDF.pattern}", path.as_posix()) else row[at]
                continue
            if path.is_absolute() or not re.fullmatch(rf"pdfs/{re.escape(pid)}/{_PDF.pattern}", path.as_posix()):  # older versions left some PDFs elsewhere
                row[at] = f"pdfs/{pid}/{_file_digest(full)[:24]}.pdf"
            files[str(row[at])] = full
            if (read := full.with_name(full.name + ".ocr.json")).is_file():
                files[f"{row[at]}.ocr.json"] = read
    own = root / "pdfs" / pid  # also the PDFs that were replaced later: a value may have been read from them
    for full in sorted(own.iterdir()) if own.is_dir() else []:
        if full.is_file() and not full.is_symlink() and _PDF.fullmatch(full.name):
            files.setdefault(f"pdfs/{pid}/{full.name}", full)
    return write(target, pid, version, rows, files, missing)


def write(target: Path, pid: str, version: int, rows: dict[str, tuple[list[str], list[list[Any]]]], files: dict[str, Any], missing: list[str]) -> dict[str, Any]:
    """`files`: where each one is, on the disk or inside another backup."""
    head = rows["projects"]
    about: dict[str, Any] = {
        "format": FORMAT, "app": __version__, "schema": version, "made": utc_now_iso(), "project_id": pid, "title": head[1][0][head[0].index("title")],
        "tables": {t: {"rows": len(r), "sha256": _digest(c, r)} for t, (c, r) in rows.items()}, "files": {}, "missing_pdfs": sorted(set(missing)),
    }
    part = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            for t, (c, r) in rows.items():
                with z.open(f"rows/{t}.jsonl", "w", force_zip64=True) as out:
                    for line in (c, *r):
                        out.write(json.dumps(line, ensure_ascii=False).encode("utf-8", "surrogatepass") + b"\n")
            for name, full in files.items():
                how = zipfile.ZIP_STORED if name.endswith(".pdf") else zipfile.ZIP_DEFLATED
                if isinstance(full, Path):
                    z.write(full, name, how)
                    about["files"][name] = _file_digest(full)
                    continue
                inside = zipfile.ZipInfo(name)
                inside.compress_type = how
                with full[0].open(full[1]) as f, z.open(inside, "w", force_zip64=True) as out:
                    shutil.copyfileobj(f, out)
                with full[0].open(full[1]) as f:
                    about["files"][name] = hashlib.file_digest(f, "sha256").hexdigest()
            z.writestr("backup.json", json.dumps(about, ensure_ascii=False, indent=1))
        look(part, thorough=True)  # a backup that cannot be read is worse than none
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return about


def lines(z: zipfile.ZipFile, table: str) -> tuple[list[str], list[list[Any]]]:
    with z.open(f"rows/{table}.jsonl") as f:
        found = [json.loads(line.decode("utf-8", "surrogatepass")) for line in f]
    if not found or not all(isinstance(r, list) and len(r) == len(found[0]) for r in found):
        raise BadBackup(_BAD)
    return found[0], found[1:]


def look(path: Path, thorough: bool = False) -> dict[str, Any]:
    """The description of a backup, after checking its shape. `thorough` also compares every checksum."""
    try:
        with zipfile.ZipFile(path) as z:
            sizes = {i.filename: i.file_size for i in z.infolist()}
            if len(sizes) != len(z.infolist()) or not 0 < sizes.get("backup.json", 0) < 50_000_000:
                raise BadBackup(_BAD)
            about = json.loads(z.read("backup.json"))
            pid, tables, files = str(about["project_id"]), dict(about["tables"]), dict(about["files"])
            if int(about["format"]) > FORMAT:
                raise BadBackup("This backup was made by a newer version of Murph. Update Murph, then restore it.")
            wanted = {f"rows/{t}.jsonl" for t in tables} | set(files) | {"backup.json"}
            safe = _PID.fullmatch(pid) and all(re.fullmatch(rf"pdfs/{re.escape(pid)}/{_PDF.pattern}", f) for f in files) and all(re.fullmatch(r"[a-z_]+", t) for t in tables)
            if not safe or set(sizes) != wanted or sum(s for n, s in sizes.items() if n.startswith("rows/")) > _ROWS_LIMIT:
                raise BadBackup(_BAD)
            about["bytes"] = sum(sizes.values())
            if thorough:
                for t, told in tables.items():
                    columns, rows = lines(z, t)
                    if _digest(columns, rows) != told["sha256"] or len(rows) != told["rows"]:
                        raise BadBackup(_BAD)
                for name, digest in files.items():
                    with z.open(name) as f:
                        if hashlib.file_digest(f, "sha256").hexdigest() != digest:  # type: ignore[arg-type]
                            raise BadBackup(_BAD)
            return about
    except BadBackup:
        raise
    except (OSError, zipfile.BadZipFile, KeyError, TypeError, ValueError, AttributeError, EOFError, NotImplementedError, RuntimeError, RecursionError, zlib.error) as exc:
        raise BadBackup(_BAD) from exc


def restore(db: Database, path: Path, *, replace: bool = False) -> dict[str, Any]:
    """Put the project back with the same ids, all or nothing. `replace` allows it to take the place of the one that is here."""
    about = look(path, thorough=True)
    pid = about["project_id"]
    if about["schema"] > db.schema_version():
        raise BadBackup("This backup was made by a newer version of Murph. Update Murph, then restore it.")
    here = db.get_project(pid) is not None
    if here and not replace:
        raise ValueError("This project is already here.")
    root = _folder(db)
    if shutil.disk_usage(root).free < about["bytes"] + 100_000_000:
        raise ValueError("There is not enough free space on this computer to restore the project.")
    known = _tables(db.conn)
    with zipfile.ZipFile(path) as z:
        rows = {t: lines(z, t) for t in about["tables"]}
        if set(rows) - set(known):
            raise BadBackup(_BAD)
        for t, key in _NUMBERED.items():  # files from before 1.14 have these numbers, and here they may belong to another project
            if t in rows and key in rows[t][0]:
                at = rows[t][0].index(key)
                rows[t] = ([c for i, c in enumerate(rows[t][0]) if i != at], [[v for i, v in enumerate(r) if i != at] for r in rows[t][1]])
        _check_rows(db, pid, rows, set(about["files"]))
        folder = root / "pdfs" / pid
        folder.mkdir(parents=True, exist_ok=True)
        new = []
        try:
            for name in about["files"]:
                target = folder / PurePosixPath(name).name
                if target.is_file() and _file_digest(target) == about["files"][name]:
                    continue
                if target.exists():
                    if not name.endswith(".ocr.json"):
                        raise BadBackup(f"Another file is already in the place of {target.name}. Nothing was changed.")
                    continue  # the text that was read here is as good
                part = target.with_name(target.name + ".part")
                new += [part, target]
                with z.open(name) as f, part.open("wb") as out:
                    shutil.copyfileobj(f, out)
                os.replace(part, target)

            def put() -> None:
                for t in known:
                    if t in rows:
                        columns, found = rows[t]
                        names, marks = ", ".join(f'"{c}"' for c in columns), ", ".join("?" * len(columns))
                        db.conn.executemany(f'INSERT INTO "{t}" ({names}) VALUES ({marks})', found)
                for t in about["tables"]:
                    columns = rows[t][0]
                    now, all_rows = _read(db.conn, t, pid)
                    at = [now.index(c) for c in columns]  # a newer version may have more columns
                    if _digest(columns, ([r[i] for i in at] for r in all_rows)) != _digest(columns, rows[t][1]):
                        raise BadBackup(_BAD)
                for look_at in (db.get_project, db.list_protocol_versions, db.list_canonical_studies, db.list_reports, db.list_screening_events, db.list_extraction_fields, db.list_audit_events):
                    look_at(pid)  # rows that Murph cannot read would leave a project that never opens

            if here:
                db.delete_project(pid, then=put)
            else:
                with db.transaction() as conn:
                    before = {tuple(r) for r in conn.execute("PRAGMA foreign_key_check")}
                    put()
                    if {tuple(r) for r in conn.execute("PRAGMA foreign_key_check")} - before:
                        raise BadBackup(_BAD)
        except BaseException as exc:
            for f in new:
                f.unlink(missing_ok=True)
            if not here and folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
            if isinstance(exc, (sqlite3.DataError, sqlite3.IntegrityError, sqlite3.ProgrammingError, sqlite3.InterfaceError, KeyError, TypeError, ValueError, OverflowError, RuntimeError, AttributeError)) and not isinstance(exc, BadBackup):
                raise BadBackup(_BAD) from exc
            raise
    return about


def _check_rows(db: Database, pid: str, rows: dict[str, tuple[list[str], list[list[Any]]]], files: set[str]) -> None:
    """Every row belongs to this project, and no path leads out of its folder."""
    for t, (columns, found) in rows.items():
        real = {c[1] for c in db.conn.execute(f'PRAGMA table_info("{t}")')} - {_NUMBERED.get(t)}
        if not all(isinstance(c, str) for c in columns) or set(columns) - real or len(set(columns)) != len(columns):
            raise BadBackup(_BAD)
        if t != "extracted_values" and any(r[columns.index("project_id")] != pid for r in found):
            raise BadBackup(_BAD)
        if "pdf_path" in columns:
            for r in found:
                path = r[columns.index("pdf_path")]
                if path and path not in files:
                    r_path = str(path)
                    # A PDF that was already gone when the backup was made. Its name may stay, but only inside the folder of the project
                    if not re.fullmatch(rf"pdfs/{re.escape(pid)}/{_PDF.pattern}", r_path):
                        raise BadBackup(_BAD)
    if len(rows.get("projects", ([], []))[1]) != 1:
        raise BadBackup(_BAD)
