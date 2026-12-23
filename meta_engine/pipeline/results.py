"""More than one result from the same paper: another group, time point or subgroup.

The values of the whole study belong to the report alone. Every further result is a row in `studies`,
linked to its report, and its values carry both ids. Nothing is copied from the whole study, because a
total of everyone next to the cases of one group would be wrong.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from meta_engine.core.db import Database
from meta_engine.core.models import ReportStudyLink, ReportStudyRelationship, Study

WHOLE = "Whole study"


@dataclass(frozen=True)
class Result:
    id: str
    report_id: str
    name: str
    separate: bool  # its people are in no other separate result of this paper, so both may be pooled


def list_results(db: Database, project_id: str) -> dict[str, list[Result]]:
    """The further results of every paper, by report id."""
    removed = {e.entity_id for e in db.list_audit_events(project_id, entity_type="paper_result") if e.action == "removed"}
    out: dict[str, list[Result]] = {}
    for study in db.list_studies(project_id):
        try:
            notes = json.loads(study.notes)
            result = Result(study.study_id, notes["result_of"], study.label, bool(notes["separate"]))
        except (ValueError, KeyError, TypeError):
            continue  # a study made by another part of DALIL
        if result.id not in removed:
            out.setdefault(result.report_id, []).append(result)
    return out


def get_result(db: Database, project_id: str, report_id: str, result_id: str | None) -> Result | None:
    """None means the whole study."""
    if not result_id:
        return None
    for result in list_results(db, project_id).get(report_id, []):
        if result.id == result_id:
            return result
    raise ValueError("This result is not in the paper any more. Reload the page.")


def add_result(db: Database, project_id: str, report_id: str, name: str, separate: bool) -> Result:
    name = " ".join(name.split())[:120]
    if not name:
        raise ValueError("Name the result, for example: Men, or 12 months.")
    taken = {WHOLE.lower(), *(r.name.lower() for r in list_results(db, project_id).get(report_id, []))}
    if name.lower() in taken:
        raise ValueError(f"This paper already has a result called {name}.")
    with db.transaction():
        study = db.create_study(Study(project_id=project_id, label=name, notes=json.dumps({"result_of": report_id, "separate": separate})))
        db.link_report_to_study(ReportStudyLink(
            project_id=project_id, report_id=report_id, study_id=study.study_id, relationship=ReportStudyRelationship.SUB_ANALYSIS,
        ))
    return Result(study.study_id, report_id, name, separate)


def remove_result(db: Database, project_id: str, report_id: str, result_id: str) -> None:
    """Hides it everywhere. Its values stay in the history, which is never deleted."""
    result = get_result(db, project_id, report_id, result_id)
    if result is None:
        raise ValueError("The whole study cannot be removed.")
    db.append_audit_event(project_id=project_id, entity_type="paper_result", entity_id=result.id, action="removed", payload={"name": result.name})
