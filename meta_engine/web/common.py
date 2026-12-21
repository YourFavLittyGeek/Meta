"""Helpers shared by the browser app's API modules."""

from __future__ import annotations

from meta_engine.core.db import Database
from meta_engine.core.models import Project


class NotFound(ValueError):
    pass


def require_project(db: Database, project_id: str) -> Project:
    project = db.get_project(project_id)
    if project is None:
        raise NotFound("This project no longer exists.")
    return project
