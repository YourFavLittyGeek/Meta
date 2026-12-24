"""Pictures of test accuracy: the summary ROC plot and the paired forest plot."""

from __future__ import annotations

import math

from meta_engine.analysis.accuracy import Accuracy, Interval
from meta_engine.analysis.plots import _esc, _frame


def render_summary_roc_svg(r: Accuracy, outcome: str) -> str:
    width, height, x0, y0, side = 760, 640, 85, 62, 480
    sx, sy = lambda v: x0 + v * side, lambda v: y0 + (1 - v) * side  # noqa: E731
    points = lambda line: " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in line)  # noqa: E731
    parts = _frame(width, height, f"Summary ROC plot: {outcome}", f"{len(r.studies)} studies. Bivariate model", (x0, y0, side, side))
    for i in range(6):
        v = i / 5
        parts.append(f'<line x1="{sx(v):.1f}" y1="{y0}" x2="{sx(v):.1f}" y2="{y0 + side}" stroke="#e5e7eb"/><line x1="{x0}" y1="{sy(v):.1f}" x2="{x0 + side}" y2="{sy(v):.1f}" stroke="#e5e7eb"/>')
        parts.append(f'<text x="{sx(v):.1f}" y="{y0 + side + 18}" text-anchor="middle" font-size="11" fill="#374151">{(1 - v) * 100:.0f}%</text>')
        parts.append(f'<text x="{x0 - 8}" y="{sy(v) + 4:.1f}" text-anchor="end" font-size="11" fill="#374151">{v * 100:.0f}%</text>')
    most = max(math.sqrt(s.tp + s.fp + s.fn + s.tn) for s in r.studies)
    for s in r.studies:
        size = 3 + 9 * math.sqrt(s.tp + s.fp + s.fn + s.tn) / most
        parts.append(f'<circle cx="{sx(1 - s.specificity.value):.1f}" cy="{sy(s.sensitivity.value):.1f}" r="{size:.1f}" fill="#1e40af" fill-opacity="0.25" stroke="#1e40af"><title>{_esc(s.label)}</title></circle>')
    parts.append(f'<polygon points="{points(r.prediction_region)}" fill="none" stroke="#6b7280" stroke-width="1.3" stroke-dasharray="3,4"/>')
    parts.append(f'<polygon points="{points(r.confidence_region)}" fill="none" stroke="#b91c1c" stroke-width="1.6" stroke-dasharray="7,4"/>')
    if r.curve:
        parts.append(f'<polyline points="{points(r.curve)}" fill="none" stroke="#111827" stroke-width="1.8"/>')
    cx, cy = sx(1 - r.specificity.value), sy(r.sensitivity.value)
    parts.append(f'<rect x="{cx - 5:.1f}" y="{cy - 5:.1f}" width="10" height="10" fill="#b91c1c"/>')
    legend = [('<rect x="{x}" y="{y}" width="10" height="10" fill="#b91c1c"/>', "Pooled result"),
              ('<line x1="{x}" y1="{m}" x2="{e}" y2="{m}" stroke="#b91c1c" stroke-width="1.6" stroke-dasharray="7,4"/>', "95% confidence"),
              ('<line x1="{x}" y1="{m}" x2="{e}" y2="{m}" stroke="#6b7280" stroke-width="1.3" stroke-dasharray="3,4"/>', "95% prediction"),
              ('<circle cx="{c}" cy="{m}" r="6" fill="#1e40af" fill-opacity="0.25" stroke="#1e40af"/>', "One study")]
    if r.curve:
        legend.insert(1, ('<line x1="{x}" y1="{m}" x2="{e}" y2="{m}" stroke="#111827" stroke-width="1.8"/>', "Summary curve"))
    for i, (mark, text) in enumerate(legend):
        y = y0 + 20 + 24 * i
        parts.append(mark.format(x=590, e=614, c=602, y=y - 9, m=y - 4) + f'<text x="622" y="{y}" font-size="11" fill="#111827">{text}</text>')
    parts.append(f'<text x="{x0 + side / 2}" y="{y0 + side + 42}" text-anchor="middle" font-size="12" fill="#111827">Specificity</text>')
    parts.append(f'<text transform="translate(28, {y0 + side / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#111827">Sensitivity</text>')
    return "\n".join([*parts, "</svg>"])


