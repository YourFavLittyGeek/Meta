"""API handlers for running and viewing analyses, and the PRISMA diagram."""

from __future__ import annotations

import json
import math
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis import r_script, sense
from meta_engine.analysis.convert import KINDS, METHODS
from meta_engine.analysis.dataset import (
    DESIGN_ROLES,
    GIVEN_ROLES,
    OPTIONAL_ROLES,
    OUTCOME_ROLES,
    DatasetBuild,
    build_study_inputs,
    guess_field_map,
    list_standalone_reports,
    optional_roles,
)
from meta_engine.analysis.engine import (
    compute_study_effect,
    contradiction,
    list_analysis_history,
    run_meta_analysis,
    save_analysis_result,
)
from meta_engine.analysis.export import _study_rows, export_meta_excel
from meta_engine.analysis.forest_table import STYLES, render_forest_table_svg
from meta_engine.analysis.models import (
    CIMethod,
    EffectMeasure,
    Estimator,
    MetaAnalysisConfig,
    MetaAnalysisResult,
    OutcomeType,
    StudyInput,
    ZeroEventMethod,
)
from meta_engine.analysis.more_plots import (
    render_baujat_svg,
    render_filled_funnel_svg,
    render_labbe_svg,
    render_radial_svg,
)
from meta_engine.analysis.plots import (
    format_effect,
    render_forest_plot_svg,
    render_funnel_plot_svg,
)
from meta_engine.analysis.robust_plots import has_leave_one_out, has_sensitivity, render_leave_one_out_svg, render_sensitivity_svg
from meta_engine.analysis.single_arm import SINGLE_ARM_MEASURES
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.export.prisma import compute_prisma_counts, render_prisma_svg
from meta_engine.pipeline import trials
from meta_engine.web import accuracy, conversions, dependencies, design, direction, figures, models
from meta_engine.web.common import NotFound, file_name, require_project, table_csv
from meta_engine.web.methods import is_on, need, need_for, offered

MEASURES = {
    OutcomeType.PROPORTION: ["PLOGIT", "PFT"],
    OutcomeType.SINGLE_MEAN: ["MEAN"],
    OutcomeType.BINARY: ["RR", "OR", "RD"],
    OutcomeType.CONTINUOUS: ["MD", "SMD", "HEDGES_G", "ROM"],
    OutcomeType.TIME_TO_EVENT: ["HR"],
    OutcomeType.RATE: ["IR"],
    OutcomeType.RATE_RATIO: ["IRR"],
    OutcomeType.CORRELATION: ["ZCOR"],
    OutcomeType.ACCURACY: ["ACCURACY"],
    OutcomeType.ADJUSTED: ["OR", "RR", "HR", "RD", "MD", "SMD"],
}
_FIXED = {Estimator.FE: "Fixed effect", Estimator.MH: "Fixed effect, Mantel-Haenszel method", Estimator.PETO: "Fixed effect, Peto method", Estimator.GLMM: "Fixed effect"}
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _columns(kind: OutcomeType) -> list[dict[str, str]]:
    return [{"id": role, "label": label} for role, (label, _) in {**OUTCOME_ROLES[kind], **GIVEN_ROLES.get(kind, {}), **(DESIGN_ROLES.get(kind, {}) if is_on("designs") else {}), **OPTIONAL_ROLES}.items()]


def _accuracy_history(db: Database, pid: str) -> list[dict[str, Any]]:
    runs = accuracy.runs(db, pid)
    old = accuracy.outdated(db, pid, runs)
    return [
        {"id": r["id"], "outcome": r["outcome"], "date": r["date"], "studies": len(r["result"]["studies"]), "estimate": accuracy.headline(r), "measure": "ACCURACY", "fixed": False, "outdated": r["id"] in old}
        for r in reversed(runs)
    ]


def extracted_outcomes(db: Database, pid: str) -> list[dict[str, str]]:
    """The outcomes whose values all have a variable."""
    fields, found = db.list_extraction_fields(pid), []
    names = {f.name for f in fields}
    for outcome in dict.fromkeys(f.name.rpartition(": ")[0] for f in fields if ": " in f.name):
        for kind, roles in OUTCOME_ROLES.items():
            if all(f"{outcome}: {label}" in names for label, _ in roles.values()):
                found.append({"name": outcome, "type": kind.value})
    return found


