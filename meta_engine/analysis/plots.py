"""Deterministic, pure-Python SVG generators for publication-quality forest and funnel plots."""

from __future__ import annotations

import html
import math

from meta_engine.analysis.models import EffectMeasure, Estimator, MetaAnalysisResult
from meta_engine.analysis.single_arm import PROPORTION_MEASURES, SINGLE_ARM_MEASURES, expit

_MEASURE_LABELS = {
    EffectMeasure.PLOGIT: "Proportion",
    EffectMeasure.PFT: "Proportion",
    EffectMeasure.MEAN: "Mean",
    EffectMeasure.IR: "Rate per 1,000 person-years",
    EffectMeasure.IRR: "Rate ratio",
    EffectMeasure.ZCOR: "Correlation",
}


def measure_label(measure: EffectMeasure) -> str:
    return _MEASURE_LABELS.get(measure, measure.value)


def format_effect(measure: EffectMeasure, value: float) -> str:
    if measure in PROPORTION_MEASURES:
        return f"{value * 100:.1f}%"
    # A rare event has a small rate: always two digits that say something
    digits = min(8, 1 - math.floor(math.log10(value))) if measure == EffectMeasure.IR and 0 < value < 0.1 else 2
    return f"{value:.{digits}f}"


def _format_ci(measure: EffectMeasure, est: float, lower: float, upper: float) -> str:
    return f"{format_effect(measure, est)} [{format_effect(measure, lower)}, {format_effect(measure, upper)}]"


def _esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def _wrap_text(text: str, max_chars: int) -> list[str]:
    words = str(text).split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _trunc_ellipsis(text: str, max_chars: int) -> str:
    s = str(text).strip()
    if len(s) <= max_chars:
        return s
    cut = s[: max_chars - 3].rsplit(" ", 1)[0]
    return (cut or s[: max_chars - 3]) + "..."


_ROB_COLOURS = (
    (("low", "yes", "no concerns", "high confidence"), "#1b7f4b"),
    (("some concerns", "moderate", "partial yes", "moderate confidence"), "#d9a400"),
    (("high", "serious", "at risk", "serious concerns", "low confidence"), "#c0392b"),
    (("critical", "very high", "critically low confidence"), "#7b1e14"),
)


def _rob_colour(judgement: str) -> str:
    """The colour of an overall judgement of risk of bias, as in the traffic-light figure"""
    said = judgement.strip().lower()
    for names, colour in _ROB_COLOURS:
        if said in names:
            return colour
    return "#7f8c8d"


