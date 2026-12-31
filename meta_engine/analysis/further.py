"""Further calculations on a saved analysis: other tests for small-study effects, influence, cumulative results and meta-regression.

They read the effects of the analysis and never change it. Each one equals R: metafor's influence(), cumul() and rma(mods=), and meta's metabias().
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from meta_engine.analysis.engine import (
    _estimate_tau2_dl,
    _estimate_tau2_reml,
    _glmm_undefined,
    _pool_effects,
    _reg_beta_i,
    _wls,
    chi2_sf,
    t_crit,
    t_sf_two_sided,
)
from meta_engine.analysis.models import CIMethod, EffectMeasure, OutcomeType, Estimator, MetaAnalysisResult, ModelType, StudyEffect
from meta_engine.analysis.single_arm import SINGLE_ARM_MEASURES

LEAST_FOR_TESTS = 10


# --- Small-study effects of odds ratios ---------------------------------------------------------


@dataclass(frozen=True)
class AsymmetryTest:
    name: str
    t: float
    df: int
    p: float


def _regression_test(name: str, y: np.ndarray, x: np.ndarray, w: np.ndarray, coefficient: int) -> AsymmetryTest:
    design = np.column_stack([np.ones(len(y)), x])
    beta, xtwx, rss = _wls(y, w, design)
    df = len(y) - 2
    se = math.sqrt(rss / df * float(np.linalg.inv(xtwx)[coefficient, coefficient]))
    if se <= 0:
        raise ValueError("The studies lie exactly on a line, so this test cannot be calculated.")
    t = float(beta[coefficient]) / se
    return AsymmetryTest(name, t, df, t_sf_two_sided(t, df))


def odds_ratio_tests(result: MetaAnalysisResult) -> list[AsymmetryTest]:
    """Harbord 2006 (score test) and Peters 2006. For odds ratios, where Egger's test finds asymmetry that is not there."""
    if result.config.effect_measure != EffectMeasure.OR or result.config.outcome_type != OutcomeType.BINARY:
        raise ValueError("These tests are made for odds ratios from the counts of each group.")
    if result.k_included < LEAST_FOR_TESTS:
        raise ValueError(f"These tests need at least {LEAST_FOR_TESTS} studies.")
    a, n1, c, n2 = (np.array([float(s.raw_inputs[k]) for s in result.included_studies]) for k in ("events_treat", "total_treat", "events_ctrl", "total_ctrl"))
    n, events = n1 + n2, a + c
    v = n1 * n2 * events * (n - events) / (n * n * (n - 1))
    # Efficient score over its information, against its standard error
    harbord = _regression_test("Harbord", (a - n1 * events / n) / np.sqrt(v), np.sqrt(v), np.ones(len(a)), 0)
    fix = np.where((a == 0) | (c == 0) | (a == n1) | (c == n2), 0.5, 0.0)
    effect = np.log((a + fix) * (n2 - c + fix) / ((n1 - a + fix) * (c + fix)))
    peters = _regression_test("Peters", effect, 1 / n, 1 / (1 / events + 1 / (n - events)), 1)
    return [harbord, peters]


# --- Influence ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Influence:
    label: str
    residual: float  # how far the study is from the others, in standard errors
    dffits: float
    cook: float
    covariance_ratio: float
    tau2_without: float
    q_without: float
    weight: float
    marked: bool


def _spread(result: MetaAnalysisResult) -> Estimator:
    return Estimator.FE if result.config.estimator == Estimator.FE else result.config.estimator


def _tau2(kind: Estimator, y: np.ndarray, v: np.ndarray, x: np.ndarray | None = None) -> float:
    return 0.0 if kind == Estimator.FE else _estimate_tau2_dl(y, v, x) if kind == Estimator.DL else _estimate_tau2_reml(y, v, x)


