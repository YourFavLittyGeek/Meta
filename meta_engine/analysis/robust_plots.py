"""Pictures of how firm a result is: leaving out one study at a time, other methods, the result by year, and the influence of each study."""

from __future__ import annotations

from collections.abc import Sequence

from meta_engine.analysis.further import Influence, Step
from meta_engine.analysis.model_plots import Row, _open, rows_svg
from meta_engine.analysis.models import EffectMeasure, Estimator, MetaAnalysisResult, PooledEstimate
from meta_engine.analysis.plots import _esc, format_effect, measure_label
from meta_engine.analysis.single_arm import SINGLE_ARM_MEASURES


def _main(result: MetaAnalysisResult) -> PooledEstimate:
    return result.pooled_fixed if result.config.estimator == Estimator.FE else result.pooled_random


def _log(result: MetaAnalysisResult) -> bool:
    measure = result.config.effect_measure
    return result.pooled_random.on_log_scale and measure not in SINGLE_ARM_MEASURES


def _show(measure: EffectMeasure):  # noqa: ANN202
    return lambda v: format_effect(measure, v)


def _pooled_row(result: MetaAnalysisResult, name: str = "All studies") -> Row:
    p = _main(result)
    return Row(name, p.display_estimate, p.display_ci_lower, p.display_ci_upper)


def _draw(result: MetaAnalysisResult, title: str, about: str, rows: Sequence[Row]) -> str:
    measure = result.config.effect_measure
    return rows_svg(title, about, rows, _log(result), _show(measure), measure_label(measure))


def has_leave_one_out(result: MetaAnalysisResult) -> bool:
    return len(result.leave_one_out) >= 2


def render_leave_one_out_svg(result: MetaAnalysisResult) -> str:
    """The pooled result again without each study in turn, with the result of all studies last."""
    if not has_leave_one_out(result):
        raise ValueError("Leaving out one study at a time needs at least 3 studies.")
    rows = [Row(e.label.replace("Omitting ", "Without "), e.display_estimate, e.display_ci_lower, e.display_ci_upper, size=0.35, note=f"I² {e.i2:.0f}%") for e in result.leave_one_out]
    title = f"Leave one out: {result.config.outcome_name}"
    return _draw(result, title, "Each row pools all studies but one. A study that moves the result across the line of no effect deserves a second look.", [*rows, _pooled_row(result)])


def sensitivity_rows(result: MetaAnalysisResult) -> list[Row]:
    """The main result beside the same studies pooled in other ways."""
    rows: list[Row] = []
    main = _main(result).estimator
    names = {Estimator.FE: "Fixed effect", Estimator.DL: "Random effects, DerSimonian-Laird", Estimator.REML: "Random effects, REML", Estimator.GLMM: "Random effects, GLMM"}
    for e in result.sensitivity_estimators:
        kind = next((k for k in names if e.label.endswith(k.value)), None)
        if kind is None or kind == main:
            continue
        rows.append(Row(names[kind], e.display_estimate, e.display_ci_lower, e.display_ci_upper, size=0.35))
    for e in result.sensitivity_rob:
        rows.append(Row(f"Without high risk of bias ({e.k_studies} studies)", e.display_estimate, e.display_ci_lower, e.display_ci_upper, size=0.35))
    bias = result.publication_bias
    low, high = bias.trim_and_fill_display_ci_lower, bias.trim_and_fill_display_ci_upper
    if bias.trim_and_fill_side and bias.trim_and_fill_k0 and bias.trim_and_fill_adjusted_display is not None and low is not None and high is not None:
        rows.append(Row(f"Trim-and-fill, {bias.trim_and_fill_k0} added", bias.trim_and_fill_adjusted_display, low, high, size=0.35))
    return rows


def has_sensitivity(result: MetaAnalysisResult) -> bool:
    return bool(sensitivity_rows(result))


def render_sensitivity_svg(result: MetaAnalysisResult) -> str:
    rows = sensitivity_rows(result)
    if not rows:
        raise ValueError("There is nothing to compare with yet.")
    title = f"Sensitivity: {result.config.outcome_name}"
    return _draw(result, title, "The same studies pooled in other ways. Similar results mean the conclusion does not depend on the method.", [_pooled_row(result, "Main result"), *rows])


def render_cumulative_svg(result: MetaAnalysisResult, steps: Sequence[Step]) -> str:
    """The pooled result after each year of publication, as a forest plot."""
    if not steps:
        raise ValueError("There are no studies to add up.")
    rows = [Row(f"{s.year}  + {s.label}", s.estimate, s.low, s.high, size=0.35, note=f"{s.studies} {'study' if s.studies == 1 else 'studies'}") for s in steps]
    title = f"Cumulative result: {result.config.outcome_name}"
    return _draw(result, title, "Each row pools all studies published up to that year. A line that settles early means later studies changed little.", rows)


def render_influence_svg(result: MetaAnalysisResult, rows: Sequence[Influence]) -> str:
    """Cook's distance of each study as a bar. Studies that stand out are drawn in amber."""
    if not rows:
        raise ValueError("Influence needs at least 3 studies.")
    names = max(120.0, min(300.0, max(len(r.label) for r in rows) * 6.8 + 16))
    plot, step, top, x0 = 360.0, 26, 78, 24 + names
    most = max(max(r.cook for r in rows), 1e-9)
    bottom = top + len(rows) * step
    title = f"Influence of single studies: {result.config.outcome_name}"
    about = "Cook's distance: how much the result changes when the study is left out. Amber bars stand out from the others."
    out = _open(max(x0 + plot + 90, len(about) * 6.2 + 48), bottom + 46, title, about)
    for i, r in enumerate(rows):
        y = top + i * step
        width = max(1.0, r.cook / most * plot)
        colour = "#d97706" if r.marked else "#1e40af"
        out.append(f'<text x="24" y="{y + 16:.1f}" font-size="12" fill="#111827">{_esc(r.label)}</text>')
        out.append(f'<rect x="{x0:.1f}" y="{y + 6:.1f}" width="{width:.1f}" height="14" rx="2" fill="{colour}"/>')
        out.append(f'<text x="{x0 + width + 6:.1f}" y="{y + 17:.1f}" font-size="11" fill="#374151">{r.cook:.2f}</text>')
    out.append(f'<line x1="{x0:.1f}" y1="{bottom + 4}" x2="{x0 + plot:.1f}" y2="{bottom + 4}" stroke="#374151"/>')
    out.append(f'<text x="{x0 + plot / 2:.1f}" y="{bottom + 30}" text-anchor="middle" font-size="12" fill="#111827">Cook\'s distance</text>')
    return "\n".join([*out, "</svg>"])
