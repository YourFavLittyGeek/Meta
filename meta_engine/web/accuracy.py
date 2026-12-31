"""How accurate a test is: runs of the bivariate model, saved beside the other analyses in a log of their own."""

from __future__ import annotations

import io
from dataclasses import asdict
from types import SimpleNamespace
from typing import Any

import numpy as np
from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis import accuracy, r_script
from meta_engine.analysis.accuracy import Accuracy, Interval, StudyAccuracy
from meta_engine.analysis.accuracy_plots import render_paired_forest_svg, render_summary_roc_svg
from meta_engine.analysis.models import OutcomeType, StudyInput
from meta_engine.core.db import Database
from meta_engine.core.models import new_id, utc_now_iso
from meta_engine.web.common import NotFound, file_name, table_csv

LOG = "accuracy_run"
PREFIX = "acc-"
_INTERVALS = ("sensitivity", "specificity", "positive_ratio", "negative_ratio", "odds_ratio")


def run(db: Database, pid: str, outcome: str, studies: list[StudyInput], warnings: list[str]) -> str:
    used = [s for s in studies if s.human_verified]
    left = [{"label": s.label, "reason": "Not all of its values are there and verified."} for s in studies if not s.human_verified]
    if not used:
        raise ValueError("None of the studies has all four numbers verified.")
    made = accuracy.bivariate([(s.label, s.tp, s.fp, s.fn, s.tn) for s in used])  # type: ignore[misc]
    aid = PREFIX + new_id()
    payload = {
        "id": aid, "outcome": outcome, "date": utc_now_iso(), "result": asdict(made), "excluded": left, "warnings": [*made.warnings, *warnings],
        "judged": [s.risk_of_bias for s in used if s.risk_of_bias], "snapshot": [s.model_dump() for s in studies],
    }
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=aid, action="calculated", payload=payload)
    return aid


def runs(db: Database, pid: str) -> list[dict[str, Any]]:
    """Oldest first."""
    return [e.payload for e in db.list_audit_events(pid, entity_type=LOG)]


def latest(db: Database, pid: str) -> list[dict[str, Any]]:
    """The last run of each outcome."""
    return list({r["outcome"].strip().lower(): r for r in runs(db, pid)}.values())


def outdated_now(db: Database, pid: str) -> dict[str, list[str]]:
    return outdated(db, pid, latest(db, pid))


def outdated(db: Database, pid: str, found: list[dict[str, Any]]) -> dict[str, list[str]]:
    from meta_engine.web import dependencies

    return dependencies.outdated(db, pid, [
        SimpleNamespace(analysis_id=r["id"], created_at=r["date"], input_snapshot=r["snapshot"], config=SimpleNamespace(outcome_name=r["outcome"], outcome_type=OutcomeType.ACCURACY))  # type: ignore[misc]
        for r in found
    ])


def result_of(run: dict[str, Any]) -> Accuracy:
    r = run["result"]
    studies = [StudyAccuracy(**(s | {k: Interval(**s[k]) for k in ("sensitivity", "specificity")})) for s in r["studies"]]
    return Accuracy(**(r | {k: Interval(**r[k]) for k in _INTERVALS} | {"studies": studies}))


def share(i: Interval) -> str:
    return f"{i.value * 100:.1f}% (95% CI {i.low * 100:.1f}% to {i.high * 100:.1f}%)"


def ratio(i: Interval) -> str:
    return f"{i.value:.2f} (95% CI {i.low:.2f} to {i.high:.2f})"


def headline(run: dict[str, Any]) -> str:
    r = result_of(run)
    return f"{r.sensitivity.value * 100:.0f}% and {r.specificity.value * 100:.0f}%"


def _find(db: Database, request: Request) -> dict[str, Any]:
    for r in runs(db, request.path_params["pid"]):
        if r["id"] == request.path_params["aid"]:
            return r
    raise NotFound("This analysis is not in the project.")


def _people(i: Interval) -> str:
    return f"{i.value:.0f} ({i.low:.0f} to {i.high:.0f})"


