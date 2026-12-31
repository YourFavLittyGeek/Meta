"""Trial sequential analysis (Wetterslev, Thorlund, Brok and Gluud 2008): is there enough evidence yet?

The cumulative Z of a meta-analysis is compared with monitoring boundaries, which are stricter while little
information has accrued. The boundaries spend alpha with the O'Brien-Fleming function of Lan and DeMets,
alpha/2 on each side as 2 - 2 Phi(z(1 - alpha/4) / sqrt(t)) (gsDesign's sfLDOF, as in RTSA), and come from the recursive numerical integration of Armitage, McPherson and Rowe.
Information is the number of participants. The required information size (RIS) is the sample size of one trial
that would find the chosen effect, made larger for the diversity D² between studies (Wetterslev 2009).
Futility boundaries are not drawn.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from meta_engine.analysis.engine import _pool_effects, norm_cdf, norm_ppf
from meta_engine.analysis.models import EffectMeasure, Estimator, OutcomeType, MetaAnalysisResult, ModelType, StudyEffect

_GRID = 1601


def spend(t: float, alpha: float) -> float:
    """Alpha spent by information fraction t, both sides together, O'Brien-Fleming type.

    Each side spends alpha/2 with 2 - 2 Phi(z(1 - alpha/4) / sqrt(t)), as gsDesign's sfLDOF and RTSA do for a two-sided design.
    """
    if t <= 0:
        return 0.0
    return min(alpha, 4 * 0.5 * math.erfc(norm_ppf(1 - alpha / 4) / math.sqrt(min(t, 1.0)) / math.sqrt(2)))


_upper = np.frompyfunc(lambda x: 0.5 * math.erfc(x / math.sqrt(2)), 1, 1)  # 1 - Phi(x), exact far in the tail


def _tail(x: np.ndarray | float) -> np.ndarray:
    return np.asarray(_upper(np.asarray(x, dtype=float)), dtype=float)


def boundaries(fractions: Sequence[float], alpha: float = 0.05) -> list[float]:
    """Two-sided monitoring boundaries on the Z scale at increasing information fractions, each at most 1.

    Found up to Z = 40, so a very early boundary is a real number however high. Looks closer than 1e-4 apart
    can't be integrated on the grid: sequential() merges them before it calls this.
    """
    out: list[float] = []
    grid: np.ndarray | None = None  # values of the sum S = Z sqrt(t) not yet stopped, and their density
    dens: np.ndarray | None = None
    last_t, spent = 0.0, 0.0
    for t in fractions:
        if t <= last_t:
            raise ValueError("The information has to grow from one look to the next.")
        step = spend(t, alpha) - spent
        gap = t - last_t
        sd = math.sqrt(gap)

        def beyond(c: float) -> float:
            """The chance, under no effect, to be past ±c on the S scale now, and not stopped before."""
            if grid is None:
                return float(2 * _tail(c / math.sqrt(t)))
            return float(np.trapezoid(dens * (_tail((c - grid) / sd) + _tail((c + grid) / sd)), grid))

        low, high = 0.0, 40 * math.sqrt(t)
        if step <= 0 or beyond(high) > step:
            c = high
        else:
            for _ in range(60):
                mid = (low + high) / 2
                if beyond(mid) > step:
                    low = mid
                else:
                    high = mid
            c = (low + high) / 2
        out.append(c / math.sqrt(t))
        spent += beyond(c)  # what was spent in fact
        # The density of S at this look, where nothing stopped
        reach = c
        new_grid = np.linspace(-reach, reach, _GRID)
        if grid is None:
            new = np.exp(-(new_grid**2) / (2 * t)) / math.sqrt(2 * math.pi * t)
        else:
            kernel = np.exp(-((new_grid[:, None] - grid[None, :]) ** 2) / (2 * gap)) / math.sqrt(2 * math.pi * gap)
            new = np.trapezoid(kernel * dens[None, :], grid, axis=1)
        grid, dens, last_t = new_grid, new, t
    return out


@dataclass
class Look:
    label: str
    year: int
    people: int
    z: float
    boundary: float  # at and after the required information size, the one at that size
    study_id: str = ""
    tested: bool = True  # False for a look so close to the next that only the later one is tested


@dataclass
class Sequential:
    looks: list[Look]
    required: int
    diversity: float  # D², the share of the variance of the random-effects result that comes from the differences
    assumed: str  # what the required information size assumes, in words
    crossed: str | None  # the study after which Z passed the boundary
    reached: bool
    alpha: float
    power: float
    final: float  # the boundary at the required information size, if the next look were there


def required_information(result: MetaAnalysisResult, *, alpha: float, power: float, relative: float | None = None, difference: float | None = None, sd: float | None = None) -> tuple[int, float, str]:
    """Participants needed, the diversity D² and what was assumed. Events: a relative risk reduction. Means: a difference and an SD."""
    if not (0 < alpha < 0.5 and 0.5 <= power < 1):
        raise ValueError("Alpha has to be between 0% and 50%, and power between 50% and 100%.")
    studies = result.included_studies
    fixed, _ = _pool_effects(studies, model=ModelType.FIXED, estimator=Estimator.FE, alpha=alpha)
    random, _ = _pool_effects(studies, model=ModelType.RANDOM, estimator=Estimator.DL, alpha=alpha)
    # A fixed-effect analysis assumes no differences between studies, so its size is not made larger (as in the TSA software)
    d2 = 0.0 if result.config.estimator == Estimator.FE or random.se <= 0 else max(0.0, 1 - fixed.se**2 / random.se**2)
    z = norm_ppf(1 - alpha / 2) + norm_ppf(power)
    measure = result.config.effect_measure
    if result.config.outcome_type == OutcomeType.ADJUSTED:
        raise ValueError("Trial sequential analysis needs the counts or means of each group, and these results were given with their CI.")
    if measure in (EffectMeasure.RR, EffectMeasure.OR, EffectMeasure.RD):
        events = sum(s.raw_inputs.get("events_ctrl") or 0 for s in studies)
        total = sum(s.raw_inputs.get("total_ctrl") or 0 for s in studies)
        if not total or not events:
            raise ValueError("The control groups have no events, so the risk without treatment is not known.")
        pc = events / total
        rrr = 0.2 if relative is None else relative
        if not 0 < rrr < 1:
            raise ValueError("The relative risk reduction has to be between 0% and 100%.")
        pe = pc * (1 - rrr)
        mean = (pc + pe) / 2
        n = 4 * z**2 * mean * (1 - mean) / (pc - pe) ** 2
        said = f"risk {pc:.1%} without treatment, a relative risk reduction of {rrr:.0%}"
    elif measure in (EffectMeasure.MD,):
        if difference is None or sd is None or difference <= 0 or sd <= 0:
            raise ValueError("Give the smallest difference that matters and the SD.")
        n = 4 * z**2 * sd**2 / difference**2
        said = f"a difference of {difference:g} with an SD of {sd:g}"
    else:
        raise ValueError("Trial sequential analysis is offered for risk ratios, odds ratios, risk differences and mean differences.")
    n /= 1 - d2 if d2 < 1 else 1e-9
    return math.ceil(n), d2, f"{said}, alpha {alpha:.0%}, power {power:.0%}, diversity D² {d2:.0%}"


def _people(s: StudyEffect) -> int:
    """People in the study, each once: a crossover trial's people are in both groups."""
    r = s.raw_inputs
    if r.get("people") is not None:
        return int(r["people"])
    return int(sum(v for k in ("total_treat", "total_ctrl", "n_treat", "n_ctrl") if (v := r.get(k)) is not None))


