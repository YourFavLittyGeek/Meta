"""Pure-Python / NumPy statistical meta-analysis engine.

Implements textbook-exact inverse-variance fixed-effect pooling, DerSimonian–Laird
(DL) and Restricted Maximum Likelihood (REML) random-effects estimators, Cochran's Q,
I², H², subgroup interaction tests (Q_between), leave-one-out / RoB / estimator
sensitivity analyses, safeguarded Egger's regression and exploratory Duval–Tweedie
trim-and-fill, and immutable provenance persistence in `audit_events`.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Sequence
import platform

import numpy as np

from meta_engine.analysis import sense
from meta_engine.analysis.single_arm import (
    PROPORTION_MEASURES,
    SINGLE_ARM_MEASURES,
    back_transform,
    exact_binomial_ci,
    fit_binomial_glmm,
    freeman_tukey,
    harmonic_mean,
)
from meta_engine.analysis.models import (
    RATES,
    CIMethod,
    EffectMeasure,
    Estimator,
    ExcludedStudy,
    HeterogeneityStats,
    MetaAnalysisConfig,
    MetaAnalysisResult,
    ModelType,
    OutcomeType,
    PooledEstimate,
    PublicationBiasResult,
    SensitivityEntry,
    StudyEffect,
    StudyInput,
    SubgroupAnalysisResult,
    SubgroupResult,
    ZeroEventMethod,
)
from meta_engine.core.db import Database

_RATIO_MEASURES = {EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.HR, EffectMeasure.IR, EffectMeasure.IRR, EffectMeasure.ROM}

_VALID_MEASURE_BY_TYPE: dict[OutcomeType, set[EffectMeasure]] = {
    OutcomeType.BINARY: {EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.RD},
    OutcomeType.CONTINUOUS: {EffectMeasure.MD, EffectMeasure.SMD, EffectMeasure.HEDGES_G, EffectMeasure.ROM},
    OutcomeType.TIME_TO_EVENT: {EffectMeasure.HR},
    OutcomeType.PROPORTION: {EffectMeasure.PLOGIT, EffectMeasure.PFT},
    OutcomeType.SINGLE_MEAN: {EffectMeasure.MEAN},
    OutcomeType.RATE: {EffectMeasure.IR},
    OutcomeType.RATE_RATIO: {EffectMeasure.IRR},
    OutcomeType.CORRELATION: {EffectMeasure.ZCOR},
    OutcomeType.ACCURACY: set(),
    OutcomeType.ADJUSTED: {EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.HR, EffectMeasure.RD, EffectMeasure.MD, EffectMeasure.SMD},
}


# ---------------------------------------------------------------------------
# Exact probability distributions (zero scipy dependency)
# ---------------------------------------------------------------------------


def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def norm_sf_two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def norm_ppf(p: float) -> float:
    """Acklam's rational approximation to the inverse standard normal CDF (|err| < 1.15e-9)."""
    if not (0.0 < p < 1.0):
        raise ValueError(f"p must be in (0, 1), got {p}")
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    p_low = 0.02425
    p_high = 1.0 - p_low
    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
        )
    if p <= p_high:
        q = p - 0.5
        r = q * q
        return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (
            (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
        )
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    )


def _reg_gamma_q(a: float, x: float) -> float:
    """Upper regularized incomplete gamma function Q(a, x) = P(Chi2 >= 2x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        # Series representation for P(a, x) then return 1 - P
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(300):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p_val = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p_val))
    # Lentz continued fraction for Q(a, x)
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b if abs(b) > fpmin else 1.0 / fpmin
    h = d
    for i in range(1, 300):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return max(0.0, min(1.0, math.exp(-x + a * math.log(x) - math.lgamma(a)) * h))


def chi2_sf(x: float, df: int) -> float:
    if df <= 0:
        return 1.0
    return _reg_gamma_q(df / 2.0, max(0.0, x) / 2.0)


def chi2_ppf(p: float, df: int) -> float:
    """The value below which a share p of a chi-square with df degrees of freedom lies."""
    low, high = 0.0, max(10.0, 10.0 * df)
    while chi2_sf(high, df) > 1 - p:
        high *= 2
    for _ in range(200):
        mid = (low + high) / 2
        if 1 - chi2_sf(mid, df) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def q_profile(y: Sequence[float] | np.ndarray, v: Sequence[float] | np.ndarray, alpha: float = 0.05) -> dict[str, float] | None:
    """95% intervals of tau², I² and H² by the Q-profile method (Viechtbauer 2007), the default of metafor's confint().

    The generalised Q falls as tau² grows. Each end of the interval is the tau² at which it equals a quantile of chi-square
    with k - 1 df. I² and H² come from tau² and the typical within-study variance, as metafor does.
    """
    y, v = np.asarray(y, dtype=float), np.asarray(v, dtype=float)
    k = len(y)
    if k < 2 or np.any(v <= 0):
        return None

    def q_gen(t2: float) -> float:
        w = 1.0 / (v + t2)
        mu = float(np.sum(w * y) / np.sum(w))
        return float(np.sum(w * (y - mu) ** 2))

    def root(target: float) -> float:
        if q_gen(0.0) < target:
            return 0.0
        high = max(1.0, float(np.var(y)) * 10)
        while q_gen(high) > target:
            high *= 2
            if high > 1e12:
                return high
        low = 0.0
        for _ in range(200):
            mid = (low + high) / 2
            if q_gen(mid) > target:
                low = mid
            else:
                high = mid
        return (low + high) / 2

    df = k - 1
    lower, upper = root(chi2_ppf(1 - alpha / 2, df)), root(chi2_ppf(alpha / 2, df))
    w = 1.0 / v
    typical = df * float(np.sum(w)) / (float(np.sum(w)) ** 2 - float(np.sum(w**2)))
    i2 = lambda t2: 100.0 * t2 / (t2 + typical)  # noqa: E731
    return {"tau2_ci_lower": lower, "tau2_ci_upper": upper, "i2_ci_lower": i2(lower), "i2_ci_upper": i2(upper), "h2_ci_lower": 1 + lower / typical, "h2_ci_upper": 1 + upper / typical}


def _betacf(a: float, b: float, x: float) -> float:
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return h


def _reg_beta_i(x: float, a: float, b: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_sf_two_sided(t_stat: float, df: int) -> float:
    if df <= 0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return max(0.0, min(1.0, _reg_beta_i(x, df / 2.0, 0.5)))


def _bisect(func, lo: float, hi: float) -> float:
    """Root of a decreasing function on [lo, hi]."""
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if func(mid) > 0.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


@functools.lru_cache(maxsize=4096)
def t_crit(alpha: float, df: int) -> float:
    """Two-sided critical value of Student's t. The same few are asked for again and again, so they are kept."""
    return _bisect(lambda t: t_sf_two_sided(t, df) - alpha, 0.0, 1e6)


# ---------------------------------------------------------------------------
# Effect-size calculations (matching R metafor::escalc conventions)
# ---------------------------------------------------------------------------


_TWO_GROUPS = (EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.RD, EffectMeasure.MD, EffectMeasure.SMD, EffectMeasure.HEDGES_G, EffectMeasure.HR, EffectMeasure.ROM)


def _hedges_j(df: int) -> float:
    """Exact Hedges' small-sample correction factor J(df) = Gamma(df/2)/(sqrt(df/2)*Gamma((df-1)/2))."""
    return math.exp(math.lgamma(df / 2.0) - math.log(math.sqrt(df / 2.0)) - math.lgamma((df - 1.0) / 2.0))


def _design_effect(study: StudyInput, measure: EffectMeasure) -> tuple[float, str | None]:
    """How many times less a cluster-randomised trial says than one that randomised its people (Cochrane Handbook 23.1.4)."""
    if study.cluster_size is None and study.icc is None or measure not in _TWO_GROUPS:
        return 1.0, None
    if study.cluster_size is None or study.icc is None:
        return 1.0, "A cluster trial needs both the people in each cluster and the intracluster correlation."
    if study.pair_r is not None:
        return 1.0, "Murph cannot adjust a trial that is both a cluster and a crossover trial."
    return 1.0 + (study.cluster_size - 1.0) * study.icc, None