def render_paired_forest_svg(r: Accuracy, outcome: str) -> str:
    row, top = 26, 84
    width, height = 1060, top + row * (len(r.studies) + 1) + 60
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="DejaVu Sans, Arial, sans-serif">', f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="20" y="28" font-size="15" font-weight="bold" fill="#111827">{_esc(f"Sensitivity and specificity: {outcome}")}</text>',
        '<text x="20" y="46" font-size="11" fill="#4b5563">95% confidence intervals: exact for single studies, from the bivariate model for the pooled row</text>',
    ]
    head = lambda x, t, a="start": parts.append(f'<text x="{x}" y="{top - 12}" text-anchor="{a}" font-size="11" font-weight="bold" fill="#1f2937">{t}</text>')  # noqa: E731
    head(20, "Study")
    for i, t in enumerate(("TP", "FP", "FN", "TN")):
        head(270 + 42 * i, t, "end")
    plots = ((420, "Sensitivity"), (740, "Specificity"))
    for x, t in plots:
        head(x, t)
        bottom = top + row * (len(r.studies) + 1)
        parts.append(f'<line x1="{x}" y1="{bottom + 4}" x2="{x + 150}" y2="{bottom + 4}" stroke="#374151"/>')
        for f in (0, 0.5, 1):
            parts.append(f'<line x1="{x + 150 * f}" y1="{top - 4}" x2="{x + 150 * f}" y2="{bottom + 8}" stroke="#d1d5db"/><text x="{x + 150 * f}" y="{bottom + 22}" text-anchor="middle" font-size="10" fill="#374151">{f * 100:.0f}%</text>')

    def bar(x: float, y: float, i: Interval, pooled: bool) -> None:
        a, b, m, colour = x + 150 * i.low, x + 150 * i.high, x + 150 * i.value, "#b91c1c" if pooled else "#1e40af"
        if pooled:
            parts.append(f'<polygon points="{a:.1f},{y:.1f} {m:.1f},{y - 7:.1f} {b:.1f},{y:.1f} {m:.1f},{y + 7:.1f}" fill="{colour}"/>')
        else:
            parts.append(f'<line x1="{a:.1f}" y1="{y:.1f}" x2="{b:.1f}" y2="{y:.1f}" stroke="{colour}" stroke-width="1.5"/><rect x="{m - 3.5:.1f}" y="{y - 3.5:.1f}" width="7" height="7" fill="{colour}"/>')
        parts.append(f'<text x="{x + 162}" y="{y + 4:.1f}" font-size="11" fill="#111827"{" font-weight=" + chr(34) + "bold" + chr(34) if pooled else ""}>{i.value * 100:.1f}% [{i.low * 100:.1f}, {i.high * 100:.1f}]</text>')

    for n, s in enumerate(r.studies):
        y = top + row * n + row / 2
        name = s.label if len(s.label) <= 28 else s.label[:27] + "…"
        parts.append(f'<text x="20" y="{y + 4:.1f}" font-size="11" fill="#111827">{_esc(name)}</text>')
        for i, v in enumerate((s.tp, s.fp, s.fn, s.tn)):
            parts.append(f'<text x="{270 + 42 * i}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#111827">{v}</text>')
        bar(plots[0][0], y, s.sensitivity, False)
        bar(plots[1][0], y, s.specificity, False)
    y = top + row * len(r.studies) + row / 2
    parts.append(f'<line x1="20" y1="{y - row / 2:.1f}" x2="{width - 20}" y2="{y - row / 2:.1f}" stroke="#d1d5db"/><text x="20" y="{y + 4:.1f}" font-size="11" font-weight="bold" fill="#7f1d1d">Pooled</text>')
    bar(plots[0][0], y, r.sensitivity, True)
    bar(plots[1][0], y, r.specificity, True)
    return "\n".join([*parts, "</svg>"])
