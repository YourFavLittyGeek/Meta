"""A second judgement of some papers that the reviewer excluded, drawn at random.

A paper that is left out by mistake is never seen again, whoever made the mistake. The first reason and the view of the AI are hidden until
the reviewer has judged again. Where the two judgements differ nothing changes until the reviewer settles it. No AI takes part.
With two independent reviewers there is no such check, because every paper is judged twice already.
"""

from __future__ import annotations

import random
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningEvent, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline.fulltext import decide, list_fulltext_items
from meta_engine.web.common import interval, require_project
from meta_engine.web.screen_review import _final, _histories

LOG, NOTE = "own_check", "Second look"
SIZE = {ScreeningStage.ABSTRACT: (20, 10), ScreeningStage.FULLTEXT: (10, 5)}  # how many are drawn, and the fewest that are worth it: a full text takes long


def _excluded(db: Database, pid: str, stage: ScreeningStage, reviewer: str) -> dict[str, ScreeningEvent]:
    """What this person excluded, and nobody changed since."""
    there = {i.study.study_id for i in list_fulltext_items(db, pid)} if stage == ScreeningStage.FULLTEXT else {s.study_id for s in db.list_canonical_studies(pid)}
    found = {i: _final(h) for i, h in _histories(db, pid, stage).items() if i in there}
    return {i: e for i, e in found.items() if e and e.decision == ScreeningVerdict.EXCLUDE and e.reviewer_id == reviewer}


def view(db: Database, pid: str, stage: ScreeningStage, reviewer: str) -> dict[str, Any]:
    """`left`: still to judge. `differ`: judged differently this time and not settled. `back`: no longer excluded. `others`: excluded and not in the sample."""
    out: dict[str, Any] = {"status": "", "total": 0, "done": 0, "left": [], "differ": [], "back": 0, "others": 0, "most": None}
    if not reviewer or db.double_screening(pid):
        return out
    size, fewest = SIZE[stage]
    now = _excluded(db, pid, stage, reviewer)
    log = [e for e in db.list_audit_events(pid, entity_type=LOG) if e.entity_id == reviewer and e.payload["stage"] == stage.value]
    starts = [n for n, e in enumerate(log) if e.action == "started"]
    drawn = {i for n in starts for i in log[n].payload["ids"]}
    fresh = [i for i in now if i not in drawn]
    if starts:
        first = log[starts[-1]].payload
        ids, since = first["ids"], log[starts[-1] + 1 :]
        said = {e.payload["id"]: e.payload["decision"] for e in since if e.action == "answered"}
        settled = {e.payload["id"] for e in since if e.action == "settled"}
        left = [i for i in ids if i in now and i not in said]
        titles = {s.study_id: s.title or "Untitled" for s in db.list_canonical_studies(pid)}
        rules = {c.code: c.description for c in require_project(db, pid).criteria.exclusion}
        differ = [
            {"id": i, "title": titles.get(i, "Untitled"), "now": said[i], "reason": rules.get(now[i].rule_code or "", now[i].rule_code) or None}
            for i in ids if i in now and i not in settled and said.get(i, "exclude") != ScreeningVerdict.EXCLUDE.value
        ]
        out |= {"total": len(ids), "done": len(ids) - len(left), "left": left, "differ": differ}
        if left or differ:
            return out | {"status": "open" if left else "settle"}
        if len([i for i in now if i not in set(first["from"])]) < fewest:
            back = sum(i not in now for i in ids)
            others = len(fresh)
            return out | {"status": "done", "back": back, "others": others, "most": interval(back, len(ids))[1]}
    if len(fresh) < fewest:
        return out | {"total": 0, "done": 0}
    return out | {"status": "offer", "total": min(size, len(fresh)), "done": 0, "others": len(fresh)}


def get(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    return view(db, pid, ScreeningStage(request.query_params.get("stage")), request.query_params.get("reviewer") or "")


def change(db: Database, request: Request, body: Any) -> Any:
    pid, action = request.path_params["pid"], body.get("action")
    require_project(db, pid)
    stage, reviewer = ScreeningStage(body.get("stage")), str(body.get("reviewer_id") or "")
    now = view(db, pid, stage, reviewer)

    def log(what: str, payload: dict[str, Any]) -> None:
        db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=reviewer, action=what, payload={"stage": stage.value, **payload}, actor_reviewer_id=reviewer)

    if action == "start":
        if now["status"] != "offer":
            raise ValueError("There is nothing to check now.")
        drawn = {i for e in db.list_audit_events(pid, entity_type=LOG) if e.action == "started" and e.entity_id == reviewer and e.payload["stage"] == stage.value for i in e.payload["ids"]}
        every = sorted(_excluded(db, pid, stage, reviewer))
        log("started", {"ids": random.SystemRandom().sample([i for i in every if i not in drawn], now["total"]), "from": every})
    elif action == "answer":
        study_id, verdict = str(body.get("id")), ScreeningVerdict(body.get("decision"))
        if study_id not in now["left"]:
            raise ValueError("This paper is not waiting in the check.")
        log("answered", {"id": study_id, "decision": verdict.value})
    elif action == "settle":
        paper = next((d for d in now["differ"] if d["id"] == body.get("id")), None)
        if not paper:
            raise ValueError("This paper is settled already.")
        if body.get("keep") is not True:  # the first decision stays in the history
            decide(db, pid, reviewer, stage, ScreeningVerdict(paper["now"]), paper["id"], rationale=NOTE)
        log("settled", {"id": paper["id"], "changed": body.get("keep") is not True})
    else:
        raise ValueError("Request refused.")
    return view(db, pid, stage, reviewer)


def unfinished(db: Database, pid: str) -> dict[str, int]:
    """For the final check: how many papers wait in each stage."""
    found = {}
    for stage in SIZE:
        views = [view(db, pid, stage, r.reviewer_id) for r in db.list_reviewers(pid)]
        if n := sum(len(v["left"]) + len(v["differ"]) for v in views):
            found[stage.value] = n
    return found