def compute_study_effect(
    study: StudyInput,
    measure: EffectMeasure,
    *,
    zero_event_method: ZeroEventMethod = ZeroEventMethod.EXCLUDE,
    alpha: float = 0.05,
) -> tuple[StudyEffect | None, str | None]:
    """Compute a single study's effect size, variance, and CI.

    Returns `(StudyEffect, None)` on success or `(None, exclusion_reason)` when
    the study cannot be included (e.g., missing fields or excluded zero-event study).
    """
    z_crit = norm_ppf(1.0 - alpha / 2.0)
    on_log = measure in _RATIO_MEASURES
    if study.estimate is not None:
        return _given_effect(study, measure, z_crit, on_log)
    less, reason = _design_effect(study, measure)
    if reason:
        return None, reason
    people = None

    if measure in (EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.RD):
        if any(v is None for v in (study.events_treat, study.total_treat, study.events_ctrl, study.total_ctrl)):
            return None, "Missing required 2x2 binary outcome counts."
        a = float(study.events_treat)  # type: ignore[arg-type]
        n1 = float(study.total_treat)  # type: ignore[arg-type]
        c = float(study.events_ctrl)   # type: ignore[arg-type]
        n2 = float(study.total_ctrl)   # type: ignore[arg-type]
        b = n1 - a
        d = n2 - c
        cc_applied: float | None = None
        if less != 1.0:  # as if the trial had fewer people, with the same risks
            people = n1 + n2
            a, b, c, d, n1, n2 = (v / less for v in (a, b, c, d, n1, n2))
        counts = (a, n1, c, n2) if less != 1.0 else (study.events_treat, study.total_treat, study.events_ctrl, study.total_ctrl)

        if measure in (EffectMeasure.OR, EffectMeasure.RR):
            if a == 0 and c == 0:
                return None, "Double-zero events study excluded (uninformative for ratio measures)."
            if measure == EffectMeasure.OR and b == 0 and d == 0:
                return None, "Double-all events study excluded (uninformative for OR)."
            has_zero = a == 0 or b == 0 or c == 0 or d == 0  # any empty cell, as metafor's escalc and RevMan
            if has_zero:
                if zero_event_method == ZeroEventMethod.EXCLUDE:
                    return None, "Zero-event cell excluded (zero_event_method='exclude'; no continuity correction invented)."
                cc = 0.5
                a += cc
                b += cc
                c += cc
                d += cc
                n1 = a + b
                n2 = c + d
                cc_applied = cc

        if measure == EffectMeasure.OR:
            est = math.log((a * d) / (b * c))
            var = 1.0 / a + 1.0 / b + 1.0 / c + 1.0 / d
            direction = "OR > 1 indicates higher odds in treatment; OR < 1 lower odds."
        elif measure == EffectMeasure.RR:
            est = math.log((a / n1) / (c / n2))
            var = 1.0 / a - 1.0 / n1 + 1.0 / c - 1.0 / n2
            direction = "RR > 1 indicates higher risk in treatment; RR < 1 lower risk."
        else:  # RD
            p1 = a / n1
            p2 = c / n2
            est = p1 - p2
            var = p1 * (1.0 - p1) / n1 + p2 * (1.0 - p2) / n2
            if var == 0.0 and zero_event_method == ZeroEventMethod.EXCLUDE:
                return None, "Zero variance RD study excluded (zero_event_method='exclude')."
            if zero_event_method != ZeroEventMethod.EXCLUDE and 0.0 in (a, b, c, d):
                # As metafor's escalc: 0.5 in every cell of a study with an empty one, so that its variance is not too small
                cc = 0.5
                p1 = (a + cc) / (n1 + 1.0)
                p2 = (c + cc) / (n2 + 1.0)
                est = p1 - p2
                var = p1 * (1.0 - p1) / (n1 + 1.0) + p2 * (1.0 - p2) / (n2 + 1.0)
                cc_applied = cc
            direction = "RD > 0 indicates higher risk in treatment; RD < 0 lower risk."

        raw_inputs = dict(zip(("events_treat", "total_treat", "events_ctrl", "total_ctrl"), counts))

    elif measure in (EffectMeasure.MD, EffectMeasure.SMD, EffectMeasure.HEDGES_G, EffectMeasure.ROM):
        if any(v is None for v in (study.mean_treat, study.sd_treat, study.n_treat, study.mean_ctrl, study.sd_ctrl, study.n_ctrl)):
            return None, "Missing required continuous outcome inputs (mean, sd, n)."
        m1 = float(study.mean_treat)  # type: ignore[arg-type]
        s1 = float(study.sd_treat)    # type: ignore[arg-type]
        n1 = float(study.n_treat)     # type: ignore[arg-type]
        m2 = float(study.mean_ctrl)   # type: ignore[arg-type]
        s2 = float(study.sd_ctrl)     # type: ignore[arg-type]
        n2 = float(study.n_ctrl)      # type: ignore[arg-type]
        cc_applied = None
        pair = study.pair_r
        if pair is not None and n1 != n2:
            return None, "In a crossover trial the same people are in both groups, so both need the same number of people."
        if less != 1.0:
            people, n1, n2 = n1 + n2, n1 / less, n2 / less
            if n1 + n2 <= 3:
                return None, "After the adjustment for clusters, too few people are left."

        if measure == EffectMeasure.MD:
            est = m1 - m2
            var = (s1 * s1) / n1 + (s2 * s2) / n2 if pair is None else (s1 * s1 + s2 * s2 - 2 * pair * s1 * s2) / n1
            direction = "MD = treatment - control; negative means lower in treatment."
        elif measure == EffectMeasure.ROM:  # Friedrich 2008, as metafor's escalc(measure = "ROM")
            if m1 <= 0 or m2 <= 0:
                return None, "The ratio of means needs means above 0 in both groups, such as a length of stay or a score that starts at 0."
            est = math.log(m1 / m2)
            a, b = s1 * s1 / (n1 * m1 * m1), s2 * s2 / (n2 * m2 * m2)
            var = a + b if pair is None else a + b - 2 * pair * s1 * s2 / (n1 * m1 * m2)
            direction = "ROM = treatment mean / control mean; below 1 means lower in treatment."
        else:
            df = n1 + n2 - 2
            s_pooled = math.sqrt(((n1 - 1.0) * s1 * s1 + (n2 - 1.0) * s2 * s2) / df)
            d_val = (m1 - m2) / s_pooled
            if measure == EffectMeasure.SMD:
                est = d_val
                var = (n1 + n2) / (n1 * n2) + (est * est) / (2.0 * (n1 + n2))
                direction = "SMD (Cohen's d) = (treatment - control) / pooled SD."
            else:
                j_fac = _hedges_j(df)
                est = j_fac * d_val
                var = (n1 + n2) / (n1 * n2) + (est * est) / (2.0 * (n1 + n2))
                direction = "Hedges' g = J * (treatment - control) / pooled SD (exact small-sample correction)."
            if pair is not None:  # Cochrane Handbook 23.2.7.2
                var = (1.0 / n1 + est * est / (2.0 * n1)) * 2.0 * (1.0 - pair)

        raw_inputs = {
            "mean_treat": study.mean_treat,
            "sd_treat": study.sd_treat,
            "n_treat": study.n_treat if less == 1.0 else n1,
            "mean_ctrl": study.mean_ctrl,
            "sd_ctrl": study.sd_ctrl,
            "n_ctrl": study.n_ctrl if less == 1.0 else n2,
        }
        if pair is not None:
            people = n1
            raw_inputs["pair_r"] = pair

    elif measure in PROPORTION_MEASURES:
        if study.events is None or study.total is None:
            return None, "Missing required single-arm inputs (events, total)."
        x, n = float(study.events), float(study.total)
        cc_applied = None
        if measure == EffectMeasure.PFT:
            est = freeman_tukey(x, n)
            var = 1.0 / (4.0 * n + 2.0)
        else:
            if x == 0 or x == n:
                if zero_event_method == ZeroEventMethod.EXCLUDE:
                    return None, "0% or 100% proportion excluded (zero_event_method='exclude'); this biases the pooled value. Use the GLMM estimator to keep it."
                cc_applied = 0.5
                x, n = x + 0.5, n + 1.0
            est = math.log(x / (n - x))
            var = 1.0 / x + 1.0 / (n - x)
        direction = "Proportion of participants with the outcome (single arm, no comparison)."
        raw_inputs = {"events": study.events, "total": study.total}

    elif measure == EffectMeasure.MEAN:
        if study.mean is None or study.sd is None or study.n is None:
            return None, "Missing required single-arm inputs (mean, sd, n)."
        cc_applied = None
        est = float(study.mean)
        var = float(study.sd) ** 2 / study.n
        direction = "Mean in a single arm (no comparison)."
        raw_inputs = {"mean": study.mean, "sd": study.sd, "n": study.n}

    elif measure == EffectMeasure.IR:
        if study.events is None or study.time is None:
            return None, "Missing required inputs for a rate (events, person-years)."
        x, cc_applied = float(study.events), None
        if x == 0:
            if zero_event_method == ZeroEventMethod.EXCLUDE:
                return None, "Zero-event study excluded: a rate of 0 has no logarithm, and no correction was chosen."
            x = cc_applied = 0.5
        est = math.log(x / study.time * 1000.0)
        var = 1.0 / x
        direction = "Events for 1,000 person-years (single arm, no comparison)."
        raw_inputs = {"events": study.events, "time": study.time}

    elif measure == EffectMeasure.IRR:
        if any(v is None for v in (study.events_treat, study.time_treat, study.events_ctrl, study.time_ctrl)):
            return None, "Missing required inputs for a rate ratio (events and person-years of both groups)."
        a, c, cc_applied = float(study.events_treat), float(study.events_ctrl), None  # type: ignore[arg-type]
        if a == 0 and c == 0:
            return None, "Double-zero events study excluded (uninformative for ratio measures)."
        if a == 0 or c == 0:
            if zero_event_method == ZeroEventMethod.EXCLUDE:
                return None, "Zero-event cell excluded (zero_event_method='exclude'; no continuity correction invented)."
            a, c, cc_applied = a + 0.5, c + 0.5, 0.5
        est = math.log((a / study.time_treat) / (c / study.time_ctrl))  # type: ignore[operator]
        var = 1.0 / a + 1.0 / c
        direction = "Rate ratio > 1 indicates more events for the same person-time in treatment; < 1 fewer."
        raw_inputs = {"events_treat": study.events_treat, "time_treat": study.time_treat, "events_ctrl": study.events_ctrl, "time_ctrl": study.time_ctrl}

    elif measure == EffectMeasure.ZCOR:
        if study.r is None or study.n is None:
            return None, "Missing required inputs for a correlation (the correlation and the number of people)."
        if study.n < 4:
            return None, "Fisher's z needs at least 4 people."
        cc_applied = None
        est = math.atanh(study.r)
        var = 1.0 / (study.n - 3)
        direction = "Correlation: above 0 both go up together, below 0 one goes down as the other goes up."
        raw_inputs = {"r": study.r, "n": study.n}

    else:  # HR
        cc_applied = None
        if study.log_hr is not None and study.se_log_hr is not None:
            est = float(study.log_hr)
            se = float(study.se_log_hr)
            var = se * se
        elif study.hr is not None and study.se_log_hr is not None:
            est = math.log(float(study.hr))
            se = float(study.se_log_hr)
            var = se * se
        elif study.hr is not None and study.ci_lower_hr is not None and study.ci_upper_hr is not None:
            est = math.log(float(study.hr))
            se = (math.log(float(study.ci_upper_hr)) - math.log(float(study.ci_lower_hr))) / (2.0 * norm_ppf(0.975))
            var = se * se
        else:
            return None, "Missing required time-to-event inputs (need log_hr+se_log_hr, hr+se_log_hr, or hr+95% CI)."
        direction = "HR > 1 indicates higher hazard in treatment; HR < 1 lower hazard."
        raw_inputs = {
            "hr": study.hr,
            "log_hr": study.log_hr,
            "se_log_hr": study.se_log_hr,
            "ci_lower_hr": study.ci_lower_hr,
            "ci_upper_hr": study.ci_upper_hr,
        }
        if less != 1.0:
            var *= less
            raw_inputs |= {"log_hr": est, "se_log_hr": math.sqrt(var)}

    if people is not None:
        raw_inputs["people"] = people
    if not math.isfinite(est) or not math.isfinite(var) or var <= 0.0:
        return None, "Computed effect size or variance is non-finite or non-positive."

    se = math.sqrt(var)
    ci_l = est - z_crit * se
    ci_u = est + z_crit * se
    disp_est = math.exp(est) if on_log else est
    disp_l = math.exp(ci_l) if on_log else ci_l
    disp_u = math.exp(ci_u) if on_log else ci_u
    if measure == EffectMeasure.ZCOR:
        disp_est, disp_l, disp_u = (math.tanh(v) for v in (est, ci_l, ci_u))
    if measure in PROPORTION_MEASURES:
        # Report what the study observed, with an exact (Clopper-Pearson) interval
        disp_est = study.events / study.total  # type: ignore[operator]
        disp_l, disp_u = exact_binomial_ci(study.events, study.total, alpha, _reg_beta_i)  # type: ignore[arg-type]

    return (
        StudyEffect(
            study_id=study.study_id,
            label=study.label,
            report_id=study.report_id,
            extraction_version_ids=list(study.extraction_version_ids),
            human_verified=study.human_verified,
            subgroup=study.subgroup,
            risk_of_bias=study.risk_of_bias,
            effect_measure=measure,
            on_log_scale=on_log,
            estimate=est,
            display_estimate=disp_est,
            se=se,
            variance=var,
            ci_lower=ci_l,
            ci_upper=ci_u,
            display_ci_lower=disp_l,
            display_ci_upper=disp_u,
            continuity_correction_applied=cc_applied,
            direction_note=direction,
            raw_inputs=raw_inputs,
        ),
        None,
    )


