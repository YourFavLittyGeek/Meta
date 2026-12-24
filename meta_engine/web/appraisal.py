"""API handlers for risk of bias and GRADE."""

from __future__ import annotations

import io
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis.appraisal import (
    DOWN,
    TOOLS,
    UP,
    Grade,
    Rating,
    RiskOfBias,
    list_grades,
    list_risk_of_bias,
    render_risk_of_bias_svg,
    save_grade,
    save_risk_of_bias,
    suggest_overall,
)
from meta_engine.analysis.engine import is_high_risk, list_analysis_history
from meta_engine.analysis.models import Estimator, MetaAnalysisResult, OutcomeType
from meta_engine.analysis.plots import format_effect
from meta_engine.core.db import Database
from meta_engine.core.models import Project
from meta_engine.web import analysis, dependencies, design
from meta_engine.web.common import NotFound, require_project

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _papers(db: Database, pid: str) -> list[dict[str, Any]]:
    from meta_engine.web.server import _papers as papers  # the server imports this module

    return papers(db, pid)


def _subject(paper: dict[str, Any]) -> str:
    """The id used by the analysis: the study for papers from a search, the report for papers added directly."""
    return paper["study_id"] or paper["key"]


def _short(title: str, year: int | None) -> str:
    """Fits the name column of the figure without losing the year."""
    end = f" ({year})" if year else ""
    room = 34 - len(end)
    return (title if len(title) <= room else title[: room - 1].rstrip() + "…") + end


def count_judged(papers: list[dict[str, Any]], judged: dict[str, RiskOfBias]) -> int:
    return sum(1 for p in papers if _subject(p) in judged)


def default_tool(db: Database, project: Project) -> str:
    """The tool that was used last, or else the one that fits the question."""
    used = [v.tool for v in list_risk_of_bias(db, project.project_id).values()]
    return used[-1] if used else "jbi_prevalence" if project.pico.framework == "cocopop" else "robins_i" if project.pico.framework in ("peco", "pfo") else "rob2"


