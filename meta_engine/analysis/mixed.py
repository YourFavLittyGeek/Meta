"""Random-effects models for results that depend on each other: networks of treatments, several results from one study, and dose-response.

All three are one linear model. The results of a study have a known covariance S, and the model adds a covariance between
studies that is estimated by restricted maximum likelihood (REML). Compared with R in tests/test_phase51_models.py:
netmeta for networks, metafor's rma.mv() and robust() for several results, and dosresmeta for dose-response.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np

from meta_engine.analysis.accuracy import _minimise, _Model
from meta_engine.analysis.engine import chi2_sf, norm_ppf, norm_sf_two_sided, t_crit, t_sf_two_sided

_FAILED = "The model did not converge on these numbers, so there is no result. Check them for mistakes, or ask a biostatistician."
_Z = norm_ppf(0.975)


@dataclass
class Block:
    """One study: its results, what they measure in terms of the unknowns, and the covariance of their errors."""

    name: str
    y: np.ndarray
    x: np.ndarray
    s: np.ndarray


@dataclass
class Fit:
    b: np.ndarray
    cov: np.ndarray
    between: list[np.ndarray]  # for each study
    theta: np.ndarray
    q: float  # with no differences between studies
    df: int


def _gls(blocks: Sequence[Block], between: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray, float, float]:
    p = blocks[0].x.shape[1]
    a, c, logs, yy = np.zeros((p, p)), np.zeros(p), 0.0, 0.0
    for block, more in zip(blocks, between):
        factor = np.linalg.cholesky(block.s + more)
        x, y = np.linalg.solve(factor, block.x), np.linalg.solve(factor, block.y)
        a, c, yy = a + x.T @ x, c + x.T @ y, yy + float(y @ y)
        logs += 2 * float(np.sum(np.log(np.diag(factor))))
    cov = np.linalg.inv(a)
    b = cov @ c
    return b, cov, yy - float(c @ b), logs + float(np.linalg.slogdet(a)[1])


class _Reml:
    """Minus the restricted log-likelihood."""

    slopes = _Model.slopes

    def __init__(self, blocks: Sequence[Block], between: Callable[[np.ndarray, Block], np.ndarray]) -> None:
        self.blocks, self.between = blocks, between

    def __call__(self, p: np.ndarray) -> float:
        try:
            _, _, rest, logs = _gls(self.blocks, [self.between(p, b) for b in self.blocks])
        except np.linalg.LinAlgError:
            return math.inf
        return 0.5 * (rest + logs)


def fit(blocks: Sequence[Block], between: Callable[[np.ndarray, Block], np.ndarray], starts: Sequence[Sequence[float]]) -> Fit:
    """`between` gives the covariance between studies for the unknowns theta, which count in units of the usual standard error."""
    p, total = blocks[0].x.shape[1], sum(len(b.y) for b in blocks)
    if np.linalg.matrix_rank(np.vstack([b.x for b in blocks])) < p:
        raise ValueError("These studies are too few, or too alike, for this model.")
    # In units of the usual standard error and of each column, so that the size of the numbers makes no difference
    unit = math.sqrt(float(np.mean(np.concatenate([np.diag(b.s) for b in blocks]))))
    scaled = [Block(b.name, b.y / unit, b.x, b.s / unit**2) for b in blocks]
    none = [np.zeros_like(b.s) for b in blocks]
    b0, _, q, _ = _gls(scaled, none)
    if total == p:
        theta, extra = np.zeros(len(starts[0])), none
    else:
        model = _Reml(scaled, between)
        found = [_minimise(model, np.array(s, dtype=float)) for s in starts]  # type: ignore[arg-type]
        good = [f for f in found if f[3]]
        if not good:
            raise ValueError(_FAILED)
        theta = min(good, key=lambda f: f[1])[0]
        extra = [between(theta, b) for b in scaled]
        if min(f[1] for f in found) < model(theta) - 1e-4:  # it was lower somewhere, and did not settle there
            raise ValueError(_FAILED)
    b, cov, _, _ = _gls(scaled, extra)
    return Fit(b * unit, cov * unit**2, [e * unit**2 for e in extra], theta * unit, q, total - p)


# ---- Networks of treatments ----


@dataclass
class Estimate:
    value: float
    se: float
    low: float
    high: float
    p: float


def _estimate(value: float, se: float, df: int | None = None) -> Estimate:
    if df is None:
        return Estimate(value, se, value - _Z * se, value + _Z * se, norm_sf_two_sided(value / se))
    half = t_crit(0.05, df) * se
    return Estimate(value, se, value - half, value + half, t_sf_two_sided(value / se, df))


@dataclass
class Arm:
    study: str
    treatment: str
    y: float
    v: float
    people: float = 0


@dataclass
class Side:
    """What the studies that compare two treatments say, and what the rest of the network says."""

    a: str
    b: str
    studies: int
    direct: Estimate
    indirect: Estimate | None  # None when nothing else in the network says anything
    network: Estimate
    p: float | None


@dataclass
class Network:
    treatments: list[str]
    reference: str
    studies: int
    people: dict[str, float]
    edges: dict[tuple[str, str], int]
    tau: float
    q: float
    df: int
    p: float | None
    i2: float
    q_within: float
    df_within: int
    q_between: float
    df_between: int
    p_between: float | None
    league: dict[tuple[str, str], Estimate]  # the first compared with the second
    scores: dict[str, float]  # P-scores, when a higher value is better
    sides: list[Side]
    warnings: list[str] = field(default_factory=list)


def _groups(edges: Sequence[tuple[str, str]], names: Sequence[str]) -> list[set[str]]:
    groups = [{n} for n in names]
    for a, b in edges:
        ga, gb = next(g for g in groups if a in g), next(g for g in groups if b in g)
        if ga is not gb:
            ga |= gb
            groups.remove(gb)
    return groups


def _design(arms: Sequence[Arm], place: dict[str, int]) -> Block:
    """Everything against the first arm of the study, whose error is in all of the comparisons."""
    first, rest = arms[0], arms[1:]
    x = np.zeros((len(rest), len(place)))
    for i, arm in enumerate(rest):
        if arm.treatment in place:
            x[i, place[arm.treatment]] = 1
        if first.treatment in place:
            x[i, place[first.treatment]] -= 1
    return Block(first.study, np.array([a.y - first.y for a in rest]), x, np.diag([a.v for a in rest]) + first.v)


def _common(theta: np.ndarray, block: Block) -> np.ndarray:
    """The same spread for every comparison, so half of it is shared by two comparisons with one arm in common."""
    k = len(block.y)
    return theta[0] ** 2 * (np.eye(k) + np.ones((k, k))) / 2


def network(arms: Sequence[Arm], reference: str) -> Network:
    by_study: dict[str, list[Arm]] = {}
    for arm in arms:
        by_study.setdefault(arm.study, []).append(arm)
    for name, found in by_study.items():
        if len(found) < 2:
            raise ValueError(f"{name}: it needs at least two treatments.")
        if len({a.treatment for a in found}) < len(found):
            raise ValueError(f"{name}: a treatment is there twice. Put its groups together first.")
    names = sorted({a.treatment for a in arms}, key=str.lower)
    if len(names) < 3:
        raise ValueError("A network needs at least three treatments. For two, use the usual analysis.")
    if reference not in names:
        raise ValueError("Choose a treatment to compare with.")
    edges = Counter(tuple(sorted((a.treatment, b.treatment), key=str.lower)) for found in by_study.values() for a, b in combinations(found, 2))
    groups = _groups(list(edges), names)  # type: ignore[arg-type]
    if len(groups) > 1:
        raise ValueError(f"The network is in {len(groups)} parts that no study connects: " + "; ".join(", ".join(sorted(g)) for g in groups) + ". Analyse each part on its own.")
    others = [n for n in names if n != reference]
    place = {n: i for i, n in enumerate(others)}
    blocks = [_design(found, place) for found in by_study.values()]
    made = fit(blocks, _common, [[0.1], [1.0], [3.0]])
    tau = abs(float(made.theta[0]))

    def compare(a: str, b: str) -> Estimate:
        c = np.zeros(len(others))
        if a in place:
            c[place[a]] += 1
        if b in place:
            c[place[b]] -= 1
        return _estimate(float(c @ made.b), math.sqrt(float(c @ made.cov @ c)))

    league = {(a, b): compare(a, b) for a in names for b in names if a != b}
    scores = {a: float(np.mean([0.5 * math.erfc(-league[a, b].value / league[a, b].se / math.sqrt(2)) for b in names if b != a])) for a in names}

    # Cochran's Q in two parts (Krahn 2013): between studies that compare the same treatments, and between such groups
    designs: dict[frozenset[str], list[list[Arm]]] = {}
    for found in by_study.values():
        designs.setdefault(frozenset(a.treatment for a in found), []).append(sorted(found, key=lambda a: a.treatment))
    q_within = 0.0
    for design, found_in in designs.items():
        inner = {n: i for i, n in enumerate(sorted(design)[1:])}
        same = [_design(f, inner) for f in found_in]
        q_within += _gls(same, [np.zeros_like(b.s) for b in same])[2]
    df_within = sum((len(f) - 1) * (len(d) - 1) for d, f in designs.items())
    df_between = made.df - df_within
    q_within = q_within if df_within else 0.0
    q_between = max(0.0, made.q - q_within) if df_between else 0.0

    sides = []
    for (a, b), count in sorted(edges.items(), key=lambda e: (e[0][0].lower(), e[0][1].lower())):
        rows = [(x.y - y.y, x.v + y.v + tau**2) for f in by_study.values() for x in f if x.treatment == a for y in f if y.treatment == b]
        weight = sum(1 / v for _, v in rows)
        direct, whole = _estimate(sum(d / v for d, v in rows) / weight, math.sqrt(1 / weight)), league[a, b]
        share = whole.se**2 / direct.se**2
        # With a study of three arms the share is only close to the truth: its other arms speak on both sides
        indirect = None if share > 1 - 1e-6 else _estimate((whole.value - share * direct.value) / (1 - share), whole.se / math.sqrt(1 - share))
        test = None if indirect is None else norm_sf_two_sided((direct.value - indirect.value) / math.hypot(direct.se, indirect.se))
        sides.append(Side(a, b, count, direct, indirect, whole, test))
    warnings = []
    if not df_between:
        warnings.append("No comparison has both direct and indirect evidence, so nothing here can show whether they agree.")
    if made.df and len(by_study) < 2 * len(others):
        warnings.append(f"{len(by_study)} studies are few for {len(names)} treatments, so the differences between studies are estimated poorly.")
    return Network(
        names, reference, len(by_study), {n: sum(a.people for a in arms if a.treatment == n) for n in names}, dict(edges), tau, made.q, made.df,  # type: ignore[arg-type]
        chi2_sf(made.q, made.df) if made.df else None, max(0.0, 100 * (made.q - made.df) / made.q) if made.q > 0 else 0.0,
        q_within, df_within, q_between, df_between, chi2_sf(q_between, df_between) if df_between else None, league, scores, sides, warnings,
    )


def arms_of_contrasts(study: str, rows: Sequence[tuple[str, str, float, float]]) -> list[Arm]:
    """The arms behind the comparisons of one study: `rows` are first treatment, second, difference and its variance.

    Three arms give three comparisons, and the variance of each is the sum of the variances of its two arms."""
    names = list(dict.fromkeys(n for a, b, *_ in rows for n in (a, b)))
    pairs = {frozenset((a, b)) for a, b, *_ in rows}
    if len(pairs) < len(rows) or any(a == b for a, b, *_ in rows):
        raise ValueError(f"{study}: a comparison is there twice, or compares a treatment with itself.")
    if len(rows) != len(names) * (len(names) - 1) // 2:
        raise ValueError(f"{study}: with {len(names)} treatments, give all {len(names) * (len(names) - 1) // 2} comparisons between them.")
    if len(names) == 2:
        a, b, d, v = rows[0]
        return [Arm(study, a, d, v / 2), Arm(study, b, 0.0, v / 2)]
    sums, differences = np.zeros((len(rows), len(names))), np.zeros((len(rows), len(names)))
    for i, (a, b, *_) in enumerate(rows):
        sums[i, names.index(a)] = sums[i, names.index(b)] = 1
        differences[i, names.index(a)], differences[i, names.index(b)] = 1, -1
    v = np.linalg.lstsq(sums, np.array([r[3] for r in rows]), rcond=None)[0]
    if min(v) <= 0:
        raise ValueError(f"{study}: the intervals of its comparisons do not fit together. Check them.")
    y = np.linalg.lstsq(differences, np.array([r[2] for r in rows]), rcond=None)[0]
    if max(abs(differences @ y - np.array([r[2] for r in rows])) / np.sqrt([r[3] for r in rows])) > 0.25:
        raise ValueError(f"{study}: its comparisons contradict each other: two of them do not add up to the third. Check them.")
    return [Arm(study, n, float(a), float(b)) for n, a, b in zip(names, y, v)]


# ---- Several results from one study ----


@dataclass
class Several:
    studies: int
    results: int
    pooled: Estimate  # t distribution with the studies less one
    robust: Estimate  # the same value, with an error that does not trust the correlation
    tau_between: float
    tau_within: float
    i2_between: float
    i2_within: float
    q: float
    df: int
    p: float
    weights: list[float]
    rho: float
    warnings: list[str] = field(default_factory=list)


def several(rows: Sequence[tuple[str, float, float]], rho: float) -> Several:
    """`rows`: study, result and its variance. `rho`: how closely the errors of two results of one study go together."""
    if not 0 <= rho < 1:
        raise ValueError("The correlation has to be from 0 to below 1, for example 0.6.")
    names = list(dict.fromkeys(r[0] for r in rows))
    m, k = len(names), len(rows)
    if m < 3:
        raise ValueError("This needs at least three studies.")
    if k == m:
        raise ValueError("Every study has one result, so the usual analysis is right for them.")
    blocks = []
    for name in names:
        own = [(y, v) for n, y, v in rows if n == name]
        se = np.sqrt([v for _, v in own])
        blocks.append(Block(name, np.array([y for y, _ in own]), np.ones((len(own), 1)), np.outer(se, se) * (rho + (1 - rho) * np.eye(len(own)))))
    def between(t: np.ndarray, b: Block) -> np.ndarray:
        n = len(b.y)
        return t[0] ** 2 * np.ones((n, n)) + t[1] ** 2 * np.eye(n)

    made = fit(blocks, between, [[0.5, 0.5], [1.5, 0.2], [0.2, 1.5]])
    b, cov = float(made.b[0]), float(made.cov[0, 0])
    inverse = [np.linalg.inv(x.s + e) for x, e in zip(blocks, made.between)]
    scores = [float(np.sum(w @ (x.y - b))) for w, x in zip(inverse, blocks)]
    robust = math.sqrt(sum(s * s for s in scores) * m / (m - 1)) * cov
    plain = [np.linalg.inv(x.s) for x in blocks]
    total = sum(float(w.sum()) for w in plain)
    usual = (k - 1) / (sum(float(np.trace(w)) for w in plain) - sum(float((w.sum(axis=1) ** 2).sum()) for w in plain) / total)
    t1, t2 = (abs(float(t)) for t in made.theta)
    all_of_it = t1**2 + t2**2 + usual
    weights = np.concatenate([w.sum(axis=1) for w in inverse])
    order = {name: iter(weights[start:start + len(x.y)]) for name, x, start in zip(names, blocks, np.cumsum([0, *(len(x.y) for x in blocks)]))}
    warnings = []
    if m < 10:
        warnings.append(f"There are only {m} studies. Whether the results differ more between studies or inside them is hard to tell from so few.")
    return Several(
        m, k, _estimate(b, math.sqrt(cov), m - 1), _estimate(b, robust, m - 1) if robust > 0 else _estimate(b, math.sqrt(cov), m - 1), t1, t2, 100 * t1**2 / all_of_it, 100 * t2**2 / all_of_it,
        made.q, made.df, chi2_sf(made.q, made.df), [100 * float(next(order[r[0]])) / float(weights.sum()) for r in rows], rho, warnings,
    )


# ---- Dose-response ----


@dataclass
class DoseRow:
    study: str
    dose: float
    log_rr: float
    se: float | None  # None for the group that the others are compared with
    cases: float
    total: float  # people, or person-years


@dataclass
class DoseResponse:
    studies: int
    kind: str  # linear or spline
    knots: list[float]
    b: list[float]
    cov: list[list[float]]
    p: float
    p_curve: float | None  # whether a curve fits better than a line
    q: float
    df: int
    p_q: float | None
    tau: list[float]
    low: float
    high: float
    warnings: list[str] = field(default_factory=list)


def dose_basis(dose: float, knots: Sequence[float]) -> np.ndarray:
    """The dose, and with three knots the curved part of a restricted cubic spline (Harrell), which is straight outside of them."""
    if not knots:
        return np.array([dose])
    a, b, c = knots
    cube = lambda v: max(v, 0.0) ** 3  # noqa: E731
    return np.array([dose, (cube(dose - a) - cube(dose - b) * (c - a) / (c - b) + cube(dose - c) * (b - a) / (c - b)) / (c - a) ** 2])


def reconstruct(rows: Sequence[DoseRow], design: str) -> np.ndarray:
    """The covariance of the log ratios of one study, which share a reference group (Greenland and Longnecker 1992).

    The cases of each group are found again so that they fit the adjusted ratios and the totals. `design`: cc (case-control),
    ci (cohort with people) or ir (cohort with person-years)."""
    ratio, total, cases = np.array([math.exp(r.log_rr) for r in rows]), np.array([r.total for r in rows], dtype=float), float(sum(r.cases for r in rows))
    if design == "ir":
        found = ratio * total * cases / float((ratio * total).sum())
        size = 1 / found
    else:
        # R's dosresmeta reads the ratios as odds ratios here for cohorts too. We do the same, so that both give the same numbers
        def filled(odds: float) -> np.ndarray:
            return total * odds * ratio / (1 + odds * ratio)

        low, high = -40.0, 40.0
        for _ in range(200):
            middle = (low + high) / 2
            low, high = (middle, high) if filled(math.exp(middle)).sum() < cases else (low, middle)
        found = filled(math.exp((low + high) / 2))
        size = 1 / found + (1 / (total - found) if design == "cc" else -1 / total)
    at = next(i for i, r in enumerate(rows) if r.se is None)
    rest = [i for i in range(len(rows)) if i != at]
    se = np.array([rows[i].se for i in rest], dtype=float)
    spread = np.sqrt(size[rest] + size[at])
    shared = size[at] / np.outer(spread, spread)
    np.fill_diagonal(shared, 1.0)
    return shared * np.outer(se, se)


def dose_response(rows: Sequence[DoseRow], design: str, curve: bool) -> DoseResponse:
    by_study: dict[str, list[DoseRow]] = {}
    for r in rows:
        by_study.setdefault(r.study, []).append(r)
    if len(by_study) < 2:
        raise ValueError("This needs at least two studies.")
    for name, own in by_study.items():
        if sum(r.se is None for r in own) != 1:
            raise ValueError(f"{name}: exactly one group has to be the one the others are compared with. Leave its interval empty.")
        if len(own) < 2 or len({r.dose for r in own}) < len(own):
            raise ValueError(f"{name}: it needs at least two groups with different doses.")
        if any(r.cases <= 0 or r.total <= 0 or design != "ir" and r.cases >= r.total for r in own):
            raise ValueError(f"{name}: every group needs cases, and more people than cases.")
    doses = [r.dose for r in rows]
    knots = [float(k) for k in np.quantile(doses, (0.1, 0.5, 0.9))] if curve else []
    if knots and not knots[0] < knots[1] < knots[2]:
        raise ValueError("The doses are too alike for a curve. Use a straight line.")
    blocks, size = [], np.ones(1)
    for name, own in by_study.items():
        zero = next(r for r in own if r.se is None)
        rest = [r for r in own if r.se is not None]
        x = np.array([dose_basis(r.dose, knots) - dose_basis(zero.dose, knots) for r in rest])
        blocks.append(Block(name, np.array([r.log_rr - zero.log_rr for r in rest]), x, reconstruct(own, design)))
    size = np.sqrt(np.mean(np.vstack([b.x for b in blocks]) ** 2, axis=0))
    scaled = [Block(b.name, b.y, b.x / size, b.s) for b in blocks]
    if curve and sum(len(b.y) for b in blocks) < 2 + 3:
        raise ValueError("There are too few groups for a curve. Use a straight line.")

    def between(t: np.ndarray, block: Block) -> np.ndarray:
        factor = np.array([[t[0]]]) if not curve else np.array([[t[0], 0.0], [t[1], t[2]]])
        half = block.x @ factor
        return half @ half.T

    made = fit(scaled, between, [[0.3, 0.0, 0.3], [1.0, -0.5, 0.5], [1.0, 0.5, 0.5]] if curve else [[0.2], [1.0], [3.0]])
    b, cov = made.b / size, made.cov / np.outer(size, size)
    wald = float(b @ np.linalg.solve(cov, b))
    half = np.array([[made.theta[0]]]) if not curve else np.array([[made.theta[0], 0.0], [made.theta[1], made.theta[2]]])
    tau = np.sqrt(np.diag(half @ half.T)) / size
    warnings = []
    if curve and len(by_study) < 5:
        warnings.append(f"A curve from {len(by_study)} studies is very uncertain. Look at the straight line too.")
    return DoseResponse(
        len(by_study), "spline" if curve else "linear", knots, b.tolist(), cov.tolist(), chi2_sf(wald, len(b)), norm_sf_two_sided(float(b[1]) / math.sqrt(cov[1, 1])) if curve else None,
        made.q, made.df, chi2_sf(made.q, made.df) if made.df else None, tau.tolist(), min(doses), max(doses), warnings,
    )


def at_dose(r: DoseResponse, dose: float, reference: float) -> Estimate:
    """The log ratio of a dose compared with another one."""
    x = dose_basis(dose, r.knots) - dose_basis(reference, r.knots)
    se = math.sqrt(max(0.0, float(x @ np.array(r.cov) @ x)))
    return _estimate(float(x @ np.array(r.b)), se) if se else Estimate(0.0, 0.0, 0.0, 0.0, 1.0)
