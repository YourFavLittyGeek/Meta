"""Advanced methods for a saved analysis. Meta-regressions are saved with the values they used; the rest is calculated when asked."""

from __future__ import annotations

import io
import math
import re
from dataclasses import asdict
from typing import Any

import numpy as np

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis import further
from meta_engine.analysis.dataset import OUTCOME_ROLES
from meta_engine.analysis.fragility import permutation_test
from meta_engine.analysis.further import shown
from meta_engine.analysis.models import EffectMeasure, MetaAnalysisResult
from meta_engine.analysis.more_plots import why_not
from meta_engine.analysis.plots import format_effect, render_bubble_plot_svg, render_contour_funnel_svg
from meta_engine.analysis import bayes, gosh, rve, tsa
from meta_engine.analysis.robust_plots import render_cumulative_svg, render_influence_svg
from meta_engine.core.db import Database
from meta_engine.core.models import FieldDataType, new_id
from meta_engine.pipeline.extractor import ValueState, classify_value_state
from meta_engine.web import analysis
from meta_engine.web.common import NotFound, file_name, require_project
from meta_engine.web.methods import is_on, need
from meta_engine.web.summary import NAMES as MEASURE_NAMES

LOG = "meta_regression"
_MOST = 3  # covariates at once
_NUMBERS = (FieldDataType.INTEGER, FieldDataType.FLOAT)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def years(db: Database, pid: str, result: MetaAnalysisResult) -> dict[str, int | None]:
    """From the record of the paper, or from the name of a study that was typed by hand."""
    studies = {s.study_id: s.year for s in db.list_canonical_studies(pid)}
    by_report = {r.report_id: studies.get(study) for study, r in db.map_study_reports(pid).items()}
    own = {r.report_id: r.year for r in db.list_reports(pid)}
    out: dict[str, int | None] = {}
    for s in result.included_studies:
        said = _YEAR.findall(s.label)
        out[s.study_id] = studies.get(s.study_id) or by_report.get(s.report_id or "") or own.get(s.report_id or "") or (int(said[-1]) if said else None)
    return out


def covariates(db: Database, pid: str, result: MetaAnalysisResult) -> dict[str, dict[str, Any]]:
    """By id: the name, and the confirmed value of each study that has one. Outcomes themselves are not offered."""
    outcome_labels = {label for roles in OUTCOME_ROLES.values() for label, _ in roles.values()}
    found: dict[str, dict[str, Any]] = {"year": {"name": "Year of publication", "values": {k: v for k, v in years(db, pid, result).items() if v}}}
    whole, single = db.map_effective_extraction_values(pid), db.map_result_values(pid)
    for f in db.list_extraction_fields(pid):
        outcome, _, label = f.name.rpartition(": ")
        if outcome and label in outcome_labels:
            continue
        values: dict[str, Any] = {}
        for s in result.included_studies:
            v = single.get((s.study_id, f.field_id)) or whole.get((s.report_id or s.study_id, f.field_id)) or whole.get((s.study_id, f.field_id))
            if v and v.is_human_verified and classify_value_state(v.raw_value) == ValueState.PRESENT:
                if f.data_type in _NUMBERS:
                    if v.normalized_value is not None:
                        values[s.study_id] = float(v.normalized_value)
                else:
                    values[s.study_id] = " ".join(str(v.raw_value).split())
        if values:
            found[f.field_id] = {"name": f"{f.name} ({f.unit})" if f.unit else f.name, "values": values}
    for key, name, of in (("subgroup", "Subgroup in the analysis", lambda s: s.subgroup), ("risk_of_bias", "Risk of bias", lambda s: s.risk_of_bias)):
        if values := {s.study_id: of(s) for s in result.included_studies if of(s)}:
            found[key] = {"name": name, "values": values}
    return {k: v for k, v in found.items() if len(v["values"]) >= 3 and len(set(v["values"].values())) > 1}


def saved(db: Database, pid: str, aid: str) -> list[dict[str, Any]]:
    """Newest first."""
    return [e.payload for e in reversed(db.list_audit_events(pid, entity_type=LOG)) if e.entity_id == aid]


