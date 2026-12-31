"""More checks for small-study effects, beside Egger's test and trim-and-fill.

- A step-function selection model (Vevea and Hedges 1995), as metafor's selmodel(type = "stepfun", steps = c(0.025, 1)):
  studies with a one-sided p of 0.025 or more are published with relative chance delta. The pooled effect is
  re-estimated as if all studies had been published, with a likelihood-ratio test of delta = 1.
- PET and PEESE (Stanley and Doucouliagos 2014): weighted regressions of the effects on their standard errors and on
  their variances. The intercept is the effect of a study with no sampling error. PEESE is used when PET finds an effect.
- Rosenthal's fail-safe N, as metafor's fsn(): how many null studies would make the combined result not significant.
  The Cochrane Handbook advises against it, so it is shown with that warning.

None of these proves or rules out publication bias. They show how much the result could depend on it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from meta_engine.analysis.accuracy import _minimise, _Model
from meta_engine.analysis.engine import chi2_sf, norm_cdf, norm_ppf, t_sf_two_sided


@dataclass
class Selection:
    estimate: float  # on the scale of the calculation, like the log of a ratio
    se: float
    tau2: float
    delta: float  # the relative chance that a study with p >= 0.025 (one-sided) is published
    p_delta: float  # likelihood-ratio test of delta = 1
    side: str  # "greater" or "less": the direction counted as significant
    k_significant: int


@dataclass
class Regression:
    estimate: float  # the intercept: the effect of a study with no sampling error
    se: float
    p: float


@dataclass
class SmallStudy:
    selection: Selection | None
    selection_problem: str
    pet: Regression
    peese: Regression
    use_peese: bool  # PET found an effect (p < 0.05), so PEESE is the less biased one
    fail_safe_n: int


_STEP = 0.025


class _Selection:
    """Minus the log-likelihood of (mean, log tau, log delta) for the step-function model."""

    slopes = _Model.slopes

    def __init__(self, y: np.ndarray, v: np.ndarray, side: str, fixed: bool) -> None:
        self.y, self.v, self.fixed = y, v, fixed
        self.sign = 1.0 if side == "greater" else -1.0
        se = np.sqrt(v)
        p = 1 - np.array([norm_cdf(self.sign * a / b) for a, b in zip(y, se)])  # one-sided p of each study
        self.low = p >= _STEP  # in the interval with weight delta
        self.cut = self.sign * se * norm_ppf(1 - _STEP)  # where the effect becomes significant

    def __call__(self, q: np.ndarray) -> float:
        mu, tau2, delta = q[0], 0.0 if self.fixed else math.exp(2 * q[1]), math.exp(q[-1])
        s = np.sqrt(self.v + tau2)
        z = (self.y - mu) / s
        dens = -0.5 * z**2 - np.log(s)
        # Chance that a study would be significant, under the model
        above = np.array([1 - norm_cdf(self.sign * (c - mu) / si) for c, si in zip(self.cut, s)])
        above = np.clip(above, 1e-300, 1.0)
        a = above + delta * (1 - above)
        weight = np.where(self.low, math.log(delta), 0.0)
        return -float(np.sum(dens + weight - np.log(a)))


def selection_model(y: np.ndarray, v: np.ndarray, side: str, fixed: bool = False) -> Selection:
    model = _Selection(y, v, side, fixed)
    k_sig = int(np.sum(~model.low))
    if k_sig == 0 or k_sig == len(y):
        raise ValueError("every study is on one side of p = 0.025, so the model cannot tell how likely the others were to be published")
    w = 1 / v
    mu0 = float(np.sum(w * y) / np.sum(w))
    start = np.array([mu0, 0.0, 0.0]) if fixed else np.array([mu0, math.log(max(float(np.var(y)), 0.01)) / 2, 0.0])
    if fixed:
        model_fixed = _Fixed(model)
        found, value, hessian, good = _minimise(model_fixed, np.array([mu0, 0.0]))  # type: ignore[arg-type]
        params = np.array([found[0], -50.0, found[1]])
    else:
        found, value, hessian, good = min((_minimise(model, start + [0, d, 0]) for d in (0.0, -1.5, 1.0)), key=lambda f: f[1])  # type: ignore[arg-type]
        params = found
    if not good:
        raise ValueError("the selection model did not settle on an answer")
    if not fixed and math.exp(2 * params[1]) < 1e-8:  # tau² at its edge: its row would make the inverse unstable
        _, _, hessian, _ = _minimise(_Fixed(model), np.array([params[0], params[2]]))  # type: ignore[arg-type]
        cov = np.linalg.inv(hessian)
    else:
        cov = np.linalg.inv(hessian)
    # The same model with delta = 1 is the usual one: compare the two
    null = _Fixed(model, delta=False) if fixed else _NoDelta(model)
    _, null_value, _, _ = _minimise(null, np.array([mu0]) if fixed else start[:2])  # type: ignore[arg-type]
    lrt = max(0.0, 2 * (null_value - value))
    return Selection(
        estimate=float(params[0]), se=math.sqrt(max(cov[0, 0], 0.0)), tau2=0.0 if fixed else math.exp(2 * params[1]),
        delta=math.exp(params[-1]), p_delta=chi2_sf(lrt, 1), side=side, k_significant=k_sig,
    )


class _NoDelta:
    """The model with delta = 1: the ordinary random-effects likelihood."""

    slopes = _Model.slopes

    def __init__(self, full: _Selection) -> None:
        self.full = full

    def __call__(self, q: np.ndarray) -> float:
        return self.full(np.array([q[0], q[1], 0.0]))


class _Fixed:
    """With no spread between studies. With `delta` False also delta = 1."""

    slopes = _Model.slopes

    def __init__(self, full: _Selection, delta: bool = True) -> None:
        self.full, self.delta = full, delta

    def __call__(self, q: np.ndarray) -> float:
        return self.full(np.array([q[0], -50.0, q[1] if self.delta else 0.0]))  # tau² = exp(-100), which is 0


def _intercept(y: np.ndarray, x: np.ndarray, v: np.ndarray) -> Regression:
    """Weighted least squares of y on x with weights 1/v, its residual variance free, as lm(y ~ x, weights = 1/v)."""
    if float(np.ptp(x)) == 0.0:
        raise ValueError("all studies have the same standard error")
    w = 1 / v
    design = np.column_stack([np.ones(len(y)), x])
    xtwx = design.T @ (w[:, None] * design)
    beta = np.linalg.solve(xtwx, design.T @ (w * y))
    df = len(y) - 2
    sigma2 = float(np.sum(w * (y - design @ beta) ** 2)) / df
    se = math.sqrt(sigma2 * float(np.linalg.inv(xtwx)[0, 0]))
    return Regression(float(beta[0]), se, t_sf_two_sided(float(beta[0]) / se, df) if se > 0 else 1.0)


def fail_safe_n(y: np.ndarray, v: np.ndarray, alpha: float = 0.05) -> int:
    """Rosenthal's fail-safe N, as metafor's fsn(type = "Rosenthal"): null studies that would make Stouffer's sum not significant."""
    z = y / np.sqrt(v)
    return max(0, math.ceil((float(np.sum(z)) / norm_ppf(1 - alpha)) ** 2 - len(y)))  # one-sided, as Rosenthal (1979)