def sequential(result: MetaAnalysisResult, years: dict[str, int | None], *, alpha: float = 0.05, power: float = 0.8, **effect: float | None) -> Sequential:
    if missing := [s.label for s in result.included_studies if not years.get(s.study_id)]:
        raise ValueError(f"The year of publication is missing for: {', '.join(missing)}.")
    required, d2, said = required_information(result, alpha=alpha, power=power, **effect)
    ordered = sorted(result.included_studies, key=lambda s: (years[s.study_id], s.label.lower()))
    fixed = result.config.estimator == Estimator.FE
    looks, people = [], 0
    for n in range(1, len(ordered) + 1):
        people += _people(ordered[n - 1])
        p, _ = _pool_effects(ordered[:n], model=ModelType.FIXED if fixed else ModelType.RANDOM, estimator=Estimator.FE if fixed else Estimator.DL, alpha=alpha)
        looks.append(Look(ordered[n - 1].label, int(years[ordered[n - 1].study_id]), people, p.estimate / p.se if p.se > 0 else 0.0, math.inf, ordered[n - 1].study_id))
    if looks[-1].people <= 0:
        raise ValueError("The studies give no numbers of people.")
    # Looks with the same number of people, or closer than 1/10,000 of the required size, count once: the last of
    # them is the look, tested at its own fraction. The earlier ones show its boundary and are not tested.
    inside = [k for k in looks if k.people < required]
    fractions: list[float] = []
    for i, k in enumerate(inside):
        f = k.people / required
        later = inside[i + 1].people / required if i + 1 < len(inside) else None
        if later is not None and later - f < 1e-4:
            k.tested = False
        else:
            fractions.append(f)
    found = boundaries(fractions + [1.0], alpha)
    for k in looks:
        f = k.people / required
        # at and after the required size, the boundary at the required size
        k.boundary = found[-1] if f >= 1 else found[min(i for i, x in enumerate(fractions) if x >= f - 1e-12)]
    crossed = next((k.label for k in looks if k.tested and abs(k.z) >= k.boundary), None)
    return Sequential(looks, required, d2, said, crossed, looks[-1].people >= required, alpha, power, found[-1])


