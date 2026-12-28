"""Practice rounds: the reviewer and the AI judge the same papers separately, then compare.

Abstracts: the reviewer decides on about 20 without seeing what the AI thinks. Their final decisions
count, so no work is lost. Values: the reviewer fills in a few papers before the AI has read them.
"""

from __future__ import annotations

import random
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.core.models import FieldDataType, ScreeningEvent, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline.extractor import ValueState, classify_value_state
from meta_engine.pipeline.fulltext import decide
from meta_engine.pipeline.screener import derive_screening_state
from meta_engine.web.common import require_project

ABSTRACTS, PAPERS = "practice_abstracts", "practice_papers"
SAMPLE, FEWEST = 20, 10  # with fewer abstracts a practice round costs as much as the work itself
PAPER_SAMPLE, FEWEST_PAPERS = 3, 5


def _round(db: Database, pid: str, kind: str) -> dict[str, Any]:
    """Where the latest round stands: number of rounds, whether it is open, its ids and answers."""
    now: dict[str, Any] = {"round": 0, "status": "", "ids": [], "answers": {}}
    for e in db.list_audit_events(pid, entity_type=kind):
        if e.action == "started":
            now = {"round": now["round"] + 1, "status": "open", "ids": e.payload["ids"], "answers": {}}
        elif e.action == "answered":
            now["answers"][e.payload["id"]] = e.payload["decision"]
        else:
            now["status"] = e.action  # finished or skipped
    return now


def _sample(pid: str, number: int, ids: list[str], size: int) -> list[str]:
    return random.Random(f"{pid}:{number}").sample(sorted(ids), min(size, len(ids)))


def _log(db: Database, pid: str, kind: str, action: str, payload: dict[str, Any] | None = None) -> None:
    db.append_audit_event(project_id=pid, entity_type=kind, entity_id=pid, action=action, payload=payload or {})


# --- Abstracts -------------------------------------------------------------------------------------


def _untouched(db: Database, pid: str, events: dict[str, list[ScreeningEvent]]) -> list[str]:
    return [s.study_id for s in db.list_canonical_studies(pid) if not events.get(s.study_id) and (s.abstract or "").strip()]


def abstracts(db: Database, pid: str, events: dict[str, list[ScreeningEvent]], running: bool) -> dict[str, Any]:
    now = _round(db, pid, ABSTRACTS)
    free = len(_untouched(db, pid, events))
    out: dict[str, Any] = {"status": "", "round": now["round"], "can_start": now["status"] != "open" and free >= FEWEST, "items": []}
    if now["status"] == "open":
        ai = {i: derive_screening_state(events.get(i, [])).ai_event for i in now["ids"]}
        answered = all(i in now["answers"] for i in now["ids"])
        out["status"] = "decide" if not answered else "compare" if all(ai.values()) else "waiting"
        out["ai_left"] = sum(1 for e in ai.values() if e is None)
        out["items"] = [
            {"id": i, "mine": now["answers"].get(i), "ai": ai[i].decision.value if out["status"] == "compare" and ai[i] else None}
            for i in now["ids"]
        ]
    elif not now["status"] and free >= FEWEST and not any(events.values()):
        out["status"] = "offer"
    return out


def open_ids(db: Database, pid: str) -> set[str]:
    now = _round(db, pid, ABSTRACTS)
    return set(now["ids"]) if now["status"] == "open" else set()


def wanted(db: Database, pid: str, events: dict[str, list[ScreeningEvent]]) -> bool:
    """Whether to stop before the AI reads everything, so that a practice round is still possible."""
    return abstracts(db, pid, events, False)["status"] in ("offer", "decide", "waiting", "compare")


