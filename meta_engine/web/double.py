"""Two reviewers who screen independently. Neither sees a decision of the other before both have decided."""

from __future__ import annotations

import io
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis.agreement import Agreement, cohen_kappa
from meta_engine.core.db import Database
from meta_engine.core.models import Reviewer, ReviewerRole, ScreeningEvent, ScreeningEventSource, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline.fulltext import list_fulltext_items
from meta_engine.pipeline.screener import _status_for_verdict, derive_screening_state
from meta_engine.web import analysis, appraisal, autopilot, double_values, export
from meta_engine.web.common import NotFound, require_project

KIND = "double_screening"
_WORDS = {ScreeningVerdict.INCLUDE: "Include", ScreeningVerdict.EXCLUDE: "Exclude", ScreeningVerdict.UNCERTAIN: "Unsure"}
_STAGES = {ScreeningStage.ABSTRACT: "Title and abstract", ScreeningStage.FULLTEXT: "Full text"}


def decided_by(db: Database, pid: str, stage: ScreeningStage, reviewer: str | None) -> set[str]:
    """Which studies this reviewer has decided. Not what: that stays hidden, also from the reviewer, until both are done."""
    if not reviewer or not db.double_screening(pid):
        return set()
    events = db.list_screening_events(pid, stage=stage, include_waiting=True)
    return {e.study_id for e in events if e.study_id and e.reviewer_id == reviewer and e.source_type == ScreeningEventSource.HUMAN_DECISION}


def _by_study(events: list[ScreeningEvent]) -> dict[str, list[ScreeningEvent]]:
    found: dict[str, list[ScreeningEvent]] = {}
    for e in events:
        if e.study_id:
            found.setdefault(e.study_id, []).append(e)
    return found


def independent(events: list[ScreeningEvent], since: str) -> dict[str, ScreeningEvent] | None:
    """The decisions of the two reviewers as they were when the second one came in. Later changes are not independent any more."""
    mine: dict[str, ScreeningEvent] = {}
    for e in events:
        if e.source_type == ScreeningEventSource.ADJUDICATION:
            return None
        if e.source_type != ScreeningEventSource.HUMAN_DECISION or not e.reviewer_id:
            continue
        if e.created_at < since:
            return None
        mine[e.reviewer_id] = e
        if len(mine) == 2:
            return mine
    return None


def _setting(db: Database, pid: str) -> tuple[list[str], str] | None:
    """The present two reviewers, or the last two when it was turned off."""
    for e in reversed(db.list_audit_events(pid, entity_type=KIND)):
        if e.payload.get("reviewers"):
            return list(e.payload["reviewers"]), e.payload.get("since") or e.created_at
    return None


def _pairs(db: Database, pid: str, stage: ScreeningStage) -> list[tuple[str, dict[str, ScreeningEvent]]]:
    setting = _setting(db, pid)
    if not setting:
        return []
    who, since = setting
    there = {s.study_id for s in db.list_canonical_studies(pid)}
    found = ((i, independent(events, since)) for i, events in _by_study(db.list_screening_events(pid, stage=stage)).items() if i in there)
    return [(i, two) for i, two in found if two and set(two) == set(who)]


def stages(db: Database, pid: str) -> list[dict[str, Any]]:
    """How many each reviewer has decided, and how far they agree where both have."""
    setting = _setting(db, pid)
    if not setting:
        return []
    who, rows = setting[0], []
    for stage, name in _STAGES.items():
        there = {s.study_id for s in db.list_canonical_studies(pid)} if stage == ScreeningStage.ABSTRACT else {i.study.study_id for i in list_fulltext_items(db, pid)}
        pairs = _pairs(db, pid, stage)
        a: Agreement = cohen_kappa([(two[who[0]].decision.value, two[who[1]].decision.value) for _, two in pairs])
        rows.append({
            "stage": stage.value, "name": name, "total": len(there), "done": [len(decided_by(db, pid, stage, r) & there) for r in who], "both": a.n, "same": a.same,
            "kappa": a.kappa, "low": a.low, "high": a.high,
        })
    if setting_bias(db, pid):
        rows.append(_bias(db, pid, who))
    if double_values.active(db, pid):
        rows.append(double_values.stage(db, pid, who))
    return rows