def get_analysis(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    project = require_project(db, pid)
    history = list_analysis_history(db, pid)
    old = dependencies.outdated(db, pid, history)
    outcomes = extracted_outcomes(db, pid)
    return {
        "stop": design.cannot(db, project), "outcomes": outcomes,
        "types": [{"id": k.value, "measures": MEASURES[k], "columns": _columns(k)} for k in OUTCOME_ROLES if offered(k) or any(o["type"] == k.value for o in outcomes)],
        "standalone": len(list_standalone_reports(db, pid)),
        "models": [k for k in models.KINDS if is_on(k)],
        "history": models.history(db, pid) + _accuracy_history(db, pid) + [
            {"id": r.analysis_id, "outcome": r.config.outcome_name, "date": r.created_at, "studies": r.k_included, "estimate": _interval(r, "random"),
             "measure": r.config.effect_measure.value, "fixed": r.config.estimator == Estimator.FE, "outdated": r.analysis_id in old}
            for r in reversed(history)
        ],
    }


def _build(db: Database, pid: str, outcome: str, kind: OutcomeType, standalone: bool, choices: Any = None) -> DatasetBuild:
    mapping = guess_field_map(db.list_extraction_fields(pid), outcome, kind)
    if not isinstance(choices, dict) or not all(isinstance(c, list) for c in choices.values()):
        choices = {}
    return build_study_inputs(db, pid, outcome, kind, mapping, include_standalone=standalone, choices=choices)


def get_dataset(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    query = request.query_params
    build = _build(
        db, pid, query.get("outcome", ""), OutcomeType(query.get("type")), query.get("standalone") == "1", json.loads(query.get("choices") or "{}")
    )
    rows = [s.model_dump(include={"study_id", "label", "human_verified", *_ROLES}) for s in build.studies]
    return {"rows": rows, "issues": build.issues, "papers": build.papers, "trials": build.trials, "ask": build.ask}


def settle_trial(db: Database, request: Request, body: Any) -> Any:
    """Whether two papers report the same people."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    if not isinstance(body.get("same"), bool):
        raise ValueError("Say whether these papers are about the same people.")
    trials.settle(db, pid, str(body.get("a")), str(body.get("b")), body["same"], str(body.get("reviewer_id") or "") or None)
    return {}


_ROLES = {role for roles in OUTCOME_ROLES.values() for role in roles} | set(OPTIONAL_ROLES) | {role for roles in DESIGN_ROLES.values() for role in roles} | {role for roles in GIVEN_ROLES.values() for role in roles}


def _read_rows(rows: Any, outcome: str, kind: OutcomeType, borrow: bool = False) -> tuple[list[StudyInput], list[str]]:
    """Rows a person typed or pasted, and what is wrong with the others. With `borrow`, an SD may be missing: it comes from the other studies."""
    allowed = {**OUTCOME_ROLES[kind], **optional_roles(kind)}
    studies, problems, labels = [], [], set()
    for n, row in enumerate(rows, start=1):
        label = str(row.get("label") or "").strip()
        name = label or f"Row {n}"
        values: dict[str, Any] = {r: str(row[r]).strip() for r in allowed if str(row.get(r) or "").strip()}
        missing = [text for role, (text, _) in OUTCOME_ROLES[kind].items() if role not in values and not (borrow and role in ("sd_treat", "sd_ctrl"))]
        if not label:
            problems.append(f"{name} has no study name.")
        elif label.lower() in labels:
            problems.append(f"{name} is listed twice.")
        labels.add(label.lower())
        if missing:
            problems.append(f"{name} has no {', '.join(missing)}.")
            continue
        try:
            studies.append(StudyInput(study_id=f"typed-{n}", label=name, human_verified=True, outcome_name=outcome, **values))
            if wrong := contradiction(studies[-1]):
                problems.append(f"{name}: {wrong}")
        except ValidationError as exc:
            error = exc.errors()[0]
            where = allowed[error["loc"][0]][0] + ": " if error["loc"] and error["loc"][0] in allowed else ""
            problems.append(f"{name}: {where}{error['msg'].removeprefix('Value error, ')}.")
    return studies, problems


def _typed_studies(rows: Any, outcome: str, kind: OutcomeType, borrow: bool = False) -> list[StudyInput]:
    """Any mistake refuses the whole table, so no study is lost quietly."""
    studies, problems = _read_rows(rows, outcome, kind, borrow)
    if problems:
        raise ValueError(" ".join(problems[:8]))
    return studies


def effects_of(studies: list[StudyInput], measure: str) -> dict[str, tuple[float, float]]:
    made = {s.study_id: compute_study_effect(s, EffectMeasure(measure))[0] for s in studies}
    return {k: (e.estimate, e.se) for k, e in made.items() if e is not None}


def check_analysis(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    return {k: v for k, v in check(db, pid, body).items() if k != "studies"}


def check(db: Database, pid: str, body: Any) -> dict[str, Any]:
    """What looks wrong before anything is calculated: in the numbers, and in the settings."""
    kind = OutcomeType(body.get("type"))
    measure = str(body.get("measure") or "")
    if measure not in MEASURES[kind]:
        raise ValueError("Request refused.")
    outcome, rows = str(body.get("outcome") or "").strip(), body.get("rows")
    if rows is not None:
        studies = _read_rows([r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else [], outcome, kind)[0]
    else:
        studies = _build(db, pid, outcome, kind, body.get("standalone") is True, body.get("choices")).studies
    accurate = kind == OutcomeType.ACCURACY
    effects = {} if accurate else effects_of(studies, measure)
    found = sense.check(studies, effects)
    pooled = [s for s in studies if s.human_verified]
    values = [effects[s.study_id] for s in pooled if s.study_id in effects and effects[s.study_id][1] > 0]
    i2 = None
    if len(values) > 1:
        weight = [1 / se**2 for _, se in values]
        middle = sum(w * y for w, (y, _) in zip(weight, values)) / sum(weight)
        q = sum(w * (y - middle) ** 2 for w, (y, _) in zip(weight, values))
        i2 = max(0.0, 100 * (q - len(values) + 1) / q) if q > 0 else 0.0
    tips = sense.advise(pooled, kind, measure, str(body.get("model")), str(body.get("fixed_method")), str(body.get("ci_method")), str(body.get("zero_events")), i2)
    return {
        "studies": len(pooled), "numbers": [{"text": f.line, "sure": f.sure} for f in found],
        "settings": [{"text": t.text, "why": t.why, "use": t.use} for t in tips],
    }


def calculated_values(db: Database, pid: str, studies: list[StudyInput]) -> list[str]:
    """Studies whose mean or SD is not from the paper itself. A reader has to know."""
    made = conversions.saved(db, pid)
    kinds: dict[str, list[str]] = {}
    for s in studies:
        for kind in sorted({made[v]["kind"] for v in s.extraction_version_ids if v in made}):
            kinds.setdefault(kind, []).append(s.label)
    return [f"Read from {figures.NAMES[k]}, not from the text: {', '.join(names)}." for k, names in kinds.items() if k in figures.NAMES] + [f"Mean and SD calculated from {KINDS[k][0][0].lower()}{KINDS[k][0][1:]} ({METHODS[k]}): {', '.join(names)}." for k, names in kinds.items() if k not in figures.NAMES]


def run_analysis(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    stop, reason = design.cannot(db, require_project(db, pid)), " ".join(str(body.get("reason") or "").split())[:500]
    if stop and len(reason) < 10:
        raise ValueError(f"{stop['text']} If these numbers answer a question of their own, write down why this analysis is right for them.")
    outcome, kind = str(body.get("outcome") or "").strip(), OutcomeType(body.get("type"))
    if not outcome:
        raise ValueError("Name the outcome.")
    need_for(kind)
    rows = body.get("rows")
    if rows is not None:
        if body.get("checked") is not True:
            raise ValueError("Confirm that you checked these numbers against the papers.")
        studies = _typed_studies(rows, outcome, kind, bool(body.get("borrow_sd")) and kind == OutcomeType.CONTINUOUS)
    else:
        build = _build(db, pid, outcome, kind, body.get("standalone") is True, body.get("choices"))
        trials.read_missing_notes(db, pid, [s.study_id for s in build.studies])
        build = _build(db, pid, outcome, kind, body.get("standalone") is True, body.get("choices"))
        if pair := next((p for p in build.ask if p["sure"]), None):
            raise ValueError(f"{pair['a']['label']} and {pair['b']['label']} may be about the same people, who would count twice. {pair['why']} Answer the question about them first.")  # type: ignore[index]
        studies = build.studies
    if not studies:
        raise ValueError("There are no studies to analyse yet.")
    notes = [f"This review is planned as: {stop['name'].lower()}. {stop['text'].partition('. ')[0]}. Run all the same, because: {reason}"] if stop else []
    if kind == OutcomeType.ACCURACY:
        return {"id": accuracy.run(db, pid, outcome, studies, notes)}
    settings: dict[str, Any] = {}
    if body.get("model") == "fixed":
        settings["estimator"] = Estimator.FE
        settings["fixed_method"] = Estimator(body.get("fixed_method") or "FE")
    elif body.get("measure") != "PLOGIT":  # proportions use the GLMM, which has no Hartung-Knapp form
        settings["ci_method"] = CIMethod(body.get("ci_method") or "hksj")
    try:
        config = MetaAnalysisConfig(
            direction_description="",  # which direction is better depends on the outcome, and nobody was asked
            outcome_name=outcome, outcome_type=kind, effect_measure=EffectMeasure(body.get("measure")),
            zero_event_method=ZeroEventMethod(body.get("zero_events") or "exclude"), borrow_sd=str(body.get("borrow_sd") or "") if kind == OutcomeType.CONTINUOUS else "", **settings,
        )
    except ValidationError as exc:  # in words, without the names of the fields
        raise ValueError(str(exc.errors()[0]["msg"]).removeprefix("Value error, ")) from None
    result = run_meta_analysis(studies, config, project_id=pid)
    result.warnings += calculated_values(db, pid, studies)
    result.warnings += notes
    save_analysis_result(db, pid, result)
    return {"id": result.analysis_id}


def _find(db: Database, request: Request) -> MetaAnalysisResult:
    for result in list_analysis_history(db, request.path_params["pid"]):
        if result.analysis_id == request.path_params["aid"]:
            return result
    raise NotFound("This analysis is not in the project.")


def _begg(result: MetaAnalysisResult) -> dict[str, float | None]:
    """Begg's test, from the run, or for a run saved before Murph had it, from its studies: it changes nothing in the result."""
    bias = result.publication_bias
    if bias.begg_p is not None:
        return {"begg_tau": bias.begg_tau, "begg_p": bias.begg_p}
    from meta_engine.analysis.small_study import rank_test

    try:
        found = rank_test(np.array([e.estimate for e in result.included_studies]), np.array([e.variance for e in result.included_studies]))
    except (ValueError, ZeroDivisionError):
        return {"begg_tau": None, "begg_p": None}
    return {"begg_tau": float(found.tau), "begg_p": found.p}


def _evidence(result: MetaAnalysisResult) -> dict[str, Any]:
    """p-curve, p-uniform and the Copas model, worked out from the studies when the result is opened: they change nothing in it."""
    from meta_engine.analysis.small_study import copas, p_curve, p_uniform

    if not has_funnel(result) or result.k_included < 3:
        return {}
    measure = result.config.effect_measure
    y, v = np.array([e.estimate for e in result.included_studies]), np.array([e.variance for e in result.included_studies])
    fixed = result.config.estimator == Estimator.FE
    pooled = (result.pooled_fixed if fixed else result.pooled_random).estimate
    show = lambda x: format_effect(measure, math.exp(x) if result.pooled_fixed.on_log_scale else math.tanh(x) if measure == EffectMeasure.ZCOR else x)  # noqa: E731
    out: dict[str, Any] = {}
    try:
        c = p_curve(y, v, pooled)
        out["p_curve"] = {"k": c.k, "p_skew": c.p_skew, "p_flat": c.p_flat, "p_skew_half": c.p_skew_half}
    except ValueError as exc:
        out["p_curve"] = {"note": f"Not shown: {exc}."}
    try:
        u = p_uniform(y, v, pooled)
        interval = f" (95% CI {show(u.ci_lower)} to {show(u.ci_upper)})" if u.ci_lower is not None and u.ci_upper is not None else ""
        out["p_uniform"] = {"k": u.k, "estimate": show(u.estimate) + interval, "p": u.p_effect}
    except ValueError as exc:
        out["p_uniform"] = {"note": f"Not shown: {exc}."}
    try:
        rows = copas(y, v)
        out["copas"] = {"rows": [{"published": r.published, "estimate": f"{show(r.estimate)} (95% CI {show(r.estimate - 1.959964 * r.se)} to {show(r.estimate + 1.959964 * r.se)})",
                                  "missing": round(r.missing, 1)} for r in rows],
                          "against": rows[-1].rho * pooled < 0,  # the model fits better if the small studies with smaller effects were the missing ones
                          "left": [round(c * 100) for c in (0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3) if all(abs(r.published - c) > 1e-9 for r in rows)]}
    except ValueError as exc:
        out["copas"] = {"note": f"Not shown: {exc}."}
    return out


def has_funnel(result: MetaAnalysisResult) -> bool:
    """One-group results have no value of no difference."""
    return result.config.effect_measure not in SINGLE_ARM_MEASURES


def _interval(result: MetaAnalysisResult, which: str) -> str:
    pooled = result.pooled_random if which == "random" and result.config.estimator != Estimator.FE else result.pooled_fixed
    show = lambda v: format_effect(result.config.effect_measure, v)  # noqa: E731
    return f"{show(pooled.display_estimate)} (95% CI {show(pooled.display_ci_lower)} to {show(pooled.display_ci_upper)})"


def get_result(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.appraisal import grade_view  # that module uses this one

    result = _find(db, request)
    measure, pooled = result.config.effect_measure, result.pooled_random
    fixed = result.config.estimator == Estimator.FE
    spread = pooled.heterogeneity
    bias = result.publication_bias
    prediction = trimmed = None
    if bias.trim_and_fill_side and bias.trim_and_fill_adjusted_display is not None:  # not on results from before it was corrected
        low, high = bias.trim_and_fill_display_ci_lower, bias.trim_and_fill_display_ci_upper
        trimmed = {
            "added": bias.trim_and_fill_k0, "side": bias.trim_and_fill_side,
            "estimate": f"{format_effect(measure, bias.trim_and_fill_adjusted_display)} (95% CI {format_effect(measure, low)} to {format_effect(measure, high)})",
        }
    if not fixed and pooled.display_pi_lower is not None and pooled.display_pi_upper is not None:
        prediction = f"{format_effect(measure, pooled.display_pi_lower)} to {format_effect(measure, pooled.display_pi_upper)}"
    return {
        "id": result.analysis_id, "outcome": result.config.outcome_name, "date": result.created_at,
        "measure": measure.value, "model": _FIXED[result.pooled_fixed.estimator] if fixed else f"Random effects ({pooled.estimator.value})",
        "studies": result.k_included, "main": _interval(result, "random"), "fixed": None if fixed else _interval(result, "fixed"),
        "p": pooled.p_value if not fixed else result.pooled_fixed.p_value,
        "prediction": prediction, "i2": spread.i2, "tau2": None if fixed else spread.tau2, "q_p": spread.q_pvalue,
        # The Q-profile intervals do not depend on the model, so a fixed-effect result shows them too
        "spread_ci": None if (h := result.pooled_random.heterogeneity).tau2_ci_lower is None else {
            "tau2": [h.tau2_ci_lower, h.tau2_ci_upper], "i2": [h.i2_ci_lower, h.i2_ci_upper], "h2": [h.h2_ci_lower, h.h2_ci_upper]},
        "hartung_knapp": not fixed and pooled.ci_method == CIMethod.HKSJ, "trimmed": trimmed,
        "bias_valid": measure not in SINGLE_ARM_MEASURES,
        "without_high_risk": [
            {"studies": s.k_studies, "estimate": f"{format_effect(measure, s.display_estimate)} (95% CI {format_effect(measure, s.display_ci_lower)} to {format_effect(measure, s.display_ci_upper)})"}
            for s in result.sensitivity_rob
        ] if not fixed else [],
        "better": direction.better(db, request.path_params["pid"], result), "has_sides": direction.asked(result),
        "style": get_settings().forest_style, "styles": [{"id": k, "name": v} for k, v in STYLES.items()],
        "grade": grade_view(db, request.path_params["pid"], result),
        "egger_p": bias.egger_p, "min_bias_studies": bias.min_studies_required,
        "more_bias": None if bias.pet_display is None else {
            "selection": None if bias.selection_display is None else {
                "estimate": f"{format_effect(measure, bias.selection_display)} (95% CI {format_effect(measure, bias.selection_display_ci_lower)} to {format_effect(measure, bias.selection_display_ci_upper)})",
                "delta": bias.selection_delta, "p": bias.selection_p},
            "selection_note": bias.selection_note,
            "pet": f"{format_effect(measure, bias.pet_display)} (95% CI {format_effect(measure, bias.pet_display_ci_lower)} to {format_effect(measure, bias.pet_display_ci_upper)})",
            "peese": f"{format_effect(measure, bias.peese_display)} (95% CI {format_effect(measure, bias.peese_display_ci_lower)} to {format_effect(measure, bias.peese_display_ci_upper)})",
            "use_peese": bias.use_peese, "pet_p": bias.pet_p, "fail_safe_n": bias.fail_safe_n, **_begg(result), **_evidence(result)},
        "subgroups": [
            {"name": g.subgroup_name, "studies": g.k_studies, "estimate": _pooled_text(measure, g.pooled_fixed if fixed else g.pooled_random)}
            for g in result.subgroups.subgroups
        ] if result.subgroups else [],
        "subgroup_p": result.subgroups.p_between if result.subgroups else None,
        "excluded": [{"label": e.label, "reason": "Not all of its values are there and verified." if "unverified" in e.reason else e.reason} for e in result.excluded_studies],
        "warnings": [
            *result.warnings,
            *(["This prediction interval was calculated by an older version, with one degree of freedom less than Cochrane uses now. Run the analysis again for the present one."] if prediction and pooled.pi_df is None else []),
        ],
        "outdated": dependencies.outdated(db, request.path_params["pid"], [result]).get(result.analysis_id, []),
        "robust": _robust(result),
    }


def _robust(result: MetaAnalysisResult) -> dict[str, Any]:
    """How firm the result is, for its card: the range of leave-one-out and how many of them change the conclusion."""
    measure = result.config.effect_measure
    main = result.pooled_fixed if result.config.estimator == Estimator.FE else result.pooled_random
    loo = result.leave_one_out
    flips = [e.label.replace("Omitting ", "") for e in loo if e.p_value is not None and main.p_value is not None and (e.p_value < 0.05) != (main.p_value < 0.05)]
    return {
        "leave_one_out": has_leave_one_out(result), "sensitivity": has_sensitivity(result),
        "low": format_effect(measure, min(e.display_estimate for e in loo)) if loo else None,
        "high": format_effect(measure, max(e.display_estimate for e in loo)) if loo else None,
        "flips": flips,
    }


def _pooled_text(measure: EffectMeasure, p: Any) -> str:
    return f"{format_effect(measure, p.display_estimate)} ({format_effect(measure, p.display_ci_lower)} to {format_effect(measure, p.display_ci_upper)})"


def _download(content: bytes, media_type: str, name: str) -> Response:
    # Shown as an image or saved as a file: never run as a page of this app
    headers = {"Content-Disposition": f'inline; filename="{name}"', "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", "Cache-Control": "no-cache"}
    return Response(content, media_type=media_type, headers=headers)


_MORE = {"baujat.svg": render_baujat_svg, "galbraith.svg": render_radial_svg, "labbe.svg": render_labbe_svg}


def get_result_file(db: Database, request: Request, body: Any) -> Response:
    result, name = _find(db, request), request.path_params["name"]
    kind, _, ending = name.partition(".")
    saved = f"{kind}-{file_name(result.config.outcome_name, 'outcome')}.{ending}"
    if name == "forest.svg":
        style = get_settings().forest_style
        return _download((render_forest_plot_svg(result) if style == "dalil" else render_forest_table_svg(result, style, direction.better(db, request.path_params["pid"], result))).encode(), "image/svg+xml", saved)
    if name == "funnel.svg":
        return _download(render_funnel_plot_svg(result).encode(), "image/svg+xml", saved)
    if name == "funnel-filled.svg":
        return _download(render_filled_funnel_svg(result).encode(), "image/svg+xml", saved)
    if name == "leave-one-out.svg":
        return _download(render_leave_one_out_svg(result).encode(), "image/svg+xml", saved)
    if name == "sensitivity.svg":
        return _download(render_sensitivity_svg(result).encode(), "image/svg+xml", saved)
    if name in _MORE:
        need("plots")
        return _download(_MORE[name](result).encode(), "image/svg+xml", saved)
    if name == "analysis.xlsx":
        with tempfile.TemporaryDirectory() as folder:
            return _download(export_meta_excel(result, Path(folder) / name).read_bytes(), _XLSX, saved)
    if name == "analysis.csv":
        return _download(table_csv(_study_rows(result)), "text/csv", saved)
    if name == "analysis.R":
        return _download(r_script.write(result).encode(), "text/plain", saved)
    if ending == "R" and (code := r_script.figure(result, kind)) is not None:  # the R code behind one picture
        return _download(code.encode(), "text/plain", saved)
    raise NotFound("There is no such file.")


def get_prisma(db: Database, request: Request, body: Any) -> Response:
    project = require_project(db, request.path_params["pid"])
    svg = render_prisma_svg(compute_prisma_counts(db, project.project_id), title=f"PRISMA 2020: {project.title}")
    return _download(svg.encode(), "image/svg+xml", "prisma.svg")