def small_study(y: list[float], v: list[float], pooled: float, fixed: bool = False) -> SmallStudy:
    yy, vv = np.asarray(y, dtype=float), np.asarray(v, dtype=float)
    side = "greater" if pooled >= 0 else "less"  # results in the direction of the pooled effect count as significant
    selection, problem = None, ""
    try:
        selection = selection_model(yy, vv, side, fixed)
    except (ValueError, np.linalg.LinAlgError) as exc:
        problem = f"The selection model could not be fitted: {exc}."
    pet, peese = _intercept(yy, np.sqrt(vv), vv), _intercept(yy, vv, vv)  # raise for equal standard errors, which the caller reports
    return SmallStudy(selection, problem, pet, peese, pet.p < 0.05, fail_safe_n(yy, vv))


# --- Begg and Mazumdar's rank correlation test -------------------------------------------------


@dataclass(frozen=True)
class RankTest:
    tau: float  # Kendall's tau between the standardised effects and their variances
    p: float
    exact: bool


def _mahonian(n: int) -> list[int]:
    """How many orderings of n items have each number of discordant pairs."""
    counts = [1]
    for m in range(2, n + 1):
        new = [0] * (len(counts) + m - 1)
        running = 0
        for k in range(len(new)):
            running += counts[k] if k < len(counts) else 0
            if k - m >= 0:
                running -= counts[k - m]
            new[k] = running
        counts = new
    return counts


