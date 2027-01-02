"""Today: what each project needs from the reviewer now, worked out from what is saved."""

from __future__ import annotations

from typing import Any

from starlette.requests import Request

from meta_engine.analysis.appraisal import list_risk_of_bias
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.core.db import Database
from meta_engine.web import accuracy, autopilot, dependencies, models, paper_check, planner, search_again
from meta_engine.web.common import require_project


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count:,} {one if count == 1 else many or one + 's'}"


def _screening(state: dict[str, Any], auto: bool) -> list[tuple[str, str]]:
    left = [r for r in state["records"] if r["decision"] is None]
    if not auto:
        return [(f"Screen {_n(len(left), 'abstract')}", "screen")] if left else []
    practice, page = state["practice"], "auto/screen"
    if practice["status"]:
        unanswered = sum(1 for i in practice["items"] if i["mine"] is None)
        return [({
            "offer": f"Practise with Murph before it reads {_n(state['waiting'], 'abstract')}",
            "decide": f"Judge {_n(unanswered, 'practice abstract')}",
            "waiting": "Let Murph judge the practice abstracts",
            "compare": "Compare your practice answers with Murph's",
        }[practice["status"]], page)]
    suggested = len(left) - state["waiting"]
    rows = [(f"Check Murph's suggestions for {_n(suggested, 'abstract')}", page)] if suggested else []
    return rows + ([(f"Let Murph read {_n(state['waiting'], 'abstract')}", page)] if state["waiting"] else [])


def _papers(state: dict[str, Any], auto: bool, extra: list[dict[str, Any]], screened: bool) -> list[tuple[str, str]]:
    """PDFs to get, papers to read, and values to check. `extra` are papers added without a search.

    By hand, values wait until the stages before them are done, as the pages do.
    """
    fields, rows = state["field_count"], []
    active = [p for p in state["papers"] if p["decision"] != "exclude" and p["retrieval"] != "not_retrieved"]
    without = [p for p in active if not p["has_pdf"]]
    unsought = [p for p in without if p["retrieval"] == "not_sought"] if auto else []
    missing = [p for p in without if p not in unsought and (auto or p["retrieval"] != "retrieved")]  # by hand, a paper can be read in print
    if unsought:
        rows.append((f"Find the free PDFs of {_n(len(unsought), 'paper')}", "auto/papers"))
    if missing:
        rows.append((f"Add {_n(len(missing), 'PDF')}", "auto/papers" if auto else "pdfs"))
    have = [p for p in active if p["has_pdf"]]
    if auto:
        practice = state["paper_practice"]["status"]
        if practice in ("fill", "ready", "compare"):
            rows.append(({
                "fill": "Fill in the practice papers yourself", "ready": "Let Murph read the practice papers",
                "compare": "Compare your practice values with Murph's",
            }[practice], "auto/papers"))
        else:
            unread = [p for p in have if not p["read"] and not p["failed"] and (p["verified"] < fields or p["decision"] != "include")]
            if unread:
                rows.append((f"Let Murph read {_n(len(unread), 'paper')}", "auto/papers"))
            check = [p for p in have if p["read"] and (p["verified"] < fields or p["decision"] != "include")]
            if check:
                rows.append((f"Check the values of {_n(len(check), 'paper')}", "auto/values"))
        by_hand = [p for p in have if p["failed"] and not p["read"] and p["verified"] < fields]
        if by_hand:
            rows.append((f"Fill in {_n(len(by_hand), 'paper')} Murph could not read", f"extract/{by_hand[0]['key']}"))
    else:
        undecided = [p for p in active if p["decision"] is None and p["retrieval"] == "retrieved"]
        if undecided:
            rows.append((f"Decide on {_n(len(undecided), 'full text')}", "fulltext"))
        have = [p for p in have if p["decision"]] if (screened and not rows) or any(p["verified"] for p in have) else []
    if not auto or extra:
        open_ = [p for p in (extra if auto else have + extra) if p["verified"] < fields]
        if open_:
            rows.append((f"Collect the values of {_n(len(open_), 'paper')}", f"extract/{open_[0]['key']}"))
        elif not fields and (have or extra):
            rows.append(("Choose what to collect from each paper", "extract"))
    return rows


