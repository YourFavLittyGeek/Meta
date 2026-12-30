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