# ---------------------------------------------------------------------------
# Fixed-effect, DL, and REML pooling
# ---------------------------------------------------------------------------


def _given_effect(study: StudyInput, measure: EffectMeasure, z_crit: float, on_log: bool) -> tuple[StudyEffect | None, str | None]:
    """A result as the paper gives it, already adjusted where the paper adjusted it (generic inverse variance, as RevMan and metafor do).

    Ratios are pooled on the log scale. The SE comes from the 95% CI, which is symmetric on that scale, or is given; a given SE of a ratio is the SE of its log.
    """
    est, low, high, se = study.estimate, study.ci_lower, study.ci_upper, study.se_estimate
    if est is None or (se is None and (low is None or high is None)):
        return None, "Give the estimate with its 95% CI, or with its SE."
    if on_log and (est <= 0 or (low is not None and low <= 0) or (high is not None and high <= 0)):
        return None, "A ratio and its interval must be above 0."
    if se is None:
        if not low < high:  # type: ignore[operator]
            return None, "The lower end of the interval must be below the upper end."
        se = (math.log(high) - math.log(low) if on_log else high - low) / (2.0 * norm_ppf(0.975))  # type: ignore[arg-type]
    y = math.log(est) if on_log else float(est)
    var = se * se
    if not math.isfinite(y) or not math.isfinite(var) or var <= 0.0:
        return None, "Computed effect size or variance is non-finite or non-positive."
    lo, hi = y - z_crit * se, y + z_crit * se
    raw: dict[str, Any] = {"estimate": est, "ci_lower": low, "ci_upper": high, "se_estimate": study.se_estimate, "yi": y, "sei": se}
    if study.n is not None:
        raw["people"] = study.n
    return StudyEffect(
        study_id=study.study_id, label=study.label, report_id=study.report_id, extraction_version_ids=list(study.extraction_version_ids), human_verified=study.human_verified,
        subgroup=study.subgroup, risk_of_bias=study.risk_of_bias, effect_measure=measure, on_log_scale=on_log,
        estimate=y, display_estimate=math.exp(y) if on_log else y, se=se, variance=var, ci_lower=lo, ci_upper=hi,
        display_ci_lower=math.exp(lo) if on_log else lo, display_ci_upper=math.exp(hi) if on_log else hi,
        direction_note="As the paper gives it, adjusted where the paper adjusted it.", raw_inputs=raw,
    ), None


