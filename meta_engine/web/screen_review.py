"""Looking back at the decisions: those that Murph has strong evidence against, and how often its suggestions were right.

It changes no decision. With two independent reviewers there are no warnings, because they would tell one what the AI thinks.
"""

from __future__ import annotations

from typing import Any

from starlette.requests import Request

from meta_engine.analysis.agreement import cohen_kappa
from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningEvent, ScreeningEventSource, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline import judge
from meta_engine.pipeline.screener import derive_screening_state
from meta_engine.web import criteria_check, practice
from meta_engine.web.common import interval, require_project
from meta_engine.web.dependencies import _Protocol

SURE = "decision_sure"
KEEP = (ScreeningVerdict.INCLUDE.value, ScreeningVerdict.UNCERTAIN.value)


def _histories(db: Database, pid: str, stage: ScreeningStage) -> dict[str, list[ScreeningEvent]]:
    found: dict[str, list[ScreeningEvent]] = {}
    for e in db.list_screening_events(pid, stage=stage):
        if e.study_id:
            found.setdefault(e.study_id, []).append(e)
    return found


def _final(history: list[ScreeningEvent]) -> ScreeningEvent | None:
    """The decision of a person that counts."""
    state = derive_screening_state(history)
    if state.has_disagreement:
        return None
    return state.adjudication_event or (list(state.human_events_by_reviewer.values()) or [None])[-1]


# --- Decisions to look at again ------------------------------------------------------------------


def doubts(db: Database, pid: str) -> list[dict[str, Any]]:
    """An abstract that was excluded although every part fits, and a full text that was decided against sentences found in it."""
    if db.double_screening(pid):
        return []
    sure = {e.entity_id for e in db.list_audit_events(pid, entity_type=SURE)}
    titles = {s.study_id: s.title or "Untitled" for s in db.list_canonical_studies(pid)}
    protocol, found = _Protocol(db, pid), []

    def add(stage: str, study_id: str, human: ScreeningEvent, why: str) -> None:
        if human.event_id not in sure and study_id in titles:
            found.append({"id": study_id, "stage": stage, "title": titles[study_id], "decision": human.decision.value, "why": why, "event": human.event_id, "when": human.created_at})

    for study_id, history in _histories(db, pid, ScreeningStage.ABSTRACT).items():
        human, ai = _final(history), derive_screening_state(history).ai_event
        if not human or not ai or human.decision != ScreeningVerdict.EXCLUDE or ai.decision != ScreeningVerdict.INCLUDE:
            continue
        checks = [line for line in (ai.rationale or "").splitlines() if ": met. " in line or ": unclear. " in line or ": not met. " in line]
        if checks and all(": met. " in c for c in checks) and not protocol.since_version(ai.protocol_version_id, ai.created_at):
            add("abstract", study_id, human, "You excluded it, but Murph found in the abstract that every part of your question fits.")
    levels = judge.levels(db, require_project(db, pid))
    checked, reports = criteria_check.saved(db, pid), db.map_study_reports(pid)
    for study_id, history in _histories(db, pid, ScreeningStage.FULLTEXT).items():
        human, c = _final(history), checked.get(study_id)
        if not human or not c or c["old"] or not (report := reports.get(study_id)) or report.pdf_path != c["file"]:
            continue
        if human.decision == ScreeningVerdict.EXCLUDE and c["decision"] == "include":
            add("fulltext", study_id, human, "You excluded it, but Murph thinks that it belongs in the review, and found a sentence in the full text for each of your musts.")
        elif human.decision == ScreeningVerdict.INCLUDE and c["decision"] == "exclude":
            against = criteria_check.against_must(c, levels)[0]
            add("fulltext", study_id, human, f"You included it, but Murph found this against it on page {against['page']}: “{against['quote']}” ({against['name']}: {against['text']})")
    return sorted(found, key=lambda d: d["when"], reverse=True)