def get_rob(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    project = require_project(db, pid)
    judged = list_risk_of_bias(db, pid)
    used = [v.tool for v in judged.values()]
    return {
        "tools": [{"id": t.id, "name": t.name, "use": t.use, "answers": t.answers, "overall": t.overall, "items": t.items} for t in TOOLS.values()],
        "missing_tool": design.missing_tool(db, project), "default_tool": default_tool(db, project),
        "figures": [t for t in TOOLS if t in used],
        "papers": [
            {
                "id": _subject(p), "title": p["title"], "year": p["year"], "report": p["key"] if p["has_pdf"] else None,
                "judgement": judged[_subject(p)].model_dump(exclude={"reviewer_id"}) if _subject(p) in judged else None,
            }
            for p in _papers(db, pid)
        ],
    }


def save_rob(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    subject = str(body.get("id"))
    if subject not in {_subject(p) for p in _papers(db, pid)}:
        raise NotFound("This paper is not in the project.")
    answers = body.get("answers")
    save_risk_of_bias(db, pid, subject, RiskOfBias(
        tool=str(body.get("tool")), answers=[str(a) for a in answers] if isinstance(answers, list) else [],
        overall=str(body.get("overall") or ""), note=str(body.get("note") or "").strip(), reviewer_id=str(body.get("reviewer_id") or ""),
    ))
    return get_rob(db, request, None)


def suggest_rob(db: Database, request: Request, body: Any) -> Any:
    tool, answers = str(body.get("tool")), body.get("answers")
    complete = tool in TOOLS and isinstance(answers, list) and len(answers) == len(TOOLS[tool].items) and all(a in TOOLS[tool].answers for a in answers)
    return {"overall": suggest_overall(tool, answers) if complete else None}


def get_rob_figure(db: Database, request: Request, body: Any) -> Response:
    pid, tool = request.path_params["pid"], request.path_params["tool"]
    require_project(db, pid)
    judged = list_risk_of_bias(db, pid)
    rows = [
        (_short(p["title"], p["year"]), judged[_subject(p)])
        for p in _papers(db, pid) if _subject(p) in judged and judged[_subject(p)].tool == tool
    ]
    if not rows:
        raise NotFound("No study has been judged with this tool yet.")
    return analysis._download(render_risk_of_bias_svg(rows, tool).encode(), "image/svg+xml", "risk-of-bias.svg")


# --- GRADE -------------------------------------------------------------------


def participants(result: MetaAnalysisResult) -> int | None:
    """People in the pooled studies. Hazard ratios are entered without the number of people."""
    total = 0
    for effect in result.included_studies:
        raw = effect.raw_inputs
        n = [raw[k] for k in ("total", "n", "total_treat", "total_ctrl", "n_treat", "n_ctrl") if raw.get(k) is not None]
        if not n:
            return None
        total += int(sum(n))
    return total


def _hints(result: MetaAnalysisResult) -> dict[str, str]:
    """Facts from the analysis that bear on each rating. They inform the judgement; they do not make it."""
    config, measure = result.config, result.config.effect_measure
    fixed = config.estimator == Estimator.FE
    pooled = result.pooled_fixed if fixed else result.pooled_random
    studies = result.included_studies
    rated = [s for s in studies if s.risk_of_bias]
    weight = sum(s.weight_fixed if fixed else s.weight_random for s in studies if is_high_risk(s.risk_of_bias))
    people = participants(result)
    spread = f"I² {pooled.heterogeneity.i2:.0f}%"
    if not fixed and pooled.display_pi_lower is not None and pooled.display_pi_upper is not None:
        spread += f". 95% prediction interval {format_effect(measure, pooled.display_pi_lower)} to {format_effect(measure, pooled.display_pi_upper)}"
    bias = result.publication_bias
    if bias.egger_p is not None:
        shown = "below 0.001" if bias.egger_p < 0.001 else f"{bias.egger_p:.3f}"
        small = f"Egger's test p {shown}" + (f". Trim-and-fill adds {bias.trim_and_fill_k0}" if bias.trim_and_fill_side else "")
    elif config.outcome_type in (OutcomeType.PROPORTION, OutcomeType.SINGLE_MEAN):
        small = "Funnel plot tests are not valid for one-group results. Judge from how complete the search was."
    else:
        small = f"Not tested with {result.k_included} studies. Judge from how complete the search was."
    return {
        "risk_of_bias": f"{len(rated)} of {len(studies)} studies judged. High-risk studies carry {weight:.0f}% of the weight." if rated else "No risk-of-bias judgements are part of this analysis.",
        "inconsistency": f"{spread}.",
        "indirectness": "Compare the studies' population, measurement and setting with your question.",
        "imprecision": f"{analysis._interval(result, 'random')}{f', {people:,} people' if people else ''}.",
        "publication_bias": small if small.endswith(".") else f"{small}.",
    }


def grade_view(db: Database, pid: str, result: MetaAnalysisResult) -> dict[str, Any]:
    comparative = result.config.outcome_type not in (OutcomeType.PROPORTION, OutcomeType.SINGLE_MEAN)
    saved = list_grades(db, pid).get(result.analysis_id)
    hints = _hints(result)
    return {
        "saved": saved.model_dump(exclude={"reviewer_id"}) if saved else None,
        "comparative": comparative,
        "down": [{"id": k, "name": v, "hint": hints[k]} for k, v in DOWN.items()],
        "up": [{"id": k, "name": v, "most": 2 if k == "large_effect" else 1} for k, v in UP.items()] if comparative else [],
    }


def rate(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    result = analysis._find(db, request)
    ratings = body.get("ratings")
    parsed = {}
    for key, value in (ratings if isinstance(ratings, dict) else {}).items():
        levels = value.get("levels") if isinstance(value, dict) else None
        if type(levels) is not int or not -2 <= levels <= 2:
            raise ValueError("Rate every part first.")
        parsed[str(key)] = Rating(levels=levels, reason=str(value.get("reason") or "").strip())
    if set(parsed) & set(UP) and any(parsed[k].levels for k in UP if k in parsed) and result.config.outcome_type in (OutcomeType.PROPORTION, OutcomeType.SINGLE_MEAN):
        raise ValueError("Raising the certainty applies to comparisons only.")
    save_grade(db, pid, result.analysis_id, Grade(start=str(body.get("start")), ratings=parsed, reviewer_id=str(body.get("reviewer_id") or "")))
    return grade_view(db, pid, result)


def _summary(db: Database, pid: str) -> list[dict[str, Any]]:
    grades = list_grades(db, pid)
    rows = []
    history = [r for r in list_analysis_history(db, pid) if r.analysis_id in grades]
    old = dependencies.outdated(db, pid, history)
    for result in history:
        grade = grades[result.analysis_id]
        people = participants(result)
        rows.append({
            "id": result.analysis_id, "outcome": result.config.outcome_name, "studies": result.k_included, "people": people,
            "measure": result.config.effect_measure.value, "result": analysis._interval(result, "random"), "certainty": grade.certainty,
            "outdated": old.get(result.analysis_id, []),
            "reasons": [
                f"{DOWN.get(k) or UP[k]}: {'lowered' if r.levels < 0 else 'raised'} by {abs(r.levels)}. {r.reason}"
                for k, r in grade.ratings.items() if r.levels
            ],
        })
    return rows


def get_summary(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    return _summary(db, pid)


def get_summary_file(db: Database, request: Request, body: Any) -> Response:
    import pandas as pd

    pid = request.path_params["pid"]
    require_project(db, pid)
    rows = _summary(db, pid)
    if not rows:
        raise NotFound("No result has been rated yet.")
    table = pd.DataFrame([
        {"Outcome": r["outcome"], "Studies": r["studies"], "Participants": r["people"], "Measure": r["measure"], "Result": r["result"],
         "Certainty (GRADE)": r["certainty"], "Reasons": "\n".join(r["reasons"]),
         **({"Out of date": " ".join(r["outdated"])} if any(x["outdated"] for x in rows) else {})}
        for r in rows
    ])
    # A cell that starts with = would run as a formula in Excel
    table = table.map(lambda v: f"'{v}" if isinstance(v, str) and v[:1] in "=+@" else v)
    buffer = io.BytesIO()
    table.to_excel(buffer, sheet_name="Summary of findings", index=False)
    return analysis._download(buffer.getvalue(), _XLSX, "summary-of-findings.xlsx")