def _scale(result: MetaAnalysisResult) -> str:
    measure = result.config.effect_measure
    if measure == EffectMeasure.PLOGIT:
        return "The odds are multiplied by (95% CI)"
    if measure == EffectMeasure.ZCOR:
        return "Change of Fisher's z (95% CI)"
    if measure == EffectMeasure.PFT:
        return "Change on the Freeman-Tukey scale (95% CI)"
    name = MEASURE_NAMES[measure.value]
    return f"The {name.lower() if measure != EffectMeasure.HEDGES_G else name} {'is multiplied by' if shown(result, 0.0) == 1.0 else 'changes by'} (95% CI)"


def _regression_view(result: MetaAnalysisResult, run: dict[str, Any], now: dict[str, dict[str, Any]]) -> dict[str, Any]:
    r = run["result"]
    rows = [
        {"name": c["name"], "estimate": f"{shown(result, c['estimate']):.3g} (95% CI {shown(result, c['low']):.3g} to {shown(result, c['high']):.3g})", "p": c["p"],
         "p_shuffled": (run.get("permutation") or {}).get("coefficients", {}).get(c["name"])}
        for c in r["coefficients"][1:]
    ]
    shuffled = run.get("permutation")  # saved before Murph had it: none
    return {
        "id": run["id"], "names": [c["name"] for c in run["covariates"].values()], "studies": r["studies"], "rows": rows, "p": r["p"], "r2": r["r2"], "tau2": r["tau2"], "q_p": r["q_p"],
        "scale": _scale(result), "warnings": r["warnings"], "bubble": bool(run["line"]),
        "permutation": {"p": shuffled["p"], "shuffles": shuffled["shuffles"], "exact": shuffled["exact"]} if shuffled else None,
        "outdated": any((now.get(k) or {}).get("values") != c["values"] for k, c in run["covariates"].items()),
    }


def _try(call: Any) -> dict[str, Any]:
    try:
        return {"rows": call(), "problem": ""}
    except ValueError as exc:
        return {"rows": [], "problem": str(exc)}


def _steps(db: Database, pid: str, result: MetaAnalysisResult) -> list[dict[str, Any]]:
    show = lambda v: format_effect(result.config.effect_measure, v)  # noqa: E731
    return [{"label": s.label, "year": s.year, "studies": s.studies, "result": f"{show(s.estimate)} ({show(s.low)} to {show(s.high)})"} for s in further.cumulative(result, years(db, pid, result))]


PLOTS = (
    ("baujat", "Baujat plot", "Studies far to the right cause most of the differences, and those at the top change the result most. Check their numbers first."),
    ("galbraith", "Galbraith plot", "Studies outside the band differ from the pooled result by more than chance explains."),
    ("labbe", "L'Abbé plot", "Shows whether the effect depends on the risk that people have without treatment."),
)


def more(result: MetaAnalysisResult) -> list[dict[str, str]]:
    """The further plots that fit this analysis."""
    return [{"id": kind, "name": name, "about": about} for kind, name, about in PLOTS if not why_not(kind, result)]


def get_further(db: Database, request: Request, body: Any) -> Any:
    """Only what is turned on. A method that does not fit the analysis says why."""
    pid = request.path_params["pid"]
    result = analysis._find(db, request)
    out: dict[str, Any] = {"small_study": None, "influence": None, "cumulative": None, "regression": None, "plots": []}
    if is_on("small_study") and analysis.has_funnel(result):
        out["small_study"] = _try(lambda: [asdict(t) for t in further.odds_ratio_tests(result)])
    if is_on("influence"):
        out["influence"] = _try(lambda: [asdict(x) for x in further.influence(result)])
    if is_on("cumulative"):
        out["cumulative"] = _try(lambda: _steps(db, pid, result))
    if is_on("plots"):
        out["plots"] = more(result)
    if is_on("regression"):
        offered = covariates(db, pid, result)
        out["regression"] = {
            "offered": [{"id": k, "name": v["name"], "studies": len(v["values"])} for k, v in offered.items()],
            "saved": [_regression_view(result, run, offered) for run in saved(db, pid, result.analysis_id)],
        }
    return out