def influence(result: MetaAnalysisResult) -> list[Influence]:
    config = result.config
    if config.estimator == Estimator.GLMM or config.fixed_method != Estimator.FE:
        raise ValueError("Influence is calculated for the inverse-variance methods only. This analysis works with the counts themselves.")
    k = result.k_included
    if k < 3:
        raise ValueError("Influence needs at least 3 studies.")
    kind = _spread(result)
    hartung = config.ci_method == CIMethod.HKSJ
    y, v = (np.array([getattr(s, f) for s in result.included_studies]) for f in ("estimate", "variance"))

    def fit(yy: np.ndarray, vv: np.ndarray) -> tuple[float, float, float, float, float]:
        """mean, its variance, tau², the Hartung-Knapp factor and Q"""
        tau2 = _tau2(kind, yy, vv)
        w = 1 / (vv + tau2)
        mean = float(np.sum(w * yy) / np.sum(w))
        factor = float(np.sum(w * (yy - mean) ** 2)) / (len(yy) - 1) if hartung else 1.0
        fixed = 1 / vv
        q = float(np.sum(fixed * (yy - np.sum(fixed * yy) / np.sum(fixed)) ** 2))
        return mean, factor / float(np.sum(w)), tau2, factor, q

    mean, var, tau2, _, _ = fit(y, v)
    if var <= 0:
        raise ValueError("All studies have the same effect, so none can stand out.")
    w = 1 / (v + tau2)
    hat = w / np.sum(w)
    out = []
    for i, s in enumerate(result.included_studies):
        rest = np.arange(k) != i
        m, var_i, tau2_i, factor, q = fit(y[rest], v[rest])
        total = factor * (v[i] + tau2_i) + var_i
        if factor <= 0 or total <= 0:
            raise ValueError(f"Without {s.label} all studies have the same effect, so influence cannot be calculated.")
        change = mean - m
        dffits = change / math.sqrt(factor * hat[i] * (v[i] + tau2_i))
        cook = change**2 / var
        # The standardised change of the mean, with all studies weighted by the tau² found without this one
        dfbetas = change / math.sqrt(factor / float(np.sum(1 / (v + tau2_i))))
        marked = abs(dffits) > 3 * math.sqrt(1 / (k - 1)) or chi2_sf(cook, 1) < 0.5 or hat[i] > 3 / k or abs(dfbetas) > 1
        out.append(Influence(s.label, (y[i] - m) / math.sqrt(total), dffits, cook, var_i / var, tau2_i, q, float(hat[i] * 100), bool(marked)))
    return out


# --- Cumulative ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    label: str
    year: int
    studies: int
    estimate: float  # as shown
    low: float
    high: float


def cumulative(result: MetaAnalysisResult, years: Mapping[str, int | None]) -> list[Step]:
    """The pooled result as it stood after each study, by year of publication. Studies of one year are ordered by name."""
    config = result.config
    if missing := [s.label for s in result.included_studies if not years.get(s.study_id)]:
        raise ValueError(f"The year of publication is missing for: {', '.join(missing)}.")
    ordered = sorted(result.included_studies, key=lambda s: (years[s.study_id], s.label.lower()))
    fixed, out = config.estimator == Estimator.FE, []
    for n in range(1, len(ordered) + 1):
        now: list[StudyEffect] = ordered[:n]
        if config.estimator == Estimator.GLMM and _glmm_undefined(now):
            continue  # nothing but 0% or 100% so far
        p, _ = _pool_effects(
            now, model=ModelType.FIXED if fixed else ModelType.RANDOM, estimator=config.fixed_method if fixed else config.estimator, alpha=config.alpha, ci_method=config.ci_method,
        )
        last = ordered[n - 1]
        out.append(Step(last.label, int(years[last.study_id]), n, p.display_estimate, p.display_ci_lower, p.display_ci_upper))  # type: ignore[arg-type]
    return out


# --- Meta-regression ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Coefficient:
    name: str
    estimate: float  # on the scale of the analysis: a log for ratios
    se: float
    t: float
    p: float
    low: float
    high: float


@dataclass(frozen=True)
class Regression:
    studies: int
    df: int
    coefficients: list[Coefficient]
    f: float
    f_df: int
    p: float  # of all covariates together
    tau2: float
    tau2_without: float
    r2: float | None  # share of the variance between studies that the covariates explain, in %
    q: float
    q_p: float
    warnings: list[str] = field(default_factory=list)
    covariance: list[list[float]] = field(default_factory=list)


def _f_sf(f: float, d1: int, d2: int) -> float:
    return min(1.0, max(0.0, _reg_beta_i(d2 / (d2 + d1 * f), d2 / 2, d1 / 2))) if f > 0 else 1.0


