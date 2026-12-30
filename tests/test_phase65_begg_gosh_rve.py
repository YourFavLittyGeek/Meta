"""Begg's rank correlation test, the GOSH plot and cluster-robust variance."""

import itertools
import math

import numpy as np
import pytest

from meta_engine.analysis.gosh import for_result as gosh_of, r_code as gosh_r, render_gosh_svg, subsets
from meta_engine.analysis.rve import for_result as rve_of, r_code as rve_r, robust
from meta_engine.analysis.small_study import kendall, rank_test
from tests.test_phase58_fixed_effect_audit import _log_rr
from tests.test_phase62_tsa import _bcg


def test_begg_on_bcg_is_metafors() -> None:
    y, v = map(np.array, _log_rr())
    found = rank_test(y, v)
    assert found.exact and found.tau == pytest.approx(0.0256, abs=5e-5) and found.p == pytest.approx(0.9524, abs=5e-5)  # metafor's ranktest() on dat.bcg


def test_the_exact_p_value_counts_every_ordering() -> None:
    rng = np.random.default_rng(1)
    x, y = rng.normal(size=7), rng.normal(size=7)
    found = kendall(x, y)
    order = np.argsort(np.argsort(y))
    s = lambda r: sum(np.sign(i - j) * np.sign(r[i] - r[j]) for i, j in itertools.combinations(range(7), 2))  # noqa: E731
    xr = np.argsort(np.argsort(x))
    observed = s([order[i] for i in np.argsort(xr)])
    every = [s(p) for p in itertools.permutations(range(7))]
    p = min(1.0, 2 * min(np.mean([e <= observed for e in every]), np.mean([e >= observed for e in every])))
    assert found.p == pytest.approx(p, abs=1e-12) and found.tau == pytest.approx(observed / 21)


def test_ties_use_tau_b_and_the_normal_approximation() -> None:
    x, y = np.array([1, 2, 2, 3, 4, 5.0]), np.array([1, 3, 2, 2, 5, 4.0])
    found = kendall(x, y)
    assert not found.exact
    c = d = 0
    for i, j in itertools.combinations(range(6), 2):
        s = np.sign(x[i] - x[j]) * np.sign(y[i] - y[j])
        c, d = c + (s > 0), d + (s < 0)
    assert found.tau == pytest.approx((c - d) / math.sqrt((15 - 1) * (15 - 1)))


def test_gosh_fits_every_subset() -> None:
    result = _bcg("FE")
    g = gosh_of(result)
    assert g.every and len(g.estimate) == 2**13 - 1 - 13
    whole = int(np.argmax(g.members.sum(axis=1)))
    assert g.estimate[whole] == pytest.approx(result.pooled_fixed.estimate, abs=1e-9)
    assert g.i2[whole] == pytest.approx(result.pooled_random.heterogeneity.i2 if result.pooled_random.heterogeneity.i2 > 1 else result.pooled_random.heterogeneity.i2 * 100, rel=1e-6)
    assert render_gosh_svg(result, g, 0).startswith("<svg") and "gosh(" in gosh_r(result, g)


def test_gosh_draws_the_same_random_subsets_each_time() -> None:
    rng = np.random.default_rng(5)
    y, v = rng.normal(size=20), rng.uniform(0.05, 0.2, 20)
    a, b = subsets(y, v), subsets(y, v)
    assert not a.every and np.array_equal(a.estimate, b.estimate)


def test_robust_with_one_effect_per_paper_is_hc2() -> None:
    y, v = map(np.array, _log_rr())
    tau2 = 0.3132
    found = robust(y, v, tau2, [str(i) for i in range(len(y))])
    w = 1 / (v + tau2)
    m = 1 / w.sum()
    mu = m * np.sum(w * y)
    hc2 = m**2 * np.sum(w**2 * (y - mu) ** 2 / (1 - m * w))
    assert found.estimate == pytest.approx(mu) and found.se == pytest.approx(math.sqrt(hc2), rel=1e-10)
    assert 1 < found.df < len(y)


def test_robust_for_a_result_and_clusters() -> None:
    result = _bcg()
    found = rve_of(result)
    assert found.estimate == pytest.approx(result.pooled_random.estimate, abs=1e-9) and found.clusters == 13
    assert "clubSandwich = TRUE" in rve_r(result, found)
    y, v = map(np.array, _log_rr())
    two = robust(y, v, 0.3, ["a"] * 6 + ["b"] * 7)
    assert two.clusters == 2 and two.df < 2
    with pytest.raises(ValueError):
        robust(y, v, 0.3, ["a"] * 13)


def test_robust_with_tiny_variances_and_gosh_with_large_effects() -> None:
    rng = np.random.default_rng(2)
    y, v = 0.2 + rng.normal(0, 0.001, 8), np.full(8, 1e-6)
    assert robust(y, v, 0.0, list("aabbccdd")).se > 0
    big = 1e4 + rng.normal(0, 0.01, 6)
    g = subsets(big, np.full(6, 1e-6))
    whole = int(np.argmax(g.members.sum(axis=1)))
    w = np.full(6, 1e6)
    q = float(np.sum(w * (big - big.mean()) ** 2))
    assert g.i2[whole] == pytest.approx(max(0.0, (q - 5) / q) * 100, abs=1e-6)