def render_tsa_svg(result: MetaAnalysisResult, s: Sequential) -> str:
    """The cumulative Z against the people so far, with the monitoring boundaries, ±1.96 and the required information size."""
    from meta_engine.analysis.plots import _esc, _frame

    width, height, x0, y0, w, h = 780, 500, 70, 62, 670, 370
    most = max(s.required, s.looks[-1].people) * 1.08
    top = max(4.0, min(8.0, max([abs(k.z) for k in s.looks] + [k.boundary for k in s.looks]) * 1.1))
    sx = lambda n: x0 + n / most * w  # noqa: E731
    sy = lambda z: y0 + (top - z) / (2 * top) * h  # noqa: E731
    first, _, rest = s.assumed.partition(", alpha")
    parts = _frame(width, height + 14, f"Trial sequential analysis: {result.config.outcome_name}", f"Required information size {s.required:,} people, for {first}", (x0, y0 + 14, w, h))
    parts.append(f'<text x="20" y="60" font-size="11" fill="#4b5563">alpha{_esc(rest)}</text>')
    y0 += 14
    conventional = norm_ppf(1 - s.alpha / 2)
    for z in (conventional, -conventional):
        parts.append(f'<line x1="{x0}" y1="{sy(z):.1f}" x2="{x0 + w}" y2="{sy(z):.1f}" stroke="#6b7280" stroke-dasharray="4,3"/>')
    parts.append(f'<line x1="{x0}" y1="{sy(0):.1f}" x2="{x0 + w}" y2="{sy(0):.1f}" stroke="#d1d5db"/>')
    edge = [(k.people, k.boundary) for k in s.looks if k.people < s.required and k.boundary <= top]
    if s.reached:
        edge.append((s.required, s.final))
    for sign in (1, -1):
        if len(edge) > 1:
            parts.append(f'<polyline points="{" ".join(f"{sx(n):.1f},{sy(sign * b):.1f}" for n, b in edge)}" fill="none" stroke="#b91c1c" stroke-width="2"/>')
        if edge and not s.reached:  # beyond the last study the boundary is not known yet: where it would end
            n, b = edge[-1]
            parts.append(f'<line x1="{sx(n):.1f}" y1="{sy(sign * b):.1f}" x2="{sx(s.required):.1f}" y2="{sy(sign * s.final):.1f}" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="5,4"/>')
    rx = sx(s.required)
    parts.append(f'<line x1="{rx:.1f}" y1="{y0}" x2="{rx:.1f}" y2="{y0 + h}" stroke="#b91c1c" stroke-dasharray="6,3"/>')
    parts.append(f'<text x="{rx - 4:.1f}" y="{y0 + 14}" text-anchor="end" font-size="11" fill="#b91c1c">RIS {s.required:,}</text>')
    curve = [(0, 0.0)] + [(k.people, max(-top, min(top, k.z))) for k in s.looks]
    parts.append(f'<polyline points="{" ".join(f"{sx(n):.1f},{sy(z):.1f}" for n, z in curve)}" fill="none" stroke="#1d4ed8" stroke-width="2.4"/>')
    for k in s.looks:
        parts.append(f'<circle cx="{sx(k.people):.1f}" cy="{sy(max(-top, min(top, k.z))):.1f}" r="3.5" fill="#1d4ed8"><title>{_esc(k.label)}: Z = {k.z:.2f}</title></circle>')
    for z in range(-int(top), int(top) + 1, 2):
        parts.append(f'<text x="{x0 - 8}" y="{sy(z) + 4:.1f}" text-anchor="end" font-size="10" fill="#374151">{z}</text>')
    step = 10 ** math.floor(math.log10(most / 4))
    step = next(m * step for m in (1, 2, 5, 10) if most / (m * step) <= 6)
    for n in range(0, int(most) + 1, int(step)):
        parts.append(f'<text x="{sx(n):.1f}" y="{y0 + h + 16}" text-anchor="middle" font-size="10" fill="#374151">{n:,}</text>')
    parts += [
        f'<text x="{x0 + w / 2}" y="{y0 + h + 34}" text-anchor="middle" font-size="11" fill="#111827">People so far</text>',
        f'<text x="18" y="{y0 + h / 2}" font-size="11" fill="#111827" transform="rotate(-90 18 {y0 + h / 2})" text-anchor="middle">Cumulative Z</text>',
        f'<text x="20" y="{height}" font-size="11" fill="#4b5563">Blue: cumulative Z. Red: monitoring boundaries (Lan-DeMets O&apos;Brien-Fleming), dashed past the studies so far. Grey: ±{conventional:.2f}.</text>',
        "</svg>",
    ]
    return "\n".join(parts)