def regression(result: MetaAnalysisResult, covariates: Mapping[str, Mapping[str, float | str]]) -> Regression:
    """Mixed-effects meta-regression with the Knapp-Hartung test.

    `covariates`: by name, the value for each study id. Numbers go in as they are. Words become groups, compared with the first in the alphabet.
    """
    config, measure = result.config, result.config.effect_measure
    if not covariates:
        raise ValueError("Choose at least one covariate.")
    if config.fixed_method == Estimator.PETO:
        raise ValueError("Meta-regression does not fit the Peto method. Run the analysis with another method first.")
    studies = [s for s in result.included_studies if all(v.get(s.study_id) not in (None, "") for v in covariates.values())]
    k, warnings = len(studies), []
    if left := result.k_included - k:
        warnings.append(f"{left} {'study has' if left == 1 else 'studies have'} no value for a covariate and {'is' if left == 1 else 'are'} left out.")
    names, columns, back, shift = ["Intercept"], [np.ones(k)], [1.0], [0.0]
    for name, by_study in covariates.items():
        values = [by_study[s.study_id] for s in studies]
        if all(isinstance(v, (int, float)) for v in values):
            x = np.array(values, dtype=float)
            if not np.all(np.isfinite(x)):
                raise ValueError(f"{name}: a value is not a number.")
            middle, scale = (float(np.mean(x)), float(np.std(x))) if k else (0.0, 0.0)
            if scale <= 1e-12 * max(1.0, abs(middle)):
                raise ValueError(f"{name} is the same in all studies, so it cannot explain differences.")
            # Years are large and close together. Centred and scaled, the sums stay exact
            names.append(name)
            columns.append((x - middle) / scale)
            back.append(1 / scale)
            shift.append(-middle / scale)
        else:
            groups = sorted({str(v).strip() for v in values}, key=str.lower)
            if len(groups) < 2:
                raise ValueError(f"{name} is the same in all studies, so it cannot explain differences.")
            for g in groups[1:]:
                names.append(f"{name}: {g} instead of {groups[0]}")
                columns.append(np.array([float(str(v).strip() == g) for v in values]))
                back.append(1.0)
                shift.append(0.0)
    p = len(names)
    if k < p + 2:
        raise ValueError(f"This needs at least {p + 2} studies with values for all covariates. There are {k}.")
    x = np.column_stack(columns)
    if np.linalg.matrix_rank(x) < p:
        raise ValueError("These covariates say the same thing in different words. Leave one out.")
    y, v = np.array([s.estimate for s in studies]), np.array([s.variance for s in studies])
    kind = Estimator.DL if config.estimator == Estimator.DL else Estimator.REML
    tau2, without = _tau2(kind, y, v, x), _tau2(kind, y, v)
    beta, xtwx, rss = _wls(y, 1 / (v + tau2), x)
    df = k - p
    factor = rss / df
    if factor <= 1e-12:
        raise ValueError("The covariates fit the studies exactly, so there is nothing left to test with.")
    turn = np.diag(back)
    turn[0, :] = [1.0, *shift[1:]]
    cov = turn @ (factor * np.linalg.inv(xtwx)) @ turn.T
    b = turn @ beta
    crit = t_crit(config.alpha, df)
    rows = []
    for i, name in enumerate(names):
        se = math.sqrt(float(cov[i, i]))
        rows.append(Coefficient(name, float(b[i]), se, float(b[i]) / se, t_sf_two_sided(float(b[i]) / se, df), float(b[i]) - crit * se, float(b[i]) + crit * se))
    inner = factor * np.linalg.inv(xtwx)[1:, 1:]
    f = float(beta[1:] @ np.linalg.solve(inner, beta[1:])) / (p - 1)
    q = _wls(y, 1 / v, x)[2]
    if k < 10 * (p - 1):
        warnings.append(f"There are {k} studies for {p - 1} {'covariate' if p == 2 else 'covariates or groups'}. With fewer than 10 for each, a chance finding is likely.")
    if measure in SINGLE_ARM_MEASURES and config.estimator == Estimator.GLMM:
        warnings.append("The regression uses the logit of each proportion, not the exact counts of the main analysis.")
    return Regression(k, df, rows, f, p - 1, _f_sf(f, p - 1, df), tau2, without, max(0.0, (without - tau2) / without * 100) if without > 0 else None, q, chi2_sf(q, df), warnings, cov.tolist())


def shown(result: MetaAnalysisResult, value: float) -> float:
    """A slope of a ratio is itself a ratio: how the result multiplies for one more unit."""
    ratio = result.included_studies[0].on_log_scale or result.config.effect_measure == EffectMeasure.PLOGIT
    return math.exp(value) if ratio else value


def line(result: MetaAnalysisResult, made: Regression, values: Mapping[str, float]) -> list[list[float]]:
    """The regression line with its interval, on the scale of the analysis: x, middle, low, high."""
    xs = [float(values[s.study_id]) for s in result.included_studies if s.study_id in values]
    crit, b, c, out = t_crit(result.config.alpha, made.df), [x.estimate for x in made.coefficients], made.covariance, []
    for x in np.linspace(min(xs), max(xs), 25):
        middle, half = b[0] + b[1] * x, crit * math.sqrt(max(0.0, c[0][0] + 2 * x * c[0][1] + x * x * c[1][1]))
        out.append([float(x), float(middle), float(middle - half), float(middle + half)])
    return out


__all__: Sequence[str] = ("AsymmetryTest", "Coefficient", "Influence", "Regression", "Step", "cumulative", "influence", "line", "odds_ratio_tests", "regression", "shown")
