"""Help around the suggestions for include or exclude: what the AI can learn from the reviewer, which suggestions are out of date,
and a check of a random part of what it would exclude. None of this decides about a paper.
"""

from __future__ import annotations

import random
import re
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningEvent, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline import judge
from meta_engine.pipeline.fulltext import decide
from meta_engine.pipeline.planted import planted_orders
from meta_engine.pipeline.screener import _no_headings, derive_screening_state
from meta_engine.web import practice
from meta_engine.web.common import interval, require_project
from meta_engine.web.dependencies import _Protocol

CHECK = "exclude_check"
SAMPLE, FEWEST = 20, 10
SHOWN = 3  # examples of each kind. More make the question long, and an AI on this computer slow
WORTH = 3  # new corrections before reading the rest again is offered
_BY_MURPH = re.compile(r"Confirmed Murph's suggestion|Changed from Murph's suggestion|Practice round \d+|Random check|Second look")

Events = dict[str, list[ScreeningEvent]]


def _corrections(db: Database, pid: str, events: Events, protocol: _Protocol) -> list[tuple[str, ScreeningEvent]]:
    """Papers that a person included or excluded and the AI had judged in another way, the newest first. Old rules teach nothing."""
    if db.double_screening(pid):  # what one reviewer thinks must not reach the other through the AI
        return []
    found = []
    for study_id, history in events.items():
        state = derive_screening_state(history)
        human = state.adjudication_event or (list(state.human_events_by_reviewer.values()) or [None])[-1]
        if not human or not state.ai_event or state.has_disagreement or human.decision in (state.ai_event.decision, ScreeningVerdict.UNCERTAIN):
            continue
        if not protocol.since_version(human.protocol_version_id, human.created_at):
            found.append((study_id, human))
    return sorted(found, key=lambda f: f[1].created_at, reverse=True)


def examples(db: Database, pid: str, events: Events) -> tuple[str, int]:
    """The corrections as text for the AI, and how many there are in it."""
    project, studies = require_project(db, pid), {s.study_id: s for s in db.list_canonical_studies(pid)}
    rules = {c.code: c.description for c in project.criteria.exclusion}
    taken: dict[ScreeningVerdict, list[str]] = {ScreeningVerdict.INCLUDE: [], ScreeningVerdict.EXCLUDE: []}
    for study_id, human in _corrections(db, pid, events, _Protocol(db, pid)):
        study = studies.get(study_id)
        if study is None or len(taken[human.decision]) == SHOWN or planted_orders(f"{study.title}\n{study.abstract or ''}"):
            continue
        note = "" if not human.rationale or _BY_MURPH.fullmatch(human.rationale) else human.rationale
        why = ". ".join(x.rstrip(".") for x in (rules.get(human.rule_code or "", ""), _no_headings(" ".join(note.split()))[:200]) if x)
        taken[human.decision].append(f"- Title: {_no_headings(study.title)}\n  Abstract: {_no_headings(' '.join((study.abstract or 'none').split()))[:500]}\n  The reviewer's decision: {human.decision.value}{f'. {why}' if why else ''}")
    lines = [*taken[ScreeningVerdict.INCLUDE], *taken[ScreeningVerdict.EXCLUDE]]
    if not lines:
        return "", 0
    head = "EARLIER DECISIONS of the reviewer on other papers, where an AI had judged differently. They show how the reviewer understands the criteria. Do not return entries for them."
    return "\n".join(["", head, *lines, ""]), len(lines)


def _undecided(db: Database, pid: str, events: Events) -> dict[str, ScreeningEvent]:
    """Suggestions that nobody has decided on. Those of an open practice round stay as they are."""
    practising = practice.open_ids(db, pid)
    states = {i: derive_screening_state(h) for i, h in events.items() if i not in practising}
    return {i: s.ai_event for i, s in states.items() if s.ai_event and not s.human_events_by_reviewer and not s.adjudication_event}


def again(db: Database, pid: str, events: Events) -> dict[str, Any]:
    """Which suggestions are worth a new reading: those from before the protocol changed, and those from before the reviewer corrected some."""
    protocol, waiting = _Protocol(db, pid), _undecided(db, pid, events)
    weighed = judge.changed_at(db, pid)
    old = [i for i, e in waiting.items() if e.created_at < weighed or protocol.since_version(e.protocol_version_id, e.created_at)]
    first = min((e.created_at for e in waiting.values()), default="")
    newer = [h.created_at for _, h in _corrections(db, pid, events, protocol) if h.created_at > first]
    unaware = [i for i, e in waiting.items() if len(newer) >= WORTH and e.created_at < newer[0]]
    return {"old": old, "corrections": len(newer) if unaware else 0, "ids": sorted({*old, *unaware})}


# --- A random part of what would be excluded -----------------------------------------------------


def _excluded(db: Database, pid: str, events: Events) -> dict[str, ScreeningEvent]:
    return {i: e for i, e in _undecided(db, pid, events).items() if e.decision == ScreeningVerdict.EXCLUDE}


def _human(history: list[ScreeningEvent]) -> ScreeningVerdict | None:
    state = derive_screening_state(history)
    return state.effective_decision if state.human_events_by_reviewer or state.adjudication_event else None


def check(db: Database, pid: str, events: Events) -> dict[str, Any]:
    """Where the check stands. Its result counts only for the suggestions that were there when the papers were drawn."""
    out: dict[str, Any] = {"status": "", "left": [], "total": 0, "kept": 0, "others": 0, "most": None}
    if db.double_screening(pid):
        return out
    there = _excluded(db, pid, events)
    rounds = db.list_audit_events(pid, entity_type=CHECK)
    if rounds:
        last = rounds[-1]
        ids = [i for i in last.payload["ids"] if i in events]
        said = {i: d for i in ids if (d := _human(events[i])) is not None}
        left = [i for i in ids if i not in said]
        drawn_from = set(last.payload["from"])
        kept = sum(d != ScreeningVerdict.EXCLUDE for d in said.values())
        if left:
            return out | {"status": "open", "left": left, "total": len(ids)}
        if ids and all(i in drawn_from and e.created_at <= last.created_at for i, e in there.items()):
            return out | {"status": "done", "total": len(ids), "kept": kept, "others": len(there), "most": interval(kept, len(ids))[1]}
    return out | {"status": "offer", "total": min(SAMPLE, len(there)), "others": len(there)} if len(there) >= FEWEST else out


def change_check(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web import autopilot  # that module uses this one

    pid, action = request.path_params["pid"], body.get("action")
    project = require_project(db, pid)
    events = autopilot._events(db, pid)
    now = check(db, pid, events)
    if action == "start":
        if now["status"] != "offer":
            raise ValueError("There is nothing to check now.")
        there = sorted(_excluded(db, pid, events))
        db.append_audit_event(project_id=pid, entity_type=CHECK, entity_id=pid, action="started", payload={"ids": random.SystemRandom().sample(there, now["total"]), "from": there})
    elif action == "answer":
        study_id, verdict = str(body.get("id")), ScreeningVerdict(body.get("decision"))
        if study_id not in now["left"]:
            raise ValueError("This paper is not waiting in the check.")
        ai = derive_screening_state(events[study_id]).ai_event
        codes = {c.code for c in project.criteria.exclusion}
        reason = ai.rule_code if ai and ai.decision == verdict == ScreeningVerdict.EXCLUDE and ai.rule_code in codes else None
        decide(db, pid, str(body.get("reviewer_id") or ""), ScreeningStage.ABSTRACT, verdict, study_id, rule_code=reason, rationale="Random check")
    else:
        raise ValueError("Request refused.")
    return autopilot.get_state(db, request, None)