def run_regression(db: Database, request: Request, body: Any) -> Any:
    need("regression")
    pid = request.path_params["pid"]
    result = analysis._find(db, request)
    wanted = body.get("covariates")
    if not isinstance(wanted, list) or not wanted or len(set(map(str, wanted))) != len(wanted):
        raise ValueError("Choose at least one covariate.")
    if len(wanted) > _MOST:
        raise ValueError(f"Choose at most {_MOST} covariates. More need far more studies than a review has.")
    offered = covariates(db, pid, result)
    if missing := [w for w in wanted if w not in offered]:
        raise ValueError(f"This covariate cannot be used here any more ({len(missing)}). Reload the page.")
    used = {str(w): offered[str(w)] for w in wanted}
    made = further.regression(result, {v["name"]: v["values"] for v in used.values()})
    shuffled = permutation_test(result, {v["name"]: v["values"] for v in used.values()}, made)
    values = next(iter(used.values()))["values"]
    one = len(used) == 1 and all(isinstance(v, (int, float)) for v in values.values())
    db.append_audit_event(
        project_id=pid, entity_type=LOG, entity_id=result.analysis_id, action="calculated",
        payload={"id": new_id(), "covariates": used, "result": asdict(made), "permutation": asdict(shuffled), "line": further.line(result, made, values) if one else []},
    )
    return get_further(db, request, None)


def _run(db: Database, request: Request, result: MetaAnalysisResult) -> dict[str, Any]:
    for run in saved(db, request.path_params["pid"], result.analysis_id):
        if run["id"] == request.path_params["run"]:
            return run
    raise NotFound("This meta-regression is not in the project.")


def get_bubble(db: Database, request: Request, body: Any) -> Response:
    result = analysis._find(db, request)
    run = _run(db, request, result)
    if not run["line"]:
        raise NotFound("Only a meta-regression with one numeric covariate has a picture.")
    covariate = next(iter(run["covariates"].values()))
    svg = render_bubble_plot_svg(result, covariate["name"], covariate["values"], run["line"], float(run["result"].get("tau2") or 0.0))
    return analysis._download(svg.encode(), "image/svg+xml", f"meta-regression-{file_name(result.config.outcome_name, 'outcome')}.svg")


def get_contour(db: Database, request: Request, body: Any) -> Response:
    need("small_study")
    result = analysis._find(db, request)
    if not analysis.has_funnel(result):
        raise NotFound("One-group results have no value of no difference, so there is nothing to draw.")
    return analysis._download(render_contour_funnel_svg(result).encode(), "image/svg+xml", f"contour-funnel-{file_name(result.config.outcome_name, 'outcome')}.svg")


def get_cumulative_plot(db: Database, request: Request, body: Any) -> Response:
    need("cumulative")
    result = analysis._find(db, request)
    steps = further.cumulative(result, years(db, request.path_params["pid"], result))
    return analysis._download(render_cumulative_svg(result, steps).encode(), "image/svg+xml", f"cumulative-{file_name(result.config.outcome_name, 'outcome')}.svg")


def get_influence_plot(db: Database, request: Request, body: Any) -> Response:
    need("influence")
    result = analysis._find(db, request)
    return analysis._download(render_influence_svg(result, further.influence(result)).encode(), "image/svg+xml", f"influence-{file_name(result.config.outcome_name, 'outcome')}.svg")


def get_file(db: Database, request: Request, body: Any) -> Response:
    """Everything that is turned on, one sheet each."""
    import pandas as pd

    pid = request.path_params["pid"]
    require_project(db, pid)
    result = analysis._find(db, request)
    data = get_further(db, request, None)
    sheets: dict[str, list[dict[str, Any]]] = {}
    if rows := (data["small_study"] or {}).get("rows"):
        sheets["Small-study tests"] = [{"Test": r["name"], "t": r["t"], "df": r["df"], "p": r["p"]} for r in rows]
    if rows := (data["influence"] or {}).get("rows"):
        sheets["Influence"] = [
            {"Study": r["label"], "Studentised residual": r["residual"], "DFFITS": r["dffits"], "Cook's distance": r["cook"], "Covariance ratio": r["covariance_ratio"],
             "tau² without it": r["tau2_without"], "Q without it": r["q_without"], "Weight %": r["weight"], "Stands out": "yes" if r["marked"] else ""} for r in rows
        ]
    if rows := (data["cumulative"] or {}).get("rows"):
        sheets["Cumulative"] = [{"Year": r["year"], "Study added": r["label"], "Studies": r["studies"], "Result (95% CI)": r["result"]} for r in rows]
    if data["regression"]:
        sheets["Meta-regression"] = [
            {"Run": n, "Term": c["name"], "Coefficient": c["estimate"], "SE": c["se"], "t": c["t"], "p": c["p"], "Low": c["low"], "High": c["high"], "Studies": run["result"]["studies"],
             "tau²": run["result"]["tau2"], "R² %": run["result"]["r2"], "F": run["result"]["f"], "p of all": run["result"]["p"]}
            for n, run in enumerate(reversed(saved(db, pid, result.analysis_id)), 1) for c in run["result"]["coefficients"]
        ]
    sheets = {k: v for k, v in sheets.items() if v}
    if not sheets:
        raise NotFound("There is nothing to save yet.")
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer) as book:
        for name, rows in sheets.items():
            # A cell that starts with = would run as a formula in Excel
            pd.DataFrame(rows).map(lambda v: f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "@") else None if isinstance(v, float) and not math.isfinite(v) else v).to_excel(book, sheet_name=name, index=False)
    return analysis._download(buffer.getvalue(), analysis._XLSX, f"further-{file_name(result.config.outcome_name, 'outcome')}.xlsx")


