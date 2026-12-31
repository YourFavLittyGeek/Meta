"""Accuracy of a test: the bivariate model of sensitivity and specificity, with exact binomial counts.

logit(sensitivity) and logit(specificity) of the studies follow a joint normal distribution (Reitsma 2005, Chu and Cole 2006).
Fitted by maximum likelihood with the Laplace approximation, which equals R: lme4::glmer(cbind(yes, no) ~ 0 + group + (0 + group | study), binomial).
A fit that does not converge is an error, never a number.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from meta_engine.analysis.engine import _reg_beta_i, norm_ppf
from meta_engine.analysis.single_arm import exact_binomial_ci, expit

LEAST = 4
_FLAT = 1e-3  # a standard deviation below this is no spread at all
_FAILED = "The bivariate model did not converge on these numbers, so there is no result. This happens with few studies, or when nearly all have 0 false results. Look at the single studies instead, or ask a biostatistician."


@dataclass(frozen=True)
class Interval:
    value: float
    low: float
    high: float


@dataclass(frozen=True)
class StudyAccuracy:
    label: str
    tp: int
    fp: int
    fn: int
    tn: int
    sensitivity: Interval
    specificity: Interval


@dataclass(frozen=True)
class Accuracy:
    studies: list[StudyAccuracy]
    sensitivity: Interval
    specificity: Interval
    positive_ratio: Interval  # likelihood ratio of a positive result
    negative_ratio: Interval
    odds_ratio: Interval
    mean: list[float]  # logit sensitivity, logit specificity
    covariance: list[list[float]]  # of `mean`
    sd: list[float]  # between studies, on the logit scale
    correlation: float | None  # None when one of them does not vary
    log_likelihood: float
    curve: list[list[float]]  # false positive rate, sensitivity. Empty when it has no meaning
    confidence_region: list[list[float]]
    prediction_region: list[list[float]]
    warnings: list[str] = field(default_factory=list)


def _log1pexp(x: np.ndarray) -> np.ndarray:
    return np.logaddexp(0.0, x)


class _Model:
    """Minus the log-likelihood of (mean 1, mean 2, a, b, c), where [[a, 0], [b, c]] is the Cholesky factor of the covariance."""

    def __init__(self, yes: np.ndarray, total: np.ndarray) -> None:
        self.y, self.n = yes, total
        self.constant = sum(math.lgamma(n + 1) - math.lgamma(y + 1) - math.lgamma(n - y + 1) for y, n in zip(yes.ravel(), total.ravel()))

    def __call__(self, p: np.ndarray) -> float:
        y, n = self.y, self.n
        factor = np.array([[p[2], 0.0], [p[3], p[4]]])
        v = np.zeros_like(y)

        def penalised(v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            eta = p[:2] + v @ factor.T
            return np.sum(y * eta - n * _log1pexp(eta), axis=1) - 0.5 * np.sum(v * v, axis=1), eta

        value, eta = penalised(v)
        for _ in range(60):
            prob = 1 / (1 + np.exp(-np.clip(eta, -700, 700)))
            slope = (y - n * prob) @ factor - v
            curve = np.einsum("ji,kj,jl->kil", factor, n * prob * (1 - prob), factor) + np.eye(2)
            step = np.linalg.solve(curve, slope[..., None])[..., 0]
            if np.max(np.abs(step)) < 1e-11:
                break
            size = np.ones(len(y))
            for _ in range(30):  # the function is concave, so a shorter step always helps
                new, eta_new = penalised(v + size[:, None] * step)
                worse = new < value - 1e-12 * np.abs(value)
                if not worse.any():
                    break
                size[worse] /= 2
            v, value, eta = v + size[:, None] * step, new, eta_new
        prob = 1 / (1 + np.exp(-np.clip(eta, -700, 700)))
        curve = np.einsum("ji,kj,jl->kil", factor, n * prob * (1 - prob), factor) + np.eye(2)
        return -float(np.sum(value - 0.5 * np.log(np.linalg.det(curve)))) - self.constant

    def slopes(self, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Gradient and Hessian by central differences."""
        k, h = len(p), 1e-4
        at, unit = self(p), np.eye(k) * h
        up, down = np.array([self(p + u) for u in unit]), np.array([self(p - u) for u in unit])
        hessian = np.diag((up - 2 * at + down) / h**2)
        for i in range(k):
            for j in range(i):
                both = self(p + unit[i] + unit[j]) - self(p + unit[i] - unit[j]) - self(p - unit[i] + unit[j]) + self(p - unit[i] - unit[j])
                hessian[i, j] = hessian[j, i] = both / (4 * h * h)
        return (up - down) / (2 * h), hessian


