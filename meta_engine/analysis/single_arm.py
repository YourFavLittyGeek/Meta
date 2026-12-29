"""Single-arm (proportion and mean) helpers: transformations, exact intervals, and the binomial GLMM.

Reference values from R `metafor` are in `tests/reference/single_arm_metafor.json`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import numpy as np

from meta_engine.analysis.models import EffectMeasure

PROPORTION_MEASURES = {EffectMeasure.PLOGIT, EffectMeasure.PFT}
SINGLE_ARM_MEASURES = PROPORTION_MEASURES | {EffectMeasure.MEAN, EffectMeasure.IR}

_NODES, _WEIGHTS = np.polynomial.hermite.hermgauss(15)


def expit(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x)) if x >= 0 else math.exp(x) / (1.0 + math.exp(x))


def harmonic_mean(values: Sequence[float]) -> float:
    return len(values) / sum(1.0 / v for v in values)


def freeman_tukey(events: float, total: float) -> float:
    return 0.5 * (math.asin(math.sqrt(events / (total + 1.0))) + math.asin(math.sqrt((events + 1.0) / (total + 1.0))))


def _inverse_freeman_tukey(x: float, n: float) -> float:
    """Miller (1978) inversion, clamped to the attainable range."""
    if x <= freeman_tukey(0.0, n):
        return 0.0
    if x >= freeman_tukey(n, n):
        return 1.0
    s = math.sin(2.0 * x)
    inner = 1.0 - (s + (s - 1.0 / s) / n) ** 2
    return 0.5 * (1.0 - math.copysign(1.0, math.cos(2.0 * x)) * math.sqrt(max(0.0, inner)))


def back_transform(measure: EffectMeasure, value: float, n_harmonic: float | None = None) -> float:
    if measure == EffectMeasure.PLOGIT:
        return expit(value)
    if measure == EffectMeasure.PFT:
        assert n_harmonic is not None
        return _inverse_freeman_tukey(value, n_harmonic)
    if measure == EffectMeasure.ZCOR:
        return math.tanh(value)
    return value


def exact_binomial_ci(
    events: int, total: int, alpha: float, beta_cdf: Callable[[float, float, float], float]
) -> tuple[float, float]:
    """Clopper-Pearson interval."""

    def quantile(p: float, a: float, b: float) -> float:
        lo, hi = 0.0, 1.0
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            if beta_cdf(mid, a, b) < p:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    lower = 0.0 if events == 0 else quantile(alpha / 2.0, events, total - events + 1.0)
    upper = 1.0 if events == total else quantile(1.0 - alpha / 2.0, events + 1.0, total - events)
    return lower, upper


def _glmm_loglik(mu: float, tau: float, x: np.ndarray, n: np.ndarray) -> float:
    """Marginal log-likelihood (up to a constant) by adaptive Gauss-Hermite quadrature."""

    def joint(u: np.ndarray, xx: np.ndarray, nn: np.ndarray) -> np.ndarray:
        eta = mu + tau * u
        return xx * eta - nn * np.logaddexp(0.0, eta) - 0.5 * u * u

    # Mode of each study's concave integrand, by step-halving Newton
    u = np.zeros_like(x)
    cur = joint(u, x, n)
    for _ in range(100):
        p = 1.0 / (1.0 + np.exp(-(mu + tau * u)))
        step = (tau * (x - n * p) - u) / (tau * tau * n * p * (1.0 - p) + 1.0)
        for _ in range(30):
            new = joint(u + step, x, n)
            worse = new < cur - 1e-12
            if not worse.any():
                break
            step = np.where(worse, 0.5 * step, step)
        u, cur = u + step, new
        if np.max(np.abs(step)) < 1e-10:
            break
    p = 1.0 / (1.0 + np.exp(-(mu + tau * u)))
    sd = 1.0 / np.sqrt(tau * tau * n * p * (1.0 - p) + 1.0)
    pts = u[:, None] + math.sqrt(2.0) * sd[:, None] * _NODES
    log_terms = joint(pts, x[:, None], n[:, None]) + _NODES**2 + np.log(_WEIGHTS)
    peak = log_terms.max(axis=1)
    return float(np.sum(peak + np.log(np.exp(log_terms - peak[:, None]).sum(axis=1)) + np.log(sd)))


def _maximize_2d(func: Callable[[float, float], float], start: tuple[float, float]) -> tuple[float, float]:
    """Nelder-Mead in two dimensions, restarted once to guard against a collapsed simplex."""
    best = np.array(start, dtype=float)
    for size in (0.5, 0.05):
        pts = [best, best + [size, 0.0], best + [0.0, size]]
        simplex = sorted(((-func(*p), p) for p in pts), key=lambda t: t[0])
        for _ in range(400):
            if max(float(np.max(np.abs(p - simplex[0][1]))) for _, p in simplex[1:]) < 1e-8:
                break
            centroid = 0.5 * (simplex[0][1] + simplex[1][1])
            worst = simplex[2][1]

            def at(coef: float) -> tuple[float, np.ndarray]:
                p = centroid + coef * (centroid - worst)
                return -func(*p), p

            trial = at(1.0)
            if trial[0] < simplex[0][0]:
                expanded = at(2.0)
                trial = expanded if expanded[0] < trial[0] else trial
            elif trial[0] >= simplex[1][0]:
                trial = at(0.5 if trial[0] < simplex[2][0] else -0.5)
                if trial[0] >= simplex[2][0]:
                    b = simplex[0][1]
                    shrunk = [b + 0.5 * (p - b) for _, p in simplex[1:]]
                    simplex = sorted([simplex[0], *((-func(*p), p) for p in shrunk)], key=lambda t: t[0])
                    continue
            simplex = sorted([*simplex[:2], trial], key=lambda t: t[0])
        best = simplex[0][1]
    return float(best[0]), float(best[1])


def fit_binomial_glmm(events: Sequence[int], totals: Sequence[int], *, random: bool = True) -> tuple[float, float, float]:
    """Maximum-likelihood random-intercept logistic model. Returns (mean logit, SE, tau²)."""
    x = np.array(events, dtype=float)
    n = np.array(totals, dtype=float)
    sx, sn = float(x.sum()), float(n.sum())
    if sx == 0.0 or sx == sn:
        raise ValueError("The GLMM cannot be estimated when every study reports 0% or every study reports 100%.")
    mu0 = math.log(sx / (sn - sx))
    common = (mu0, math.sqrt(1.0 / sx + 1.0 / (sn - sx)), 0.0)
    if not random or len(x) < 2:
        return common

    def loglik(mu: float, tau: float) -> float:
        return _glmm_loglik(mu, abs(tau), x, n)

    mu, tau = _maximize_2d(loglik, (mu0, 0.5))
    tau = abs(tau)
    if tau < 1e-4 or loglik(mu0, 0.0) >= loglik(mu, tau):
        return common

    # SE from the observed information for (mu, tau); a tiny tau leaves no room for a central difference
    h = min(1e-3, tau / 2.0)
    f0 = loglik(mu, tau)
    h_mm = (loglik(mu + h, tau) - 2.0 * f0 + loglik(mu - h, tau)) / h**2
    h_tt = (loglik(mu, tau + h) - 2.0 * f0 + loglik(mu, tau - h)) / h**2
    h_mt = (
        loglik(mu + h, tau + h) - loglik(mu + h, tau - h) - loglik(mu - h, tau + h) + loglik(mu - h, tau - h)
    ) / (4.0 * h**2)
    info = -h_mm - (h_mt * h_mt / -h_tt if h_tt < 0.0 else 0.0)
    return mu, math.sqrt(1.0 / info), tau * tau