def _tsa(db: Database, request: Request) -> tuple[MetaAnalysisResult, tsa.Sequential]:
    result = analysis._find(db, request)
    q = request.query_params

    def number(name: str) -> float | None:
        try:
            return float(q[name]) if q.get(name) else None
        except ValueError:
            raise ValueError(f"{name} has to be a number.") from None

    rrr = number("rrr")
    found = tsa.sequential(
        result, years(db, request.path_params["pid"], result), alpha=0.05 if (a := number("alpha")) is None else a, power=0.8 if (b := number("power")) is None else b,
        **({"relative": rrr / 100 if rrr is not None else None} if result.config.effect_measure.value in ("RR", "OR", "RD") else {"difference": number("difference"), "sd": number("sd")}),
    )
    return result, found


def get_fragility(db: Database, request: Request, body: Any) -> Any:
    """The fragility index, worked out when it is asked for: it can take some seconds."""
    from meta_engine.analysis.fragility import fragility

    result = analysis._find(db, request)
    try:
        f = fragility(result)
    except ValueError as exc:
        return {"problem": f"Not shown: {exc}."}
    alpha = result.config.alpha
    if f.index is None:
        verdict = (f"Even {len(f.changes)} changed outcomes did not {'take away' if f.significant else 'bring'} significance"
                   + (", and Murph stops looking there." if len(f.changes) >= f.limit else ": no group had people left whose outcome could change."))
    else:
        verdict = (f"{f.index} {'person' if f.index == 1 else 'people'} with the other outcome would make this result {'no longer significant' if f.significant else 'significant'}"
                   f" (p {f.p_after:.3f} instead of {f.p_before:.3g}).")
    people = sum(int(s.raw_inputs.get("total_treat", 0)) + int(s.raw_inputs.get("total_ctrl", 0)) for s in result.included_studies)
    return {
        "problem": "", "index": f.index, "significant": f.significant, "p_before": f.p_before, "p_after": f.p_after, "verdict": verdict, "alpha": alpha,
        "quotient": (f.index / people) if f.index and people else None, "people": people,
        "changes": [{"study": c.study, "group": c.group, "events": c.events} for c in f.changes],
    }


def get_tsa(db: Database, request: Request, body: Any) -> Any:
    result = analysis._find(db, request)
    kind = "events" if result.config.effect_measure.value in ("RR", "OR", "RD") else "means" if result.config.effect_measure.value == "MD" else "none"
    try:
        _, s = _tsa(db, request)
    except ValueError as e:
        return {"kind": kind, "problem": str(e)}
    return {
        "kind": kind, "problem": "", "verdict": tsa.verdict(s),
        "required": s.required, "people": s.looks[-1].people, "assumed": s.assumed, "diversity": s.diversity, "crossed": s.crossed, "reached": s.reached,
        "looks": [{"label": k.label, "year": k.year, "people": k.people, "z": k.z, "boundary": k.boundary} for k in s.looks],
    }


def get_tsa_plot(db: Database, request: Request, body: Any) -> Response:
    result, s = _tsa(db, request)
    if request.url.path.endswith(".R"):
        return analysis._download(tsa.r_code(result, s).encode(), "text/plain", f"trial-sequential-{file_name(result.config.outcome_name, 'outcome')}.R")
    return analysis._download(tsa.render_tsa_svg(result, s).encode(), "image/svg+xml", f"trial-sequential-{file_name(result.config.outcome_name, 'outcome')}.svg")


def _bayes(db: Database, request: Request) -> tuple[MetaAnalysisResult, bayes.Posterior]:
    result = analysis._find(db, request)
    text = request.query_params.get("scale") or ""
    try:
        scale = float(text) if text else None
    except ValueError:
        raise ValueError("The scale of the prior for τ has to be a number.") from None
    return result, bayes.for_result(result, scale)


