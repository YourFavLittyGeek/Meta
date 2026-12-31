"""Pictures of the models for networks, several results from one study, and dose-response."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import NamedTuple

import numpy as np

from meta_engine.analysis.forest_table import _limits, _ticks, text_width
from meta_engine.analysis.mixed import Arm, DoseResponse, DoseRow, Network, at_dose
from meta_engine.analysis.plots import _esc

_FONT = 'font-family="system-ui, -apple-system, Segoe UI, sans-serif"'


class Row(NamedTuple):
    name: str
    value: float  # as shown to the reader
    low: float
    high: float
    size: float = 0  # share of the largest box. 0 draws a diamond
    note: str = ""


def _open(width: float, height: float, title: str, about: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" viewBox="0 0 {width:.0f} {height:.0f}" {_FONT}>', f'<rect width="{width:.0f}" height="{height:.0f}" fill="#ffffff"/>',
        f'<text x="24" y="30" font-size="15" font-weight="700" fill="#111827">{_esc(title)}</text>', f'<text x="24" y="50" font-size="11" fill="#4b5563">{_esc(about)}</text>',
    ]


def rows_svg(title: str, about: str, rows: Sequence[Row], log: bool, show: Callable[[float], str], axis: str, sides: tuple[str, str] | None = None) -> str:
    """A forest plot of any results with their intervals."""
    result = [f"{show(r.value)} [{show(r.low)}, {show(r.high)}]" for r in rows]
    names = min(380.0, max(text_width(r.name, 12) for r in rows) + 20)
    notes = max(text_width(r.note, 12) for r in rows) + (16 if any(r.note for r in rows) else 0)
    plot, x0, top, step = 330.0, 24 + names, 78, 26
    at_result = x0 + plot + 24
    at_note = at_result + max(text_width(t, 12) for t in result) + 16
    null = 1.0 if log else 0.0
    low, high = _limits([v for r in rows for v in (r.low, r.high)], log, null)
    scale = math.log if log else float
    sx = lambda v: x0 + (scale(min(max(v, low), high)) - scale(low)) / (scale(high) - scale(low)) * plot  # noqa: E731
    bottom = top + len(rows) * step
    out = _open(max(at_note + notes + 16, text_width(about, 11) * 1.12 + 48, text_width(title, 15) + 48), bottom + (66 if sides else 50), title, about)
    out.append(f'<line x1="{sx(null):.1f}" y1="{top - 6}" x2="{sx(null):.1f}" y2="{bottom}" stroke="#6b7280" stroke-dasharray="4,3"/>')
    for i, (r, t) in enumerate(zip(rows, result)):
        y, whole = top + i * step + step / 2 - 4, not r.size
        look = ' font-weight="700"' if whole else ""
        most = int((names - 12) / 6.7)
        out.append(f'<text x="24" y="{y + 4:.1f}" font-size="12" fill="#111827"{look}>{_esc(r.name if text_width(r.name, 12) < names else r.name[:most - 1] + "…")}<title>{_esc(r.name)}</title></text>')
        if whole:
            out.append(f'<polygon points="{sx(r.low):.1f},{y:.1f} {sx(r.value):.1f},{y - 7:.1f} {sx(r.high):.1f},{y:.1f} {sx(r.value):.1f},{y + 7:.1f}" fill="#b91c1c"/>')
        else:
            side = 5 + 8 * math.sqrt(r.size)
            out.append(f'<line x1="{sx(r.low):.1f}" y1="{y:.1f}" x2="{sx(r.high):.1f}" y2="{y:.1f}" stroke="#1e40af" stroke-width="1.6"/>')
            for cut, edge, turn in ((r.low < low, x0, 1), (r.high > high, x0 + plot, -1)):
                if cut:
                    out.append(f'<polygon points="{edge:.1f},{y:.1f} {edge + 7 * turn:.1f},{y - 4:.1f} {edge + 7 * turn:.1f},{y + 4:.1f}" fill="#1e40af"/>')
            if low <= r.value <= high:
                out.append(f'<rect x="{sx(r.value) - side / 2:.1f}" y="{y - side / 2:.1f}" width="{side:.1f}" height="{side:.1f}" fill="#1e40af"/>')
        out.append(f'<text x="{at_result:.1f}" y="{y + 4:.1f}" font-size="12" fill="#111827"{look}>{t}</text>')
        if r.note:
            out.append(f'<text x="{at_note:.1f}" y="{y + 4:.1f}" font-size="12" fill="#4b5563">{_esc(r.note)}</text>')
    out.append(f'<line x1="{x0:.1f}" y1="{bottom}" x2="{x0 + plot:.1f}" y2="{bottom}" stroke="#374151"/>')
    last = -1e9
    for t in _ticks(low, high, log):
        if sx(t) - last > text_width(show(t), 10) + 8:
            last = sx(t)
            out.append(f'<line x1="{last:.1f}" y1="{bottom}" x2="{last:.1f}" y2="{bottom + 5}" stroke="#374151"/><text x="{last:.1f}" y="{bottom + 17}" text-anchor="middle" font-size="10" fill="#374151">{t:g}</text>')
    if sides:
        out.append(f'<text x="{sx(null) - 10:.1f}" y="{bottom + 34}" text-anchor="end" font-size="11" fill="#374151">{_esc(sides[0])}</text><text x="{sx(null) + 10:.1f}" y="{bottom + 34}" font-size="11" fill="#374151">{_esc(sides[1])}</text>')
    out.append(f'<text x="{x0 + plot / 2:.1f}" y="{bottom + (52 if sides else 36)}" text-anchor="middle" font-size="12" fill="#111827">{_esc(axis)}</text>')
    return "\n".join([*out, "</svg>"])


def network_svg(title: str, n: Network) -> str:
    """Every treatment is a circle, larger with more people, and every direct comparison a line, thicker with more studies."""
    width, r = 760.0, 185.0
    cx, cy, k = width / 2, 310.0, len(n.treatments)
    place = {t: (cx + r * math.sin(2 * math.pi * i / k), cy - r * math.cos(2 * math.pi * i / k)) for i, t in enumerate(n.treatments)}
    most, crowd = max(n.edges.values()), max(n.people.values()) or 1.0
    about = "Lines: treatments that a study compared directly, with the number of studies." + (" Larger circles: more people" if any(n.people.values()) else "")
    height = max(y for _, y in place.values()) + 60  # three treatments leave the lower part empty
    out = _open(width, height, title, about)
    for (a, b), count in n.edges.items():
        (x1, y1), (x2, y2) = place[a], place[b]
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#93c5fd" stroke-width="{1.5 + 9 * count / most:.1f}"/>')
    for (a, b), count in n.edges.items():
        # Away from the middle, where many lines cross
        x, y = (place[a][0] * 0.62 + place[b][0] * 0.38, place[a][1] * 0.62 + place[b][1] * 0.38)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9.5" fill="#ffffff" stroke="#93c5fd"/><text x="{x:.1f}" y="{y + 3.7:.1f}" text-anchor="middle" font-size="10.5" fill="#111827">{count}</text>')
    for t, (x, y) in place.items():
        size = 8 + 18 * math.sqrt(n.people[t] / crowd) if any(n.people.values()) else 14
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{size:.1f}" fill="#1e40af" stroke="#ffffff" stroke-width="2"/>')
        dx, dy = (x - cx) / r, (y - cy) / r
        anchor = "middle" if abs(dx) < 0.25 else "start" if dx > 0 else "end"
        lx, ly = x + dx * (size + 8), y + dy * (size + 14) + 4
        name = t if text_width(t, 12) < 170 else t[:24] + "…"
        out.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="12" font-weight="600" fill="#111827">{_esc(name)}{f" ({n.people[t]:,.0f})" if n.people[t] else ""}</text>')
    return "\n".join([*out, "</svg>"])


def dose_svg(title: str, made: DoseResponse, rows: Sequence[DoseRow], reference: float, unit: str, measure: str) -> str:
    """The line or curve with its 95% band, and the groups of every study around it."""
    x0, y0, w, h = 75.0, 66.0, 645.0, 366.0
    grid = np.linspace(made.low, made.high, 90)
    line = [at_dose(made, float(d), reference) for d in grid]
    first = {r.study: r for r in rows if r.se is None}
    weights = [1 / r.se**2 for r in rows if r.se]
    # A study is drawn against its own first group, which starts on the line
    points = [(r, math.exp(r.log_rr - first[r.study].log_rr + at_dose(made, first[r.study].dose, reference).value), 1 / r.se**2) for r in rows if r.se]
    shown = [math.exp(v) for e in line for v in (e.low, e.high)] + [p for _, p, _ in points]
    low, high = _limits(sorted(shown), True, 1.0)
    span = made.high - made.low
    sx = lambda d: x0 + (d - made.low + span * 0.03) / (span * 1.06) * w  # noqa: E731
    sy = lambda v: y0 + (math.log(high) - math.log(min(max(v, low), high))) / (math.log(high) - math.log(low)) * h  # noqa: E731
    out = _open(760, 500, title, f"Line: {measure.lower()} compared with {reference:g} {unit}, with the 95% confidence band. Circles: the groups of the studies, larger with more weight".replace(" ,", ","))
    out.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="none" stroke="#9ca3af"/>')
    band = [f"{sx(d):.1f},{sy(math.exp(e.high)):.1f}" for d, e in zip(grid, line)] + [f"{sx(d):.1f},{sy(math.exp(e.low)):.1f}" for d, e in reversed(list(zip(grid, line)))]
    out.append(f'<polygon points="{" ".join(band)}" fill="#dbeafe"/><line x1="{x0}" y1="{sy(1):.1f}" x2="{x0 + w}" y2="{sy(1):.1f}" stroke="#6b7280" stroke-dasharray="5,3"/>')
    out.append(f'<polyline points="{" ".join(f"{sx(d):.1f},{sy(math.exp(e.value)):.1f}" for d, e in zip(grid, line))}" fill="none" stroke="#1d4ed8" stroke-width="2.4"/>')
    for r, value, weight in points:
        out.append(f'<circle cx="{sx(r.dose):.1f}" cy="{sy(value):.1f}" r="{3 + 7 * math.sqrt(weight / max(weights)):.1f}" fill="#1e40af" fill-opacity="0.3" stroke="#1e40af"><title>{_esc(r.study)}, {r.dose:g}</title></circle>')
    out += [f'<text x="{x0 - 8}" y="{sy(t) + 3.5:.1f}" text-anchor="end" font-size="10" fill="#374151">{t:g}</text>' for t in _ticks(low, high, True)]
    out += [f'<text x="{sx(t):.1f}" y="{y0 + h + 18}" text-anchor="middle" font-size="10" fill="#374151">{t:g}</text>' for t in _ticks(made.low, made.high, False)]
    out.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 42}" text-anchor="middle" font-size="12" fill="#111827">{_esc(f"Dose ({unit})" if unit else "Dose")}</text>')
    out.append(f'<text transform="translate(24, {y0 + h / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#111827">{_esc(measure)}</text>')
    return "\n".join([*out, "</svg>"])


def network_funnel(arms: Sequence[Arm], n: Network, order: Sequence[str]) -> tuple[list[tuple[str, float, float]], float | None]:
    """The comparison-adjusted funnel plot (Chaimani 2013): for each comparison in a study, its difference from the network's
    estimate of that comparison, against its standard error. Each comparison runs from the earlier treatment in `order` to
    the later one, so asymmetry means that later treatments look better in small studies. The p is Egger's test on these points."""
    place = {t: i for i, t in enumerate(order)}
    by_study: dict[str, list[Arm]] = {}
    for a in arms:
        by_study.setdefault(a.study, []).append(a)
    points = []
    for study, group in by_study.items():
        group = sorted(group, key=lambda a: place.get(a.treatment, len(place)))
        for i, first in enumerate(group):
            for later in group[i + 1:]:
                if first.treatment == later.treatment:
                    continue
                points.append((study, (later.y - first.y) - n.league[later.treatment, first.treatment].value, math.sqrt(first.v + later.v)))
    if len(points) < 10:
        return points, None
    from meta_engine.analysis.engine import t_sf_two_sided

    se = np.array([p[2] for p in points])
    z, precision = np.array([p[1] for p in points]) / se, 1 / se
    design = np.column_stack([np.ones_like(precision), precision])
    beta, *_ = np.linalg.lstsq(design, z, rcond=None)
    resid = z - design @ beta
    df = len(points) - 2
    cov = float(np.sum(resid**2) / df) * np.linalg.inv(design.T @ design)
    return points, t_sf_two_sided(float(beta[0] / math.sqrt(cov[0, 0])), df)


