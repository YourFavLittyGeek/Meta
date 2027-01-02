"""Forest plots in the look of Cochrane reviews and of JAMA: the numbers of each group stand beside the plot, with the subgroups in blocks.

Cochrane: Arial, "Study or Subgroup", Experimental and Control with Events and Total, the weight before the result,
"Risk Ratio M-H, Random, 95% CI" over both the numbers and the plot, blue squares for counts and green for means, a black diamond,
a "Total events" row, an axis even on both sides of no effect, the side that is better under it (once a person has said whether more of the outcome is good),
and the heterogeneity and the test for the overall effect in the bottom left corner.
JAMA: sans serif, "Source", events as No./total, the result as "(95% CI)" with "to", the weight in its own column at the right,
"Favors" with arrows under the axis, P without a zero before the point, and "Overall" for the pooled row.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from meta_engine.analysis.models import (
    CIMethod,
    EffectMeasure,
    Estimator,
    MetaAnalysisResult,
    OutcomeType,
    PooledEstimate,
    StudyEffect,
)
from meta_engine.analysis.plots import _esc, format_effect
from meta_engine.analysis.single_arm import SINGLE_ARM_MEASURES

STYLES = {"cochrane": "Cochrane", "jama": "JAMA", "dalil": "Murph"}
M = EffectMeasure
_NAMES = {
    M.OR: "Odds ratio", M.RR: "Risk ratio", M.RD: "Risk difference", M.MD: "Mean difference", M.SMD: "Std. mean difference", M.HEDGES_G: "Std. mean difference", M.HR: "Hazard ratio",
    M.PLOGIT: "Proportion", M.PFT: "Proportion", M.MEAN: "Mean", M.IR: "Rate per 1,000 person-years", M.IRR: "Rate ratio", M.ZCOR: "Correlation", M.ROM: "Ratio of means",
}
# Cochrane reviews write every word of the measure with a capital
_COCHRANE = {M.OR: "Odds Ratio", M.RR: "Risk Ratio", M.RD: "Risk Difference", M.MD: "Mean Difference", M.SMD: "Std. Mean Difference", M.HEDGES_G: "Std. Mean Difference", M.HR: "Hazard Ratio", M.IRR: "Rate Ratio", M.ROM: "Ratio of Means"}
_ROW, _SIZE = 22, 12


class _Column(NamedTuple):
    group: str
    head: str
    key: str
    total: bool  # whether a sum of it means something


def _columns(measure: EffectMeasure, cochrane: bool = False) -> list[_Column]:
    names = ("Experimental", "Control") if cochrane else ("Treatment", "Control")
    two = lambda parts: [_Column(name, head, key + end, total) for name, end in zip(names, ("_treat", "_ctrl")) for head, key, total in parts]  # noqa: E731
    if measure in (M.OR, M.RR, M.RD):
        return two((("Events", "events", True), ("Total", "total", True)))
    if measure in (M.MD, M.SMD, M.HEDGES_G, M.ROM):
        return two((("Mean", "mean", False), ("SD", "sd", False), ("Total", "n", True)))
    if measure == M.IRR:
        return two((("Events", "events", True), ("Years", "time", True)))
    if measure == M.IR:
        return [_Column("", "Events", "events", True), _Column("", "Years", "time", True)]
    if measure in (M.PLOGIT, M.PFT):
        return [_Column("", "Events", "events", True), _Column("", "Total", "total", True)]
    if measure == M.MEAN:
        return [_Column("", "Mean", "mean", False), _Column("", "SD", "sd", False), _Column("", "Total", "n", True)]
    return [_Column("", "Total", "n", True)] if measure == M.ZCOR else []


def text_width(text: str, size: float = _SIZE) -> float:
    """About as wide as Arial draws it."""
    return size * sum(0.28 if c in "il.,|:;'![]() " else 0.72 if c.isupper() or c in "mw%" else 0.56 for c in text)


def _number(value: float) -> str:
    return f"{int(value):,}" if float(value).is_integer() else f"{value:,.2f}".rstrip("0")


def _p(p: float, jama: bool) -> str:
    if jama:  # no zero before the point, which is the house style
        return "P < .001" if p < 0.001 else f"P = {p:.3f}".replace("0.", ".") if p < 0.01 else f"P = {p:.2f}".replace("0.", ".") if p < 0.995 else "P > .99"
    return "P < 0.001" if p < 0.001 else f"P = {p:.3f}" if p < 0.01 else f"P = {p:.2f}"


def _ticks(low: float, high: float, log: bool) -> list[float]:
    """Round values of the axis, as shown to the reader."""
    if log:
        steps = [m * 10.0**e for e in range(-8, 9) for m in (1, 2, 5)]
        inside = [s for s in steps if low * 0.999 <= s <= high * 1.001]
        if len(inside) > 7:
            inside = [s for s in inside if math.isclose(math.log10(s), round(math.log10(s)))]
        return inside
    gap = 10 ** math.floor(math.log10((high - low) / 4))
    gap = next(m * gap for m in (1, 2, 5, 10) if m * gap >= (high - low) / 6)
    return [n * gap for n in range(math.ceil(low / gap - 1e-9), math.floor(high / gap + 1e-9) + 1)]


def _limits(values: list[float], log: bool, null: float | None) -> tuple[float, float]:
    low, high = min(values), max(values)
    if null is not None:
        low, high = min(low, null), max(high, null)
    if log:  # a very wide interval gets an arrow, so that the others can still be seen
        low, high = max(low, 0.01 if null else low), min(high, 100.0 if null else high)
        low, high = min(low, 0.9 if null else low), max(high, 1.1 if null else high)
        reach = (high / low) ** 0.06
        return low / reach, high * reach
    room = (high - low or 1.0) * 0.06
    return low - room, high + room


def side_words(better: str | None, treatment: str, control: str, favours: str = "Favours") -> tuple[str, str]:
    """What stands left and right of no effect. Without an answer to "is more of this good?" it only says what is always true."""
    if better is None:
        return "Lower with treatment", "Higher with treatment"
    sides = (f"{favours} {treatment}", f"{favours} {control}")
    return sides if better == "less" else (sides[1], sides[0])


def render_forest_table_svg(result: MetaAnalysisResult, style: str, better: str | None = None) -> str:
    """`better` is "more" when more of the outcome is good, "less" when it is bad, and None when nobody said."""
    c, jama = result.config, style == "jama"
    cochrane = not jama
    measure, fixed = c.effect_measure, c.estimator == Estimator.FE
    pooled = result.pooled_fixed if fixed else result.pooled_random
    log, null = pooled.on_log_scale, None if measure in SINGLE_ARM_MEASURES else 1.0 if pooled.on_log_scale else 0.0
    weight = lambda s: s.weight_fixed if fixed else s.weight_random  # noqa: E731
    show = lambda e, lo, hi: f"{format_effect(measure, e)} ({format_effect(measure, lo)} to {format_effect(measure, hi)})" if jama else f"{format_effect(measure, e)} [{format_effect(measure, lo)}, {format_effect(measure, hi)}]"  # noqa: E731
    columns = [] if result.config.outcome_type == OutcomeType.ADJUSTED else _columns(measure, cochrane)  # a result given with its CI has no counts to show
    # JAMA gives the events of a group as No./total in one column
    paired = jama and [k.head for k in columns][:2] == ["Events", "Total"]

    # What stands in each row: (kind, name, numbers, weight, result)
    rows: list[tuple[str, str, list[str], str, StudyEffect | PooledEstimate | None]] = []

    def pair(values: list[str]) -> list[str]:
        return [f"{a}/{b}" if a and b else "" for a, b in zip(values[::2], values[1::2])] if paired else values

    def cells(studies: list[StudyEffect], events: bool = True) -> list[str]:
        """The sums of a block. Cochrane reviews put the events in a row of their own under the total."""
        return pair([_number(sum(s.raw_inputs.get(k.key) or 0 for s in studies)) if k.total and (events or k.head != "Events") else "" for k in columns])

    def share(value: float) -> str:
        return f"{value:.1f}" if jama else f"{value:.1f}%"

    def add(studies: list[StudyEffect]) -> None:
        for s in studies:
            rows.append(("study", s.label, pair([_number(v) if (v := s.raw_inputs.get(k.key)) is not None else "" for k in columns]), share(weight(s)), s))

    has_events = any(k.head == "Events" for k in columns)

    studies = result.included_studies
    if result.subgroups:
        used: set[str] = set()
        for g in result.subgroups.subgroups:
            part = [s for s in studies if (s.subgroup or "").strip() == g.subgroup_name]
            used |= {s.study_id for s in part}
            rows.append(("group", g.subgroup_name, [], "", None))
            add(part)
            sub = g.pooled_fixed if fixed else g.pooled_random
            rows.append(("sub", "Subtotal" if jama else "Subtotal (95% CI)", cells(part, jama), share(sum(map(weight, part))), sub))
            if cochrane and has_events:
                rows.append(("events", "Total events", [v if k.head == "Events" else "" for v, k in zip(cells(part), columns)], "", None))
            rows.append(("note", _spread(sub, fixed, jama), [], "", None))
        if rest := [s for s in studies if s.study_id not in used]:
            rows.append(("group", "No subgroup given", [], "", None))
            add(rest)
    else:
        add(studies)
    rows.append(("total", "Overall" if jama else "Total (95% CI)", cells(studies, jama), "100" if jama else "100.0%", pooled))
    if cochrane and has_events:
        rows.append(("events", "Total events", [v if k.head == "Events" else "" for v, k in zip(cells(studies), columns)], "", None))
    shown = [(r[4].display_estimate, r[4].display_ci_lower, r[4].display_ci_upper) if r[4] else None for r in rows]
    prediction = None if pooled.display_pi_lower is None or pooled.display_pi_upper is None or fixed else (pooled.display_pi_lower, pooled.display_pi_upper)

    # Columns are as wide as what stands in them
    how = {Estimator.MH: "M-H", Estimator.PETO: "Peto", Estimator.GLMM: "GLMM"}.get(pooled.estimator, "IV")
    head = [_NAMES[measure], "(95% CI)"] if jama else [_COCHRANE.get(measure, _NAMES[measure]), f"{how}, {'Fixed' if fixed else 'Random'}, 95% CI"]
    if paired:
        columns = [_Column(k.group, "No./total", k.key, True) for k in columns[::2]]
    name_w = min(330.0, max(text_width(r[1]) + (10 if r[0] == "study" and result.subgroups else 0) for r in rows if r[0] != "note") + 22)
    widths = [max(text_width(k.head), *(text_width(r[2][i]) for r in rows if r[2])) + 14 for i, k in enumerate(columns)]
    for g in {k.group for k in columns if k.group}:  # the name of a group needs its room too
        of = [i for i, k in enumerate(columns) if k.group == g]
        missing = text_width(g) + 14 - sum(widths[i] for i in of)
        for i in of:
            widths[i] += max(0.0, missing) / len(of)
    result_w = max(*(text_width(h) for h in head), *(text_width(show(*s)) for s in shown if s)) + 24
    weight_w, plot_w, x0 = (74.0 if jama else 58.0), 300.0, 16.0
    at_data = x0 + name_w
    at_weight = at_data + sum(widths) if not jama else at_data + sum(widths) + result_w + plot_w + 10
    at_result = at_data + sum(widths) + (0 if jama else weight_w)
    at_plot = at_result + result_w
    width = at_plot + plot_w + (weight_w + 26 if jama else 20)
    top = 44 + 2 * _ROW
    end = top + len(rows) * _ROW + (_ROW if prediction else 0)

    seen = [v for s, r in zip(shown, rows) if s for v in (s[1:] if r[0] == "study" else s)] + list(prediction or ())
    low, high = _limits(seen, log, null)
    if cochrane and null is not None:  # Cochrane reviews draw the axis as far on both sides of no effect
        if log:
            reach = max(high / null, null / low)
            low, high = null / reach, null * reach
        else:
            reach = max(high - null, null - low)
            low, high = null - reach, null + reach
    scale = (lambda v: math.log(max(v, 1e-300))) if log else float
    sx = lambda v: at_plot + (scale(v) - scale(low)) / (scale(high) - scale(low)) * plot_w  # noqa: E731
    colour = "#1f4e9c" if jama else "#2a5fa5" if measure in (M.OR, M.RR, M.RD, M.HR, M.IRR, M.PLOGIT, M.PFT, M.IR) else "#2e8b57"
    text = lambda x, y, t, anchor="start", bold=False, size=_SIZE, fill="#000": f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}"{" font-weight=" + chr(34) + "bold" + chr(34) if bold else ""} fill="{fill}">{_esc(t)}</text>'  # noqa: E731
    line = lambda x1, y1, x2, y2, w=1.0, dash="": f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#000" stroke-width="{w}"{dash}/>'  # noqa: E731

    out = [text(x0, 24, c.outcome_name, bold=True, size=14)]
    y1, y2 = 44 + 14, 44 + _ROW + 14
    out.append(text(x0, y2, "Source" if jama else "Study or Subgroup", bold=True))
    x = at_data
    for i, k in enumerate(columns):
        if k.group and (i == 0 or columns[i - 1].group != k.group):
            span = sum(w for w, other in zip(widths, columns) if other.group == k.group)
            out.append(text(x + span / 2 + 4, y1, k.group, "middle", True))
        x += widths[i]
        out.append(text(x, y2, k.head, "end", True))
    out += [text(at_result + result_w / 2 + 4, y1, head[0], "middle", True), text(at_result + result_w / 2 + 4, y2, head[1], "middle", True)]
    out.append(text(at_weight + weight_w, y2, "Weight, %" if jama else "Weight", "end", True))
    if not jama:
        out += [text(at_plot + plot_w / 2, y1, head[0], "middle", True), text(at_plot + plot_w / 2, y2, head[1], "middle", True)]
    out.append(line(x0, top - 4, width - 16, top - 4, 0.8))
    if null is not None:
        out.append(line(sx(null), top - 4, sx(null), end + 4, 1.0))
    if jama:
        out.append(line(sx(pooled.display_estimate), top - 4, sx(pooled.display_estimate), end - _ROW, 0.7, ' stroke-dasharray="3,3"'))

    heaviest = max(map(weight, studies)) or 1.0
    for n, ((kind, name, numbers, share, of), values) in enumerate(zip(rows, shown)):
        y = top + n * _ROW + _ROW / 2 + 2
        bold = kind not in ("study", "note", "events")
        if kind == "note":
            out.append(text(x0 + 10, y + 2, name, size=11, fill="#333"))
            continue
        most = int((name_w - 14) / (_SIZE * 0.56))
        label = name if text_width(name) <= name_w - 8 else name[: most - 1].rstrip() + "…"
        out.append(text(x0 + (10 if kind == "study" and result.subgroups else 0), y + 4, label, bold=bold))
        x = at_data
        for i, value in enumerate(numbers):
            x += widths[i]
            out.append(text(x, y + 4, value, "end", bold))
        if not values:
            continue
        out.append(text(at_weight + weight_w, y + 4, share, "end", bold))
        out.append(text(at_result + result_w / 2 + 4, y + 4, show(*values), "middle", bold))
        est, lo, hi = values
        if kind == "study":
            a, b = max(sx(lo), at_plot) if lo > 0 or not log else at_plot, min(sx(hi), at_plot + plot_w)
            out.append(line(a, y, b, y, 1.2))
            for cut, edge, turn in ((lo < low, at_plot, 1), (hi > high, at_plot + plot_w, -1)):
                if cut:
                    out.append(f'<polygon points="{edge:.1f},{y:.1f} {edge + 7 * turn:.1f},{y - 4:.1f} {edge + 7 * turn:.1f},{y + 4:.1f}" fill="#000"/>')
            if low <= est <= high:
                side = max(2.5, 13 * math.sqrt(weight(of) / heaviest))  # type: ignore[arg-type]  # the area follows the weight, as in Cochrane reviews
                out.append(f'<rect x="{sx(est) - side / 2:.1f}" y="{y - side / 2:.1f}" width="{side:.1f}" height="{side:.1f}" fill="{colour}"/>')
        else:
            left, mid, right = (min(max(sx(v), at_plot), at_plot + plot_w) for v in (lo, est, hi))
            out.append(f'<polygon points="{left:.1f},{y:.1f} {mid:.1f},{y - 7:.1f} {right:.1f},{y:.1f} {mid:.1f},{y + 7:.1f}" fill="{colour if jama else "#000"}" stroke="#000" stroke-width="0.6"/>')
    if prediction:
        y = top + len(rows) * _ROW + _ROW / 2 + 2
        out += [text(x0, y + 4, "95% prediction interval"), text(at_result + result_w / 2 + 4, y + 4, f"{'(' if jama else '['}{format_effect(measure, prediction[0])}{' to ' if jama else ', '}{format_effect(measure, prediction[1])}{')' if jama else ']'}", "middle")]
        out.append(line(max(sx(prediction[0]), at_plot), y, min(sx(prediction[1]), at_plot + plot_w), y, 2.4))

    out.append(line(at_plot, end + 4, at_plot + plot_w, end + 4))
    last = -1e9
    for t in _ticks(low, high, log):
        label = f"{t * 100:g}%" if measure in (M.PLOGIT, M.PFT) else f"{t:g}"
        if sx(t) - last < text_width(label, 11) + 8:
            continue
        last = sx(t)
        out += [line(last, end + 4, last, end + 9), text(last, end + 21, label, "middle", size=11)]
    foot = end + 21
    if jama:  # the name of the axis, as JAMA asks
        foot += 17
        out.append(text(at_plot + plot_w / 2, foot, f"{head[0]} (95% CI)", "middle", size=11))
    if null is not None:
        if measure == M.ZCOR:
            less, more = "Negative", "Positive"
        else:
            less, more = side_words(better, "treatment", "control", "Favors") if jama else side_words(better, "[experimental]", "[control]")
        foot += 18
        out += [text(sx(null) - 10, foot, less, "end", size=11), text(sx(null) + 10, foot, more, size=11)]
        if jama and measure != M.ZCOR:  # arrows point away from no effect
            a, b = sx(null) - 10 - text_width(less, 11), sx(null) + 10 + text_width(more, 11)
            out += [line(a, foot + 6, sx(null) - 10, foot + 6, 0.8), f'<polygon points="{a - 5:.1f},{foot + 6:.1f} {a + 1:.1f},{foot + 3:.1f} {a + 1:.1f},{foot + 9:.1f}" fill="#000"/>',
                    line(sx(null) + 10, foot + 6, b, foot + 6, 0.8), f'<polygon points="{b + 5:.1f},{foot + 6:.1f} {b - 1:.1f},{foot + 3:.1f} {b - 1:.1f},{foot + 9:.1f}" fill="#000"/>']
            foot += 8
        width = max(width, sx(null) + 10 + text_width(more, 11) + 24)
    notes = []
    notes.append(_spread(pooled, fixed, jama))
    if pooled.z_value is not None and pooled.p_value is not None:
        by_t = pooled.ci_method == CIMethod.HKSJ
        notes.append(f"Test for overall effect: {_p(pooled.p_value, True)}" if jama else f"Test for overall effect: {'T' if by_t else 'Z'} = {abs(pooled.z_value):.2f}{f', df = {pooled.k_studies - 1}' if by_t else ''} ({_p(pooled.p_value, False)})")
    if s := result.subgroups:
        notes.append(f"Test for subgroup differences: {_p(s.p_between, True)}" if jama else f"Test for subgroup differences: Chi² = {s.q_between:.2f}, df = {s.df_between} ({_p(s.p_between, False)})")
    y = end + 21 if max(text_width(n, 11) for n in notes) < at_plot - x0 - 24 else foot + 20  # beside the axis when there is room
    for note in notes:
        out.append(text(x0, y, note, size=11))
        y += 16
    height, width = round(max(y, foot + 16) + 4), round(width)
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Arial, Helvetica, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#fff"/>', *out, "</svg>",
    ])


def _spread(p: PooledEstimate, fixed: bool, jama: bool) -> str:
    h = p.heterogeneity
    if p.k_studies < 2:
        return "Heterogeneity: not applicable"
    if jama:
        return f"Heterogeneity: {'' if fixed else f'τ² = {h.tau2:.2f}; '}I² = {h.i2:.0f}%; {_p(h.q_pvalue, True)}"
    return f"Heterogeneity: {'' if fixed else f'Tau² = {h.tau2:.2f}; '}Chi² = {h.q:.2f}, df = {h.q_df} ({_p(h.q_pvalue, False)}); I² = {h.i2:.0f}%"