def change_abstracts(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web import autopilot  # that module uses this one

    pid, action = request.path_params["pid"], body.get("action")
    project = require_project(db, pid)
    events = autopilot._events(db, pid)
    now = _round(db, pid, ABSTRACTS)
    if action == "start":
        free = _untouched(db, pid, events)
        if now["status"] == "open" or not free:
            raise ValueError("A practice round needs abstracts that nobody has judged yet.")
        _log(db, pid, ABSTRACTS, "started", {"ids": _sample(pid, now["round"], free, SAMPLE)})
    elif action == "skip":
        _log(db, pid, ABSTRACTS, "skipped")
    elif now["status"] != "open":
        raise ValueError("There is no practice round to work on.")
    elif action == "answer":
        if body.get("id") not in now["ids"]:
            raise ValueError("This abstract is not in the practice round.")
        if abstracts(db, pid, events, False)["status"] == "compare":
            raise ValueError("The answers are already being compared.")
        _log(db, pid, ABSTRACTS, "answered", {"id": body["id"], "decision": ScreeningVerdict(body.get("decision")).value})
    elif action == "finish" and db.double_screening(pid):
        raise ValueError("Two reviewers decide independently in this project. Do it on the Screening page, one by one.")
    elif action == "finish":
        final = body.get("decisions")
        if not isinstance(final, dict) or set(final) != set(now["ids"]):
            raise ValueError("Give a final decision for every abstract.")
        codes = {c.code for c in project.criteria.exclusion}
        with db.transaction():
            for study_id, decision in final.items():
                state = derive_screening_state(events.get(study_id, []))
                if state.human_events_by_reviewer or state.adjudication_event:
                    continue  # decided on the screening page in the meantime
                verdict, ai = ScreeningVerdict(decision), state.ai_event
                reason = ai.rule_code if ai and ai.decision == verdict == ScreeningVerdict.EXCLUDE and ai.rule_code in codes else None
                decide(
                    db, pid, str(body.get("reviewer_id") or ""), ScreeningStage.ABSTRACT, verdict, study_id,
                    rule_code=reason, rationale=f"Practice round {now['round']}",
                )
            _log(db, pid, ABSTRACTS, "finished")
    else:
        raise ValueError("Request refused.")
    return autopilot.get_state(db, request, None)


# --- Values ----------------------------------------------------------------------------------------


def _same(kind: FieldDataType, mine: Any, ai: Any) -> bool:
    def plain(v: Any) -> str | None:
        if v is None or classify_value_state(v.raw_value) != ValueState.PRESENT:
            return None
        text = v.normalized_value if v.normalized_value is not None else v.raw_value
        return " ".join(str(text).lower().split())

    a, b = plain(mine), plain(ai)
    if a is None or b is None or kind not in (FieldDataType.INTEGER, FieldDataType.FLOAT):
        return a == b
    try:
        return float(a) == float(b)
    except ValueError:
        return a == b


def paper_ids(db: Database, pid: str) -> list[str]:
    now = _round(db, pid, PAPERS)
    return now["ids"] if now["status"] == "open" else []


def is_open(db: Database, pid: str) -> bool:
    """The reviewer is filling in papers alone, so DALIL must not read them yet."""
    return bool(_round(db, pid, PAPERS)["status"] == "open")


def papers(db: Database, pid: str, listed: list[dict[str, Any]], n_fields: int, running: bool) -> dict[str, Any]:
    """`listed` are the papers of the automatic page that are still in the review."""
    now = _round(db, pid, PAPERS)
    out: dict[str, Any] = {"status": "", "papers": [], "rows": []}
    if now["status"] == "open":
        mine = [p for p in listed if p["key"] in now["ids"] and p["has_pdf"]]
        out["papers"] = [{"key": p["key"], "title": p["title"], "verified": p["verified"], "read": p["read"]} for p in mine]
        read = [p for p in mine if p["read"]]
        out["status"] = "compare" if read and not running else "ready" if mine and all(p["verified"] == n_fields for p in mine) else "fill"
        if out["status"] == "compare":
            out["rows"] = [row for p in read for row in _rows(db, pid, p)]
    elif not now["status"] and not any(p["read"] or p["verified"] for p in listed) and sum(p["has_pdf"] for p in listed) >= FEWEST_PAPERS:
        out["status"] = "offer"
    return out


def _rows(db: Database, pid: str, paper: dict[str, Any]) -> list[dict[str, Any]]:
    runs = [r.extraction_run_id for r in db.list_extraction_runs(pid) if r.report_id == paper["key"] and not r.research_study_id and r.status == "completed"]
    rows = []
    for f in db.list_extraction_fields(pid):
        history = db.list_extraction_value_history(pid, f.field_id, report_id=paper["key"])
        mine = next((v for v in reversed(history) if v.is_human_verified), None)
        ai = next((v for v in reversed(history) if v.extraction_run_id == runs[-1]), None)  # none: it found nothing
        rows.append({
            "key": paper["key"], "title": paper["title"], "field_id": f.field_id, "field": f.name, "description": f.description,
            "text": f.data_type in (FieldDataType.STRING, FieldDataType.LIST), "mine": mine.raw_value if mine else None,
            "ai": ai.raw_value if ai else None, "quote": ai.source_quote if ai else None, "page": ai.page_number if ai else None,
            "same": _same(f.data_type, mine, ai),
        })
    return rows


def change_papers(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web import autopilot

    pid, action = request.path_params["pid"], body.get("action")
    require_project(db, pid)
    now = _round(db, pid, PAPERS)
    if action == "start":
        read = autopilot._read(db, pid)
        free = [i.report.report_id for i in autopilot._chosen(db, pid) if autopilot._has_pdf(db, i) and i.report.report_id not in read]
        if now["status"] == "open" or not free:
            raise ValueError("Practice needs papers with a PDF that DALIL has not read yet.")
        _log(db, pid, PAPERS, "started", {"ids": _sample(pid, now["round"], free, PAPER_SAMPLE)})
    elif action in ("skip", "finish"):
        _log(db, pid, PAPERS, "skipped" if action == "skip" else "finished")
    elif action == "describe":
        db.update_extraction_field_description(pid, str(body.get("field_id")), " ".join(str(body.get("description") or "").split())[:500])
    else:
        raise ValueError("Request refused.")
    return autopilot.get_state(db, request, None)