def render_forest_plot_svg(
    result: MetaAnalysisResult,
    *,
    use_random: bool | None = None,
    title: str | None = None,
) -> str:
    """Render a deterministic SVG forest plot with study squares, CIs, weights, and pooled diamond."""
    use_random = result.config.estimator != Estimator.FE if use_random is None else use_random  # the model of the analysis
    pooled = result.pooled_random if use_random else result.pooled_fixed
    studies = result.included_studies
    on_log = pooled.on_log_scale
    measure = result.config.effect_measure
    is_prop = measure in PROPORTION_MEASURES
    has_null = measure not in SINGLE_ARM_MEASURES
    null_val = 0.0  # log(1)=0 on log scale, 0 on linear scale

    def on_axis(display: float) -> float:
        """Map a displayed value onto the plotted axis (log for ratios, linear otherwise)."""
        return math.log(display) if on_log else display

    # Axis bounds include all CIs, the prediction interval, and the null line where one exists
    all_vals = [null_val] if has_null else []
    all_vals += [on_axis(pooled.display_ci_lower), on_axis(pooled.display_ci_upper)]
    has_pi = pooled.display_pi_lower is not None and pooled.display_pi_upper is not None
    if has_pi:
        all_vals += [on_axis(pooled.display_pi_lower), on_axis(pooled.display_pi_upper)]  # type: ignore[arg-type]
    for s in studies:
        all_vals.extend([on_axis(s.display_ci_lower), on_axis(s.display_ci_upper)])
    x_min = min(all_vals)
    x_max = max(all_vals)
    span = x_max - x_min
    if span <= 0.0:
        span = 1.0
    pad = span * 0.12
    x_min -= pad
    x_max += pad
    if is_prop:
        x_min, x_max = max(0.0, x_min), min(1.0, x_max)
    elif measure == EffectMeasure.ZCOR:
        x_min, x_max = max(-1.0, x_min), min(1.0, x_max)

    # Layout dimensions. Studies with a judgement of risk of bias get a coloured dot beside them, as in Cochrane reviews
    has_rob = any(s.risk_of_bias for s in studies)
    width = 1010 if has_rob else 960
    weight_x = 880
    rob_x = 975
    left_label_w = 270
    plot_x = left_label_w
    plot_w = 390
    right_col_x = plot_x + plot_w + 20
    row_h = 28
    header_h = 74
    footer_h = 92
    n_rows = len(studies)
    n_summary = 2 if has_pi else 1
    height = header_h + (n_rows + n_summary) * row_h + footer_h

    def sx(val: float) -> float:
        return plot_x + (val - x_min) / (x_max - x_min) * plot_w

    plot_title = title or f"Forest Plot — {result.config.outcome_name} ({measure_label(measure)})"
    model_lbl = f"{pooled.model.value.title()}-effect ({pooled.estimator.value}{', Hartung-Knapp' if pooled.ci_method.value == 'hksj' else ''})"
    axis_lbl = f"{_MEASURE_LABELS.get(measure, measure.value)} (log scale)" if on_log else measure_label(measure)
    subtitle = f"{model_lbl} | k = {pooled.k_studies}"
    if has_null and result.config.direction_description:
        subtitle += f" | {_trunc_ellipsis(result.config.direction_description, 95)}"

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="DejaVu Sans, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="20" y="28" font-size="15" font-weight="bold" fill="#111827">{_esc(plot_title)}</text>',
        f'<text x="20" y="48" font-size="11" fill="#4b5563">{_esc(subtitle)}</text>',
        # Column headers
        f'<text x="20" y="{header_h - 8}" font-size="11" font-weight="bold" fill="#1f2937">Study</text>',
        f'<text x="{right_col_x}" y="{header_h - 8}" font-size="11" font-weight="bold" fill="#1f2937">{_esc("Rate" if measure == EffectMeasure.IR else measure_label(measure))} [95% CI]</text>',
        f'<text x="{weight_x}" y="{header_h - 8}" font-size="11" font-weight="bold" fill="#1f2937">Weight</text>',
        f'<line x1="20" y1="{header_h - 2}" x2="{width - 20}" y2="{header_h - 2}" stroke="#d1d5db" stroke-width="1"/>',
    ]
    if has_rob:
        parts.append(f'<text x="{rob_x}" y="{header_h - 8}" text-anchor="middle" font-size="11" font-weight="bold" fill="#1f2937">Bias</text>')

    # Null reference line
    null_x = sx(null_val)
    pooled_y = header_h + n_rows * row_h + row_h / 2.0
    parts += [f'<rect x="16" y="{header_h + i * row_h}" width="{width - 32}" height="{row_h}" fill="#f9fafb"/>' for i in range(1, len(studies), 2)]  # below the line
    if has_null:
        parts.append(
            f'<line x1="{null_x:.1f}" y1="{header_h}" x2="{null_x:.1f}" y2="{pooled_y + 18:.1f}" '
            f'stroke="#6b7280" stroke-width="1" stroke-dasharray="4,3"/>'
        )

    # Individual study rows
    weights = [s.weight_random if use_random else s.weight_fixed for s in studies]
    max_w = max(weights) if weights else 1.0
    for idx, (s, w_pct) in enumerate(zip(studies, weights)):
        cy = header_h + idx * row_h + row_h / 2.0
        x1 = sx(on_axis(s.display_ci_lower))
        x2 = sx(on_axis(s.display_ci_upper))
        xm = sx(on_axis(s.display_estimate))
        box = max(2.5, 14.0 * math.sqrt(max(0.0, w_pct) / max(max_w, 1e-9)))  # the area follows the weight
        lbl = s.label if len(s.label) <= 34 else s.label[:31] + "..."
        ci_txt = _format_ci(measure, s.display_estimate, s.display_ci_lower, s.display_ci_upper)
        parts.append(f'<text x="20" y="{cy + 4:.1f}" font-size="11" fill="#111827">{_esc(lbl)}</text>')
        parts.append(f'<line x1="{x1:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{cy:.1f}" stroke="#1e40af" stroke-width="1.6"/>')
        parts.append(
            f'<rect x="{xm - box / 2:.1f}" y="{cy - box / 2:.1f}" width="{box:.1f}" height="{box:.1f}" fill="#1d4ed8"/>'
        )
        parts.append(f'<text x="{right_col_x}" y="{cy + 4:.1f}" font-size="11" fill="#111827">{_esc(ci_txt)}</text>')
        parts.append(f'<text x="{weight_x}" y="{cy + 4:.1f}" font-size="11" fill="#374151">{w_pct:.1f}%</text>')
        if s.risk_of_bias:
            colour = _rob_colour(s.risk_of_bias)
            parts.append(f'<g><title>Risk of bias: {_esc(s.risk_of_bias)}</title><circle cx="{rob_x}" cy="{cy:.1f}" r="7" fill="{colour}"/></g>')

    # Pooled diamond
    px_l = sx(on_axis(pooled.display_ci_lower))
    px_r = sx(on_axis(pooled.display_ci_upper))
    px_m = sx(on_axis(pooled.display_estimate))
    dh = 8.0
    parts.append(
        f'<line x1="20" y1="{header_h + n_rows * row_h}" x2="{width - 20}" y2="{header_h + n_rows * row_h}" stroke="#d1d5db" stroke-width="1"/>'
    )
    parts.append(
        f'<polygon points="{px_l:.1f},{pooled_y:.1f} {px_m:.1f},{pooled_y - dh:.1f} {px_r:.1f},{pooled_y:.1f} {px_m:.1f},{pooled_y + dh:.1f}" '
        f'fill="#b91c1c" stroke="#7f1d1d" stroke-width="1"/>'
    )
    pool_txt = _format_ci(measure, pooled.display_estimate, pooled.display_ci_lower, pooled.display_ci_upper)
    parts.append(f'<text x="20" y="{pooled_y + 4:.1f}" font-size="11" font-weight="bold" fill="#7f1d1d">Pooled ({_esc(pooled.estimator.value)})</text>')
    parts.append(f'<text x="{right_col_x}" y="{pooled_y + 4:.1f}" font-size="11" font-weight="bold" fill="#7f1d1d">{_esc(pool_txt)}</text>')
    parts.append(f'<text x="{weight_x}" y="{pooled_y + 4:.1f}" font-size="11" font-weight="bold" fill="#7f1d1d">100.0%</text>')

    if has_pi:
        pi_y = pooled_y + row_h
        pi_l, pi_u = pooled.display_pi_lower, pooled.display_pi_upper
        pi_txt = f"[{format_effect(measure, pi_l)}, {format_effect(measure, pi_u)}]"  # type: ignore[arg-type]
        parts.append(f'<text x="20" y="{pi_y + 4:.1f}" font-size="11" fill="#7f1d1d">95% prediction interval</text>')
        parts.append(
            f'<line x1="{sx(on_axis(pi_l)):.1f}" y1="{pi_y:.1f}" x2="{sx(on_axis(pi_u)):.1f}" y2="{pi_y:.1f}" '  # type: ignore[arg-type]
            f'stroke="#b91c1c" stroke-width="3"/>'
        )
        parts.append(f'<text x="{right_col_x}" y="{pi_y + 4:.1f}" font-size="11" fill="#7f1d1d">{_esc(pi_txt)}</text>')

    # X-axis & ticks
    axis_y = header_h + (n_rows + n_summary) * row_h + 14
    parts.append(f'<line x1="{plot_x}" y1="{axis_y}" x2="{plot_x + plot_w}" y2="{axis_y}" stroke="#374151" stroke-width="1"/>')
    from meta_engine.analysis.forest_table import _ticks  # round numbers, and 1 on a ratio

    for shown in _ticks(math.exp(x_min), math.exp(x_max), True) if on_log else _ticks(x_min, x_max, False):
        tv = on_axis(shown)
        if not x_min - 1e-9 <= tv <= x_max + 1e-9:
            continue
        tx = sx(tv)
        tick = format_effect(measure, shown)
        parts.append(f'<line x1="{tx:.1f}" y1="{axis_y}" x2="{tx:.1f}" y2="{axis_y + 5}" stroke="#374151" stroke-width="1"/>')
        parts.append(f'<text x="{tx:.1f}" y="{axis_y + 18}" text-anchor="middle" font-size="10" fill="#374151">{tick}</text>')
    parts.append(f'<text x="{plot_x + plot_w / 2:.1f}" y="{axis_y + 34}" text-anchor="middle" font-size="11" fill="#111827">{_esc(axis_lbl)}</text>')

    # Heterogeneity footer
    het = pooled.heterogeneity
    het_line = (
        f"Heterogeneity: Q = {het.q:.2f} (df = {het.q_df}, p = {het.q_pvalue:.4f}) | "
        f"tau² = {het.tau2:.4f} | I² = {het.i2:.1f}% | H² = {het.h2:.2f}"
    )
    if pooled.z_value is not None and pooled.p_value is not None:
        het_line += f" | Test for overall effect: {'t' if pooled.ci_method.value == 'hksj' else 'z'} = {pooled.z_value:.2f}, p = {pooled.p_value:.4g}"
    parts.append(f'<text x="20" y="{height - 16}" font-size="10.5" fill="#374151">{_esc(het_line)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def render_funnel_plot_svg(
    result: MetaAnalysisResult,
    *,
    use_random: bool | None = None,
    title: str | None = None,
) -> str:
    """Render a deterministic SVG funnel plot (inverted SE axis vs effect estimate)."""
    use_random = result.config.estimator != Estimator.FE if use_random is None else use_random  # the model of the analysis
    pooled = result.pooled_random if use_random else result.pooled_fixed
    studies = result.included_studies
    on_log = pooled.on_log_scale
    measure = result.config.effect_measure

    width = 760
    height = 500
    pad_l, pad_r, pad_t, pad_b = 75, 40, 62, 82
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    max_se = max([s.se for s in studies] + [0.1]) * 1.15
    x_center = pooled.estimate
    half_span = max(
        1.96 * max_se * 1.1,
        max(abs(s.estimate - x_center) for s in studies) * 1.25,
        0.5,
    )
    x_min = x_center - half_span
    x_max = x_center + half_span

    def sx(val: float) -> float:
        return pad_l + (val - x_min) / (x_max - x_min) * plot_w

    def sy(se_val: float) -> float:
        # Inverted SE axis: 0 at top, max_se at bottom
        return pad_t + (se_val / max_se) * plot_h

    plot_title = title or f"Funnel Plot — {result.config.outcome_name} ({measure_label(measure)})"
    axis_lbl = {
        EffectMeasure.PLOGIT: "Proportion (logit scale)",
        EffectMeasure.PFT: "Freeman-Tukey transformed proportion",
    }.get(measure, f"{measure.value} (log scale)" if on_log else measure_label(measure))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="DejaVu Sans, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="20" y="28" font-size="15" font-weight="bold" fill="#111827">{_esc(plot_title)}</text>',
        f'<text x="20" y="46" font-size="11" fill="#4b5563">k = {len(studies)} | Pseudo 95% CI region around pooled estimate ({format_effect(measure, pooled.display_estimate)})</text>',
        f'<rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{plot_h}" fill="#f9fafb" stroke="#d1d5db"/>',
    ]

    # Pseudo 95% CI triangle
    top_x = sx(x_center)
    bot_l = sx(x_center - 1.96 * max_se)
    bot_r = sx(x_center + 1.96 * max_se)
    parts.append(
        f'<polygon points="{top_x:.1f},{sy(0):.1f} {bot_l:.1f},{sy(max_se):.1f} {bot_r:.1f},{sy(max_se):.1f}" '
        f'fill="#eff6ff" stroke="#93c5fd" stroke-width="1" stroke-dasharray="4,3"/>'
    )
    parts.append(
        f'<line x1="{top_x:.1f}" y1="{pad_t}" x2="{top_x:.1f}" y2="{pad_t + plot_h}" stroke="#1d4ed8" stroke-width="1.4" stroke-dasharray="5,3"/>'
    )

    # Study points
    for s in studies:
        cx = sx(s.estimate)
        cy = sy(s.se)
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="#1e40af" stroke="#ffffff" stroke-width="1">'
            f'<title>{_esc(s.label)}: {format_effect(measure, s.display_estimate)}, SE={s.se:.3f}</title></circle>'
        )

    # Axes ticks
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tv = x_min + frac * (x_max - x_min)
        tx = sx(tv)
        tick = f"{math.exp(tv) if on_log else tv:.2f}"
        if measure == EffectMeasure.PLOGIT:
            tick = format_effect(measure, expit(tv))
        elif measure == EffectMeasure.ZCOR:
            tick = format_effect(measure, math.tanh(tv))
        parts.append(f'<text x="{tx:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" font-size="10" fill="#374151">{tick}</text>')
        sv = frac * max_se
        sy_pos = sy(sv)
        parts.append(f'<text x="{pad_l - 8}" y="{sy_pos + 3:.1f}" text-anchor="end" font-size="10" fill="#374151">{sv:.2f}</text>')

    parts.append(f'<text x="{pad_l + plot_w / 2:.1f}" y="{pad_t + plot_h + 36}" text-anchor="middle" font-size="11" fill="#111827">{_esc(axis_lbl)}</text>')
    parts.append(
        f'<text transform="translate(22, {pad_t + plot_h / 2:.1f}) rotate(-90)" text-anchor="middle" font-size="11" fill="#111827">Standard Error (inverted)</text>'
    )
    note_lines = _wrap_text(result.publication_bias.note, 118)[:2]
    for i_line, line_txt in enumerate(note_lines):
        parts.append(
            f'<text x="20" y="{height - 22 + i_line * 13}" font-size="9.5" fill="#4b5563">{_esc(line_txt)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def _shown(result: MetaAnalysisResult, value: float) -> str:
    """A value on the scale of the analysis, as a reader knows it."""
    measure = result.config.effect_measure
    if measure == EffectMeasure.PLOGIT:
        return format_effect(measure, expit(value))
    if measure == EffectMeasure.ZCOR:
        return format_effect(measure, math.tanh(value))
    return format_effect(measure, math.exp(value) if result.included_studies[0].on_log_scale else value)


def _frame(width: int, height: int, title: str, about: str, box: tuple[float, float, float, float]) -> list[str]:
    x, y, w, h = box
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="DejaVu Sans, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>', f'<text x="20" y="28" font-size="15" font-weight="bold" fill="#111827">{_esc(title)}</text>',
        f'<text x="20" y="46" font-size="11" fill="#4b5563">{_esc(about)}</text>', f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#9ca3af"/>',
    ]


