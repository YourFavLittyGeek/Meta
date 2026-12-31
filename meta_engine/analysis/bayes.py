"""Bayesian random-effects meta-analysis, the normal-normal model of the R package bayesmeta (Röver 2020, J Stat Softw 93:6).

y_i ~ N(theta_i, s_i²), theta_i ~ N(mu, tau²), a flat prior for mu and a half-normal prior for tau. With mu flat, mu given tau is
normal, so the posterior of tau has a closed form up to a constant, and everything else is a mixture of normals over tau: no
sampling, the same answer every time. Murph integrates over a fine grid of tau, as bayesmeta's DIRECT method does with its own grid.

The default scale of the half-normal prior, 0.5 on the log scale of a ratio, is the one Röver et al. (2021, Res Synth Methods 12:448)
call weakly informative for most meta-analyses; for other measures the scale has to be chosen.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from meta_engine.analysis.models import EffectMeasure, MetaAnalysisResult
from meta_engine.analysis.single_arm import back_transform

_GRID = 4001
_Z = 1.959963984540054


def _cdf(x: np.ndarray) -> np.ndarray:
    return 0.5 * np.asarray(np.frompyfunc(lambda v: math.erfc(-v / math.sqrt(2)), 1, 1)(x), dtype=float)


@dataclass(frozen=True)
class Summary:
    mean: float
    median: float
    low: float
    high: float


@dataclass(frozen=True)
class Posterior:
    mu: Summary
    tau: Summary
    predicted: Summary  # the effect in a new study
    below: float  # the chance that mu is below the value of no difference
    scale: float  # of the half-normal prior of tau
    tau_grid: np.ndarray
    tau_density: np.ndarray
    mu_parts: tuple[np.ndarray, np.ndarray, np.ndarray]  # weights, means and SDs of the normals that make the posterior of mu


def _simpson(n: int) -> np.ndarray:
    w = np.ones(n)
    w[1:-1:2], w[2:-1:2] = 4, 2
    return w / 3


def _quantile(weights: np.ndarray, means: np.ndarray, sds: np.ndarray, p: float) -> float:
    low, high = float(np.min(means - 12 * sds)), float(np.max(means + 12 * sds))
    for _ in range(100):
        mid = (low + high) / 2
        if float(np.sum(weights * _cdf((mid - means) / sds))) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def _mixture(weights: np.ndarray, means: np.ndarray, sds: np.ndarray) -> Summary:
    return Summary(float(np.sum(weights * means)), _quantile(weights, means, sds, 0.5), _quantile(weights, means, sds, 0.025), _quantile(weights, means, sds, 0.975))


def posterior(y: np.ndarray, v: np.ndarray, scale: float = 0.5, null: float = 0.0) -> Posterior:
    """y: effects on the scale of the calculation, v: their variances, scale: of the half-normal prior of tau."""
    y, v = np.asarray(y, dtype=float), np.asarray(v, dtype=float)
    if len(y) < 1 or len(y) != len(v) or np.any(v <= 0) or not np.all(np.isfinite(y)):
        raise ValueError("Each study needs an effect and a variance above 0.")
    if not scale > 0 or not math.isfinite(scale):
        raise ValueError("The scale of the prior for τ has to be above 0.")
    # The grid is even on log tau, from a billionth of its top to the top, so it is fine where the posterior piles up
    # near 0 and still reaches far: 8 prior scales at first, wider when the studies ask for it
    top = 8 * scale
    for _ in range(12):
        s_grid = np.linspace(math.log(top * 1e-9), math.log(top), _GRID)
        tau = np.exp(s_grid)
        total = v[None, :] + tau[:, None] ** 2
        w = 1 / total
        var_mu = 1 / w.sum(axis=1)
        mu_hat = (w * y[None, :]).sum(axis=1) * var_mu
        log_like = 0.5 * np.log(var_mu) - 0.5 * np.log(total).sum(axis=1) - 0.5 * (w * (y[None, :] - mu_hat[:, None]) ** 2).sum(axis=1)
        log_post = log_like - 0.5 * (tau / scale) ** 2
        if log_post[-1] - log_post.max() < -40:
            break
        top *= 2
    dens = np.exp(log_post - log_post.max())
    ds = s_grid[1] - s_grid[0]
    on_log = dens * tau  # the density on the scale of log tau
    area = float(np.sum(on_log * _simpson(_GRID) * ds))
    dens /= area
    on_log /= area
    weights = on_log * _simpson(_GRID) * ds  # the share of the posterior at each tau
    cumulative = np.concatenate([[0.0], np.cumsum((on_log[1:] + on_log[:-1]) / 2 * ds)])
    cumulative /= cumulative[-1]

    def tau_at(q: float) -> float:
        return float(np.exp(np.interp(q, cumulative, s_grid)))

    tau_sum = Summary(float(np.sum(weights * tau)), tau_at(0.5), tau_at(0.025), tau_at(0.975))
    sd_mu = np.sqrt(var_mu)
    mu = _mixture(weights, mu_hat, sd_mu)
    new = _mixture(weights, mu_hat, np.sqrt(var_mu + tau**2))
    below = float(np.sum(weights * _cdf((null - mu_hat) / sd_mu)))
    return Posterior(mu, tau_sum, new, below, scale, tau, dens, (weights, mu_hat, sd_mu))


COMPARATIVE = {EffectMeasure.ROM, EffectMeasure.OR, EffectMeasure.RR, EffectMeasure.HR, EffectMeasure.IRR, EffectMeasure.RD, EffectMeasure.MD, EffectMeasure.SMD, EffectMeasure.HEDGES_G, EffectMeasure.ZCOR}


def default_scale(measure: EffectMeasure) -> float | None:
    """0.5 for a ratio or a standardised difference; none for measures in the units of the outcome."""
    if measure in (EffectMeasure.ROM, EffectMeasure.RR, EffectMeasure.OR, EffectMeasure.HR, EffectMeasure.IRR, EffectMeasure.SMD, EffectMeasure.HEDGES_G):
        return 0.5
    return None


def for_result(result: MetaAnalysisResult, scale: float | None = None) -> Posterior:
    studies = result.included_studies
    if not studies:
        raise ValueError("There are no studies to pool.")
    if result.config.effect_measure == EffectMeasure.PFT:
        raise ValueError("The Bayesian model is not offered for the Freeman-Tukey scale. Use the logit scale.")
    scale = scale if scale is not None else default_scale(result.config.effect_measure)
    if scale is None:
        on = {EffectMeasure.PLOGIT: "on the logit scale", EffectMeasure.IR: "on the log scale of the rate", EffectMeasure.ZCOR: "on Fisher's z scale"}.get(result.config.effect_measure, "in the units of the outcome")
        raise ValueError(f"Give the scale of the prior for τ, {on}: about half the largest difference between studies you think plausible.")
    return posterior(np.array([s.estimate for s in studies]), np.array([s.variance for s in studies]), scale)


def shown(result: MetaAnalysisResult, value: float) -> float:
    if result.included_studies[0].on_log_scale:
        return math.exp(value)
    return back_transform(result.config.effect_measure, value)


def _density(p: Posterior, x: np.ndarray) -> np.ndarray:
    w, m, sd = p.mu_parts
    return np.sum(w[None, :] * np.exp(-0.5 * ((x[:, None] - m[None, :]) / sd[None, :]) ** 2) / (sd[None, :] * math.sqrt(2 * math.pi)), axis=1)


def render_bayes_svg(result: MetaAnalysisResult, p: Posterior) -> str:
    """Two panels: the posterior of the pooled effect with its 95% credible interval, and the posterior of tau beside its prior."""
    from meta_engine.analysis.plots import _esc, _frame, format_effect

    width, height = 780, 380
    measure = result.config.effect_measure
    ratio = result.included_studies[0].on_log_scale
    parts = _frame(width, height, f"Bayesian random effects: {result.config.outcome_name}", f"Flat prior for the pooled effect, half-normal prior for τ with scale {p.scale:g}", (0, 0, 0, 0))
    parts = parts[:-1]  # no frame box: two panels of their own

    def panel(x0: float, title: str, xs: np.ndarray, ys: np.ndarray, shade: tuple[float, float] | None, ticks: list[tuple[float, str]], prior: np.ndarray | None = None) -> None:
        y0, w, h = 80, 320, 220
        parts.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#ffffff" stroke="#9ca3af"/>')
        parts.append(f'<text x="{x0}" y="{y0 - 10}" font-size="12" font-weight="bold" fill="#111827">{_esc(title)}</text>')
        top = float(max(ys.max(), prior.max() if prior is not None else 0)) * 1.08 or 1.0
        lo, hi = float(xs[0]), float(xs[-1])
        sx = lambda x: x0 + (x - lo) / (hi - lo) * w  # noqa: E731
        sy = lambda d: y0 + h - d / top * h  # noqa: E731
        if shade:
            inside = (xs >= shade[0]) & (xs <= shade[1])
            pts = [f"{sx(shade[0]):.1f},{sy(0):.1f}", *(f"{sx(a):.1f},{sy(b):.1f}" for a, b in zip(xs[inside], ys[inside])), f"{sx(shade[1]):.1f},{sy(0):.1f}"]
            parts.append(f'<polygon points="{" ".join(pts)}" fill="#bfdbfe"/>')
        parts.append(f'<polyline points="{" ".join(f"{sx(a):.1f},{sy(b):.1f}" for a, b in zip(xs, ys))}" fill="none" stroke="#1d4ed8" stroke-width="2"/>')
        if prior is not None:
            parts.append(f'<polyline points="{" ".join(f"{sx(a):.1f},{sy(b):.1f}" for a, b in zip(xs, prior))}" fill="none" stroke="#6b7280" stroke-width="1.5" stroke-dasharray="5,4"/>')
        for x, label in ticks:
            if lo <= x <= hi:
                parts.append(f'<line x1="{sx(x):.1f}" y1="{y0 + h}" x2="{sx(x):.1f}" y2="{y0 + h + 4}" stroke="#374151"/>')
                parts.append(f'<text x="{sx(x):.1f}" y="{y0 + h + 17}" text-anchor="middle" font-size="10" fill="#374151">{_esc(label)}</text>')

    mu = p.mu
    span = max(mu.high - mu.low, 1e-6)
    xs = np.linspace(mu.low - 1.2 * span, mu.high + 1.2 * span, 400)
    if ratio:
        tick_values = [v for v in (0.1, 0.2, 0.25, 0.33, 0.5, 0.67, 0.8, 1, 1.25, 1.5, 2, 3, 4, 5, 10) if xs[0] <= math.log(v) <= xs[-1]]
        ticks = [(math.log(v), f"{v:g}") for v in tick_values]
    else:
        ticks = [(float(x), format_effect(measure, shown(result, float(x)))) for x in np.linspace(xs[0], xs[-1], 5)]
    panel(40, "Pooled effect" + (" (ratio, log axis)" if ratio else ""), xs, _density(p, xs), (mu.low, mu.high), ticks)
    t_hi = max(p.tau.high * 1.6, 3 * p.scale)
    keep = p.tau_grid <= t_hi
    tg = np.concatenate([[0.0], p.tau_grid[keep]])  # the grid starts a hair above 0
    density = np.concatenate([[p.tau_density[0]], p.tau_density[keep]])
    prior = 2 / (p.scale * math.sqrt(2 * math.pi)) * np.exp(-0.5 * (tg / p.scale) ** 2)
    panel(420, "Heterogeneity τ: posterior, and prior dashed", tg, density, (p.tau.low, p.tau.high), [(float(x), f"{x:.2g}") for x in np.linspace(0, tg[-1], 5)], prior)
    est = lambda s: f"{format_effect(measure, shown(result, s.median))} [{format_effect(measure, shown(result, s.low))}, {format_effect(measure, shown(result, s.high))}]"  # noqa: E731
    parts += [
        f'<text x="40" y="{height - 34}" font-size="11" fill="#111827">Pooled (median, 95% credible interval): {_esc(est(mu))}. In a new study: {_esc(est(p.predicted))}.</text>',
        f'<text x="40" y="{height - 16}" font-size="11" fill="#111827">τ {p.tau.median:.3g} [{p.tau.low:.3g}, {p.tau.high:.3g}]. Blue area: the 95% credible interval.</text>',
        "</svg>",
    ]
    return "\n".join(parts)


def r_code(result: MetaAnalysisResult, p: Posterior) -> str:
    """The same model in R with bayesmeta, and Murph's numbers beside it."""
    from meta_engine.analysis import r_script as r

    lines = r._setup(result, f"{result.config.outcome_name}: Bayesian random effects")
    lines += [
        "# ---- Bayesian random effects ----",
        '# install.packages("bayesmeta")',
        "library(bayesmeta)",
        f"bayes <- bayesmeta(y = studies$yi, sigma = sqrt(studies$vi), labels = studies$study, tau.prior = function(t) dhalfnormal(t, scale = {p.scale!r}))",
        "print(bayes$summary)",
        *r._compare([
            ("mu median", p.mu.median, 'bayes$summary["median", "mu"]'), ("mu 2.5%", p.mu.low, 'bayes$summary["95% lower", "mu"]'), ("mu 97.5%", p.mu.high, 'bayes$summary["95% upper", "mu"]'),
            ("mu mean", p.mu.mean, 'bayes$summary["mean", "mu"]'),
            ("tau median", p.tau.median, 'bayes$summary["median", "tau"]'), ("tau 2.5%", p.tau.low, 'bayes$summary["95% lower", "tau"]'), ("tau 97.5%", p.tau.high, 'bayes$summary["95% upper", "tau"]'),
            ("new study 2.5%", p.predicted.low, 'bayes$summary["95% lower", "theta"]'), ("new study 97.5%", p.predicted.high, 'bayes$summary["95% upper", "theta"]'),
            ("chance below 0", p.below, "bayes$pposterior(mu = 0)"),
        ], 5e-3, "bayesmeta's own integration is approximate, so small differences are expected. It gives equal-tailed 95% intervals with interval.type = \"central\"; its default is the shortest interval, so set it to compare"),
        "",
    ]
    text = "\n".join(lines).replace('install.packages(c("metafor"))', 'install.packages(c("metafor", "bayesmeta"))', 1)
    return text.replace("labels = studies$study, ", 'labels = studies$study, interval.type = "central", ', 1)