def get_doubts(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    return doubts(db, pid)


def confirm(db: Database, request: Request, body: Any) -> Any:
    """The reviewer looked again and stays with the decision. A new decision can be doubted again."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    now = doubts(db, pid)
    if body.get("event") not in {d["event"] for d in now}:
        raise ValueError("This decision has changed. Reload the page and look once more.")
    db.append_audit_event(project_id=pid, entity_type=SURE, entity_id=str(body["event"]), action="confirmed", payload={})
    return [d for d in now if d["event"] != body["event"]]


# --- How often Murph was right -------------------------------------------------------------------


def _score(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """`pairs`: what Murph said and what the person decided. Unsure papers are kept, as in the review."""
    kept = [ai for ai, human in pairs if human in KEEP]
    out = [ai for ai, human in pairs if human not in KEEP]
    found = sum(ai in KEEP for ai in kept)
    a = cohen_kappa([(str(ai in KEEP), str(human in KEEP)) for ai, human in pairs]) if pairs else None
    return {
        "papers": len(pairs), "kept": len(kept), "found": found, "interval": interval(found, len(kept)) if kept else None,
        "out": len(out), "set_aside": sum(ai not in KEEP for ai in out), "same": a.same if a else 0, "kappa": a.kappa if a else None,
    }


def score(db: Database, pid: str) -> dict[str, Any]:
    """`blind`: the practice rounds, where the reviewer answered before seeing what Murph thinks. Only they are a fair test."""
    abstracts = _histories(db, pid, ScreeningStage.ABSTRACT)
    every = []
    for history in abstracts.values():
        human = _final(history)
        before = [e for e in history if e.source_type == ScreeningEventSource.AI_PROPOSAL and human and e.created_at <= human.created_at]
        if human and before:
            every.append((before[-1].decision.value, human.decision.value))
    blind, answers = [], {}
    for event in db.list_audit_events(pid, entity_type=practice.ABSTRACTS):
        if event.action == "started":
            answers = {}
        elif event.action == "answered":
            answers[event.payload["id"]] = event.payload["decision"]
        elif event.action == "finished":
            for study_id, mine in answers.items():
                said = [e for e in abstracts.get(study_id, []) if e.source_type == ScreeningEventSource.AI_PROPOSAL and e.created_at <= event.created_at]
                if said:
                    blind.append((said[-1].decision.value, mine))
    checks: dict[str, list[Any]] = {}
    for c in db.list_audit_events(pid, entity_type=criteria_check.LOG):
        checks.setdefault(c.entity_id, []).append(c)
    full = []
    for study_id, history in _histories(db, pid, ScreeningStage.FULLTEXT).items():
        human = _final(history)
        seen = [c for c in checks.get(study_id, []) if human and c.created_at <= human.created_at]
        if human and seen and human.decision != ScreeningVerdict.UNCERTAIN:
            full.append((criteria_check.suggestion(seen[-1].payload, judge.levels(db, require_project(db, pid), human.created_at))[0], human.decision.value))
    return {"abstracts": _score(every), "blind": _score(blind), "fulltext": _score(full)}


def get_score(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    return score(db, pid)


def sentences(db: Database, pid: str) -> list[str]:
    """For the statement on the use of AI."""
    s, out = score(db, pid), []
    for key, what in (("abstracts", "title and abstract"), ("blind", "title and abstract that the reviewer judged before seeing the suggestion"), ("fulltext", "full text")):
        r = s[key]
        if not r["papers"]:
            continue
        text = f"In {r['papers']:,} {'paper' if r['papers'] == 1 else 'papers'} screened by {what}, the last suggestion of the AI was compared with the decision of the reviewers."
        if r["kept"]:
            text += f" Of the {r['kept']:,} papers that the reviewers kept, the AI had kept {r['found']:,} ({100 * r['found'] / r['kept']:.0f}%, 95% CI {100 * r['interval'][0]:.0f} to {100 * r['interval'][1]:.0f}%)."
        if r["out"]:
            text += f" Of the {r['out']:,} that they excluded, the AI had suggested to exclude {r['set_aside']:,}."
        out.append(text + (f" Cohen's kappa was {r['kappa']:.2f}." if r["kappa"] is not None else ""))
    if s["abstracts"]["papers"] or s["fulltext"]["papers"]:
        out.append("Outside the practice rounds the reviewers could see the suggestions while deciding, which can make the agreement look better than it is.")
    return out
