"""Sentences for the PRISMA 2020 checklist, written by fixed rules from what stands in the project.

No AI, on purpose: in a test, one wrote that no sensitivity analysis was done although there was one. Each sentence is an offer. Only
the text that a person kept goes into the checklist.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from starlette.requests import Request

from meta_engine.analysis.dataset import OUTCOME_ROLES
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import Estimator, MetaAnalysisResult, OutcomeType
from meta_engine.core.db import Database
from meta_engine.analysis.plots import format_effect
from meta_engine.web import accuracy, analysis, appraisal, models
from meta_engine.web.common import require_project

LOG = "prisma_text"
_FEW = 10  # below this number of studies, a test for missing studies says little


def _and(parts: list[str]) -> str:
    return " and ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)


def _n(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def _pooled(r: MetaAnalysisResult) -> Any:
    return r.pooled_fixed if r.config.estimator == Estimator.FE else r.pooled_random


def _span(r: MetaAnalysisResult, entry: Any) -> str:
    low, mid, high = (format_effect(r.config.effect_measure, v) for v in (entry.display_ci_lower, entry.display_estimate, entry.display_ci_upper))
    return f"{mid} (95% CI {low} to {high})"


def offers(db: Database, pid: str) -> dict[str, str]:
    """By item. An item without an offer needs the author."""
    project = require_project(db, pid)
    latest = {r.config.outcome_name: r for r in list_analysis_history(db, pid)}
    results = list(latest.values())
    others = [*accuracy.latest(db, pid), *models.latest(db, pid)]
    out: dict[str, str] = {}

    include, leave_out = [c.description for c in project.criteria.inclusion], [c.description for c in project.criteria.exclusion]
    if include or leave_out:
        said = [f"We included studies by these criteria: {'; '.join(include)}."] if include else []
        said += [f"We excluded studies for these reasons: {'; '.join(leave_out)}."] if leave_out else []
        out["5"] = " ".join([*said, *(["We grouped the studies by outcome."] if results or others else [])])

    fields = db.list_extraction_fields(pid)
    planned = [o["name"] for o in analysis.extracted_outcomes(db, pid)]
    labels = {f"{o}: {label}" for o in planned for roles in OUTCOME_ROLES.values() for label, _ in roles.values()}
    if planned:
        out["10a"] = f"We collected data on {_and(planned)}."
    rest = [f.name for f in fields if f.name not in labels]
    if rest:
        out["10b"] = f"We also collected: {'; '.join(rest)}. We recorded what a paper did not say as not reported."

    versions = db.list_protocol_versions(pid)
    if len(versions) > 1:
        out["24c"] = f"We changed the protocol {_n(len(versions) - 1, 'time', 'times')} after the first version."
    if not results:
        return out

    out["13a"] = "We pooled the included studies that reported the outcome with the numbers needed: " + "; ".join(f"{name}, {_n(r.k_included, 'study', 'studies')}" for name, r in latest.items()) + "."
    out["13c"] = "We show the results of the studies and of the syntheses in tables and forest plots."
    grouped = {name: r for name, r in latest.items() if r.subgroups}
    several = [r for r in results if r.k_included > 1]
    if several:
        out["13e"] = "We measured the differences between the studies with I² and tau²" + (f", and compared subgroups for {_and(list(grouped))}." if grouped else ". We compared no subgroups.")
        out["20c"] = " ".join(
            [f"{name}: the results differed {'between' if r.subgroups.p_between < 0.1 else 'little between'} the subgroups {_and([g.subgroup_name for g in r.subgroups.subgroups])} (p {'below 0.001' if r.subgroups.p_between < 0.001 else f'= {r.subgroups.p_between:.3f}'})." for name, r in grouped.items() if r.subgroups]
        ) or "We compared no subgroups. " + "; ".join(f"I² was {_pooled(r).heterogeneity.i2:.0f}% for {r.config.outcome_name}" for r in several) + "."
    ways = [w for w, there in (("left out one study at a time", any(r.leave_one_out for r in results)), ("left out the studies at high risk of bias", any(r.sensitivity_rob for r in results)), ("used other models", any(r.sensitivity_estimators for r in results))) if there]
    out["13f"] = f"To see how firm the results are, we repeated the analyses and {_and(ways)}." if ways else "We did no sensitivity analysis."
    again = [f"{name}: without the studies at high risk of bias, {_span(r, r.sensitivity_rob[-1])} instead of {_span(r, _pooled(r))}." for name, r in latest.items() if r.sensitivity_rob]
    for name, r in latest.items():
        if len(r.leave_one_out) > 1:
            low, high = min(r.leave_one_out, key=lambda e: e.display_estimate), max(r.leave_one_out, key=lambda e: e.display_estimate)
            show = lambda e: format_effect(r.config.effect_measure, e.display_estimate)  # noqa: B023, E731
            again.append(f"{name}: leaving out one study at a time gave results from {show(low)} to {show(high)}.")
    out["20d"] = " ".join(again) if again else "We did no sensitivity analysis."

    tested = {name: r for name, r in latest.items() if r.publication_bias.egger_p is not None}
    out["14"] = f"We looked for missing results with a funnel plot and Egger's test when there were at least {_FEW} studies." if tested else f"No synthesis had {_FEW} studies, so we did not test for missing results."
    out["21"] = " ".join(f"{name}: Egger's test gave p {'below 0.001' if r.publication_bias.egger_p < 0.001 else f'= {r.publication_bias.egger_p:.3f}'}." for name, r in tested.items() if r.publication_bias.egger_p is not None) or out["14"]

    about = []
    for name, r in latest.items():
        people, levels = appraisal.participants(r), Counter(s.risk_of_bias or "not judged" for s in r.included_studies)
        about.append(f"{name}: {_n(r.k_included, 'study', 'studies')}{f' with {people:,} people' if people else ''}. The risk of bias was " + _and([f"{level} in {count}" for level, count in levels.most_common()]) + ".")
    out["20a"] = " ".join(about)

    weak = []
    for name, r in latest.items():
        points, pooled, people = [], _pooled(r), appraisal.participants(r)
        none = 1.0 if r.config.effect_measure.value in ("OR", "RR", "HR", "IRR") else 0.0
        if r.k_included < _FEW:
            points.append(f"only {_n(r.k_included, 'study', 'studies')}")
        if people and people < 400:
            points.append(f"only {people:,} people")
        if r.k_included > 1 and pooled.heterogeneity.i2 >= 50:
            points.append(f"results that differ between the studies (I² {pooled.heterogeneity.i2:.0f}%)")
        if high := sum(appraisal.is_high_risk(s.risk_of_bias) for s in r.included_studies):
            points.append(f"{_n(high, 'study', 'studies')} at high risk of bias")
        if r.config.outcome_type not in appraisal.ONE_GROUP and r.config.outcome_type != OutcomeType.CORRELATION and pooled.display_ci_lower <= none <= pooled.display_ci_upper:
            points.append("an interval that includes no effect")
        if points:
            weak.append(f"{name}: {_and(points)}.")
    if weak:
        out["23b"] = "The evidence has these limits. " + " ".join(weak)
    return out


def kept(db: Database, pid: str) -> dict[str, str]:
    """By item: the words that a person saved. An empty text takes them back."""
    said = {e.entity_id: str(e.payload["text"]) for e in db.list_audit_events(pid, entity_type=LOG)}
    return {item: text for item, text in said.items() if text}


def get(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.checklists import PRISMA, _there

    pid = request.path_params["pid"]
    require_project(db, pid)
    have, offer, own = _there(db, pid), offers(db, pid), kept(db, pid)
    return {"rows": [
        {"item": number, "topic": topic if topic == section else f"{section}: {topic}", "text": text, "where": where, "ready": bool(where) and number in have, "left": left, "draft": offer.get(number, ""), "own": own.get(number, "")}
        for section, topic, number, text, where, left in PRISMA
    ]}


def save(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.checklists import PRISMA

    pid, item = request.path_params["pid"], str(body.get("item"))
    require_project(db, pid)
    if item not in {number for _, _, number, *_ in PRISMA}:
        raise ValueError("Request refused.")
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=item, action="kept", payload={"text": " ".join(str(body.get("text") or "").split())[:2000]})
    return get(db, request, None)
