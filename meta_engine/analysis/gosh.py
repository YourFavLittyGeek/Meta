"""GOSH plot (Olkin, Dahabreh and Trikalinos 2012): the fixed-effect estimate and I² of every subset of the studies.

Clusters or a long tail in the plot point to studies that pull the result or the heterogeneity. Up to 15 studies Murph fits every
subset (32,767); with more, 20,000 subsets drawn at random with a fixed seed, so the same studies always give the same plot.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from meta_engine.analysis.models import MetaAnalysisResult

ALL_UP_TO = 15
DRAWN = 20_000


@dataclass(frozen=True)
class Gosh:
    estimate: np.ndarray  # fixed-effect estimate of each subset, on the scale of the calculation
    i2: np.ndarray  # in percent
    members: np.ndarray  # subsets x studies, True where the study is in the subset
    every: bool  # all subsets, not a random draw


def subsets(y: np.ndarray, v: np.ndarray, seed: int = 20121) -> Gosh:
    y, v = np.asarray(y, dtype=float), np.asarray(v, dtype=float)
    k = len(y)
    if k < 3:
        raise ValueError("A GOSH plot needs at least 3 studies.")
    if k <= ALL_UP_TO:
        codes = np.arange(1, 2**k, dtype=np.int64)
        members = ((codes[:, None] >> np.arange(k)[None, :]) & 1).astype(bool)
        every = True
    else:
        rng = np.random.default_rng(seed)
        members = rng.random((DRAWN, k)) < 0.5
        every = False
    members = members[members.sum(axis=1) >= 2]  # I² needs two studies
    if not every:
        members = np.unique(members, axis=0)  # a subset drawn twice counts once
    w = 1 / v
    centre = float(np.sum(w * y) / np.sum(w))  # sums around the overall estimate keep Q exact when effects are large
    d = y - centre
    sw, swy, swy2 = members @ w, members @ (w * d), members @ (w * d * d)
    estimate = centre + swy / sw
    q = np.maximum(swy2 - swy * swy / sw, 0.0)
    df = members.sum(axis=1) - 1
    i2 = np.where(q > 0, np.maximum(0.0, (q - df) / np.where(q > 0, q, 1)) * 100, 0.0)
    return Gosh(estimate, i2, members, every)


def for_result(result: MetaAnalysisResult) -> Gosh:
    s = result.included_studies
    return subsets(np.array([e.estimate for e in s]), np.array([e.variance for e in s]))


def render_gosh_svg(result: MetaAnalysisResult, g: Gosh, marked: int | None = None) -> str:
    """Subsets binned in a grid, darker where more fall. With `marked`, the subsets that hold that study are orange."""
    from meta_engine.analysis.plots import _esc, _frame

    width, height, x0, y0, w, h = 760, 480, 75, 66, 645, 370
    ratio = result.included_studies[0].on_log_scale
    lo, hi = float(np.min(g.estimate)), float(np.max(g.estimate))
    pad = (hi - lo) * 0.05 or 0.05
    lo, hi = lo - pad, hi + pad
    what = "all" if g.every else f"{len(g.estimate):,} random"
    about = f"Fixed-effect estimate and I² of {what} subsets of {g.members.shape[1]} studies" + (f"; orange: subsets with {result.included_studies[marked].label}" if marked is not None else "")
    parts = _frame(width, height, f"GOSH plot: {result.config.outcome_name}", about, (x0, y0, w, h))
    cols, rows = 130, 80

    def cells(pick: np.ndarray, colour: str) -> None:
        if not pick.any():
            return
        cx = np.clip(((g.estimate[pick] - lo) / (hi - lo) * cols).astype(int), 0, cols - 1)
        cy = np.clip(((100 - g.i2[pick]) / 100 * rows).astype(int), 0, rows - 1)
        counts = np.zeros((rows, cols))
        np.add.at(counts, (cy, cx), 1)
        top = math.log1p(counts.max())
        for r, c in zip(*np.nonzero(counts)):
            shade = 0.15 + 0.85 * math.log1p(counts[r, c]) / top
            parts.append(f'<rect x="{x0 + c * w / cols:.1f}" y="{y0 + r * h / rows:.1f}" width="{w / cols + 0.3:.1f}" height="{h / rows + 0.3:.1f}" fill="{colour}" fill-opacity="{shade:.2f}"/>')

    if marked is None:
        cells(np.ones(len(g.estimate), dtype=bool), "#1d4ed8")
    else:
        cells(~g.members[:, marked], "#1d4ed8")
        cells(g.members[:, marked], "#ea580c")
    for value in range(0, 101, 20):
        yy = y0 + (100 - value) / 100 * h
        parts.append(f'<text x="{x0 - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="10" fill="#374151">{value}%</text>')
    if ratio:
        ticks = [(math.log(t), f"{t:g}") for t in (0.1, 0.2, 0.25, 0.33, 0.5, 0.67, 0.8, 1, 1.25, 1.5, 2, 3, 4, 5, 10) if lo <= math.log(t) <= hi]
        if len(ticks) < 3:  # a narrow range: five ticks, evenly spaced on the log axis
            ticks = [(float(t), f"{math.exp(t):.2f}") for t in np.linspace(lo, hi, 5)]
    else:
        from meta_engine.analysis.bayes import shown
        from meta_engine.analysis.plots import format_effect

        ticks = [(float(t), format_effect(result.config.effect_measure, shown(result, float(t)))) for t in np.linspace(lo, hi, 6)]
    for t, label in ticks:
        xx = x0 + (t - lo) / (hi - lo) * w
        parts.append(f'<text x="{xx:.1f}" y="{y0 + h + 16}" text-anchor="middle" font-size="10" fill="#374151">{_esc(label)}</text>')
    parts += [
        f'<text x="{x0 + w / 2}" y="{y0 + h + 36}" text-anchor="middle" font-size="11" fill="#111827">Pooled effect (fixed effect){", log axis" if ratio else ""}</text>',
        f'<text x="18" y="{y0 + h / 2}" font-size="11" fill="#111827" transform="rotate(-90 18 {y0 + h / 2})" text-anchor="middle">I²</text>',
        "</svg>",
    ]
    return "\n".join(parts)


def r_code(result: MetaAnalysisResult, g: Gosh) -> str:
    from meta_engine.analysis import r_script as r

    lines = r._setup(result, f"{result.config.outcome_name}: GOSH plot")
    lines += [
        "# ---- GOSH plot: every subset, fixed effect ----",
        f'everything <- gosh(rma(yi, vi, data = studies, method = "EE"){", subsets = 20000" if not g.every else ""})',
        "plot(everything, alpha = 0.1)",
        "two <- rowSums(everything$incl) >= 2  # subsets of at least two studies",
    ]
    if g.every:  # with a random draw, R draws other subsets
        lines += r._compare([
            ("Subsets", float(len(g.estimate)), "sum(two)"),
            ("Mean estimate of the subsets", float(np.mean(g.estimate)), "mean(everything$res$estimate[two])"),
            ("Mean I² of the subsets", float(np.mean(g.i2)), "mean(everything$res$I2[two])"),
        ], 1e-6, "Murph leaves out the subsets of one study, which have no I²")
    return "\n".join([*lines, ""])