def kendall(x: np.ndarray, y: np.ndarray) -> RankTest:
    """Kendall's tau and its two-sided p value as R's cor.test(method = "kendall"): exact below 50 pairs without ties, otherwise tau-b and the normal approximation."""
    n = len(x)
    if n < 3:
        raise ValueError("The rank correlation needs at least 3 studies.")
    concordant = discordant = 0
    for i in range(n):
        for j in range(i + 1, n):
            s = np.sign(x[i] - x[j]) * np.sign(y[i] - y[j])
            concordant += s > 0
            discordant += s < 0
    s_stat = concordant - discordant
    tie_x = [c for c in np.unique(x, return_counts=True)[1] if c > 1]
    tie_y = [c for c in np.unique(y, return_counts=True)[1] if c > 1]
    pairs = n * (n - 1) / 2
    if n < 50 and not tie_x and not tie_y:
        counts = _mahonian(n)
        total = sum(counts)
        # concordant pairs T: T = pairs - inversions; P(T <= t) from the count of orderings
        t = int(concordant)
        cdf = lambda q: sum(counts[int(pairs) - k] for k in range(0, q + 1)) / total  # noqa: E731
        p = cdf(t) if t <= pairs / 2 else 1 - cdf(t - 1)
        return RankTest(s_stat / pairs, min(1.0, 2 * p), True)
    tx, ty = sum(c * (c - 1) / 2 for c in tie_x), sum(c * (c - 1) / 2 for c in tie_y)
    tau_b = s_stat / math.sqrt((pairs - tx) * (pairs - ty))
    var = (n * (n - 1) * (2 * n + 5) - sum(c * (c - 1) * (2 * c + 5) for c in tie_x) - sum(c * (c - 1) * (2 * c + 5) for c in tie_y)) / 18
    var += sum(c * (c - 1) * (c - 2) for c in tie_x) * sum(c * (c - 1) * (c - 2) for c in tie_y) / (9 * n * (n - 1) * (n - 2))
    var += sum(c * (c - 1) for c in tie_x) * sum(c * (c - 1) for c in tie_y) / (2 * n * (n - 1))
    z = s_stat / math.sqrt(var)
    return RankTest(tau_b, math.erfc(abs(z) / math.sqrt(2)), False)


def rank_test(y: np.ndarray, v: np.ndarray) -> RankTest:
    """Begg and Mazumdar (1994), as metafor's ranktest(): effects standardised against the fixed-effect estimate, against their variances."""
    y, v = np.asarray(y, dtype=float), np.asarray(v, dtype=float)
    w = 1 / v
    mu, var_mu = float(np.sum(w * y) / np.sum(w)), float(1 / np.sum(w))
    return kendall((y - mu) / np.sqrt(v - var_mu), v)


# --- p-curve, p-uniform and the Copas selection model -------------------------------------------
#
# - p-curve (Simonsohn, Nelson and Simmons 2014; Simonsohn, Simmons and Nelson 2015), as the p-curve app 4.06 does it for
#   z tests: of the results that are significant (two-sided p < 0.05) in the direction of the pooled effect, is the curve of
#   their p values right-skewed (Stouffer's test of p / 0.05), and is it flatter than with 33% power?
# - p-uniform (van Assen, van Aert and Wicherts 2015), as puniform(method = "P"): the effect at which the significant
#   results' p values, given that they are significant, are uniform. Their sum then follows the Irwin-Hall distribution.
# - The Copas selection model (Copas and Shi 2000, 2001), in the way of metasens::copas(), with rho held to ±0.95 where metasens allows ±0.9999: the chance that a study is published
#   grows with its precision. For each assumed chance that the least precise study was published, the pooled effect is
#   estimated again. It is a sensitivity analysis, not a correction.

_Z = norm_ppf(0.975)
_NCP33 = _Z - norm_ppf(2 / 3)  # the shift of a z test that is significant one time in three


@dataclass(frozen=True)
class PCurve:
    k: int  # significant results in the direction of the pooled effect
    z_skew: float
    p_skew: float  # small: the curve is right-skewed, so the results hold evidential value
    z_flat: float
    p_flat: float  # small: the curve is flatter than with 33% power, so evidential value is inadequate
    p_skew_half: float | None  # the same test with p < 0.025 only, which is harder to game