def setting_bias(db: Database, pid: str) -> bool:
    return bool((db.double_screening(pid) or {}).get("bias"))


def _bias(db: Database, pid: str, who: list[str]) -> dict[str, Any]:
    """Agreement on the overall judgement. Two judgements with different tools cannot be compared."""
    subjects = {appraisal._subject(p) for p in appraisal.to_judge(db, pid)}
    states = {k: v for k, v in appraisal.bias_states(db, pid).items() if k[0] in subjects}
    pairs = [s.pair for s in states.values() if set(s.pair) == set(who) and len({j.tool for j in s.pair.values()}) == 1]
    a = cohen_kappa([(p[who[0]].overall, p[who[1]].overall) for p in pairs])
    return {
        "stage": "bias", "name": "Risk of bias, overall judgement", "total": len(subjects), "done": [len({k[0] for k, s in states.items() if r in s.judged_by}) for r in who],
        "both": a.n, "same": a.same, "kappa": a.kappa, "low": a.low, "high": a.high,
    }


def get(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    setting = db.double_screening(pid)
    names = {r.reviewer_id: r.display_name for r in db.list_reviewers(pid)}
    decided = {e.study_id for e in db.list_screening_events(pid) if e.source_type != ScreeningEventSource.AI_PROPOSAL}
    return {"reviewers": [{"id": r, "name": names.get(r, "A reviewer")} for r in setting["reviewers"]] if setting else None, "bias": bool(setting and setting["bias"]), "values": bool(setting and setting["values"]), "stages": stages(db, pid) if setting else [], "decided": len(decided)}


def _reviewer(db: Database, pid: str, name: str) -> str:
    name = " ".join(name.split())[:100]
    if not name:
        raise ValueError("Enter both names.")
    same = [r for r in db.list_reviewers(pid) if not r.is_ai and r.display_name.lower() == name.lower()]
    return (same[0] if same else db.create_reviewer(Reviewer(project_id=pid, display_name=name, role=ReviewerRole.REVIEWER_A))).reviewer_id


def change(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    now = db.double_screening(pid)
    if body.get("add") == "values":
        if not now or now["values"]:
            raise ValueError("Request refused.")
        # It goes on since the same day, so what both have decided until now still counts for the agreement
        payload = {"reviewers": now["reviewers"], "bias": now["bias"], "values": True, "since": now["since"]}
        db.append_audit_event(project_id=pid, entity_type=KIND, entity_id=pid, action="on", payload=payload)
    elif body.get("on") is True:
        if now:
            raise ValueError("Two reviewers already screen in this project.")
        names = body.get("names")
        if not isinstance(names, list) or len(names) != 2:
            raise ValueError("Enter both names.")
        job = autopilot._jobs.get(autopilot._key(db, pid))
        if job and job.running:
            raise ValueError("DALIL is working in this project. Wait until it is done.")
        with db.transaction():
            who = [_reviewer(db, pid, str(n)) for n in names]
            if who[0] == who[1]:
                raise ValueError("Two different people have to screen. Enter two names.")
            db.append_audit_event(project_id=pid, entity_type=KIND, entity_id=pid, action="on", payload={"reviewers": who, "bias": body.get("bias") is True, "values": body.get("values") is True})
    elif now:
        with db.transaction():
            db.append_audit_event(project_id=pid, entity_type=KIND, entity_id=pid, action="off", payload={})
            _bring_out(db, pid, now)
            if now["values"]:
                double_values.bring_out(db, pid)
    return get(db, request, None)


def _bring_out(db: Database, pid: str, setting: dict[str, Any]) -> None:
    """One person decides again, so the decisions that waited for the second reviewer count from now on."""
    for stage in _STAGES:
        for study_id, events in _by_study(db.list_screening_events(pid, stage=stage)).items():
            state = derive_screening_state(events)
            if len(state.human_events_by_reviewer) != 1 or state.adjudication_event:
                continue
            last = next(iter(state.human_events_by_reviewer.values()))
            if last.created_at < setting["since"]:
                continue
            db.set_human_decision(study_id=study_id, project_id=pid, stage=stage, human_decision=last.decision, human_rule_code=last.rule_code, human_notes=last.rationale)
            db.update_study_status(study_id, _status_for_verdict(last.decision, stage))


def get_table(db: Database, request: Request, body: Any) -> Response:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    pid = request.path_params["pid"]
    project = require_project(db, pid)
    setting = _setting(db, pid)
    found = stages(db, pid)
    if not setting or not any(s["both"] for s in found):
        raise NotFound("The two reviewers have not decided on the same paper yet.")
    who = setting[0]
    names = {r.reviewer_id: r.display_name for r in db.list_reviewers(pid)}
    a, b = (names.get(r, "A reviewer") for r in who)
    why = {c.code: c.description for c in project.criteria.exclusion}
    studies = {s.study_id: s for s in db.list_canonical_studies(pid)}
    book = Workbook()
    about = book.active
    about.title = "Agreement"
    about.append(["Stage", "Decided by both", "Same decision", "Same decision (%)", "Cohen's kappa", "95% CI, low", "95% CI, high"])
    for s in found:
        if s["both"]:
            about.append([s["name"], s["both"], s["same"], round(100 * s["same"] / s["both"], 1), *(round(s[k], 3) if s[k] is not None else "Not used for values" if s["stage"] == "values" else "Not defined" for k in ("kappa", "low", "high"))])
    about.append([])
    about.append(["For screening, include, exclude and unsure count as three different answers. Only decisions made before either reviewer could see the other's are counted. Kappa is not weighted. It is not defined when both always gave the same single answer, and has no interval when there is too little to estimate one."])
    for stage, name in _STAGES.items():
        pairs = _pairs(db, pid, stage)
        if not pairs:
            continue
        sheet = book.create_sheet(name)
        sheet.append(["Study", "Year", "DOI", a, f"{a}: reason", b, f"{b}: reason", "Same", "Final decision", "Final reason", "Settled by"])
        all_events = _by_study(db.list_screening_events(pid, stage=stage))
        for study_id, two in pairs:
            state = derive_screening_state(all_events[study_id])
            study, settled = studies[study_id], state.adjudication_event
            final = state.effective_decision
            row = [study.title, study.year, study.doi]
            for r in who:
                row += [_WORDS[two[r].decision], why.get(two[r].rule_code or "", two[r].rule_code)]
            row += ["Yes" if two[who[0]].decision == two[who[1]].decision else "No", _WORDS[final] if final and not state.has_disagreement else "Not settled yet",
                    why.get(state.effective_rule_code or "", state.effective_rule_code), names.get(settled.reviewer_id or "", "") if settled else None]
            sheet.append([autopilot._cell(v) if isinstance(v, str) else v for v in row])
        sheet.freeze_panes = "B2"
    if both := double_values.table(db, pid, names, who):
        sheet = book.create_sheet("Values")
        sheet.append(["Study", "Group or time point", "Variable", a, f"{a}: page", b, f"{b}: page", "Same", "Final value", "Settled by"])
        for row in both:
            sheet.append([autopilot._cell(v) if isinstance(v, str) else v for v in row])
        sheet.freeze_panes = "B2"
    for sheet in book:
        for n in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(n)].width = 48 if n == 1 else 20
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    out = io.BytesIO()
    book.save(out)
    return export._file(out.getvalue(), analysis._XLSX, "decisions-of-both-reviewers.xlsx")