def render_contour_funnel_svg(result: MetaAnalysisResult) -> str:
    """Funnel plot around the value of no difference, with the areas where a single study would be significant (Peters 2008)."""
    studies, width, height = result.included_studies, 760, 520
    x0, y0, w, h = 75, 62, 645, 366
    most = max([s.se for s in studies] + [1e-6]) * 1.12
    reach = max(max(abs(s.estimate) for s in studies) * 1.15, 2.576 * most * 1.12)
    sx, sy = lambda v: x0 + (v + reach) / (2 * reach) * w, lambda se: y0 + se / most * h  # noqa: E731
    parts = _frame(width, height, f"Contour funnel plot: {result.config.outcome_name} ({measure_label(result.config.effect_measure)})",
                   f"{len(studies)} studies. The centre is no difference, not the pooled result", (x0, y0, w, h))
    # From the outside in: each area covers the middle of the one before
    parts.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#f3f4f6"/>')
    for z, fill in ((2.5758, "#d1d5db"), (1.96, "#9ca3af"), (1.6449, "#ffffff")):
        parts.append(f'<polygon points="{sx(0):.1f},{y0} {sx(-z * most):.1f},{y0 + h} {sx(z * most):.1f},{y0 + h}" fill="{fill}"/>')
    parts.append(f'<line x1="{sx(0):.1f}" y1="{y0}" x2="{sx(0):.1f}" y2="{y0 + h}" stroke="#374151" stroke-dasharray="5,3"/>')
    for s in studies:
        parts.append(f'<circle cx="{sx(s.estimate):.1f}" cy="{sy(s.se):.1f}" r="4.5" fill="#1e40af" stroke="#ffffff"><title>{_esc(s.label)}</title></circle>')
    for f in (0.0, 0.25, 0.5, 0.75, 1.0):
        parts.append(f'<text x="{x0 + f * w:.1f}" y="{y0 + h + 18}" text-anchor="middle" font-size="10" fill="#374151">{_shown(result, (2 * f - 1) * reach)}</text>')
        parts.append(f'<text x="{x0 - 8}" y="{y0 + f * h + 3:.1f}" text-anchor="end" font-size="10" fill="#374151">{f * most:.2f}</text>')
    parts.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 36}" text-anchor="middle" font-size="11" fill="#111827">{_esc(measure_label(result.config.effect_measure))}</text>')
    parts.append(f'<text transform="translate(22, {y0 + h / 2}) rotate(-90)" text-anchor="middle" font-size="11" fill="#111827">Standard error</text>')
    for i, (fill, text) in enumerate((("#ffffff", "p above 0.10"), ("#9ca3af", "0.05 to 0.10"), ("#d1d5db", "0.01 to 0.05"), ("#f3f4f6", "p below 0.01"))):
        parts.append(f'<rect x="{x0 + i * 150}" y="{height - 34}" width="14" height="14" fill="{fill}" stroke="#6b7280"/><text x="{x0 + 20 + i * 150}" y="{height - 23}" font-size="11" fill="#111827">{text}</text>')
    return "\n".join([*parts, "</svg>"])


