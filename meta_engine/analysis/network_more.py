"""More for networks of treatments: the certainty of each comparison as CINeMA judges it, and the same network as a Bayesian model.

CINeMA (Nikolakopoulou 2020, PLoS Med 17:e1003082; Papakonstantinou 2020, Campbell Syst Rev 16:e1080) judges six domains for
every comparison: within-study bias, reporting bias, indirectness, imprecision, heterogeneity and incoherence. For the first and
the third it needs to know how much each study contributes to each network estimate. Murph follows the flow of the network's
hat matrix with a random walk (Davies 2022, Stat Med 41:2091), as netmeta's netcontrib(method = "randomwalk") does. The hat
matrix is that of the direct comparisons, each pooled with the network's tau²; in studies with more than two groups this is an
approximation, as it is in CINeMA. The rules for each domain are those of the CINeMA manual, in their plain form; the person
can change any judgement, as in CINeMA itself.

The Bayesian network is the same model of contrasts with a flat prior for the effects and a half-normal prior for tau. With the
effects flat, their posterior for a given tau is the normal of the weighted fit, and the posterior of tau is its restricted
likelihood times its prior, so everything is a mixture of normals over a grid of tau, with no Markov chains: the same answer
every time. The chance of each rank comes from 20,000 draws of that mixture with a fixed seed.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from meta_engine.analysis.bayes import _quantile, _simpson
from meta_engine.analysis.engine import t_crit
from meta_engine.analysis.mixed import Arm, Block, Network, _common, _design, _gls

LEVELS = ("High", "Moderate", "Low", "Very low")
CONCERNS = ("No concerns", "Some concerns", "Major concerns")
_BIAS = {"low": 0, "some concerns": 1, "some": 1, "moderate": 1, "unclear": 1, "high": 2, "serious": 2, "critical": 2}
_MOST_PATHS = 50_000


def concern_of(word: str) -> int | None:
    """0, 1 or 2 for a judgement of a study, as RoB 2 and ROBINS-I word them."""
    w = " ".join(word.lower().replace("risk", "").split())
    return _BIAS.get(w) if w else None


def _blocks(arms: Sequence[Arm], reference: str) -> tuple[list[str], list[str], dict[str, int], list[Block], dict[str, list[Arm]]]:
    by_study: dict[str, list[Arm]] = {}
    for a in arms:
        by_study.setdefault(a.study, []).append(a)
    names = sorted({a.treatment for a in arms}, key=str.lower)
    others = [n for n in names if n != reference]
    place = {n: i for i, n in enumerate(others)}
    return names, others, place, [_design(f, place) for f in by_study.values()], by_study


def _contrast(a: str, b: str, place: dict[str, int], size: int) -> np.ndarray:
    c = np.zeros(size)
    if a in place:
        c[place[a]] += 1
    if b in place:
        c[place[b]] -= 1
    return c


# --- How much each comparison and study contributes ---------------------------------------------------------------------


def _walk(flows: dict[tuple[str, str], float], start: str, end: str) -> dict[tuple[str, str], float] | None:
    """The share of each edge: each path from start to end weighs as the chance of a random walk along the flow, spread evenly over its edges."""
    out: dict[str, list[tuple[str, float, tuple[str, str]]]] = {}
    for (x, y), f in flows.items():
        if f > 1e-12:
            out.setdefault(x, []).append((y, f, (x, y)))
        elif f < -1e-12:
            out.setdefault(y, []).append((x, -f, (x, y)))
    share: dict[tuple[str, str], float] = {}
    count = 0
    stack: list[tuple[str, float, list[tuple[str, str]], set[str]]] = [(start, 1.0, [], {start})]
    while stack:
        node, chance, path, seen = stack.pop()
        if node == end:
            count += 1
            if count > _MOST_PATHS:
                return None
            for e in path:
                share[e] = share.get(e, 0.0) + chance / len(path)
            continue
        steps = out.get(node, [])
        total = sum(f for _, f, _ in steps)
        for nxt, f, e in steps:
            if nxt not in seen:
                stack.append((nxt, chance * f / total, [*path, e], seen | {nxt}))
    whole = sum(share.values())
    return {e: s / whole for e, s in share.items()} if whole > 0 else None


@dataclass
class Contribution:
    a: str
    b: str
    edges: dict[tuple[str, str], float]  # share of each direct comparison, adding to 1
    studies: dict[str, float]  # share of each study, adding to 1


def contributions(arms: Sequence[Arm], made: Network) -> list[Contribution]:
    """For every pair of treatments, in the order of the league table."""
    names, others, place, _, by_study = _blocks(arms, made.reference)
    tau2 = made.tau**2
    edges = sorted(made.edges, key=lambda e: (e[0].lower(), e[1].lower()))
    # each direct comparison, pooled from its studies with the network's tau², and what each study adds to it
    direct_v, study_w = [], []
    for a, b in edges:
        rows = [(f[0].study, x.v + y.v + tau2) for f in by_study.values() for x in f if x.treatment == a for y in f if y.treatment == b]
        weights = {s: 1 / v for s, v in rows}
        direct_v.append(1 / sum(weights.values()))
        study_w.append({s: w / sum(weights.values()) for s, w in weights.items()})
    x = np.array([_contrast(a, b, place, len(others)) for a, b in edges])
    w = np.diag([1 / v for v in direct_v])
    middle = np.linalg.pinv(x.T @ w @ x)
    found = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            h = _contrast(a, b, place, len(others)) @ middle @ x.T @ w
            share = _walk(dict(zip(edges, (float(v) for v in h))), a, b)
            if share is None:  # too many paths to follow: the absolute flow instead
                total = float(np.sum(np.abs(h)))
                share = {e: abs(float(v)) / total for e, v in zip(edges, h)}
            per_study: dict[str, float] = {}
            for e, sw in zip(edges, study_w):
                for s, part in sw.items():
                    per_study[s] = per_study.get(s, 0.0) + share.get(e, 0.0) * part
            found.append(Contribution(a, b, {e: v for e, v in share.items() if v > 1e-9}, per_study))
    return found


# --- CINeMA --------------------------------------------------------------------------------------------------------------


@dataclass
class Domain:
    level: int | None  # 0 no concerns, 1 some, 2 major, None when it could not be judged
    why: str


@dataclass
class Rating:
    a: str
    b: str
    domains: dict[str, Domain]
    certainty: str
    reasons: str


@dataclass
class Cinema:
    ratings: list[Rating]
    important: float  # the smallest important effect, on the scale of the calculation
    notes: list[str] = field(default_factory=list)


def _weighted(levels: dict[str, int | None], shares: dict[str, float], what: str) -> Domain:
    judged = {s: v for s, v in levels.items() if v is not None and shares.get(s, 0) > 0}
    weight = sum(shares.get(s, 0.0) for s in judged)
    if weight < 0.5:
        return Domain(None, f"Not judged: {what} is known for less than half of the evidence")
    mean = sum(shares[s] * v for s, v in judged.items()) / weight
    high = sum(shares[s] for s, v in judged.items() if v == 2) / weight
    level = 0 if mean < 0.5 else 1 if mean < 1.5 else 2
    return Domain(level, f"{high:.0%} of the evidence is from studies at high {what}, {sum(shares[s] for s, v in judged.items() if v == 1) / weight:.0%} with some concerns")


def _regions(low: float, high: float, important: float) -> set[int]:
    """Which of the three parts it touches: clearly against, no important difference, clearly for."""
    return {r for r, (lo, hi) in enumerate(((-math.inf, -important), (-important, important), (important, math.inf))) if low < hi and high > lo}


def cinema(
    arms: Sequence[Arm], made: Network, important: float, bias: dict[str, int | None], indirect: dict[str, int | None], reporting: int | None,
) -> Cinema:
    """`important`: the smallest important effect, on the scale of the calculation (the log for ratios). `bias` and `indirect`: 0, 1 or 2 for each study."""
    if not important > 0:
        raise ValueError("The smallest important effect has to be above no effect.")
    found = contributions(arms, made)
    sides = {(s.a, s.b): s for s in made.sides} | {(s.b, s.a): s for s in made.sides}
    ratings = []
    df = made.df
    for c in found:
        e = made.league[c.a, c.b]
        domains = {
            "Within-study bias": _weighted(bias, c.studies, "risk of bias"),
            "Reporting bias": Domain(reporting, {None: "Not judged", 0: "Judged undetected", 1: "Judged suspected", 2: "Judged strongly suspected"}[reporting]),
            "Indirectness": _weighted(indirect, c.studies, "indirectness"),
        }
        ci = _regions(e.low, e.high, important)
        domains["Imprecision"] = Domain(len(ci) - 1, {1: "The 95% CI stays on one side of the smallest important effect", 2: "The 95% CI crosses one limit of the smallest important effect", 3: "The 95% CI includes important effects in both directions"}[len(ci)])
        if df > 0 and made.tau < 1e-6:
            domains["Heterogeneity"] = Domain(0, "No differences between studies were found (τ 0)")
        elif df > 0:
            half = t_crit(0.05, df) * math.sqrt(e.se**2 + made.tau**2)
            pi = _regions(e.value - half, e.value + half, important)
            more = len(pi) - len(ci)
            domains["Heterogeneity"] = Domain(more, ("The prediction interval leads to the same conclusion as the CI", "The prediction interval reaches one more region than the CI", "The prediction interval reaches two more regions than the CI")[more] + f" (τ {made.tau:.2f})")
        else:
            domains["Heterogeneity"] = Domain(None, "Not judged: no comparison has more than one study")
        side = sides.get((c.a, c.b))
        if side is not None and side.p is not None:
            p, about = side.p, "direct and indirect evidence"
        elif made.p_between is not None:
            p, about = made.p_between, "the whole network (design by treatment)"
        else:
            p, about = None, ""
        domains["Incoherence"] = Domain(None, "Not judged: nothing in the network can show it") if p is None else Domain(
            0 if p >= 0.10 else 1 if p >= 0.01 else 2, f"p = {p:.3f} for {about}" if p >= 0.001 else f"p < 0.001 for {about}")
        down = sum(d.level or 0 for d in domains.values())
        certainty = LEVELS[min(3, down)]
        reasons = "; ".join(f"{name.lower()} ({CONCERNS[d.level].lower()})" for name, d in domains.items() if d.level)
        ratings.append(Rating(c.a, c.b, domains, certainty, reasons or "no concerns"))
    notes = []
    if all(v is None for v in bias.values()):
        notes.append("Give the risk of bias of each study to judge within-study bias.")
    if reporting is None:
        notes.append("Say whether you suspect reporting bias, for example from the comparison-adjusted funnel plot and from unpublished trials.")
    return Cinema(ratings, important, notes)


# --- Bayesian network ----------------------------------------------------------------------------------------------------


@dataclass
class Interval:
    median: float
    low: float
    high: float
    better: float  # the chance that the first is below the second


@dataclass
class BayesNetwork:
    league: dict[tuple[str, str], Interval]
    tau: Interval
    ranks: dict[str, list[float]]  # the chance of each place, best first
    sucra: dict[str, float]
    scale: float


def bayes_network(arms: Sequence[Arm], made: Network, scale: float, higher_is_better: bool, draws: int = 20_000) -> BayesNetwork:
    if not scale > 0 or not math.isfinite(scale):
        raise ValueError("The scale of the prior for τ has to be above 0.")
    names, others, place, blocks, _ = _blocks(arms, made.reference)
    # the grid reaches far enough for the prior and the data
    top = max(8 * scale, 4 * made.tau + 1e-9)
    taus = np.linspace(0, top, 401)
    logs, fits = [], []
    for tau in taus:
        b, cov, rest, det = _gls(blocks, [_common(np.array([tau]), blk) for blk in blocks])
        fits.append((b, cov))
        logs.append(-0.5 * (rest + det) - 0.5 * (tau / scale) ** 2)
    logs_ = np.array(logs)
    dens = np.exp(logs_ - logs_.max()) * _simpson(len(taus))
    weights = dens / dens.sum()

    def interval(c: np.ndarray) -> Interval:
        means = np.array([float(c @ b) for b, _ in fits])
        sds = np.array([math.sqrt(max(float(c @ cov @ c), 1e-300)) for _, cov in fits])
        below = float(np.sum(weights * 0.5 * np.array([math.erfc(m / s / math.sqrt(2)) for m, s in zip(means, sds)])))
        return Interval(*(_quantile(weights, means, sds, q) for q in (0.5, 0.025, 0.975)), below)

    league = {(a, b): interval(_contrast(a, b, place, len(others))) for a in names for b in names if a != b}
    density = np.exp(logs_ - logs_.max())
    cum = np.concatenate(([0.0], np.cumsum((density[1:] + density[:-1]) / 2 * np.diff(taus))))
    cum /= cum[-1]
    tau_iv = Interval(*(float(np.interp(q, cum, taus)) for q in (0.5, 0.025, 0.975)), float("nan"))
    rng = np.random.default_rng(20261231)
    picks = rng.choice(len(taus), size=draws, p=weights)
    values = np.zeros((draws, len(names)))
    column = {n: i for i, n in enumerate(names)}
    for j in np.unique(picks):
        rows = np.flatnonzero(picks == j)
        b, cov = fits[j]
        sample = rng.multivariate_normal(b, cov, size=len(rows), method="cholesky")
        for n, i in place.items():
            values[rows, column[n]] = sample[:, i]
    order = np.argsort(-values if higher_is_better else values, axis=1)  # best first
    place_of = np.argsort(order, axis=1)
    k = len(names)
    ranks = {n: [float(np.mean(place_of[:, column[n]] == r)) for r in range(k)] for n in names}
    sucra = {n: float(sum((k - 1 - r) * p for r, p in enumerate(ranks[n])) / (k - 1)) for n in names}
    return BayesNetwork(league, tau_iv, ranks, sucra, scale)