def get(db: Database, request: Request, body: Any) -> Any:
    run = _find(db, request)
    r, typed = result_of(run), request.query_params.get("prevalence", "").strip().replace(",", ".")
    people = None
    if typed:
        try:
            of = float(typed) / 100
        except ValueError:
            raise ValueError("Give the share of people with the disease as a number.") from None
        people = {k: _people(v) for k, v in accuracy.per_thousand(r, of).items()}
    return {
        "id": run["id"], "outcome": run["outcome"], "date": run["date"], "studies": len(r.studies),
        "people": [sum(s.tp + s.fn for s in r.studies), sum(s.fp + s.tn for s in r.studies)],
        "sensitivity": share(r.sensitivity), "specificity": share(r.specificity), "positive_ratio": ratio(r.positive_ratio), "negative_ratio": ratio(r.negative_ratio),
        "odds_ratio": ratio(r.odds_ratio), "sd": r.sd, "correlation": r.correlation, "warnings": run["warnings"], "excluded": run["excluded"], "per_thousand": people,
        "outdated": outdated(db, request.path_params["pid"], [run]).get(run["id"], []), "deeks": _deeks(r),
    }


def _deeks(r: Accuracy) -> dict[str, Any]:
    try:
        found = accuracy.deeks_test(r.studies)
    except (ValueError, np.linalg.LinAlgError, ZeroDivisionError) as exc:
        return {"note": f"Not shown: {exc}."}
    return {"p": found.p, "slope": found.slope, "k": found.k}


def get_file(db: Database, request: Request, body: Any) -> Response:
    from meta_engine.web.analysis import _XLSX, _download

    run, name = _find(db, request), request.path_params["name"]
    kind, _, ending = name.partition(".")
    saved = f"{kind}-{file_name(run['outcome'], 'outcome')}.{ending}"
    if name == "sroc.svg":
        return _download(render_summary_roc_svg(result_of(run), run["outcome"]).encode(), "image/svg+xml", saved)
    if name == "forest.svg":
        return _download(render_paired_forest_svg(result_of(run), run["outcome"]).encode(), "image/svg+xml", saved)
    if name == "accuracy.xlsx":
        return _download(_workbook(run), _XLSX, saved)
    if name == "accuracy.csv":
        r = result_of(run)
        return _download(table_csv([{"Study": s.label, "TP": s.tp, "FP": s.fp, "FN": s.fn, "TN": s.tn, **{f"{n} {k}": getattr(getattr(s, n.lower()), k) for n in ("Sensitivity", "Specificity") for k in ("value", "low", "high")}} for s in r.studies]), "text/csv", saved)
    if name == "accuracy.R":
        return _download(r_script.write_accuracy(result_of(run), run["outcome"], run["date"]).encode(), "text/plain", saved)
    raise NotFound("There is no such file.")


def _workbook(run: dict[str, Any]) -> bytes:
    import pandas as pd

    r = result_of(run)
    safe = lambda t: f"'{t}" if str(t)[:1] in ("=", "+", "@", "-") else t  # noqa: E731  (such a cell would run as a formula)
    pooled = [{"Measure": n.replace("_", " ").replace("ratio", "likelihood ratio" if "odds" not in n else "ratio").capitalize(), "Value": i.value, "95% CI low": i.low, "95% CI high": i.high} for n in _INTERVALS for i in [getattr(r, n)]]
    model = [
        {"Part": "Logit sensitivity", "Value": r.mean[0]}, {"Part": "Logit specificity", "Value": r.mean[1]}, {"Part": "Variance of logit sensitivity", "Value": r.covariance[0][0]},
        {"Part": "Variance of logit specificity", "Value": r.covariance[1][1]}, {"Part": "Covariance", "Value": r.covariance[0][1]}, {"Part": "SD between studies, logit sensitivity", "Value": r.sd[0]},
        {"Part": "SD between studies, logit specificity", "Value": r.sd[1]}, {"Part": "Correlation between studies", "Value": r.correlation}, {"Part": "Log-likelihood", "Value": r.log_likelihood},
        {"Part": "Studies", "Value": len(r.studies)}, *({"Part": "Warning", "Value": safe(w)} for w in run["warnings"]),
    ]
    studies = [
        {"Study": safe(s.label), "TP": s.tp, "FP": s.fp, "FN": s.fn, "TN": s.tn, **{f"{n} {k}": getattr(getattr(s, n.lower()), k) for n in ("Sensitivity", "Specificity") for k in ("value", "low", "high")}}
        for s in r.studies
    ]
    out = io.BytesIO()
    with pd.ExcelWriter(out) as book:
        for name, rows in (("Pooled", pooled), ("Studies", studies), ("Model", model)):
            pd.DataFrame(rows).to_excel(book, sheet_name=name, index=False)
    return out.getvalue()
