"""Helpers shared by the browser app's API modules."""

from __future__ import annotations

import re

from meta_engine.core.db import Database
from meta_engine.core.models import Project


class NotFound(ValueError):
    pass


def require_project(db: Database, project_id: str) -> Project:
    project = db.get_project(project_id)
    if project is None:
        raise NotFound("This project no longer exists.")
    return project


def file_name(text: str, fallback: str) -> str:
    """A name every computer accepts, without its ending."""
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()[:60].strip("-") or fallback


def table_csv(rows: list[dict[str, object]]) -> bytes:
    """Rows as CSV that Excel opens with the right letters. A cell that Excel would run as a formula starts with a quote mark."""
    import csv
    import io

    def safe(v: object) -> object:
        t = str(v)
        return "'" + t if isinstance(v, str) and t[:1] in ("=", "+", "@", "\t", "\r") or isinstance(v, str) and t[:1] == "-" and not t[1:2].isdigit() else ("" if v is None else v)

    out = io.StringIO()
    heads = list(dict.fromkeys(k for row in rows for k in row))
    w = csv.writer(out)
    w.writerow([safe(h) for h in heads])
    for row in rows:
        w.writerow([safe(row.get(h)) for h in heads])
    return ("\ufeff" + out.getvalue()).encode("utf-8")
