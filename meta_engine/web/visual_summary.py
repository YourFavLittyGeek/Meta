"""The review on one picture (a visual abstract). Fixed rules put the saved numbers into place. No AI takes part, and it draws no conclusion."""

from __future__ import annotations

import math
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis.appraisal import list_grades
from meta_engine.analysis.forest_table import _limits, text_width
from meta_engine.analysis.models import Estimator, MetaAnalysisResult
from meta_engine.analysis.plots import _esc, format_effect
from meta_engine.analysis.single_arm import SINGLE_ARM_MEASURES
from meta_engine.core.db import Database
from meta_engine.export.manuscript import chosen
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.web import dependencies, summary
from meta_engine.web.appraisal import participants
from meta_engine.web.common import NotFound, require_project

WIDTH, _MOST = 1200, 3
_INK, _SOFT, _LINE, _BLUE, _AMBER, _PALE = "#1b2333", "#5b6475", "#c9cfda", "#23539b", "#b45309", "#eef3fa"
_STEPS = {"high": 4, "moderate": 3, "low": 2, "very low": 1}


def _wrap(text: str, size: float, width: float, most: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and text_width(f"{lines[-1]} {word}", size) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    if len(lines) > most:
        lines = [*lines[: most - 1], lines[most - 1].rstrip(" ,;") + "\u2026"]
    return [line if text_width(line, size) <= width else line[: max(1, int(len(line) * width / text_width(line, size)) - 1)] + "\u2026" for line in lines]


def _main_first(results: list[MetaAnalysisResult], outcome: str) -> list[MetaAnalysisResult]:
    """The outcome of the question, then the results with the most studies."""
    def fits(r: MetaAnalysisResult) -> bool:
        name, wanted = r.config.outcome_name.strip().lower(), outcome.lower()
        return bool(name) and (name in wanted or any(w.strip() and w.strip() in name for w in wanted.split(",")))

    return sorted(results, key=lambda r: (not fits(r), -r.k_included, r.config.outcome_name.lower()))


def render(db: Database, pid: str) -> str:
    project, results = require_project(db, pid), chosen(db, pid)
    if not results:
        raise NotFound("There is no saved analysis yet.")
    old, grades, baselines = dependencies.outdated(db, pid, results), list_grades(db, pid), summary.chosen_baselines(db, pid)
    shown, counts = _main_first(results, project.pico.outcome)[:_MOST], compute_prisma_counts(db, pid)
    body: list[str] = []

    def text(x: float, y: float, words: str, size: float = 16, fill: str = _INK, bold: bool = False, anchor: str = "start") -> None:
        body.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:g}" fill="{fill}" text-anchor="{anchor}"{" font-weight=" + chr(34) + "bold" + chr(34) if bold else ""}>{_esc(words)}</text>')

    y = 30.0
    for line in _wrap(project.title, 30, 1120, 2):
        y += 32
        text(40, y, line, 30, bold=True)
    y += 8
    for line in _wrap(project.research_question or "", 18, 1120, 2):
        y += 24
        text(40, y, line, 18, _BLUE)
    y += 26

    first = shown[0]
    people = participants(first)
    tiles = [(f"{counts.identified_total:,}", "papers found")] if counts.identified_total else []
    included = counts.included_final or first.k_included
    tiles.append((f"{included:,}", "study included" if included == 1 else "studies included"))
    if people:
        tiles.append((f"{people:,}", f"people: {first.config.outcome_name}"))
    width = (1120 - 20 * (len(tiles) - 1)) / len(tiles)
    for i, (number, about) in enumerate(tiles):
        x = 40 + i * (width + 20)
        body.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="96" rx="12" fill="{_PALE}"/>')
        text(x + width / 2, y + 48, number, 36, _BLUE, True, "middle")
        text(x + width / 2, y + 78, _wrap(about, 17, width - 20, 1)[0], 17, _SOFT, anchor="middle")
    y += 96 + 30

    for r in shown:
        y = _result(r, y, text, body, grades, old)
    made = summary.absolute_view(first, baselines.get(first.analysis_id))
    if made and made["words"]:
        y = _people(made["words"], first, project, y, text, body)
    if len(results) > len(shown):
        text(40, y + 6, f"The review has {len(results) - len(shown)} more {'result' if len(results) - len(shown) == 1 else 'results'}.", 17, _SOFT)
        y += 28
    text(40, y + 8, "CI: confidence interval, the range that fits the data. Certainty is rated with GRADE. All numbers are from the saved analyses.", 17, _SOFT)
    height = y + 34
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height:.0f}" viewBox="0 0 {WIDTH} {height:.0f}" font-family="DejaVu Sans, Arial, sans-serif">'
        f'<rect width="{WIDTH}" height="{height:.0f}" fill="#ffffff"/>{"".join(body)}</svg>'
    )


