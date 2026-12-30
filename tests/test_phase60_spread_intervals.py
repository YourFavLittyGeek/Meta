"""95% intervals of tau², I² and H² by the Q-profile method (Viechtbauer 2007), as metafor's confint()."""

import math

import pytest

from meta_engine.analysis.engine import chi2_ppf, chi2_sf, q_profile
from tests.test_phase58_fixed_effect_audit import _log_rr, _run


def test_chi2_quantiles() -> None:
    assert chi2_ppf(0.975, 12) == pytest.approx(23.3367, abs=1e-3) and chi2_ppf(0.025, 12) == pytest.approx(4.4038, abs=1e-3)
    for df in (1, 3, 30):
        assert 1 - chi2_sf(chi2_ppf(0.9, df), df) == pytest.approx(0.9, abs=1e-9)


def test_bcg_matches_metafor() -> None:
    # metafor: confint(rma(yi, vi, data = escalc("RR", ..., data = dat.bcg))) gives tau² 0.1197 to 1.1115, I² 81.9 to 97.7%, H² 5.53 to 43.07
    h = _run("REML").pooled_random.heterogeneity
    assert (h.tau2_ci_lower, h.tau2_ci_upper) == (pytest.approx(0.1197, abs=1e-4), pytest.approx(1.1115, abs=1e-4))
    assert (h.i2_ci_lower, h.i2_ci_upper) == (pytest.approx(81.92, abs=0.05), pytest.approx(97.68, abs=0.05))
    assert (h.h2_ci_lower, h.h2_ci_upper) == (pytest.approx(5.53, abs=0.01), pytest.approx(43.07, abs=0.02))


def test_each_end_is_where_the_generalised_q_meets_its_quantile() -> None:
    y, v = _log_rr()
    ends = q_profile(y, v)

    def q(t2: float) -> float:
        w = [1 / (x + t2) for x in v]
        mu = sum(a * b for a, b in zip(w, y)) / sum(w)
        return sum(a * (b - mu) ** 2 for a, b in zip(w, y))

    assert q(ends["tau2_ci_lower"]) == pytest.approx(chi2_ppf(0.975, len(y) - 1), rel=1e-6)
    assert q(ends["tau2_ci_upper"]) == pytest.approx(chi2_ppf(0.025, len(y) - 1), rel=1e-6)


def test_studies_that_agree_start_the_interval_at_zero() -> None:
    ends = q_profile([0.1, 0.3, 0.0, 0.2], [0.04] * 4)  # Q = 1.25 on 3 df
    assert ends["tau2_ci_lower"] == 0 and ends["i2_ci_lower"] == 0 and ends["h2_ci_lower"] == 1
    assert ends["tau2_ci_upper"] > 0 and math.isfinite(ends["tau2_ci_upper"])
    # Studies that agree even more than chance allows: both ends are 0, as metafor gives
    assert q_profile([0.1, 0.1001, 0.0999], [0.04] * 3)["tau2_ci_upper"] == 0


def test_one_study_has_no_interval() -> None:
    assert q_profile([0.1], [0.04]) is None
