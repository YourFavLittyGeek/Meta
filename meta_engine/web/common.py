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


def surname(name: str) -> str:
    """The last name in 'Haddad, Rami', 'Haddad R', 'De Leo V' and 'Rami A. Haddad'."""
    name = " ".join(name.split())
    if "," in name:
        return name.partition(",")[0].strip()
    first, _, end = name.rpartition(" ")
    initials = end.replace(".", "").replace("-", "")
    return first if first and len(initials) <= 3 and initials.isupper() else end