def get_bayes(db: Database, request: Request, body: Any) -> Any:
    result = analysis._find(db, request)
    suggested = bayes.default_scale(result.config.effect_measure)
    try:
        result, p = _bayes(db, request)
    except ValueError as e:
        return {"problem": str(e), "suggested": suggested}
    measure = result.config.effect_measure

    def row(s: bayes.Summary) -> str:
        return f"{format_effect(measure, bayes.shown(result, s.median))} [{format_effect(measure, bayes.shown(result, s.low))}, {format_effect(measure, bayes.shown(result, s.high))}]"

    null_name = "1" if result.included_studies[0].on_log_scale else "0"
    c = result.config
    fixed = c.estimator.value in ("FE", "MH", "PETO")
    other = result.pooled_fixed if fixed else result.pooled_random
    level = round(100 * (1 - c.alpha))
    how = {"FE": "fixed effect", "MH": "Mantel-Haenszel fixed effect", "PETO": "Peto fixed effect"}.get(c.estimator.value, f"random effects, {c.estimator.value}{' with Hartung-Knapp' if c.ci_method.value == 'hksj' else ''}")
    return {
        "problem": "", "suggested": suggested, "scale": p.scale, "pooled": row(p.mu), "predicted": row(p.predicted),
        "tau": f"{p.tau.median:.3g} [{p.tau.low:.3g}, {p.tau.high:.3g}]", "below": p.below if c.effect_measure in bayes.COMPARATIVE else None, "null": null_name,
        "frequentist": f"{format_effect(measure, other.display_estimate)} [{format_effect(measure, other.display_ci_lower)}, {format_effect(measure, other.display_ci_upper)}]",
        "frequentist_name": f"The main analysis ({how}, {level}% CI)",
    }


def get_bayes_file(db: Database, request: Request, body: Any) -> Response:
    result, p = _bayes(db, request)
    name = f"bayesian-{file_name(result.config.outcome_name, 'outcome')}"
    if request.url.path.endswith(".R"):
        return analysis._download(bayes.r_code(result, p).encode(), "text/plain", f"{name}.R")
    return analysis._download(bayes.render_bayes_svg(result, p).encode(), "image/svg+xml", f"{name}.svg")


def get_rve(db: Database, request: Request, body: Any) -> Any:
    result = analysis._find(db, request)
    try:
        found = rve.for_result(result)
    except (ValueError, np.linalg.LinAlgError) as e:
        return {"problem": str(e)}
    measure = result.config.effect_measure
    show = lambda v: format_effect(measure, bayes.shown(result, v))  # noqa: E731
    return {
        "problem": "", "result": f"{show(found.estimate)} [{show(found.low)}, {show(found.high)}]", "p": found.p, "df": found.df,
        "clusters": found.clusters, "effects": found.effects, "few": found.df < 4,
        "inverse_variance": result.config.estimator.value in ("MH", "PETO"),
    }


def get_rve_code(db: Database, request: Request, body: Any) -> Response:
    result = analysis._find(db, request)
    try:
        found = rve.for_result(result)
    except (ValueError, np.linalg.LinAlgError) as e:
        raise ValueError(str(e)) from None
    return analysis._download(rve.r_code(result, found).encode(), "text/plain", f"robust-variance-{file_name(result.config.outcome_name, 'outcome')}.R")


def get_gosh(db: Database, request: Request, body: Any) -> Any:
    result = analysis._find(db, request)
    if result.k_included < 3:
        return {"problem": "A GOSH plot needs at least 3 studies.", "studies": []}
    return {"problem": "", "studies": [s.label for s in result.included_studies], "every": result.k_included <= gosh.ALL_UP_TO}


def get_gosh_file(db: Database, request: Request, body: Any) -> Response:
    result = analysis._find(db, request)
    found = gosh.for_result(result)
    name = f"gosh-{file_name(result.config.outcome_name, 'outcome')}"
    if request.url.path.endswith(".R"):
        return analysis._download(gosh.r_code(result, found).encode(), "text/plain", f"{name}.R")
    text = request.query_params.get("mark") or ""
    marked = int(text) if text.isdigit() and int(text) < result.k_included else None
    return analysis._download(gosh.render_gosh_svg(result, found, marked).encode(), "image/svg+xml", f"{name}.svg")