def r_code(result: MetaAnalysisResult, s: Sequential) -> str:
    """R code that draws the same analysis with metafor and ldbounds, with Murph's numbers to compare."""
    from meta_engine.analysis import r_script as r

    fixed = result.config.estimator == Estimator.FE
    lines = r._setup(result, f"{result.config.outcome_name}: trial sequential analysis")
    place = {e.study_id: i + 1 for i, e in enumerate(result.included_studies)}
    lines += [
        "# ---- Trial sequential analysis ----",
        "# ldbounds gives Lan-DeMets boundaries: install.packages(\"ldbounds\")",
        "library(ldbounds)",
        "# The rows of `studies`, in the order of the year of publication",
        r._column("order", (str(place[k.study_id]) for k in s.looks)).replace("  order = ", "order <- "),
        r._column("people", (str(k.people - (s.looks[i - 1].people if i else 0)) for i, k in enumerate(s.looks))).replace("  people = ", "people <- "),
        "in_order <- studies[order, ]",
        f"# Required information size: {r._note(s.assumed.replace('D²', 'D^2'))}",
        f"required <- {s.required}",
        f'z_curve <- sapply(seq_along(order), function(n) {{ m <- rma(yi, vi, data = in_order[1:n, ], method = "{"EE" if fixed else "DL"}"); c(m$zval) }})',
        "so_far <- cumsum(people)",
        "f <- so_far / required",
        "# Looks closer than 1/10,000 of the required size count once, as in Murph: the last of them",
        "inside <- f[f < 1]",
        "tested <- c(diff(inside) >= 1e-4, TRUE)",
        "kept <- inside[tested]",
        f"edges <- ldBounds(c(kept, 1), iuse = 1, alpha = {s.alpha:g}, sides = 2)$upper.bounds",
        "boundary <- sapply(f, function(x) if (x >= 1) edges[length(edges)] else edges[min(which(kept >= x - 1e-12))])",
        "print(data.frame(study = in_order$study, people = so_far, z = round(z_curve, 3), boundary = round(boundary, 3)))",
        *r._compare(
            [(f"Z after {k.label}", k.z, f"z_curve[{i + 1}]") for i, k in enumerate(s.looks)]
            + [(f"Boundary after {k.label}", k.boundary, f"boundary[{i + 1}]") for i, k in enumerate(s.looks) if k.boundary <= 8]
            + [("Boundary at the required size", s.final, "edges[length(edges)]")],
            1e-3, "Murph integrates on a finer grid than ldbounds, so boundaries can differ in the 4th digit. Boundaries above 8 are left out.",
        ),
        "plot(so_far, z_curve, type = \"b\", pch = 19, col = \"blue\", xlim = c(0, max(required, so_far) * 1.05), ylim = c(-8, 8), xlab = \"People so far\", ylab = \"Cumulative Z\")",
        "lines(c(kept, 1) * required, edges, col = \"red\"); lines(c(kept, 1) * required, -edges, col = \"red\")",
        f"abline(h = c(-1, 1) * qnorm({1 - s.alpha / 2:g}), lty = 2, col = \"grey\"); abline(v = required, lty = 2, col = \"red\")",
        "",
    ]
    return "\n".join(lines)


def verdict(s: Sequential) -> str:
    last = s.looks[-1]
    share = f"{last.people:,} of {s.required:,} people ({last.people / s.required:.0%})"
    if s.crossed:
        k = next(x for x in s.looks if x.label == s.crossed)
        side = "lower" if k.z < 0 else "higher"
        said = (
            f"The cumulative Z crossed the monitoring boundary after {s.crossed}, with the result {side} in the treatment group. "
            "An effect beyond chance is firm, though this does not show that it is as large as the effect assumed."
        )
        if abs(last.z) < last.boundary:
            said += " Later studies brought Z back inside the boundaries, so look at them before you call it firm."
        return said
    if s.reached:
        return (
            f"The required information size is reached ({share}) and Z has not crossed the boundary. "
            f"An effect as large as the one assumed is unlikely, though at {s.power:.0%} power such an effect is missed about {1 - s.power:.0%} of the time."
        )
    if abs(last.z) >= norm_ppf(1 - s.alpha / 2):
        return f"Not firm yet: the usual test is significant, but the cumulative Z has not crossed the monitoring boundary, with {share}. The result could still be due to chance and repeated updates."
    return f"Not enough evidence yet: {share}, and the cumulative Z has not crossed the monitoring boundary."
