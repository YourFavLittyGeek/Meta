"""Which kind of review a project is, and what DALIL cannot calculate for it."""

from __future__ import annotations

from typing import Any

from meta_engine.ai import completeness
from meta_engine.core.db import Database
from meta_engine.core.models import Project

def of_project(db: Database, project: Project) -> str:
    """From the confirmed plan. Projects without one are read by their title, question and framework."""
    plan: dict[str, Any] = {}
    for e in db.list_audit_events(project.project_id, entity_type="plan_chat"):
        plan = e.payload.get("plan") or plan
    framework = project.pico.framework
    if plan.get("design") in completeness.DESIGNS:
        return completeness.fits(plan["design"], framework)
    return completeness.find_design(f"{project.title}\n{project.research_question}", framework)


def cannot(db: Database, project: Project) -> dict[str, str] | None:
    """Why pooling is not right for this review. None when it is."""
    design = of_project(db, project)
    if completeness.turned_on(design) or not (text := completeness.stop_text(design)):
        return None
    return {"name": str(completeness.DESIGNS[design]["name"]), "text": text}
