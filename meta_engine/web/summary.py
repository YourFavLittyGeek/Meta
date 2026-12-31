"""The summary of findings: each rated result with its relative effect, what it means for 1,000 people, and its certainty."""

from __future__ import annotations

import io
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis.absolute import MEASURES, absolute, control_risk, in_words
from meta_engine.analysis.appraisal import DOWN, UP, list_grades
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import EffectMeasure, MetaAnalysisResult
from meta_engine.core.db import Database
from meta_engine.web import analysis, dependencies
from meta_engine.web.appraisal import _XLSX, participants
from meta_engine.web.common import NotFound, file_name, require_project
from meta_engine.web.search_report import DOCX, _docx

LOG = "baseline_risk"
NAMES = {
    "PLOGIT": "Proportion", "PFT": "Proportion", "MEAN": "Mean", "RR": "Risk ratio", "OR": "Odds ratio", "RD": "Risk difference", "MD": "Mean difference",
    "SMD": "Standardised mean difference", "HEDGES_G": "Hedges' g", "HR": "Hazard ratio", "IR": "Incidence rate per 1,000 person-years", "IRR": "Rate ratio", "ZCOR": "Correlation", "ROM": "Ratio of means",
}


def chosen_baselines(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """By analysis id: the risk that a reviewer typed, with its source."""
    last = {e.entity_id: e.payload for e in db.list_audit_events(pid, entity_type=LOG)}
    return {k: v for k, v in last.items() if v.get("risk") is not None}


def absolute_view(result: MetaAnalysisResult, chosen: dict[str, Any] | None) -> dict[str, Any] | None:
    """None for measures that have no risk. Without `words` the reviewer has to give a baseline risk first."""
    if result.config.effect_measure not in MEASURES:
        return None
    own = control_risk(result)
    base = chosen["risk"] if chosen else own.risk if own else None
    made = absolute(result, base) if base is not None else None
    if chosen:
        source = f"Baseline risk from: {chosen['source']}."
    elif own:
        source = f"Baseline risk from the comparison groups of these studies: {own.events:,} of {own.total:,} people."
        if own.lowest != own.highest:
            source += f" It was {own.lowest * 1000:,.0f} to {own.highest * 1000:,.0f} per 1,000 in single studies."
        if left := len(result.excluded_studies):
            source += f" {left} {'study' if left == 1 else 'studies'} left out of the analysis {'does' if left == 1 else 'do'} not count here. If nobody in {'it' if left == 1 else 'them'} had the outcome, the true risk is lower."
    else:
        source = "The studies were entered without the number of events, so the baseline risk has to be typed."
    if base is not None and made is None:
        source += " At this risk the relative effect cannot be turned into people. Give another baseline risk."
    if made and made.stopped:
        source += " The calculation went past what is possible and was held at 0 or 1,000. Look at the baseline risk again."
    if made and result.config.effect_measure == EffectMeasure.HR:
        source += " A hazard ratio needs the risk over a stated time."
    return {"words": in_words(made) if made else None, "source": source, "chosen": bool(chosen), "per": round(base * 1000, 3) if base is not None else None}


def rows(db: Database, pid: str, only: set[str] | None = None) -> list[dict[str, Any]]:
    """Every rated result, or only those with these analysis ids."""
    grades, chosen = list_grades(db, pid), chosen_baselines(db, pid)
    history = [r for r in list_analysis_history(db, pid) if r.analysis_id in grades and (only is None or r.analysis_id in only)]
    old = dependencies.outdated(db, pid, history)
    out = []
    for result in history:
        grade = grades[result.analysis_id]
        out.append({
            "id": result.analysis_id, "outcome": result.config.outcome_name, "studies": result.k_included, "people": participants(result),
            "measure": result.config.effect_measure.value, "result": analysis._interval(result, "random"), "certainty": grade.certainty,
            "outdated": old.get(result.analysis_id, []), "absolute": absolute_view(result, chosen.get(result.analysis_id)),
            "reasons": [
                f"{DOWN.get(k) or UP[k]}: {'lowered' if r.levels < 0 else 'raised'} by {abs(r.levels)}. {r.reason}"
                for k, r in grade.ratings.items() if r.levels
            ],
        })
    return out


def get_summary(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    return rows(db, pid)


def set_baseline(db: Database, request: Request, body: Any) -> Any:
    """`per` is the number of people in 1,000 who have the outcome without the intervention. Null goes back to the studies."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    result = analysis._find(db, request)
    if result.config.effect_measure not in MEASURES:
        raise ValueError("This result has no risk, so it needs no baseline.")
    reviewer = db.get_reviewer(str(body.get("reviewer_id") or ""))
    if reviewer is None or reviewer.project_id != pid or reviewer.is_ai:
        raise ValueError("Enter your name in the panel first.")
    risk, source = None, " ".join(str(body.get("source") or "").split())[:300].rstrip(".")
    if body.get("per") is not None:
        try:
            per = float(str(body["per"]).strip().replace(",", "."))
        except ValueError as exc:
            raise ValueError("Enter a number from 0 to 1,000.") from exc
        if not 0 < per < 1000:
            raise ValueError("The baseline risk must be above 0 and below 1,000 people in 1,000.")
        if not source:
            raise ValueError("Say where this risk comes from. It goes in the footnotes of the table.")
        risk = per / 1000
    db.append_audit_event(project_id=pid, actor_reviewer_id=reviewer.reviewer_id, entity_type=LOG, entity_id=result.analysis_id, action="set", payload={"risk": risk, "source": source})
    return rows(db, pid)


def get_summary_file(db: Database, request: Request, body: Any) -> Response:
    import pandas as pd

    pid = request.path_params["pid"]
    require_project(db, pid)
    found = rows(db, pid)
    if not found:
        raise NotFound("No result has been rated yet.")
    said = lambda r, key: r["absolute"]["words"][key] if r["absolute"] and r["absolute"]["words"] else None
    risks = any(r["absolute"] for r in found)
    table = pd.DataFrame([
        {"Outcome": r["outcome"], "Studies": r["studies"], "Participants": r["people"], "Measure": r["measure"], "Result": r["result"],
         **({"Per 1,000 without the intervention": said(r, "without"), "Per 1,000 with the intervention (95% CI)": said(r, "with_it"), "Difference per 1,000 (95% CI)": said(r, "difference")} if risks else {}),
         "Certainty (GRADE)": r["certainty"], "Reasons": "\n".join(r["reasons"]),
         **({"Baseline risk": r["absolute"]["source"] if r["absolute"] else None} if risks else {}),
         **({"Out of date": " ".join(r["outdated"])} if any(x["outdated"] for x in found) else {})}
        for r in found
    ])
    # A cell that starts with = would run as a formula in Excel
    table = table.map(lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+@" else v)
    buffer = io.BytesIO()
    table.to_excel(buffer, sheet_name="Summary of findings", index=False)
    return analysis._download(buffer.getvalue(), _XLSX, "summary-of-findings.xlsx")


def lines(db: Database, pid: str, only: set[str] | None = None) -> list[tuple[str, Any]]:
    """The table for Word, with the reasons as numbered notes under it. A result that is out of date is marked in its row."""
    project, found = require_project(db, pid), rows(db, pid, only)
    if not found:
        raise NotFound("No result has been rated yet.")
    notes: list[str] = []

    def note(text: str) -> str:
        if text not in notes:
            notes.append(text)
        return f"[{notes.index(text) + 1}]"

    table = [["Outcome", "People (studies)", "Effect (95% CI)", "Risk without the intervention, per 1,000", "Risk with the intervention, per 1,000 (95% CI)", "Difference per 1,000 (95% CI)", "Certainty (GRADE)"]]
    for r in found:
        a, words = r["absolute"], (r["absolute"] or {}).get("words")
        cells = [words["without"] + f" {note(a['source'])}", words["with_it"], words["difference"]] if words else [f"Not calculated {note(a['source'])}", "", ""] if a else ["Does not apply", "", ""]
        people = f"{r['people']:,}" if r["people"] else "Not recorded"
        table.append([
            r["outcome"] + ("\nOUT OF DATE: run this analysis again" if r["outdated"] else ""), f"{people} ({r['studies']} {'study' if r['studies'] == 1 else 'studies'})",
            f"{NAMES[r['measure']]} {r['result']}", *cells, " ".join([r["certainty"], *(note(x) for x in r["reasons"])]),
        ])
    pico = project.pico
    about = [f"{name}: {text}" for name, text in (("Population", pico.population), ("Intervention or exposure", pico.intervention), ("Comparison", pico.comparison)) if text.strip()]
    out: list[tuple[str, Any]] = [("Title", "Summary of findings"), ("Normal", project.title), *(("Normal", x) for x in about), ("Table", table)]
    if any(r["absolute"] and r["absolute"]["words"] for r in found):
        out.append(("Normal", "The risk with the intervention and its interval come from the relative effect and the risk without the intervention, which is taken as known."))
    out += [("Normal", f"[{i}] {x}") for i, x in enumerate(notes, 1)]
    out.append(("Normal", "Certainty: high, moderate, low or very low, rated by a reviewer with GRADE."))
    return out


def get_document(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    return Response(_docx(lines(db, pid), wide=True), media_type=DOCX, headers={
        "Content-Disposition": f'attachment; filename="summary-of-findings-{file_name(require_project(db, pid).title, "project")}.docx"'})
