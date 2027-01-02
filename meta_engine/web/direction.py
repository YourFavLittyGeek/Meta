"""Is more of an outcome good or bad? Only a person can say. The words under a forest plot depend on it.

The answer belongs to the outcome, so that an analysis that is run again keeps it. Without an answer nothing is said to be better.
"""

from __future__ import annotations

from typing import Any

from starlette.requests import Request

from meta_engine.analysis.models import EffectMeasure, MetaAnalysisResult
from meta_engine.analysis.single_arm import SINGLE_ARM_MEASURES
from meta_engine.core.db import Database
from meta_engine.web.common import require_project

LOG = "outcome_direction"


def _key(outcome: str) -> str:
    return " ".join(outcome.lower().split())


def asked(result: MetaAnalysisResult) -> bool:
    """Only a comparison of two groups has a better side."""
    return result.config.effect_measure not in SINGLE_ARM_MEASURES and result.config.effect_measure != EffectMeasure.ZCOR


def answers(db: Database, pid: str) -> dict[str, str]:
    """By outcome: "more" when more of it is good, "less" when more of it is bad."""
    last = {e.entity_id: e.payload.get("better") for e in db.list_audit_events(pid, entity_type=LOG)}
    return {k: v for k, v in last.items() if v in ("more", "less")}


def better(db: Database, pid: str, result: MetaAnalysisResult) -> str | None:
    return answers(db, pid).get(_key(result.config.outcome_name)) if asked(result) else None


def save(db: Database, pid: str, outcome: str, value: str | None, reviewer_id: str) -> None:
    db.append_audit_event(project_id=pid, actor_reviewer_id=reviewer_id, entity_type=LOG, entity_id=_key(outcome), action="set", payload={"better": value, "outcome": outcome})


def set_direction(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web import analysis

    pid = request.path_params["pid"]
    require_project(db, pid)
    result = analysis._find(db, request)
    if not asked(result):
        raise ValueError("This result has no two groups, so no side is better.")
    reviewer = db.get_reviewer(str(body.get("reviewer_id") or ""))
    if reviewer is None or reviewer.project_id != pid or reviewer.is_ai:
        raise ValueError("Enter your name in the panel first.")
    value = body.get("better")
    if value not in ("more", "less", None):
        raise ValueError("Say whether more of this outcome is good or bad.")
    save(db, pid, result.config.outcome_name, value, reviewer.reviewer_id)
    return {"better": value}
