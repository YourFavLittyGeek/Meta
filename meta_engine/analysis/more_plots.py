"""Baujat, Galbraith and L'Abbé plots, and the funnel plot with the studies that trim-and-fill adds. The points equal metafor's baujat(), radial() and labbe()."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from meta_engine.analysis.engine import _fill, _pool_effects
from meta_engine.analysis.models import EffectMeasure, Estimator, OutcomeType, MetaAnalysisResult, ModelType
from meta_engine.analysis.plots import _esc, _frame, _shown, measure_label

_BOX = (75, 62, 645, 366)
_AT = (0.0, 0.25, 0.5, 0.75, 1.0)


def _chosen(result: MetaAnalysisResult) -> tuple[ModelType, Estimator, float, float]:
    """The model of the analysis, its pooled value and the variance between studies. The GLMM weighs with its approximation, like the forest plot."""
    fixed = result.config.estimator == Estimator.FE
    pooled = result.pooled_fixed if fixed else result.pooled_random
    return ModelType.FIXED if fixed else ModelType.RANDOM, pooled.estimator, pooled.estimate, 0.0 if fixed else pooled.heterogeneity.tau2


def why_not(kind: str, result: MetaAnalysisResult) -> str:
    """Why this plot does not fit the analysis, or nothing. Drawing it to find out would be slow."""
    if kind == "labbe":
        return "" if result.config.effect_measure in (EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.RD) and result.config.outcome_type == OutcomeType.BINARY else "This plot needs the events of two groups."
    if result.k_included < 3:
        return "This needs at least 3 studies."
    other = result.config.estimator == Estimator.FE and result.config.fixed_method != Estimator.FE or result.config.estimator == Estimator.GLMM
    return "This plot is made for results that are pooled by the inverse of their variance." if other and kind == "baujat" else ""


def baujat_points(result: MetaAnalysisResult) -> list[tuple[str, float, float]]:
    """For each study: its share of Q, and how far the pooled value moves without it, in units of its variance (Baujat 2002)."""
    if problem := why_not("baujat", result):
        raise ValueError(problem)
    studies, fixed = result.included_studies, result.config.estimator == Estimator.FE
    model, estimator, mu, tau2 = _chosen(result)
    how = (result.pooled_fixed if fixed else result.pooled_random).ci_method
    out = []
    for i, s in enumerate(studies):
        left, _ = _pool_effects([x for j, x in enumerate(studies) if j != i], model=model, estimator=estimator, alpha=result.config.alpha, ci_method=how)
        out.append((s.label, (s.estimate - mu) ** 2 / (s.variance + tau2), (left.estimate - mu) ** 2 / left.se**2))
    return out


def radial_points(result: MetaAnalysisResult) -> list[tuple[str, float, float]]:
    """For each study: its precision, and its result in units of its standard error (Galbraith 1988)."""
    _, _, _, tau2 = _chosen(result)
    return [(s.label, 1 / math.sqrt(s.variance + tau2), s.estimate / math.sqrt(s.variance + tau2)) for s in result.included_studies]


def _round(low: float, high: float) -> list[float]:
    gap = 10 ** math.floor(math.log10((high - low) / 4))
    gap = next(m * gap for m in (1, 2, 5, 10) if m * gap >= (high - low) / 6)
    return [n * gap for n in range(math.ceil(low / gap - 1e-9), math.floor(high / gap + 1e-9) + 1)]


def _axes(xs: tuple[float, float], ys: tuple[float, float], x_name: str, y_name: str, show: Callable[[float], str]) -> tuple[Callable[[float], float], Callable[[float], float], list[str]]:
    x0, y0, w, h = _BOX
    sx, sy = lambda v: x0 + (v - xs[0]) / (xs[1] - xs[0]) * w, lambda v: y0 + (ys[1] - v) / (ys[1] - ys[0]) * h  # noqa: E731
    parts = [f'<text x="{sx(t):.1f}" y="{y0 + h + 18}" text-anchor="middle" font-size="10" fill="#374151">{show(t)}</text>' for t in _round(*xs)]
    parts += [f'<text x="{x0 - 8}" y="{sy(t) + 3:.1f}" text-anchor="end" font-size="10" fill="#374151">{show(t)}</text>' for t in _round(*ys)]
    parts.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 40}" text-anchor="middle" font-size="12" fill="#111827">{_esc(x_name)}</text>')
    parts.append(f'<text transform="translate(22, {y0 + h / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#111827">{_esc(y_name)}</text>')
    return sx, sy, parts


def _labels(points: list[tuple[str, float, float, float]]) -> list[str]:
    """Names beside the points. One that would cover another is left out, and stays as a tooltip."""
    x0, y0, w, _ = _BOX
    taken: list[tuple[float, float, float]] = []
    out = []
    for name, x, y, r in points:
        name = name if len(name) <= 28 else name[:27] + "…"
        size, right = len(name) * 5.6, x + r + 4 + len(name) * 5.6 < x0 + w
        left = x + r + 4 if right else x - r - 4 - size
        if any(abs(y - b) < 12 and left < c and a < left + size for a, b, c in taken):
            continue
        taken.append((left, y, left + size))
        out.append(f'<text x="{x + r + 4 if right else x - r - 4:.1f}" y="{y + 3.5:.1f}" text-anchor="{"start" if right else "end"}" font-size="10" fill="#374151">{_esc(name)}</text>')
    return out


def _dot(x: float, y: float, name: str, r: float = 4.5, look: str = 'fill="#1e40af" stroke="#ffffff"') -> str:
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" {look}><title>{_esc(name)}</title></circle>'


def _title(kind: str, result: MetaAnalysisResult) -> str:
    return f"{kind}: {result.config.outcome_name} ({measure_label(result.config.effect_measure)})"


def render_baujat_svg(result: MetaAnalysisResult) -> str:
    points = baujat_points(result)
    most_x, most_y = max(p[1] for p in points) * 1.12 or 1.0, max(p[2] for p in points) * 1.12 or 1.0
    sx, sy, axes = _axes((0, most_x), (0, most_y), "Share of the differences between studies (Q)", "Influence on the pooled result", lambda v: f"{v:g}")
    placed = [(name, sx(x), sy(y), 4.5) for name, x, y in points]
    # The names of the studies that matter come first, so that they are the ones that find room
    named = sorted(placed, key=lambda p: -math.hypot(p[1] - _BOX[0], _BOX[1] + _BOX[3] - p[2]))
    return "\n".join([
        *_frame(760, 480, _title("Baujat plot", result), "Studies at the top right cause most of the differences, and change the result most", _BOX),
        *axes, *(_dot(x, y, name) for name, x, y, _ in placed), *_labels(named), "</svg>",
    ])


def render_radial_svg(result: MetaAnalysisResult) -> str:
    points = radial_points(result)
    _, _, mu, _ = _chosen(result)
    right = max(p[1] for p in points) * 1.1
    # The band of the line is part of the picture, and so is 0, where the line starts
    ys = [p[2] for p in points] + [mu * right + 1.96, mu * right - 1.96, 1.96, -1.96]
    room = (max(ys) - min(ys)) * 0.05
    sx, sy, axes = _axes((0, right), (min(ys) - room, max(ys) + room), "Precision (1 / standard error)", "Result / standard error", lambda v: f"{v:g}")
    band = " ".join(f"{sx(x):.1f},{sy(mu * x + z):.1f}" for x, z in ((0, 1.96), (right, 1.96), (right, -1.96), (0, -1.96)))
    placed = [(name, sx(x), sy(y), 4.5) for name, x, y in points]
    outside = [p for p, (_, x, y) in zip(placed, points) if abs(y - mu * x) > 1.96]
    return "\n".join([
        *_frame(760, 480, _title("Galbraith plot", result), f"The line is the pooled result, {_shown(result, mu)}. By chance alone, 95 of 100 studies lie in the band. Those outside are named", _BOX),
        f'<polygon points="{band}" fill="#dbeafe"/>', f'<line x1="{sx(0):.1f}" y1="{sy(0):.1f}" x2="{sx(right):.1f}" y2="{sy(mu * right):.1f}" stroke="#1d4ed8" stroke-width="2"/>',
        *axes, *(_dot(x, y, name) for name, x, y, _ in placed), *_labels(outside), "</svg>",
    ])


def labbe_curve(measure: EffectMeasure, mu: float, control: float) -> float:
    """The risk with treatment that the pooled result gives for a risk without it."""
    if measure == EffectMeasure.OR:
        odds = math.exp(mu) * control / (1 - control) if control < 1 else math.inf
        return odds / (1 + odds) if math.isfinite(odds) else 1.0
    return control * math.exp(mu) if measure == EffectMeasure.RR else control + mu


def render_labbe_svg(result: MetaAnalysisResult) -> str:
    measure = result.config.effect_measure
    if problem := why_not("labbe", result):
        raise ValueError(problem)
    _, _, mu, _ = _chosen(result)
    raw = [(s.label, s.raw_inputs["events_ctrl"] / s.raw_inputs["total_ctrl"], s.raw_inputs["events_treat"] / s.raw_inputs["total_treat"], 1 / s.variance) for s in result.included_studies]
    most = min(1.0, max(max(x, y) for _, x, y, _ in raw) * 1.12 or 1.0)
    percent = lambda v: f"{v * 100:g}%"  # noqa: E731
    sx, sy, axes = _axes((0, most), (0, most), "Risk in the control group", "Risk with treatment", percent)
    curve = [(x, labbe_curve(measure, mu, x)) for x in np.linspace(0, most, 80)]
    path = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in curve if 0 <= y <= most)
    heavy = max(w for *_, w in raw)
    placed = [(name, sx(x), sy(y), 4 + 11 * math.sqrt(w / heavy)) for name, x, y, w in raw]
    return "\n".join([
        *_frame(760, 480, _title("L'Abbé plot", result), f"Dashed: the same risk in both groups. Blue line: the pooled result, {_shown(result, mu)}. Larger circles weigh more", _BOX),
        f'<line x1="{sx(0):.1f}" y1="{sy(0):.1f}" x2="{sx(most):.1f}" y2="{sy(most):.1f}" stroke="#6b7280" stroke-dasharray="5,3"/>', f'<polyline points="{path}" fill="none" stroke="#1d4ed8" stroke-width="2"/>',
        *axes, *(_dot(x, y, name, r, 'fill="#1e40af" fill-opacity="0.35" stroke="#1e40af"') for name, x, y, r in placed), *_labels(placed), "</svg>",
    ])


def render_filled_funnel_svg(result: MetaAnalysisResult) -> str:
    """The funnel plot around the value after trim-and-fill. The added studies are empty circles: nobody has seen them."""
    bias = result.publication_bias
    fixed = result.config.estimator == Estimator.FE  # the model of the result, as the numbers beside it
    pooled = result.pooled_fixed if fixed else result.pooled_random
    if not bias.trim_and_fill_k0 or not bias.trim_and_fill_side:
        raise ValueError("Trim-and-fill found no missing studies.")
    if fixed:  # filled studies have no counts, so they are pooled by inverse variance
        _, _, filled = _fill(result.included_studies, Estimator.FE)
        after, _ = _pool_effects(filled, model=ModelType.FIXED, estimator=Estimator.FE, alpha=result.config.alpha)
    else:
        _, _, filled = _fill(result.included_studies, pooled.estimator)
        after, _ = _pool_effects(filled, model=ModelType.RANDOM, estimator=pooled.estimator, alpha=result.config.alpha, ci_method=pooled.ci_method)
    x0, y0, w, h = _BOX
    most = max(s.se for s in filled) * 1.12
    reach = max(1.96 * most, *(abs(s.estimate - after.estimate) for s in filled)) * 1.12
    sx, sy = lambda v: x0 + (v - after.estimate + reach) / (2 * reach) * w, lambda se: y0 + se / most * h  # noqa: E731
    middle, before = sx(after.estimate), sx(pooled.estimate)
    parts = _frame(760, 480, _title("Trim-and-fill", result), f"Filled circles: {len(result.included_studies)} studies. Empty circles: {bias.trim_and_fill_k0} that seem to be missing. They are a calculation, not real studies", _BOX)
    parts.append(f'<polygon points="{middle:.1f},{y0} {sx(after.estimate - 1.96 * most):.1f},{y0 + h} {sx(after.estimate + 1.96 * most):.1f},{y0 + h}" fill="#eff6ff" stroke="#93c5fd"/>')
    parts.append(f'<line x1="{middle:.1f}" y1="{y0}" x2="{middle:.1f}" y2="{y0 + h}" stroke="#1d4ed8" stroke-width="1.6"/><line x1="{before:.1f}" y1="{y0}" x2="{before:.1f}" y2="{y0 + h}" stroke="#6b7280" stroke-dasharray="5,3"/>')
    for s in filled:
        added = s.study_id.startswith("filled_")
        parts.append(_dot(sx(s.estimate), sy(s.se), "Added by trim-and-fill" if added else s.label, look='fill="#ffffff" stroke="#b91c1c" stroke-width="1.5"' if added else 'fill="#1e40af" stroke="#ffffff"'))
    for f in _AT:
        parts.append(f'<text x="{x0 + f * w:.1f}" y="{y0 + h + 18}" text-anchor="middle" font-size="10" fill="#374151">{_shown(result, after.estimate + (2 * f - 1) * reach)}</text>')
        parts.append(f'<text x="{x0 - 8}" y="{y0 + f * h + 3:.1f}" text-anchor="end" font-size="10" fill="#374151">{f * most:.2f}</text>')
    parts.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 40}" text-anchor="middle" font-size="12" fill="#111827">{_esc(measure_label(result.config.effect_measure))}. Blue line: with the added studies. Dashed: without them</text>')
    parts.append(f'<text transform="translate(22, {y0 + h / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#111827">Standard error</text>')
    return "\n".join([*parts, "</svg>"])