def _minimise(model: _Model, start: np.ndarray) -> tuple[np.ndarray, float, np.ndarray, bool]:
    """Newton's method, held back where the function is not convex."""
    p, value, damping = start, model(start), 1e-3
    for _ in range(100):
        g, h = model.slopes(p)
        lowest = float(np.linalg.eigvalsh(h)[0])
        if np.max(np.abs(g)) < 1e-5 and lowest > -1e-3:
            return p, value, h, True
        for _ in range(40):
            step = -np.linalg.solve(h + np.eye(len(p)) * (max(0.0, -lowest) * 1.1 + damping), g)
            step *= min(1.0, 2.0 / float(np.max(np.abs(step))))
            new = model(p + step)
            if new < value:
                break
            damping *= 4
        else:
            return p, value, h, bool(np.max(np.abs(g)) < 1e-3 and lowest > -1e-2)
        p, value, damping = p + step, new, damping / 8
        if np.max(np.abs(p)) > 25:
            break  # on its way to infinity
    return p, value, np.eye(len(p)), False


def _fit(yes: np.ndarray, total: np.ndarray) -> tuple[np.ndarray, float, np.ndarray]:
    model = _Model(yes, total)
    logits = np.log((yes + 0.5) / (total - yes + 0.5))
    middle, spread = logits.mean(axis=0), np.maximum(logits.std(axis=0, ddof=1), 0.3)
    found = []
    # From several sides, so that a lower hill is not taken for the highest
    for r in (-0.6, 0.0, 0.6):
        found.append(_minimise(model, np.array([*middle, spread[0], r * spread[1], math.sqrt(1 - r * r) * spread[1]])))
    p, value, hessian, good = min(found, key=lambda f: f[1])
    if not good:
        raise ValueError(_FAILED)
    return p, value, hessian


def _region(mean: np.ndarray, cov: np.ndarray, k: int, alpha: float) -> list[list[float]]:
    """Points of the ellipse, as false positive rate and sensitivity."""
    d = k - 2
    radius = math.sqrt(d * (alpha ** (-2 / d) - 1))  # 2 times the F(2, k-2) quantile
    values, vectors = np.linalg.eigh(cov)
    half = vectors @ np.diag(np.sqrt(np.maximum(values, 0.0))) * radius
    out = []
    for t in np.linspace(0, 2 * math.pi, 73):
        a, b = mean + half @ np.array([math.cos(t), math.sin(t)])
        out.append([expit(-b), expit(a)])
    return out


