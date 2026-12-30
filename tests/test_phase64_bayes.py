"""Bayesian random effects (normal-normal model with a half-normal prior for tau, as bayesmeta)."""

import math

import numpy as np
import pytest

from meta_engine.analysis import MetaAnalysisConfig, StudyInput, run_meta_analysis
from meta_engine.analysis.bayes import for_result, posterior, r_code, render_bayes_svg
from tests.test_phase58_fixed_effect_audit import _log_rr
from tests.test_phase62_tsa import _bcg

_Phi = np.vectorize(lambda x: 0.5 * math.erfc(-x / math.sqrt(2)))


def _brute(y, v, scale):
    """The joint posterior of mu and tau on a 2-D grid, without the closed form for mu."""
    mu = np.linspace(-2.5, 1.0, 701)
    tau = np.linspace(1e-9, 4.0, 801)
    m, t = np.meshgrid(mu, tau, indexing="ij")
    log = -0.5 * (t / scale) ** 2
    for yi, vi in zip(y, v):
        log = log - 0.5 * np.log(vi + t**2) - 0.5 * (yi - m) ** 2 / (vi + t**2)
    p = np.exp(log - log.max())
    p /= p.sum()
    pm, pt = p.sum(axis=1), p.sum(axis=0)
    q = lambda grid, w, a: float(np.interp(a, np.cumsum(w), grid))  # noqa: E731
    # a new study: the chance below x is the mean over the posterior of Phi((x - mu) / tau)
    xs = np.linspace(-4, 2.5, 1301)
    new = [float(np.sum(p * _Phi((x - m) / t))) for x in xs[::10]]
    return {
        "mu": (q(mu, pm, 0.025), q(mu, pm, 0.5), q(mu, pm, 0.975), float(np.sum(pm * mu))), "tau": (q(tau, pt, 0.025), q(tau, pt, 0.5), q(tau, pt, 0.975)),
        "below": float(pm[mu < 0].sum()), "new": (float(np.interp(0.025, new, xs[::10])), float(np.interp(0.975, new, xs[::10]))),
    }


def test_the_posterior_equals_a_brute_force_integration_on_bcg() -> None:
    y, v = map(np.array, _log_rr())
    p, b = posterior(y, v, 0.5), _brute(y, v, 0.5)
    assert (p.mu.low, p.mu.median, p.mu.high, p.mu.mean) == pytest.approx(b["mu"], abs=4e-3)
    assert (p.tau.low, p.tau.median, p.tau.high) == pytest.approx(b["tau"], abs=4e-3)
    assert p.below == pytest.approx(b["below"], abs=1e-3)
    assert (p.predicted.low, p.predicted.high) == pytest.approx(b["new"], abs=1e-2)


def test_with_tau_held_at_0_it_is_the_fixed_effect_model() -> None:
    y, v = map(np.array, _log_rr())
    p = posterior(y, v, 1e-7)
    w = 1 / v
    assert p.mu.mean == pytest.approx(float(np.sum(w * y) / np.sum(w)), abs=1e-6)
    assert p.mu.high - p.mu.median == pytest.approx(1.959964 / math.sqrt(w.sum()), rel=1e-4)


def test_one_study_leaves_the_prior_of_tau_as_it_is() -> None:
    p = posterior(np.array([0.3]), np.array([0.04]), 0.5)
    assert p.tau.median == pytest.approx(0.5 * 0.6744898, rel=2e-3) and p.tau.high == pytest.approx(0.5 * 2.241403, rel=2e-3)


def test_the_grid_grows_when_the_studies_ask_for_it() -> None:
    # very different studies and a tight prior: the posterior of tau still integrates to 1 inside the grid
    p = posterior(np.array([-3.0, 0.0, 3.0, 6.0]), np.array([0.01] * 4), 0.05)
    assert p.tau_grid[-1] > 8 * 0.05 and p.tau.high < p.tau_grid[-1]


def test_for_a_result_and_its_files() -> None:
    result = _bcg()
    p = for_result(result)
    assert p.scale == 0.5 and "bayesmeta" in r_code(result, p) and 'interval.type = "central"' in r_code(result, p)
    assert render_bayes_svg(result, p).startswith("<svg")
    md = run_meta_analysis(
        [StudyInput(study_id=f"m{i}", label=f"M{i}", human_verified=True, mean_treat=10 + i, sd_treat=4, n_treat=40, mean_ctrl=11, sd_ctrl=4, n_ctrl=40) for i in range(3)],
        MetaAnalysisConfig(outcome_type="continuous", effect_measure="MD"),
    )
    with pytest.raises(ValueError, match="scale of the prior"):
        for_result(md)
    assert for_result(md, 2.0).scale == 2.0
    with pytest.raises(ValueError):
        posterior(np.array([0.1]), np.array([0.0]))


def test_a_narrow_posterior_of_tau_gets_a_fine_grid() -> None:
    # large, similar studies and a wide prior: the posterior of tau sits close to 0
    rng = np.random.default_rng(3)
    y, v = 0.1 + rng.normal(0, 0.001, 6), np.full(6, 0.001**2)
    p = posterior(y, v, 5.0)
    tau = np.linspace(0, p.tau.high * 4, 200001)
    log = -0.5 * (tau / 5) ** 2
    w = 1 / (v[None, :] + tau[:, None] ** 2)
    m = (w * y).sum(axis=1) / w.sum(axis=1)
    log = log - 0.5 * np.log(w.sum(axis=1)) + 0.5 * np.log(w).sum(axis=1) - 0.5 * (w * (y - m[:, None]) ** 2).sum(axis=1)
    d = np.exp(log - log.max())
    c = np.cumsum(d) / d.sum()
    assert p.tau.median == pytest.approx(float(np.interp(0.5, c, tau)), rel=0.01)
    assert p.tau.high == pytest.approx(float(np.interp(0.975, c, tau)), rel=0.01)