def network_funnel_svg(title: str, points: Sequence[tuple[str, float, float]], p: float | None, ratio: bool) -> str:
    width, height, left, top, plot_w, plot_h = 760.0, 480.0, 80.0, 80.0, 620.0, 330.0
    about = "Each point: one comparison in a study, minus the network's estimate of it" + (" (on the log scale)" if ratio else "") + ". Treatments are taken in the order shown, so read its shape for comparisons with the reference first" + (f". Egger's test p = {p:.3f}" if p is not None else ". Egger's test needs at least 10 comparisons")
    out = _open(width, height, title, about)
    most_se = max(s for *_, s in points) * 1.08
    reach = max(max(abs(d) for _, d, _ in points), 1.96 * most_se) * 1.05
    x = lambda d: left + plot_w * (d + reach) / (2 * reach)  # noqa: E731
    y = lambda s: top + plot_h * s / most_se  # noqa: E731
    out.append(f'<polygon points="{x(0):.1f},{y(0):.1f} {x(-1.96 * most_se):.1f},{y(most_se):.1f} {x(1.96 * most_se):.1f},{y(most_se):.1f}" fill="#eff6ff" stroke="#93c5fd"/>')
    out.append(f'<line x1="{x(0):.1f}" y1="{top:.1f}" x2="{x(0):.1f}" y2="{top + plot_h:.1f}" stroke="#1e40af" stroke-dasharray="4 3"/>')
    out.append(f'<line x1="{left:.1f}" y1="{top + plot_h:.1f}" x2="{left + plot_w:.1f}" y2="{top + plot_h:.1f}" stroke="#6b7280"/>')
    for tick in _ticks(-reach, reach, False):
        out.append(f'<text x="{x(tick):.1f}" y="{top + plot_h + 18:.1f}" text-anchor="middle" font-size="11" fill="#374151">{tick:g}</text>')
    for _, d, s in points:
        out.append(f'<circle cx="{x(d):.1f}" cy="{y(s):.1f}" r="4.5" fill="#1e40af" fill-opacity="0.75"/>')
    out.append(f'<text x="{left + plot_w / 2:.1f}" y="{top + plot_h + 40:.1f}" text-anchor="middle" font-size="12" fill="#111827">Difference from the network estimate</text>')
    out.append(f'<text x="24" y="{top + plot_h / 2:.1f}" font-size="12" fill="#111827" transform="rotate(-90 24 {top + plot_h / 2:.1f})" text-anchor="middle">Standard error</text>')
    return "\n".join([*out, "</svg>"])