def _result(r: MetaAnalysisResult, y: float, text: Any, body: list[str], grades: dict[str, Any], old: dict[str, list[str]]) -> float:
    measure = r.config.effect_measure
    pooled = r.pooled_fixed if r.config.estimator == Estimator.FE else r.pooled_random
    null = None if measure in SINGLE_ARM_MEASURES else 1.0 if pooled.on_log_scale else 0.0
    est, low, high = pooled.display_estimate, pooled.display_ci_lower, pooled.display_ci_upper
    body.append(f'<line x1="40" y1="{y:.1f}" x2="1160" y2="{y:.1f}" stroke="{_LINE}"/>')
    name = _wrap(r.config.outcome_name, 20, 430, 1)[0]
    text(40, y + 36, name, 20, bold=True)
    text(40, y + 62, f"{summary.NAMES.get(measure.value, measure.value)} {format_effect(measure, est)}", 17)
    text(40, y + 86, f"95% CI {format_effect(measure, low)} to {format_effect(measure, high)}, {r.k_included} {'study' if r.k_included == 1 else 'studies'}", 17, _SOFT)
    # The same line as in a forest plot, with only the pooled result
    log = null == 1.0
    left, right = _limits([low, high, est], log, null)
    if null is not None:  # as far on both sides of no difference
        reach = max(null / left, right / null) if log else max(null - left, right - null)
        left, right = (null / reach, null * reach) if log else (null - reach, null + reach)
    scale = (lambda v: math.log(max(v, 1e-12))) if log else (lambda v: v)
    at = lambda v: 500 + 340 * (scale(min(max(v, left), right)) - scale(left)) / (scale(right) - scale(left))  # noqa: E731
    body.append(f'<line x1="500" y1="{y + 52:.1f}" x2="840" y2="{y + 52:.1f}" stroke="{_LINE}" stroke-width="2"/>')
    if null is not None:
        body.append(f'<line x1="{at(null):.1f}" y1="{y + 26:.1f}" x2="{at(null):.1f}" y2="{y + 72:.1f}" stroke="{_SOFT}" stroke-width="1.5" stroke-dasharray="4 3"/>')
        text(at(null), y + 92, "no difference", 17, _SOFT, anchor="middle")
    body.append(f'<line x1="{at(low):.1f}" y1="{y + 52:.1f}" x2="{at(high):.1f}" y2="{y + 52:.1f}" stroke="{_AMBER}" stroke-width="6" stroke-linecap="round"/><circle cx="{at(est):.1f}" cy="{y + 52:.1f}" r="9" fill="{_AMBER}"/>')
    grade = grades.get(r.analysis_id)
    steps = _STEPS.get(grade.certainty.lower(), 0) if grade else 0
    for i in range(4):
        body.append(f'<circle cx="{912 + i * 26}" cy="{y + 32:.1f}" r="9" fill="{_BLUE if i < steps else "#ffffff"}" stroke="{_BLUE if steps else _LINE}" stroke-width="2"/>')
    text(903, y + 66, f"{grade.certainty.capitalize()} certainty" if grade else "Certainty not rated", 17, bold=bool(grade), fill=_INK if grade else _SOFT)
    if old.get(r.analysis_id):
        text(903, y + 90, "OUT OF DATE: run it again", 17, _AMBER, True)
    return y + 112


def _people(words: dict[str, str], r: MetaAnalysisResult, project: Any, y: float, text: Any, body: list[str]) -> float:
    """Two groups of 100 people, with those who have the outcome."""
    body.append(f'<line x1="40" y1="{y:.1f}" x2="1160" y2="{y:.1f}" stroke="{_LINE}"/>')
    text(40, y + 34, _wrap(f"{r.config.outcome_name}, in 100 people", 18, 1100, 1)[0], 18, bold=True)
    sides = ((words["without"], project.pico.comparison or "Without the intervention"), (words["with_it"], project.pico.intervention or "With the intervention"))
    for n, (share, name) in enumerate(sides):
        x = 40 + n * 570
        hit = round(float(share.split()[0].replace(",", "")) / 10)
        for i in range(100):
            body.append(f'<circle cx="{x + 10 + i % 25 * 20}" cy="{y + 62 + i // 25 * 20:.1f}" r="7" fill="{_AMBER if i < hit else "#d9dee8"}"/>')
        text(x, y + 158, _wrap(name, 17, 520, 1)[0], 17, bold=True)
        text(x, y + 180, f"about {hit} of 100. For each 1,000 people: {share}", 17, _SOFT)
    return y + 208


def get_file(db: Database, request: Request, body: Any) -> Response:
    return Response(render(db, request.path_params["pid"]), media_type="image/svg+xml", headers={"Content-Disposition": 'inline; filename="visual-summary.svg"'})