def get_today(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.server import _papers as all_papers

    pid = request.path_params["pid"]
    project = require_project(db, pid)
    auto = autopilot.is_automatic(db, pid)
    state = autopilot.get_state(db, request, None)
    job = state["job"]
    values = db.map_effective_extraction_values(pid)
    fields = {f.field_id for f in db.list_extraction_fields(pid)}
    checked: dict[str, int] = {}
    for (rid, fid), value in values.items():
        if value.is_human_verified and fid in fields:
            checked[rid] = checked.get(rid, 0) + 1
    extra = [p | {"verified": checked.get(p["key"], 0)} for p in all_papers(db, pid) if not p["from_search"] and p["has_pdf"]]

    again = dependencies.stages_to_check(db, pid)
    look = search_again.last_look(db, pid)
    if job["running"]:
        items = []  # what is left changes until the AI is done
    else:
        items = [(job["error"], "chat" if job["kind"] == "chat" else "ask" if job["kind"] == "ask" else f"auto/{state['step']}", True)] if job["error"] else []
        if state["duplicates"]:
            items.append((f"Check {_n(state['duplicates'], 'pair')} that may be the same study", "search", False))
        if look and look["count"]:
            items.append((f"{_n(look['count'], 'new paper')} found with your saved search", "search", False))
        rows = _screening(state, auto)
        rows += _papers(state, auto, extra, not rows)
        analyses = list_analysis_history(db, pid) or accuracy.runs(db, pid) or models.runs(db, pid)
        searched = bool(state["records"] or db.list_search_runs(pid))
        if planner.is_draft(db, pid):
            rows = [("Finish the plan", "chat")]
        elif not searched and not extra and not analyses:
            rows = [("Check the search and start it" if auto else "Start with a search or your PDFs", "auto/search" if auto else "search")]
        elif not state["records"] and not extra and not analyses:
            rows = [("The search found nothing. Change it", "auto/search" if auto else "search")]
        elif not rows:
            included = [p for p in state["papers"] if p["decision"] == "include" and p["retrieval"] != "not_retrieved"]
            judged = list_risk_of_bias(db, pid)
            unjudged = sum(1 for p in included if p["id"] not in judged)
            if unjudged:
                rows.append((f"Judge the risk of bias of {_n(unjudged, 'paper')}", "rob"))
            elif not analyses and len(included) + len(extra) > 1:
                rows.append(("Run the analysis", "analysis"))
        kept = {p["id"]: p["title"] for p in paper_check.papers(db, pid) if p["verdict"] != "open"}
        if gone := paper_check.retracted(db, pid, kept):
            items.append((f"Look at {_n(len(gone), 'retracted paper')} in this review", "check", True))
        for page, split in dependencies.disagreements(db, pid).items():
            items.append((f"Settle {_n(len(split), 'disagreement')} in {'screening' if page == 'screen' else 'full-text review'}", page, True))
        if again:
            items.append(("The protocol changed. Check the work done before", "check", True))
        if old := dependencies.outdated_now(db, pid)[1] | accuracy.outdated_now(db, pid):
            items.append((f"Run {_n(len(old), 'analysis', 'analyses')} again. The data changed", "analysis", True))
        items += [(*row, False) for row in rows]
    events = db.last_audit_time(pid)
    return {
        "id": pid, "title": project.title, "changed": str(events or project.created_at),
        "working": {"step": job["step"], "done": job["done"], "total": job["total"]} if job["running"] else None,
        "items": [{"text": text, "view": view, "problem": problem} for text, view, problem in items],
    }