def bivariate(rows: Sequence[tuple[str, int, int, int, int]], alpha: float = 0.05) -> Accuracy:
    """`rows`: name, true positives, false positives, false negatives, true negatives."""
    for name, tp, fp, fn, tn in rows:
        if min(tp, fp, fn, tn) < 0:
            raise ValueError(f"{name}: a count is below 0.")
        if not tp + fn or not tn + fp:
            raise ValueError(f"{name}: it needs people with the disease and people without it.")
    k = len(rows)
    if k < LEAST:
        raise ValueError(f"The bivariate model needs at least {LEAST} studies. There {'is' if k == 1 else 'are'} {k}.")
    n = np.array([r[1:] for r in rows], dtype=float)
    yes, total = np.column_stack([n[:, 0], n[:, 3]]), np.column_stack([n[:, 0] + n[:, 2], n[:, 3] + n[:, 1]])
    for i, what in enumerate(("sensitivity", "specificity")):
        if np.all(yes[:, i] == total[:, i]) or np.all(yes[:, i] == 0):
            raise ValueError(f"The {what} is the same extreme, 0% or 100%, in all studies, so this model cannot be fitted.")
    p, value, hessian = _fit(yes, total)
    try:
        cov = np.linalg.inv(hessian)[:2, :2]
    except np.linalg.LinAlgError:
        raise ValueError(_FAILED) from None
    if not np.all(np.isfinite(cov)) or min(cov[0, 0], cov[1, 1], np.linalg.det(cov)) <= 0 or max(cov[0, 0], cov[1, 1]) > 25:
        raise ValueError(_FAILED)
    mean, between = p[:2], np.array([[p[2] ** 2, p[2] * p[3]], [p[2] * p[3], p[3] ** 2 + p[4] ** 2]])
    sd = [math.sqrt(between[0, 0]), math.sqrt(between[1, 1])]
    flat = min(sd) < _FLAT
    correlation = None if flat else float(np.clip(between[0, 1] / (sd[0] * sd[1]), -1, 1))
    z = norm_ppf(1 - alpha / 2)
    sens, spec = expit(mean[0]), expit(mean[1])

    def ends(centre: float, slope: Sequence[float], share: bool = False) -> Interval:
        half = z * math.sqrt(float(np.array(slope) @ cov @ np.array(slope)))
        to = expit if share else math.exp
        return Interval(to(centre), to(centre - half), to(centre + half))

    warnings = []
    if k < 10:
        warnings.append(f"There are only {k} studies for a model with five unknowns, so the differences between studies are estimated poorly.")
    if flat or (correlation is not None and abs(correlation) > 0.999):
        warnings.append("The differences between studies are at the edge of what the model can estimate: a spread of 0, or a correlation of 1 or -1. Ask a biostatistician whether a simpler model fits better.")
    if correlation is not None and correlation > 0:
        warnings.append("Studies with a higher sensitivity also had a higher specificity. A different cut-off cannot explain that, so no summary curve is drawn. Look for other differences between the studies.")
    curve = []
    if correlation is not None and correlation <= 0:
        # Harbord 2007: the summary curve of Rutter and Gatsonis, from the bivariate model. Only over what the studies observed
        ratio = sd[0] / sd[1]
        rates = 1 - yes[:, 1] / total[:, 1]
        low, high = max(0.001, float(rates.min())), min(0.999, float(rates.max()))
        curve = [[float(x), expit(ratio * math.log(x / (1 - x)) + mean[0] + ratio * mean[1])] for x in np.linspace(low, high, 60)] if high > low else []
    studies = []
    for name, tp, fp, fn, tn in rows:
        parts = [Interval(a / (a + b), *exact_binomial_ci(a, a + b, alpha, _reg_beta_i)) for a, b in ((tp, fn), (tn, fp))]
        studies.append(StudyAccuracy(name, tp, fp, fn, tn, *parts))
    return Accuracy(
        studies, ends(mean[0], (1, 0), True), ends(mean[1], (0, 1), True),
        ends(math.log(sens / (1 - spec)), (1 - sens, spec)), ends(math.log((1 - sens) / spec), (-sens, spec - 1)), ends(float(mean[0] + mean[1]), (1, 1)),
        [float(m) for m in mean], cov.tolist(), sd, correlation, -value, curve, _region(mean, cov, k, alpha), _region(mean, cov + between, k, alpha), warnings,
    )


def per_thousand(result: Accuracy, prevalence: float) -> dict[str, Interval]:
    """What the pooled values mean for 1,000 people of whom this share has the disease."""
    if not 0 < prevalence < 1:
        raise ValueError("The share of people with the disease has to be between 0 and 100%.")
    ill, well, se, sp = prevalence * 1000, (1 - prevalence) * 1000, result.sensitivity, result.specificity
    return {
        "true_positive": Interval(ill * se.value, ill * se.low, ill * se.high), "false_negative": Interval(ill * (1 - se.value), ill * (1 - se.high), ill * (1 - se.low)),
        "true_negative": Interval(well * sp.value, well * sp.low, well * sp.high), "false_positive": Interval(well * (1 - sp.value), well * (1 - sp.high), well * (1 - sp.low)),
    }


@dataclass
class Deeks:
    slope: float
    p: float  # below 0.10 is taken as a sign of missing small studies
    k: int


def deeks_test(studies: Sequence[StudyAccuracy]) -> Deeks:
    """Deeks' funnel plot asymmetry test (Deeks, Macaskill and Irwig 2005), as in Stata's midas and R's mada:
    the log diagnostic odds ratio regressed on 1 / sqrt(effective sample size), weighted by that size."""
    if len(studies) < 5:
        raise ValueError("Deeks' test needs at least 5 studies")
    zero = [any(x == 0 for x in (s.tp, s.fp, s.fn, s.tn)) for s in studies]
    tp, fp, fn, tn = (np.array([getattr(s, k) + (0.5 if z else 0.0) for s, z in zip(studies, zero)]) for k in ("tp", "fp", "fn", "tn"))
    sick, well = tp + fn, fp + tn
    ess = 4 * sick * well / (sick + well)
    y, x = np.log(tp * tn / (fp * fn)), 1 / np.sqrt(ess)
    design = np.column_stack([np.ones_like(x), x])
    w = ess
    xtw = design.T * w
    beta = np.linalg.solve(xtw @ design, xtw @ y)
    resid = y - design @ beta
    k = len(y)
    sigma2 = float(np.sum(w * resid**2) / (k - 2))
    cov = sigma2 * np.linalg.inv(xtw @ design)
    t = float(beta[1] / math.sqrt(cov[1, 1]))
    from meta_engine.analysis.engine import t_sf_two_sided

    return Deeks(float(beta[1]), t_sf_two_sided(t, k - 2), k)