def p_curve(y: np.ndarray, v: np.ndarray, pooled: float) -> PCurve:
    sign = 1.0 if pooled >= 0 else -1.0
    z = sign * np.asarray(y, dtype=float) / np.sqrt(np.asarray(v, dtype=float))
    z = z[z > _Z]
    if len(z) < 2:
        raise ValueError("p-curve needs at least 2 significant results in the direction of the pooled effect")
    p = np.array([2 * (1 - norm_cdf(float(x))) for x in z])
    pp = np.clip(p / 0.05, 1e-15, 1 - 1e-15)
    z_skew = float(np.sum([norm_ppf(float(x)) for x in pp]) / math.sqrt(len(z)))
    # Under 33% power: the chance that a significant result is at least this significant
    f33 = np.clip(np.array([3 * (1 - norm_cdf(float(x) - _NCP33)) for x in z]), 1e-15, 1 - 1e-15)
    z_flat = float(np.sum([norm_ppf(float(1 - x)) for x in f33]) / math.sqrt(len(z)))
    half = p[p < 0.025]
    p_half = norm_cdf(float(np.sum([norm_ppf(float(min(max(x / 0.025, 1e-15), 1 - 1e-15))) for x in half]) / math.sqrt(len(half)))) if len(half) >= 2 else None
    return PCurve(len(z), z_skew, norm_cdf(z_skew), z_flat, norm_cdf(z_flat), p_half)


def _irwin_hall_cdf(x: float, n: int) -> float:
    """The chance that the sum of n uniform values is at most x. Exact for small n, normal for large ones."""
    if x <= 0:
        return 0.0
    if x >= n:
        return 1.0
    if n > 30:
        return norm_cdf((x - n / 2) / math.sqrt(n / 12))
    if x > n / 2:  # the sum of alternating terms loses its digits near n: the curve is symmetric
        return 1.0 - _irwin_hall_cdf(n - x, n)
    return sum((-1) ** j * math.comb(n, j) * (x - j) ** n for j in range(int(math.floor(x)) + 1)) / math.factorial(n)


@dataclass(frozen=True)
class PUniform:
    k: int
    estimate: float  # on the scale of the calculation
    ci_lower: float | None
    ci_upper: float | None
    p_effect: float  # test of no effect, from the significant results only


def p_uniform(y: np.ndarray, v: np.ndarray, pooled: float) -> PUniform:
    sign = 1.0 if pooled >= 0 else -1.0
    yy, se = sign * np.asarray(y, dtype=float), np.sqrt(np.asarray(v, dtype=float))
    keep = yy / se > _Z
    yy, se = yy[keep], se[keep]
    k = len(yy)
    if k < 2:
        raise ValueError("p-uniform needs at least 2 significant results in the direction of the pooled effect")
    cut = _Z * se

    def total(delta: float) -> float:
        # Each significant result's p value given that it is significant, if the effect were delta
        top = np.array([1 - norm_cdf((a - delta) / s) for a, s in zip(yy, se)])
        bottom = np.array([1 - norm_cdf((c - delta) / s) for c, s in zip(cut, se)])
        return float(np.sum(np.clip(top / np.clip(bottom, 1e-300, None), 0.0, 1.0)))

    def solve(target: float) -> float | None:
        low, high = float(np.min(yy - 10 * se)) - 1.0, float(np.max(yy + 10 * se)) + 1.0
        if not total(low) <= target <= total(high):
            return None
        for _ in range(200):
            mid = (low + high) / 2
            low, high = (mid, high) if total(mid) < target else (low, mid)
        return (low + high) / 2

    def at(probability: float) -> float:  # the sum that the Irwin-Hall distribution leaves below it with this chance
        low, high = 0.0, float(k)
        for _ in range(100):
            mid = (low + high) / 2
            low, high = (mid, high) if _irwin_hall_cdf(mid, k) < probability else (low, mid)
        return (low + high) / 2

    estimate = solve(k / 2)
    if estimate is None:
        raise ValueError("p-uniform found no effect at which the significant results fit")
    # The sum grows with the effect, so the interval runs from where it is low to where it is high
    lower, upper = solve(at(0.025)), solve(at(0.975))
    if sign < 0:
        estimate, lower, upper = -estimate, None if upper is None else -upper, None if lower is None else -lower
    return PUniform(k, estimate, lower, upper, _irwin_hall_cdf(total(0.0), k))


