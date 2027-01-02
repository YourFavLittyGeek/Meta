"""The review as a PowerPoint file. Every number comes from the saved project by fixed rules. No AI takes part, so nothing can be made up."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis.appraisal import TOOLS, list_grades, list_risk_of_bias
from meta_engine.analysis.forest_table import _limits, _ticks
from meta_engine.analysis.models import Estimator, MetaAnalysisResult
from meta_engine.analysis.plots import format_effect
from meta_engine.analysis.single_arm import PROPORTION_MEASURES, SINGLE_ARM_MEASURES
from meta_engine.core.db import Database
from meta_engine.core.frameworks import FRAMEWORKS
from meta_engine.export.manuscript import _accuracy_results, _model_results, chosen, plain
from meta_engine.export.pptx import AMBER, BLUE, INK, LINE, PALE, SOFT, Slide, write
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.web import accuracy, analysis, dependencies, models, study_table, summary
from meta_engine.web.appraisal import _papers, _subject, participants
from meta_engine.web.assistant import SOURCES
from meta_engine.web.common import NotFound, file_name, require_project

PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
_ROWS = 16  # studies of a forest plot on one slide


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count:,} {one if count == 1 else many or one + 's'}"


def _cut(text: Any, most: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[: most - 1].rstrip(" ,;") + "\u2026"


def _question(db: Database, project: Any) -> list[Slide]:
    s = Slide("The question")
    s.text(0.6, 1.35, 12.1, 0.9, _cut(project.research_question, 260), 20, BLUE)
    about = FRAMEWORKS[project.pico.framework]
    rows = [[e["label"], _cut(getattr(project.pico, e["field"]), 190)] for e in about["elements"] if str(getattr(project.pico, e["field"]) or "").strip()]
    if rows:
        s.table(0.6, 2.35, [2.4, 9.7], [["Part", "In this review"], *rows], 14, 0.42)
    out = [s]
    include, exclude = ([c.description for c in side] for side in (project.criteria.inclusion, project.criteria.exclusion))
    if include or exclude:
        s = Slide("Which studies count")
        for x, name, rules in ((0.6, "Included if", include), (6.9, "Excluded if", exclude)):
            shown = [_cut(r, 120) for r in rules[:8]] + ([f"and {len(rules) - 8} more"] if len(rules) > 8 else [])
            s.text(x, 1.4, 5.8, 0.4, name, 18, BLUE, True)
            s.text(x, 1.9, 5.8, 4.9, "\n".join(shown) or "Nothing written down", 16, bullets=bool(shown), gap=6)
        out.append(s)
    return out


def _flow(db: Database, pid: str) -> Slide | None:
    c = compute_prisma_counts(db, pid)
    if not c.identified_total:
        return None
    s = Slide("How the studies were found")
    sources = ", ".join(f"{SOURCES.get(k, k)}: {v:,}" for k, v in c.identified_per_db.items())
    reasons = sorted(c.excluded_fulltext_by_reason.items(), key=lambda r: -r[1])
    removed = c.duplicates_removed + c.removed_before_screening_other
    left = [
        f"Records found: {c.identified_total:,}\n{_cut(sources, 110)}", f"Titles and abstracts screened: {c.screened:,}",
        f"Full texts sought: {c.reports_sought:,}", f"Full texts read: {c.fulltext_assessed:,}", f"Studies included: {c.included_final:,}",
    ]
    right = [
        f"Removed before screening: {removed:,}\n(duplicates: {c.duplicates_removed:,})", f"Excluded: {c.excluded_abstract:,}", f"Could not be obtained: {c.reports_not_retrieved:,}",
        f"Excluded: {c.excluded_fulltext:,}" + ("\n" + _cut("; ".join(f"{c.reason_names.get(k) or k}: {v}" for k, v in reasons), 150) if reasons else ""),
    ]
    for i, text in enumerate(left):
        y = 1.35 + i * 1.1
        s.text(1.0, y, 5.6, 0.8, text, 14, INK, i == 4, "ctr", "ctr", PALE, BLUE)
        if i < 4:
            s.line(3.8, y + 0.8, 3.8, y + 1.1, SOFT, 1.25, end=True)
            s.line(6.6, y + 0.4, 7.3, y + 0.4, SOFT, 1.25, end=True)
            s.text(7.3, y, 5.3, 0.8, right[i], 13, INK, False, "ctr", "ctr", "FFFFFF", LINE)
    waiting = c.pending_abstract + c.pending_fulltext + c.reports_pending_retrieval
    if waiting or not c.reconciles:
        s.text(1.0, 6.85, 10.5, 0.35, f"Not finished: {_n(waiting, 'paper')} still waiting for a decision or a PDF." if waiting else "These numbers do not add up yet. Look at the PRISMA page.", 12, AMBER, True)
    return s


def _tables(title: str, rows: list[list[str]], first: float, most: int = 9, size: float = 13) -> list[Slide]:
    """A long table goes on over several slides, each with its heading."""
    out, parts = [], [rows[1:][i : i + most] for i in range(0, len(rows) - 1, most)]
    others = (12.1 - first) / max(1, len(rows[0]) - 1)
    for n, part in enumerate(parts, 1):
        s = Slide(title + (f" ({n} of {len(parts)})" if len(parts) > 1 else ""))
        letters = round(others * 27)  # two lines in a cell
        s.table(0.6, 1.4, [first, *[others] * (len(rows[0]) - 1)], [[_cut(c, round(first * 24) if i == 0 else letters) for i, c in enumerate(r)] for r in [rows[0], *part]], size, 0.5)
        out.append(s)
    return out


def _studies(db: Database, pid: str) -> list[Slide]:
    try:
        found = study_table.lines(db, pid)
    except NotFound:
        return []
    return [s for style, rows in found if style == "Table" for s in _tables("The included studies", [[str(c) for c in r] for r in rows], 2.5)]


def _bias(db: Database, pid: str) -> list[Slide]:
    judged = list_risk_of_bias(db, pid)
    rows = [(f"{_cut(p['title'], 64)}{' (' + str(p['year']) + ')' if p['year'] else ''}", judged[_subject(p)]) for p in _papers(db, pid) if _subject(p) in judged]
    if not rows:
        return []
    counts = Counter(v.overall for _, v in rows)
    said = ", ".join(f"{name} {n}" for name, n in counts.most_common())
    return _tables(f"Risk of bias: {said}", [["Study", "Judgement", "Tool"], *[[t, v.overall.capitalize(), TOOLS[v.tool].name if v.tool in TOOLS else v.tool] for t, v in rows]], 7.6, 10)


def _pooled(r: MetaAnalysisResult) -> Any:
    return r.pooled_fixed if r.config.estimator == Estimator.FE else r.pooled_random


def _null(r: MetaAnalysisResult) -> float | None:
    return None if r.config.effect_measure in SINGLE_ARM_MEASURES else 1.0 if _pooled(r).on_log_scale else 0.0


def _forest(r: MetaAnalysisResult, old: list[str], grade: str | None) -> list[Slide]:
    measure, pooled, null = r.config.effect_measure, _pooled(r), _null(r)
    fixed, log = r.config.estimator == Estimator.FE, null == 1.0
    name = summary.NAMES.get(measure.value, measure.value)
    result = analysis._interval(r, "fixed" if fixed else "random")
    ends = [v for e in r.included_studies for v in (e.display_ci_lower, e.display_ci_upper)] + [pooled.display_ci_lower, pooled.display_ci_upper]
    low, high = _limits([v for v in ends if math.isfinite(v) and (v > 0 or not log)], log, null)
    scale = (lambda v: math.log(max(v, 1e-12))) if log else (lambda v: v)
    x0, x1 = 4.6, 9.3

    def at(v: float) -> float:
        return x0 + (scale(min(max(v, low), high)) - scale(low)) / (scale(high) - scale(low)) * (x1 - x0)

    weights = [e.weight_fixed if fixed else e.weight_random for e in r.included_studies]
    total = sum(weights) or 1.0
    shares = [w / total for w in weights]
    parts = [range(i, min(i + _ROWS, len(weights))) for i in range(0, len(weights), _ROWS)]
    out = []
    for n, part in enumerate(parts, 1):
        s = Slide(_cut(f"{r.config.outcome_name}: {name.lower() if name != 'Hedges' + chr(39) + ' g' else name} {result}", 110) + (f" ({n} of {len(parts)})" if len(parts) > 1 else ""))
        step = min(0.42, 4.5 / (len(part) + 1))
        size, top = (13 if step > 0.38 else 12 if step > 0.3 else 10.5), 1.65
        bottom = top + step * (len(part) + 1)
        for x, w, text, align in ((0.6, 3.9, "Study", "l"), (9.5, 2.3, f"{'Estimate' if len(name) > 22 else name} (95% CI)", "r"), (11.8, 0.9, "Weight", "r")):
            s.text(x, 1.3, w, 0.3, text, 12, SOFT, True, align)
        if null is not None:
            s.line(at(null), top, at(null), bottom, SOFT, 1)
        for row, i in enumerate(part):
            e, y = r.included_studies[i], top + step * (row + 0.5)
            a, b = e.display_ci_lower, e.display_ci_upper
            s.text(0.6, y - step / 2, 3.9, step, _cut(e.label, 42), size, anchor="ctr")
            s.line(at(a), y, at(b), y, INK, 1.25, start=a < low, end=b > high)
            box = 0.07 + 0.15 * math.sqrt(shares[i] / max(shares))
            s.shape("rect", at(e.display_estimate) - box / 2, y - box / 2, box, box, BLUE)
            s.text(9.5, y - step / 2, 2.3, step, f"{format_effect(measure, e.display_estimate)} ({format_effect(measure, a)} to {format_effect(measure, b)})", size, align="r", anchor="ctr")
            s.text(11.8, y - step / 2, 0.9, step, f"{100 * shares[i]:.1f}%", size, align="r", anchor="ctr")
        if n == len(parts):
            y = bottom - step / 2
            s.text(0.6, y - step / 2, 3.9, step, f"Together ({'fixed effect' if fixed else 'random effects'})", size, bold=True, anchor="ctr")
            wide = max(at(pooled.display_ci_upper) - at(pooled.display_ci_lower), 0.04)
            s.shape("diamond", at(pooled.display_ci_lower), y - 0.1, wide, 0.2, AMBER)
            s.text(9.5, y - step / 2, 2.3, step, f"{format_effect(measure, pooled.display_estimate)} ({format_effect(measure, pooled.display_ci_lower)} to {format_effect(measure, pooled.display_ci_upper)})", size, bold=True, align="r", anchor="ctr")
        s.line(x0, bottom + 0.05, x1, bottom + 0.05, SOFT, 1)
        for tick in _ticks(low, high, log):
            s.line(at(tick), bottom + 0.05, at(tick), bottom + 0.11, SOFT, 1)
            s.text(at(tick) - 0.5, bottom + 0.12, 1.0, 0.25, f"{tick * 100:g}%" if measure in PROPORTION_MEASURES else f"{round(tick, 10):g}", 10, SOFT, align="ctr")
        people = participants(r)
        facts = [_n(r.k_included, "study", "studies"), _n(people, "person", "people") if people else "", f"I\u00b2 {pooled.heterogeneity.i2:.0f}%" if r.k_included > 1 else ""]
        if not fixed and pooled.display_pi_lower is not None and pooled.display_pi_upper is not None:
            facts.append(f"a new study would likely give {format_effect(measure, pooled.display_pi_lower)} to {format_effect(measure, pooled.display_pi_upper)}")
        facts.append(f"certainty {grade.lower()} (GRADE)" if grade else "certainty not rated")
        s.text(0.6, bottom + 0.45, 12.1, 0.35, "  \u00b7  ".join(f for f in facts if f), 13, SOFT)
        if old:
            s.text(0.6, bottom + 0.8, 11.0, 0.3, "OUT OF DATE: the data changed after this was calculated. Run the analysis again.", 12, AMBER, True)
        out.append(s)
    return out


def _others(db: Database, pid: str) -> list[Slide]:
    """Test accuracy and the other models, in the words of the draft. Their plots are pictures on the Files page."""
    tests, out = accuracy.latest(db, pid), []
    old = accuracy.outdated(db, pid, tests)
    parts = [_accuracy_results(r, old.get(r["id"], [])) for r in tests] + [_model_results(r) for r in models.latest(db, pid)]
    for found in map(plain, parts):
        s = Slide(_cut(found[0][1], 110))
        said = [t for _, t in found[1:]]
        s.text(0.6, 1.4, 12.1, 4.7, "\n".join(_cut(t, 900) for t in said), 16 if sum(map(len, said)) < 900 else 13, gap=10)
        s.text(0.6, 6.3, 11.0, 0.5, "Put the plot of this result here. It is a picture on the Files page of Murph.", 14, AMBER)
        out.append(s)
    return out


def _meaning(db: Database, pid: str, results: list[MetaAnalysisResult], old: dict[str, list[str]]) -> Slide:
    grades, words = list_grades(db, pid), {r["id"]: (r["absolute"] or {}).get("words") for r in summary.rows(db, pid)}
    s, said = Slide("What the numbers say"), []
    for r in results[:6]:
        pooled, null = _pooled(r), _null(r)
        text = f"{r.config.outcome_name}: {summary.NAMES.get(r.config.effect_measure.value, '').lower()} {analysis._interval(r, 'fixed' if r.config.estimator == Estimator.FE else 'random')}."
        if w := words.get(r.analysis_id):
            text += f" For each 1,000 people: {w['difference']}."
        if null is not None:
            crosses = pooled.display_ci_lower <= null <= pooled.display_ci_upper
            text += " The interval includes no difference, so this does not show an effect, and does not show that there is none." if crosses else " The interval does not include \u201cno difference\u201d."
        grade = grades.get(r.analysis_id)
        text += f" Certainty: {grade.certainty.lower()}." if grade else " Certainty: not rated."
        said.append(text + (" OUT OF DATE." if old.get(r.analysis_id) else ""))
    if len(results) > 6:
        said.append(f"and {len(results) - 6} more results")
    s.text(0.6, 1.4, 12.1, 4.2, "\n".join(said), 16 if len(said) < 5 else 14, bullets=True, gap=8)
    s.text(0.6, 5.8, 12.1, 0.9, "Your conclusion: write it here. Murph does not write conclusions.", 16, AMBER, True, anchor="ctr", border=AMBER)
    return s


def _limits_slide(db: Database, pid: str, results: list[MetaAnalysisResult]) -> Slide | None:
    said = []
    judged = list_risk_of_bias(db, pid)
    if not judged:
        said.append("The risk of bias of the studies is not judged yet.")
    elif worst := sum(v.overall in ("high", "serious", "critical", "very high", "High", "Critical", "Serious") for v in judged.values()):
        said.append(f"{_n(worst, 'study has', 'studies have')} a high, serious or critical risk of bias.")
    for r in results:
        h = _pooled(r).heterogeneity
        if r.k_included > 1 and h.i2 >= 50:
            said.append(f"{r.config.outcome_name}: the results of the studies differ a lot (I\u00b2 {h.i2:.0f}%).")
        if r.k_included < 10:
            said.append(f"{r.config.outcome_name}: {_n(r.k_included, 'study', 'studies')}, too few to test for missing (unpublished) studies.")
    if not said:
        return None
    s = Slide("Limits")
    s.text(0.6, 1.4, 12.1, 5.3, "\n".join(said[:12]), 18 if len(said) < 7 else 15, bullets=True, gap=8)
    return s


def build(db: Database, pid: str) -> list[Slide]:
    project = require_project(db, pid)
    results = chosen(db, pid)
    old, grades = dependencies.outdated(db, pid, results), list_grades(db, pid)
    first = Slide(_cut(project.title, 120))
    first.shape("rect", 0.6, 1.35, 1.4, 0.06, BLUE)
    first.text(0.6, 1.7, 12.1, 1.2, "Systematic review" + (" and meta-analysis" if results or accuracy.latest(db, pid) or models.latest(db, pid) else ""), 24, SOFT)
    first.text(0.6, 5.9, 12.1, 0.8, "Names and place: write them here", 16, SOFT)
    out = [first, *_question(db, project)]
    if flow := _flow(db, pid):
        out.append(flow)
    out += _studies(db, pid) + _bias(db, pid)
    for r in results:
        out += _forest(r, old.get(r.analysis_id, []), grades[r.analysis_id].certainty if r.analysis_id in grades else None)
    others = _others(db, pid)
    out += others
    if results:
        if any(r.analysis_id in grades for r in results):
            table = next(t for kind, t in summary.lines(db, pid, {r.analysis_id for r in results}) if kind == "Table")
            plain = [[c.split(" [")[0] for c in row] for row in table]  # the notes stand in the Word file
            out += _tables("Summary of findings", plain, 2.4, 7, 12)
        out.append(_meaning(db, pid, results, old))
        if limits := _limits_slide(db, pid, results):
            out.append(limits)
    return out


def get_file(db: Database, request: Request, body: Any) -> Response:
    project = require_project(db, request.path_params["pid"])
    return Response(write(build(db, project.project_id), project.title), media_type=PPTX, headers={"Content-Disposition": f'attachment; filename="slides-{file_name(project.title, "project")}.pptx"'})