def ranks_svg(title: str, ranks: dict[str, list[float]], order: Sequence[str]) -> str:
    """The chance of each place for each treatment, best place first: a grid that is darker where the chance is higher."""
    k = len(order)
    cell, left, top = min(64.0, 520.0 / k), 40.0 + max(text_width(t, 12) for t in order), 92.0
    width, height = max(560.0, left + cell * k + 40), top + 26 * len(order) + 60
    out = _open(width, height, title, "The chance of each place, from the Bayesian network. 1 is the best")
    for r in range(k):
        out.append(f'<text x="{left + cell * (r + 0.5):.1f}" y="{top - 8:.1f}" text-anchor="middle" font-size="11" fill="#374151">{r + 1}</text>')
    for i, name in enumerate(order):
        y = top + 26 * i
        out.append(f'<text x="{left - 8:.1f}" y="{y + 17:.1f}" text-anchor="end" font-size="12" fill="#111827">{_esc(name)}</text>')
        for r, p in enumerate(ranks[name]):
            out.append(f'<rect x="{left + cell * r:.1f}" y="{y:.1f}" width="{cell - 2:.1f}" height="24" rx="3" fill="#1e40af" fill-opacity="{0.06 + 0.9 * p:.3f}"><title>{_esc(name)}, place {r + 1}: {p:.0%}</title></rect>')
            if p >= 0.05:
                out.append(f'<text x="{left + cell * (r + 0.5) - 1:.1f}" y="{y + 16:.1f}" text-anchor="middle" font-size="10.5" fill="{"#ffffff" if p > 0.45 else "#111827"}">{p:.0%}</text>')
    out.append(f'<text x="{left + cell * k / 2:.1f}" y="{top + 26 * len(order) + 24:.1f}" text-anchor="middle" font-size="12" fill="#111827">Place</text>')
    return "\n".join([*out, "</svg>"])