class _Copas:
    """Minus the log-likelihood of (mean, log tau, atanh rho) for given gamma0 and gamma1."""

    slopes = _Model.slopes

    def __init__(self, y: np.ndarray, s: np.ndarray, gamma0: float, gamma1: float) -> None:
        self.y, self.s = y, s
        self.u = gamma0 + gamma1 / s
        self.log_selected = np.array([math.log(max(norm_cdf(float(u)), 1e-300)) for u in self.u])

    def __call__(self, q: np.ndarray) -> float:
        mu, tau, rho = q[0], math.exp(q[1]), 0.95 * math.tanh(q[2])  # held off ±1, where the likelihood has no maximum
        sd = np.sqrt(tau**2 + self.s**2)
        r = rho * self.s / sd
        v = (self.u + r * (self.y - mu) / sd) / np.sqrt(1 - r**2)
        return -float(np.sum(-np.log(sd) - 0.5 * ((self.y - mu) / sd) ** 2 + np.array([math.log(max(norm_cdf(float(x)), 1e-300)) for x in v]) - self.log_selected))


class _NoSpread:
    """The Copas model with no spread between studies: (mean, atanh rho)."""

    slopes = _Model.slopes

    def __init__(self, model: _Copas) -> None:
        self.model = model

    def __call__(self, q: np.ndarray) -> float:
        return self.model(np.array([q[0], -20.0, q[1]]))


@dataclass(frozen=True)
class CopasRow:
    published: float  # the assumed chance that the least precise study was published
    estimate: float
    se: float
    missing: float  # studies that would not have been published, as the model sees it
    rho: float


def copas(y: np.ndarray, v: np.ndarray, chances: tuple[float, ...] = (0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3)) -> list[CopasRow]:
    """For each chance that the least precise study was published, with the most precise one published at 99%."""
    yy, s = np.asarray(y, dtype=float), np.sqrt(np.asarray(v, dtype=float))
    if len(yy) < 5 or float(np.max(s) / np.min(s)) < 1.5:
        raise ValueError("the Copas model needs at least 5 studies whose standard errors differ clearly")
    w = 1 / s**2
    mu0 = float(np.sum(w * yy) / np.sum(w))
    q = float(np.sum(w * (yy - mu0) ** 2))
    tau0 = math.sqrt(max(0.01, (q - (len(yy) - 1)) / (np.sum(w) - np.sum(w**2) / np.sum(w))))
    rows, start = [], np.array([mu0, math.log(tau0), 0.0])
    top = norm_ppf(0.99)
    for chance in chances:
        # Solve gamma0 + gamma1 / s_min = probit(0.99) and gamma0 + gamma1 / s_max = probit(chance)
        a, b = 1 / float(np.min(s)), 1 / float(np.max(s))
        gamma1 = (top - norm_ppf(chance)) / (a - b)
        gamma0 = top - gamma1 * a
        model = _Copas(yy, s, gamma0, gamma1)
        tries = []
        for d in (0.0, -2.0):
            for r in (-1.0, 0.0, 1.0):
                found, value, hessian, good = _minimise(model, start + [0, d, r])  # type: ignore[arg-type]
                if math.exp(found[1]) < 1e-3:  # tau at its edge, where the likelihood is flat: fit it without spread
                    two, value, hessian, good = _minimise(_NoSpread(model), np.array([found[0], found[2]]))  # type: ignore[arg-type]
                    found = np.array([two[0], -20.0, two[1]])
                if good:
                    tries.append((value, found, hessian))
        for r in (-1.0, 0.0, 1.0):  # and with no spread from the start
            two, value, hessian, good = _minimise(_NoSpread(model), np.array([mu0, r]))  # type: ignore[arg-type]
            if good:
                tries.append((value, np.array([two[0], -20.0, two[1]]), hessian))
        if not tries:
            continue
        _, found, hessian = min(tries, key=lambda t: t[0])
        try:
            se = math.sqrt(max(float(np.linalg.inv(hessian)[0, 0]), 0.0))
        except np.linalg.LinAlgError:
            continue
        missing = float(np.sum([(1 - norm_cdf(float(u))) / max(norm_cdf(float(u)), 1e-12) for u in model.u]))
        rows.append(CopasRow(chance, float(found[0]), se, missing, 0.95 * math.tanh(float(found[2]))))
        start = found
    if not rows:
        raise ValueError("the Copas model did not settle on an answer")
    return rows