def _compute_heterogeneity(yi: np.ndarray, vi: np.ndarray, tau2: float, center: float | None = None) -> HeterogeneityStats:
    k = len(yi)
    df = max(0, k - 1)
    w_fe = 1.0 / vi
    mu_fe = float(np.sum(w_fe * yi) / np.sum(w_fe)) if center is None else center
    q = float(np.sum(w_fe * (yi - mu_fe) ** 2))
    q_p = chi2_sf(q, df) if df > 0 else 1.0
    i2 = max(0.0, (q - df) / q * 100.0) if (df > 0 and q > 0.0) else 0.0
    h2 = max(1.0, q / df) if df > 0 else 1.0
    return HeterogeneityStats(q=q, q_df=df, q_pvalue=q_p, tau2=max(0.0, tau2), i2=i2, h2=h2)


def _wls(yi: np.ndarray, w: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Weighted least squares: coefficients, X'WX and the weighted residual sum of squares."""
    xtwx = x.T @ (w[:, None] * x)
    beta = np.linalg.solve(xtwx, x.T @ (w * yi))
    return beta, xtwx, float(np.sum(w * (yi - x @ beta) ** 2))


def _estimate_tau2_dl(yi: np.ndarray, vi: np.ndarray, x: np.ndarray | None = None) -> float:
    k = len(yi)
    w = 1.0 / vi
    if x is None:
        sw = float(np.sum(w))
        c = sw - float(np.sum(w * w)) / sw
        q = float(np.sum(w * (yi - float(np.sum(w * yi)) / sw) ** 2))
        return max(0.0, (q - (k - 1.0)) / c) if k > 1 and c > 0.0 else 0.0
    if k <= x.shape[1]:
        return 0.0
    _, xtwx, q = _wls(yi, w, x)
    c = float(np.sum(w)) - float(np.trace(np.linalg.solve(xtwx, x.T @ ((w * w)[:, None] * x))))
    if c <= 0.0:
        return 0.0
    return max(0.0, (q - (k - x.shape[1])) / c)


def _reml_loglik(tau2: float, yi: np.ndarray, vi: np.ndarray, x: np.ndarray | None = None) -> float:
    w = 1.0 / (vi + tau2)
    if x is None:  # the usual case, and called thousands of times
        sw = float(np.sum(w))
        mu = float(np.sum(w * yi)) / sw
        return -0.5 * (float(np.sum(np.log(vi + tau2))) + math.log(sw) + float(np.sum(w * (yi - mu) ** 2)))
    _, xtwx, rss = _wls(yi, w, x)
    return -0.5 * (float(np.sum(np.log(vi + tau2))) + float(np.linalg.slogdet(xtwx)[1]) + rss)


def _estimate_tau2_reml(yi: np.ndarray, vi: np.ndarray, x: np.ndarray | None = None) -> float:
    """Maximize the exact REML log-likelihood over tau² >= 0 via grid bracket + golden-section search."""
    if len(yi) <= (1 if x is None else x.shape[1]):
        return 0.0
    dl = _estimate_tau2_dl(yi, vi, x)
    upper = max(1.0, dl * 10.0, float(np.var(yi, ddof=1)) * 10.0)
    # Dense scan including 0.0 to locate global maximum bracket
    grid = np.concatenate(([0.0], np.geomspace(1e-8, upper, 400)))
    if x is None:  # the whole grid at once: the same sums as _reml_loglik, for every tau² together
        v = vi[None, :] + grid[:, None]
        w = 1.0 / v
        sw = w.sum(axis=1)
        mu = (w * yi[None, :]).sum(axis=1) / sw
        vals = -0.5 * (np.log(v).sum(axis=1) + np.log(sw) + (w * (yi[None, :] - mu[:, None]) ** 2).sum(axis=1))
    else:  # the same with covariates, the fits for every tau² solved together
        v = vi[None, :] + grid[:, None]
        w = 1.0 / v
        xtwx = np.einsum("gk,ki,kj->gij", w, x, x)
        xtwy = np.einsum("gk,ki,k->gi", w, x, yi)
        try:
            beta = np.linalg.solve(xtwx, xtwy[:, :, None])[:, :, 0]
            fitted = beta @ x.T
            rss = (w * (yi[None, :] - fitted) ** 2).sum(axis=1)
            vals = -0.5 * (np.log(v).sum(axis=1) + np.linalg.slogdet(xtwx)[1] + rss)
        except np.linalg.LinAlgError:
            vals = np.array([_reml_loglik(float(t), yi, vi, x) for t in grid])
    best_idx = int(np.argmax(vals))
    if best_idx == 0:
        lo, hi = 0.0, float(grid[1])
    elif best_idx == len(grid) - 1:
        lo, hi = float(grid[-2]), float(grid[-1]) * 4.0
    else:
        lo, hi = float(grid[best_idx - 1]), float(grid[best_idx + 1])

    phi = (math.sqrt(5.0) - 1.0) / 2.0
    c = hi - phi * (hi - lo)
    d = lo + phi * (hi - lo)
    fc = _reml_loglik(c, yi, vi, x)
    fd = _reml_loglik(d, yi, vi, x)
    for _ in range(120):
        if hi - lo < 1e-12:
            break
        if fc < fd:
            lo = c
            c, fc = d, fd
            d = lo + phi * (hi - lo)
            fd = _reml_loglik(d, yi, vi, x)
        else:
            hi = d
            d, fd = c, fc
            c = hi - phi * (hi - lo)
            fc = _reml_loglik(c, yi, vi, x)
    opt = 0.5 * (lo + hi)
    # Boundary check at tau² = 0
    if _reml_loglik(0.0, yi, vi, x) >= _reml_loglik(opt, yi, vi, x):
        return 0.0
    return opt


def _no_spread(q: float, k: int) -> bool:
    """All effects are the same up to rounding, so Hartung-Knapp has no spread to scale the standard error with."""
    return q <= 1e-12 * k


def _peto_effect(study: StudyInput, alpha: float) -> tuple[StudyEffect | None, str | None]:
    """Observed minus expected events, over their hypergeometric variance. Zero events in one group need no correction."""
    effect, reason = compute_study_effect(study, EffectMeasure.OR, zero_event_method=ZeroEventMethod.CONTINUITY_0_5, alpha=alpha)
    if effect is None:
        return None, reason
    a, n1, c, n2 = (float(effect.raw_inputs[k]) for k in ("events_treat", "total_treat", "events_ctrl", "total_ctrl"))
    n, events = n1 + n2, a + c
    v = n1 * n2 * events * (n - events) / (n * n * (n - 1.0))
    est, se = (a - n1 * events / n) / v, 1.0 / math.sqrt(v)
    low, high = est - norm_ppf(1.0 - alpha / 2.0) * se, est + norm_ppf(1.0 - alpha / 2.0) * se
    return effect.model_copy(update={
        "estimate": est, "display_estimate": math.exp(est), "variance": 1.0 / v, "se": se, "ci_lower": low, "ci_upper": high,
        "display_ci_lower": math.exp(low), "display_ci_upper": math.exp(high), "continuity_correction_applied": None,
    }), None


def _mantel_haenszel(effects: list[StudyEffect]) -> tuple[float, float, np.ndarray]:
    """Pooled estimate, standard error and weights from the counts as they are.

    Standard errors: Robins, Breslow and Greenland 1986 for the OR, Greenland and Robins 1985 for the RR, and
    Sato, Greenland and Robins 1989 for the RD.
    """
    a, n1, c, n2 = (np.array([e.raw_inputs[k] for e in effects], dtype=float) for k in ("events_treat", "total_treat", "events_ctrl", "total_ctrl"))
    b, d, n = n1 - a, n2 - c, n1 + n2
    measure = effects[0].effect_measure
    if measure == EffectMeasure.RD:
        w = n1 * n2 / n
        est = float(np.sum(a * n2 / n - c * n1 / n) / np.sum(w))
        spread = est * np.sum(c * (n1 / n) ** 2 - a * (n2 / n) ** 2 + (n1 / n) * (n2 / n) * (n2 - n1) / 2) + np.sum(a * d / n + c * b / n) / 2
        return est, math.sqrt(max(0.0, float(spread))) / float(np.sum(w)), w
    r, s = (a * d / n, b * c / n) if measure == EffectMeasure.OR else (a * n2 / n, c * n1 / n)
    top, bottom = float(np.sum(r)), float(np.sum(s))
    if top <= 0.0 or bottom <= 0.0:
        raise ValueError("Mantel-Haenszel cannot be calculated, because one group has no events in any study (or only events). Use the risk difference or the Peto odds ratio.")
    if measure == EffectMeasure.OR:
        p, q = (a + d) / n, (b + c) / n
        var = float(np.sum(p * r)) / (2 * top**2) + float(np.sum(p * s + q * r)) / (2 * top * bottom) + float(np.sum(q * s)) / (2 * bottom**2)
    else:
        var = float(np.sum((n1 * n2 * (a + c) - a * c * n) / n**2)) / (top * bottom)
    return math.log(top / bottom), math.sqrt(var), s


def _pool_effects(
    effects: list[StudyEffect],
    *,
    model: ModelType,
    estimator: Estimator,
    alpha: float,
    ci_method: CIMethod = CIMethod.NORMAL,
) -> tuple[PooledEstimate, list[float]]:
    yi = np.array([e.estimate for e in effects], dtype=float)
    vi = np.array([e.variance for e in effects], dtype=float)
    z_crit = norm_ppf(1.0 - alpha / 2.0)
    measure = effects[0].effect_measure

    glmm: tuple[float, float, float] | None = None
    if estimator == Estimator.GLMM:
        glmm = fit_binomial_glmm(
            [e.raw_inputs["events"] for e in effects],
            [e.raw_inputs["total"] for e in effects],
            random=model == ModelType.RANDOM,
        )
        tau2 = glmm[2]
        eff_estimator = Estimator.GLMM
        eff_model = model
    elif model == ModelType.FIXED or estimator == Estimator.FE:
        tau2 = 0.0
        eff_estimator = estimator if estimator in (Estimator.MH, Estimator.PETO) else Estimator.FE
        eff_model = ModelType.FIXED
    elif estimator == Estimator.DL:
        tau2 = _estimate_tau2_dl(yi, vi)
        eff_estimator = Estimator.DL
        eff_model = ModelType.RANDOM
    else:
        tau2 = _estimate_tau2_reml(yi, vi)
        eff_estimator = Estimator.REML
        eff_model = ModelType.RANDOM

    w = 1.0 / (vi + tau2)
    sw = float(np.sum(w))
    mu = float(np.sum(w * yi) / sw)
    se = math.sqrt(1.0 / sw)
    if glmm is not None:
        mu, se = glmm[0], glmm[1]
    weights = w
    if eff_estimator == Estimator.MH:
        mu, se, weights = _mantel_haenszel(effects)
    k = len(effects)
    # One study has no spread to estimate, so it keeps the normal interval
    spread = float(np.sum(w * (yi - mu) ** 2))
    hksj = ci_method == CIMethod.HKSJ and glmm is None and eff_model == ModelType.RANDOM and k >= 2 and not _no_spread(spread, k)
    if hksj:
        se *= math.sqrt(spread / (k - 1))
    crit = t_crit(alpha, k - 1) if hksj else z_crit
    ci_l = mu - crit * se
    ci_u = mu + crit * se
    z_val: float | None = None
    p_val: float | None = None
    if measure not in SINGLE_ARM_MEASURES:
        z_val = mu / se if se > 0.0 else 0.0
        p_val = t_sf_two_sided(z_val, k - 1) if hksj else norm_sf_two_sided(z_val)

    on_log = effects[0].on_log_scale
    n_harm = harmonic_mean([e.raw_inputs["total"] for e in effects]) if measure == EffectMeasure.PFT else None

    def disp(val: float) -> float:
        return math.exp(val) if on_log else back_transform(measure, val, n_harm)

    pi_l = pi_u = None
    if eff_model == ModelType.RANDOM and len(effects) >= 3:
        # k - 1 degrees of freedom, as in the Cochrane Handbook and RevMan since 2024. Older programs use k - 2
        half = t_crit(alpha, len(effects) - 1) * math.sqrt(tau2 + se * se)
        pi_l, pi_u = disp(mu - half), disp(mu + half)
    het = _compute_heterogeneity(yi, vi, tau2, center=mu if eff_estimator == Estimator.MH else None)
    weights_pct = [float(wi / float(np.sum(weights)) * 100.0) for wi in weights]

    pooled = PooledEstimate(
        model=eff_model,
        estimator=eff_estimator,
        effect_measure=effects[0].effect_measure,
        on_log_scale=on_log,
        estimate=mu,
        display_estimate=disp(mu),
        se=se,
        ci_lower=ci_l,
        ci_upper=ci_u,
        display_ci_lower=disp(ci_l),
        display_ci_upper=disp(ci_u),
        display_pi_lower=pi_l,
        display_pi_upper=pi_u,
        pi_df=len(effects) - 1 if pi_l is not None else None,
        ci_method=CIMethod.HKSJ if hksj else CIMethod.NORMAL,
        z_value=z_val,
        p_value=p_val,
        k_studies=len(effects),
        heterogeneity=het,
    )
    return pooled, weights_pct


# ---------------------------------------------------------------------------
# Subgroups, Sensitivity & Publication Bias
# ---------------------------------------------------------------------------


def _glmm_undefined(effects: list[StudyEffect]) -> bool:
    events = sum(e.raw_inputs["events"] for e in effects)
    return events == 0 or events == sum(e.raw_inputs["total"] for e in effects)


def _run_subgroup_analysis(
    effects: list[StudyEffect],
    *,
    estimator: Estimator,
    fixed_method: Estimator = Estimator.FE,
    alpha: float,
    ci_method: CIMethod = CIMethod.NORMAL,
    fixed: bool = False,
) -> SubgroupAnalysisResult | None:
    """With `fixed`, the test compares the fixed-effect (or Mantel-Haenszel, Peto) subtotals that the plot shows, as RevMan and meta do."""
    grouped: dict[str, list[StudyEffect]] = {}
    for e in effects:
        key = (e.subgroup or "").strip()
        if key:
            grouped.setdefault(key, []).append(e)
    if len(grouped) < 2:
        return None

    sub_results: list[SubgroupResult] = []
    wald_se: list[float] = []
    for name in sorted(grouped.keys()):
        g_eff = grouped[name]
        if estimator == Estimator.GLMM and _glmm_undefined(g_eff):
            raise ValueError(f"Subgroup '{name}' has only 0% or only 100% studies, so its logit cannot be estimated. Turn subgroups off or combine it.")
        fe_estimator = Estimator.GLMM if estimator == Estimator.GLMM else fixed_method
        pf, _ = _pool_effects(g_eff, model=ModelType.FIXED, estimator=fe_estimator, alpha=alpha)
        pr, _ = _pool_effects(g_eff, model=ModelType.RANDOM, estimator=estimator, alpha=alpha, ci_method=ci_method)
        wald_se.append(pr.se if pr.ci_method == CIMethod.NORMAL else _pool_effects(g_eff, model=ModelType.RANDOM, estimator=estimator, alpha=alpha)[0].se)
        sub_results.append(SubgroupResult(subgroup_name=name, k_studies=len(g_eff), pooled_fixed=pf, pooled_random=pr))

    # Between-subgroup interaction test: Q_between on the subtotals of the model that is shown
    if fixed:
        mus = np.array([sr.pooled_fixed.estimate for sr in sub_results], dtype=float)
        ws = np.array([1.0 / sr.pooled_fixed.se**2 for sr in sub_results], dtype=float)
    else:
        mus = np.array([sr.pooled_random.estimate for sr in sub_results], dtype=float)
        ws = np.array([1.0 / se**2 for se in wald_se], dtype=float)  # chi-square needs the unscaled standard errors
    mu_all = float(np.sum(ws * mus) / np.sum(ws))
    q_between = float(np.sum(ws * (mus - mu_all) ** 2))
    df_between = len(sub_results) - 1
    p_between = chi2_sf(q_between, df_between)
    return SubgroupAnalysisResult(
        subgroups=sub_results,
        q_between=q_between,
        df_between=df_between,
        p_between=p_between,
        interpretation_note=(
            "Subgroup differences must be judged by the formal interaction test (Q_between p-value), "
            "NOT by comparing whether one subgroup is statistically significant and another is not."
        ),
    )


def _fill(effects: list[StudyEffect], estimator: Estimator) -> tuple[int, str, list[StudyEffect]]:
    """Duval-Tweedie trim-and-fill with the L0 estimator, following the steps of metafor's trimfill().

    Returns the number of studies filled in, the side they seem to be missing from, and all studies with them.
    """
    yi = np.array([e.estimate for e in effects], dtype=float)
    vi = np.array([e.variance for e in effects], dtype=float)
    k = len(effects)
    if estimator in (Estimator.FE, Estimator.MH, Estimator.PETO):  # a fixed-effect model has no spread between studies
        tau2_of = lambda y, v, x=None: 0.0  # noqa: E731
    else:
        tau2_of = _estimate_tau2_dl if estimator == Estimator.DL else _estimate_tau2_reml

    # Small studies lean one way: the missing ones are on the other side
    x = np.column_stack([np.ones(k), np.sqrt(vi)])
    slope = float(_wls(yi, 1.0 / (vi + tau2_of(yi, vi, x)), x)[0][1])
    side = "right" if slope < 0 else "left"
    flip = -1.0 if side == "right" else 1.0

    order = np.argsort(flip * yi, kind="stable")
    y, v = flip * yi[order], vi[order]
    k0, center = 0, 0.0
    for _ in range(100):
        kept_y, kept_v = y[: k - k0], v[: k - k0]
        w = 1.0 / (kept_v + tau2_of(kept_y, kept_v))
        center = float(np.sum(w * kept_y) / np.sum(w))
        diff = y - center
        ranks = np.empty(k)
        ranks[np.argsort(np.abs(diff), kind="stable")] = np.arange(1, k + 1)
        s_r = float(np.sum(ranks[diff > 0]))
        found = min(k - 1, max(0, round((4.0 * s_r - k * (k + 1.0)) / (2.0 * k - 1.0))))
        if found == k0:
            break
        k0 = found
    else:
        raise ValueError("Trim-and-fill did not settle on a number of missing studies.")

    filled = list(effects)
    for n in range(k - k0, k):
        source = effects[int(order[n])]
        filled.append(source.model_copy(update={"study_id": f"filled_{source.study_id}", "estimate": flip * (2.0 * center - float(y[n]))}))
    return k0, side, filled


def _run_publication_bias(
    effects: list[StudyEffect],
    pooled_random: PooledEstimate,
    *,
    alpha: float = 0.05,
) -> PublicationBiasResult:
    k = len(effects)
    if pooled_random.effect_measure in SINGLE_ARM_MEASURES:
        return PublicationBiasResult(
            performed=False,
            k_studies=k,
            note=(
                "Egger's test and trim-and-fill were NOT performed: they are not valid for single-arm "
                "proportions or means, where funnel asymmetry does not indicate publication bias."
            ),
        )
    if k < 10:
        return PublicationBiasResult(
            performed=False,
            k_studies=k,
            min_studies_required=10,
            note=(
                f"Egger's regression test and trim-and-fill were NOT performed because k={k} < 10. "
                "Small-study tests have very low power and unreliable false-positive rates below 10 studies."
            ),
        )

    # Egger's regression: z_i = y_i / se_i = b0 + b1 * (1 / se_i)
    x = np.array([1.0 / e.se for e in effects], dtype=float)
    y = np.array([e.estimate / e.se for e in effects], dtype=float)
    x_mean = float(np.mean(x))
    y_mean = float(np.mean(y))
    sxx = float(np.sum((x - x_mean) ** 2))
    sxy = float(np.sum((x - x_mean) * (y - y_mean)))
    if sxx <= 0.0:
        return PublicationBiasResult(
            performed=False,
            k_studies=k,
            note="Egger's test could not be computed because all studies have identical standard errors.",
        )
    b1 = sxy / sxx
    b0 = y_mean - b1 * x_mean
    resid = y - (b0 + b1 * x)
    df = k - 2
    s2 = float(np.sum(resid ** 2)) / df
    se_b0 = math.sqrt(s2 * (1.0 / k + (x_mean ** 2) / sxx))
    t_b0 = b0 / se_b0 if se_b0 > 0.0 else 0.0
    p_b0 = t_sf_two_sided(t_b0, df)

    k0 = side = adjusted = None
    problem = ""
    try:
        if pooled_random.model == ModelType.FIXED:  # filled studies have no counts, so they are pooled by inverse variance
            k0, side, filled = _fill(effects, Estimator.FE)
            adjusted, _ = _pool_effects(filled, model=ModelType.FIXED, estimator=Estimator.FE, alpha=alpha)
        else:
            k0, side, filled = _fill(effects, pooled_random.estimator)
            adjusted, _ = _pool_effects(filled, model=ModelType.RANDOM, estimator=pooled_random.estimator, alpha=alpha, ci_method=pooled_random.ci_method)
    except ValueError as exc:
        problem = f" {exc}"

    from meta_engine.analysis.small_study import rank_test, small_study

    more: dict[str, object] = {}
    try:
        found = small_study([e.estimate for e in effects], [e.variance for e in effects], pooled_random.estimate, fixed=pooled_random.model == ModelType.FIXED)
        back = lambda x: math.exp(x) if pooled_random.on_log_scale else back_transform(pooled_random.effect_measure, x)  # noqa: E731
        z = norm_ppf(1 - alpha / 2)
        for name, reg, df in (("pet", found.pet, k - 2), ("peese", found.peese, k - 2)):
            half = t_crit(alpha, df) * reg.se
            more |= {f"{name}_display": back(reg.estimate), f"{name}_display_ci_lower": back(reg.estimate - half), f"{name}_display_ci_upper": back(reg.estimate + half)}
        more |= {"pet_p": found.pet.p, "use_peese": found.use_peese, "fail_safe_n": found.fail_safe_n, "selection_note": found.selection_problem}
        if (sel := found.selection) is not None:
            more |= {
                "selection_display": back(sel.estimate), "selection_display_ci_lower": back(sel.estimate - z * sel.se), "selection_display_ci_upper": back(sel.estimate + z * sel.se),
                "selection_delta": sel.delta, "selection_p": sel.p_delta, "selection_side": sel.side,
            }
    except (ValueError, np.linalg.LinAlgError, ZeroDivisionError) as exc:
        more["selection_note"] = f"The further checks could not be calculated: {exc}."
    try:
        begg = rank_test(np.array([e.estimate for e in effects]), np.array([e.variance for e in effects]))
        more |= {"begg_tau": float(begg.tau), "begg_p": begg.p}
    except (ValueError, ZeroDivisionError):
        pass

    return PublicationBiasResult(
        **more,  # type: ignore[arg-type]
        performed=True,
        k_studies=k,
        egger_intercept=b0,
        egger_se=se_b0,
        egger_t=t_b0,
        egger_p=p_b0,
        trim_and_fill_k0=k0,
        trim_and_fill_side=side,
        trim_and_fill_adjusted_display=adjusted.display_estimate if adjusted else None,
        trim_and_fill_display_ci_lower=adjusted.display_ci_lower if adjusted else None,
        trim_and_fill_display_ci_upper=adjusted.display_ci_upper if adjusted else None,
        note=(
            "Egger's test and Duval–Tweedie trim-and-fill are EXPLORATORY small-study effect diagnostics, "
            "NOT definitive proof of publication bias (heterogeneity or chance can also induce asymmetry)." + problem
        ),
    )


# ---------------------------------------------------------------------------
# Main Entrypoint + Reproducibility Persistence
# ---------------------------------------------------------------------------


def is_high_risk(judgement: str | None) -> bool:
    """High in RoB 2 and most checklists; serious or critical in ROBINS-I; very high in ROBINS-E. In AMSTAR 2 a high confidence is good."""
    return (judgement or "").strip().lower() in ("high", "very high", "serious", "critical", "low confidence", "critically low confidence")


def contradiction(study: StudyInput) -> str | None:
    """Why the numbers of a study cannot all be right."""
    if study.estimate is not None and study.ci_lower is not None and study.ci_upper is not None and not study.ci_lower <= study.estimate <= study.ci_upper:
        return f"The estimate {study.estimate:g} is outside its interval, {study.ci_lower:g} to {study.ci_upper:g}. Check all three numbers."
    if study.hr is not None and study.ci_lower_hr is not None and study.ci_upper_hr is not None and not study.ci_lower_hr <= study.hr <= study.ci_upper_hr:
        return f"The hazard ratio {study.hr:g} is outside its interval, {study.ci_lower_hr:g} to {study.ci_upper_hr:g}. Check all three numbers."
    return None


def borrow_sds(studies: list[StudyInput], how: str, warnings: list[str], lends: Any = lambda s: True) -> list[StudyInput]:
    """An SD that a study does not give, borrowed from the groups of the studies that do (Cochrane Handbook 6.5.2.7; Furukawa 2006).

    "pooled": the SD of all those groups together, weighted by their degrees of freedom. "largest": the largest of them, the cautious choice.
    """
    donors = [(sd, n) for s in studies if lends(s) for sd, n in ((s.sd_treat, s.n_treat), (s.sd_ctrl, s.n_ctrl)) if sd is not None and n]
    if len({s.study_id for s in studies if lends(s) and (s.sd_treat is not None or s.sd_ctrl is not None)}) < 2:
        raise ValueError("At least two studies have to give their SDs before one can be borrowed from them.")
    value = math.sqrt(sum((n - 1) * sd**2 for sd, n in donors) / sum(n - 1 for _, n in donors)) if how == "pooled" else max(sd for sd, _ in donors)
    out, borrowed = [], []
    for s in studies:
        update = {k: value for k in ("sd_treat", "sd_ctrl") if getattr(s, k) is None}
        if update and None not in (s.mean_treat, s.mean_ctrl, s.n_treat, s.n_ctrl):
            out.append(s.model_copy(update=update))
            borrowed.append(s.label)
        else:
            out.append(s)
    if borrowed:
        warnings.append(
            f"The SD was borrowed from the other studies for {', '.join(borrowed)}: {'their pooled SD' if how == 'pooled' else 'their largest SD'}, {value:.4g} (Cochrane Handbook 6.5.2.7). "
            "This assumes that the outcome varies as much in these studies. Run it again without them to see how much it changes."
        )
    return out


def run_meta_analysis(
    studies: list[StudyInput],
    config: MetaAnalysisConfig,
    *,
    project_id: str = "",
) -> MetaAnalysisResult:
    """Execute a complete, reproducible meta-analysis on validated study inputs."""
    if config.effect_measure not in _VALID_MEASURE_BY_TYPE[config.outcome_type]:
        raise ValueError(
            f"Effect measure '{config.effect_measure.value}' is incompatible with outcome type '{config.outcome_type.value}'."
        )

    warnings: list[str] = []
    excluded: list[ExcludedStudy] = []
    included: list[StudyEffect] = []

    units = {s.unit.strip().lower() for s in studies if s.unit and s.unit.strip()}
    if len(units) > 1:
        warnings.append(f"Multiple measurement units detected across studies: {sorted(units)}. Verify scale compatibility.")
    follow_ups = {s.follow_up.strip().lower() for s in studies if s.follow_up and s.follow_up.strip()}
    if len(follow_ups) > 1:
        warnings.append(f"Multiple follow-up periods detected across studies: {sorted(follow_ups)}. Consider subgrouping.")

    # The GLMM uses the raw counts; the 0.5 correction then only affects weights, Q and I²
    is_glmm = config.estimator == Estimator.GLMM
    # Mantel-Haenszel also pools the counts as they are: the correction only draws the study and gives Q and I²
    zero_method = ZeroEventMethod.CONTINUITY_0_5 if is_glmm or config.fixed_method == Estimator.MH else config.zero_event_method

    if config.borrow_sd:  # only from the studies that will be pooled themselves
        studies = borrow_sds(studies, config.borrow_sd, warnings, lambda s: (s.human_verified or not config.require_human_verified) and not contradiction(s))
    for study in studies:
        if config.require_human_verified and not study.human_verified:
            excluded.append(ExcludedStudy(study_id=study.study_id, label=study.label, reason="Excluded: unverified extraction value (require_human_verified=True; set \"human_verified\": true once checked)."))
            continue
        if wrong := contradiction(study):
            excluded.append(ExcludedStudy(study_id=study.study_id, label=study.label, reason=wrong))
            continue
        if config.fixed_method == Estimator.PETO:
            eff, err = _peto_effect(study, config.alpha)
        else:
            eff, err = compute_study_effect(
                study,
                config.effect_measure,
                zero_event_method=zero_method,
                alpha=config.alpha,
            )
        if eff is None:
            excluded.append(ExcludedStudy(study_id=study.study_id, label=study.label, reason=err or "Invalid/missing inputs."))
        else:
            included.append(eff)

    if not included:
        reasons = "; ".join(sorted({e.reason for e in excluded}))
        raise ValueError(f"No eligible studies remain after validation and exclusions. {reasons}".strip())

    used = {e.study_id: e for e in included}
    if clusters := [s.label for s in studies if s.study_id in used and s.cluster_size is not None and used[s.study_id].effect_measure in _TWO_GROUPS]:
        warnings.append(f"Cluster trials, counted with fewer people because those of one cluster are alike: {', '.join(clusters)}. The result depends on their intracluster correlation: try others.")
    if pairs := [s.label for s in studies if s.study_id in used and s.pair_r is not None and "pair_r" in used[s.study_id].raw_inputs]:
        warnings.append(f"Crossover trials, analysed as pairs: {', '.join(pairs)}. The result depends on the correlation between the two values of a person: try others.")
    used = {e.study_id: (e.estimate, e.se) for e in included}
    warnings += [f.line for f in sense.check([s for s in studies if s.study_id in used], used)]
    if any("biases the pooled value" in e.reason for e in excluded):
        warnings.append("Studies with 0% or 100% were excluded, which biases the pooled proportion. The GLMM estimator keeps them.")
    dropped = [e.label for e in excluded if e.reason.startswith("Zero-event cell")]
    if dropped:
        warnings.append(f"Left out because one group had no events: {', '.join(dropped)}. This can bias the result, most of all for rare harms. Compare it with a result that keeps them.")
    corrected = [e.label for e in included if e.continuity_correction_applied]
    if none := [e.label for e in excluded if e.reason.startswith("Zero-event study")]:
        warnings.append(f"Left out because there were no events: {', '.join(none)}. The pooled rate is then too high.")
    if corrected and config.outcome_type in RATES:
        warnings.append(f"0.5 was added to the events of studies with none: {', '.join(corrected)}. If this is more than a few, ask a biostatistician about a Poisson model.")
    elif corrected and config.fixed_method == Estimator.FE and not is_glmm:
        warnings.append(f"0.5 was added to the counts of studies with no events in a group: {', '.join(corrected)}. With rare events, compare it with the Mantel-Haenszel or Peto method.")
    fe_estimator = Estimator.GLMM if is_glmm else config.fixed_method
    pooled_fixed, w_fixed = _pool_effects(included, model=ModelType.FIXED, estimator=fe_estimator, alpha=config.alpha)
    re_estimator = Estimator.REML if config.estimator == Estimator.FE else config.estimator
    pooled_random, w_random = _pool_effects(included, model=ModelType.RANDOM, estimator=re_estimator, alpha=config.alpha, ci_method=config.ci_method)
    if (spread := q_profile([e.estimate for e in included], [e.variance for e in included], config.alpha)) is not None:
        pooled_random = pooled_random.model_copy(update={"heterogeneity": pooled_random.heterogeneity.model_copy(update=spread)})

    included = [
        e.model_copy(update={"weight_fixed": wf, "weight_random": wr})
        for e, wf, wr in zip(included, w_fixed, w_random)
    ]

    if config.ci_method == CIMethod.HKSJ and len(included) >= 2 and pooled_random.ci_method == CIMethod.NORMAL:
        warnings.append("All studies have the same effect, so the Hartung-Knapp interval cannot be calculated. The standard interval is shown.")
    if pooled_random.ci_method == CIMethod.HKSJ:
        wald, _ = _pool_effects(included, model=ModelType.RANDOM, estimator=re_estimator, alpha=config.alpha)
        if pooled_random.ci_upper - pooled_random.ci_lower < wald.ci_upper - wald.ci_lower:
            warnings.append("The Hartung-Knapp interval is narrower than the standard one here, which happens when the studies agree closely. Report the standard interval too.")
        if len(included) == 2:
            warnings.append("With two studies the Hartung-Knapp interval is often too wide to be useful.")

    is_fixed = config.estimator == Estimator.FE
    subgroups = _run_subgroup_analysis(included, estimator=re_estimator, fixed_method=config.fixed_method, alpha=config.alpha, ci_method=config.ci_method, fixed=is_fixed) if config.subgroup_analysis else None

    def main_model(subset: list[StudyEffect]) -> PooledEstimate:
        """The model of the result: sensitivity analyses of a fixed-effect analysis stay fixed effect, as in metafor's leave1out()."""
        if is_fixed:
            return _pool_effects(subset, model=ModelType.FIXED, estimator=fe_estimator, alpha=config.alpha)[0]
        return _pool_effects(subset, model=ModelType.RANDOM, estimator=re_estimator, alpha=config.alpha, ci_method=config.ci_method)[0]

    leave_one_out: list[SensitivityEntry] = []
    if len(included) >= 3:
        for idx, omitted in enumerate(included):
            subset = [e for j, e in enumerate(included) if j != idx]
            if is_glmm and _glmm_undefined(subset):
                warnings.append(f"Leave-one-out without {omitted.label} could not be computed (all remaining studies are 0% or all 100%).")
                continue
            pr = main_model(subset)
            leave_one_out.append(
                SensitivityEntry(
                    label=f"Omitting {omitted.label}",
                    k_studies=pr.k_studies,
                    display_estimate=pr.display_estimate,
                    display_ci_lower=pr.display_ci_lower,
                    display_ci_upper=pr.display_ci_upper,
                    p_value=pr.p_value,
                    tau2=pr.heterogeneity.tau2,
                    i2=pr.heterogeneity.i2,
                )
            )

    sens_est: list[SensitivityEntry] = []
    choices = [(Estimator.FE, ModelType.FIXED), (Estimator.DL, ModelType.RANDOM), (Estimator.REML, ModelType.RANDOM)]
    if is_glmm:
        choices.append((Estimator.GLMM, ModelType.RANDOM))
    for est_choice, mod in choices:
        pr, _ = _pool_effects(included, model=mod, estimator=est_choice, alpha=config.alpha, ci_method=config.ci_method)
        sens_est.append(
            SensitivityEntry(
                label=f"Estimator: {est_choice.value}",
                k_studies=pr.k_studies,
                display_estimate=pr.display_estimate,
                display_ci_lower=pr.display_ci_lower,
                display_ci_upper=pr.display_ci_upper,
                p_value=pr.p_value,
                tau2=pr.heterogeneity.tau2,
                i2=pr.heterogeneity.i2,
            )
        )

    sens_rob: list[SensitivityEntry] = []
    if config.exclude_high_rob_sensitivity and any(is_high_risk(e.risk_of_bias) for e in included):
        non_high = [e for e in included if not is_high_risk(e.risk_of_bias)]
        if non_high and not (is_glmm and _glmm_undefined(non_high)):
            pr = main_model(non_high)
            sens_rob.append(
                SensitivityEntry(
                    label="Excluding high risk-of-bias studies",
                    k_studies=pr.k_studies,
                    display_estimate=pr.display_estimate,
                    display_ci_lower=pr.display_ci_lower,
                    display_ci_upper=pr.display_ci_upper,
                    p_value=pr.p_value,
                    tau2=pr.heterogeneity.tau2,
                    i2=pr.heterogeneity.i2,
                )
            )

    pub_bias = _run_publication_bias(included, pooled_fixed if is_fixed else pooled_random, alpha=config.alpha)

    limitations = [
        "Statistical significance does not establish clinical importance; interpret pooled estimates alongside absolute risk/effect magnitude, confidence intervals, and heterogeneity.",
        *(["GLMM: study weights, Q and I² are inverse-variance approximations on the logit scale; the model itself uses exact binomial counts."] if is_glmm else []),
        *(["Freeman-Tukey back-transformation uses the harmonic mean sample size and can mislead when study sizes differ greatly; check it against the GLMM."] if config.effect_measure == EffectMeasure.PFT else []),
        *(["The interval of a rate assumes that the events are independent. When one person can have the event several times, the true interval is wider."] if config.outcome_type in RATES else []),
        *(["Correlations are pooled as Fisher's z and shown as correlations. A correlation is no proof that one thing causes the other."] if config.outcome_type == OutcomeType.CORRELATION else []),
        "Zero-event studies are handled strictly according to the configured zero_event_method; no continuity correction is applied unless explicitly requested.",
    ]

    return MetaAnalysisResult(
        project_id=project_id,
        config=config,
        library_versions={"python": platform.python_version(), "numpy": np.__version__},
        k_eligible=len(studies),
        k_included=len(included),
        included_studies=included,
        excluded_studies=excluded,
        pooled_fixed=pooled_fixed,
        pooled_random=pooled_random,
        subgroups=subgroups,
        leave_one_out=leave_one_out,
        sensitivity_estimators=sens_est,
        sensitivity_rob=sens_rob,
        publication_bias=pub_bias,
        warnings=warnings,
        limitations=limitations,
        input_snapshot=[s.model_dump() for s in studies],
    )


def save_analysis_result(db: Database, project_id: str, result: MetaAnalysisResult) -> str:
    """Persist an immutable analysis snapshot in append-only `audit_events`."""
    db.append_audit_event(
        project_id=project_id,
        entity_type="meta_analysis_run",
        entity_id=result.analysis_id,
        action="completed",
        payload=result.model_dump(),
    )
    return result.analysis_id


def list_analysis_history(db: Database, project_id: str) -> list[MetaAnalysisResult]:
    """Return all saved immutable meta-analysis runs for a project."""
    out: list[MetaAnalysisResult] = []
    for ev in db.list_audit_events(project_id):
        if ev.entity_type == "meta_analysis_run":
            out.append(MetaAnalysisResult.model_validate(ev.payload))
    return out


def reproduce_analysis(previous: MetaAnalysisResult) -> MetaAnalysisResult:
    """Re-run an analysis deterministically from its recorded input snapshot and config."""
    studies = [StudyInput.model_validate(row) for row in previous.input_snapshot]
    return run_meta_analysis(studies, previous.config, project_id=previous.project_id)