def render_bubble_plot_svg(result: MetaAnalysisResult, name: str, values: dict[str, float], line: list[list[float]], tau2: float = 0.0) -> str:
    """Meta-regression on one number: the studies, larger where they weigh more, and the line with its 95% interval."""
    studies = [s for s in result.included_studies if s.study_id in values]
    width, height, x0, y0, w, h = 760, 500, 85, 62, 635, 366
    xs = [values[s.study_id] for s in studies]
    ys = [s.estimate for s in studies] + [v for p in line for v in p[2:]]
    px, py = (max(xs) - min(xs)) * 0.06, (max(ys) - min(ys)) * 0.08 or 0.5
    left, right, low, high = min(xs) - px, max(xs) + px, min(ys) - py, max(ys) + py
    sx, sy = lambda v: x0 + (v - left) / (right - left) * w, lambda v: y0 + (high - v) / (high - low) * h  # noqa: E731
    parts = _frame(width, height, f"Meta-regression: {result.config.outcome_name}", f"{len(studies)} studies. Larger circles weigh more. The shaded area is the 95% confidence interval of the line", (x0, y0, w, h))
    area = [f"{sx(p[0]):.1f},{sy(p[3]):.1f}" for p in line] + [f"{sx(p[0]):.1f},{sy(p[2]):.1f}" for p in reversed(line)]
    parts.append(f'<polygon points="{" ".join(area)}" fill="#dbeafe"/><polyline points="{" ".join(f"{sx(p[0]):.1f},{sy(p[1]):.1f}" for p in line)}" fill="none" stroke="#1d4ed8" stroke-width="2"/>')
    # Round numbers on the axis: 1, 2 or 5 times a power of ten
    power = 10 ** math.floor(math.log10((right - left) / 4))
    gap = next(m * power for m in (1, 2, 5, 10) if m * power >= (right - left) / 6)
    for n in range(math.ceil(left / gap), math.floor(right / gap) + 1):
        parts.append(f'<text x="{sx(n * gap):.1f}" y="{y0 + h + 18}" text-anchor="middle" font-size="10" fill="#374151">{n * gap:.{max(0, -math.floor(math.log10(gap)))}f}</text>')
    # The weight in the model of the line, with the spread left between studies, as metafor's regplot()
    most = max(1 / (s.variance + tau2) for s in studies)
    for s in studies:
        parts.append(f'<circle cx="{sx(values[s.study_id]):.1f}" cy="{sy(s.estimate):.1f}" r="{max(2.5, 15 * math.sqrt(1 / (s.variance + tau2) / most)):.1f}" fill="#1e40af" fill-opacity="0.35" stroke="#1e40af"><title>{_esc(s.label)}</title></circle>')
    for f in (0.0, 0.25, 0.5, 0.75, 1.0):
        parts.append(f'<text x="{x0 - 8}" y="{y0 + h - f * h + 3:.1f}" text-anchor="end" font-size="10" fill="#374151">{_shown(result, low + f * (high - low))}</text>')
    parts.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 40}" text-anchor="middle" font-size="12" fill="#111827">{_esc(name)}</text>')
    parts.append(f'<text transform="translate(22, {y0 + h / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#111827">{_esc(measure_label(result.config.effect_measure))}</text>')
    return "\n".join([*parts, "</svg>"])
