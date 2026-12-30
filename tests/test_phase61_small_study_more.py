"""Selection model, PET-PEESE and fail-safe N."""

import math

import numpy as np
import pytest

from meta_engine.analysis.small_study import _intercept, _NoDelta, _Selection, fail_safe_n, selection_model, small_study
from meta_engine.analysis.accuracy import _minimise
from tests.test_phase58_fixed_effect_audit import _log_rr, _run


def test_fail_safe_n_of_bcg_is_598_as_in_metafor() -> None:
    y, v = _log_rr()
    assert fail_safe_n(np.array(y), np.array(v)) == 598  # metafor's documentation of fsn() on dat.bcg


def test_pet_and_peese_are_weighted_regressions() -> None:
    y, v = map(np.array, _log_rr())
    for x in (np.sqrt(v), v):
        a = np.column_stack([np.ones(len(y)), x]) / np.sqrt(v)[:, None]
        beta = np.linalg.lstsq(a, y / np.sqrt(v), rcond=None)[0]
        assert _intercept(y, x, v).estimate == pytest.approx(beta[0], rel=1e-9)


def test_without_selection_the_model_is_the_maximum_likelihood_random_effects_model() -> None:
    y, v = map(np.array, _log_rr())
    model = _Selection(y, v, "less", False)
    found, _, _, good = _minimise(_NoDelta(model), np.array([-0.7, -0.5]))
    mu, tau2 = found[0], math.exp(2 * found[1])
    w = 1 / (v + tau2)
    assert good and mu == pytest.approx(float(np.sum(w * y) / np.sum(w)), abs=1e-5)  # the ML equations
    assert tau2 == pytest.approx(0.2800, abs=2e-3)  # metafor: rma(..., method = "ML") gives tau² 0.2800 on dat.bcg


def test_a_flip_of_every_sign_flips_the_answer() -> None:
    y, v = map(np.array, _log_rr())
    a, b = selection_model(y, v, "less"), selection_model(-y, v, "greater")
    assert b.estimate == pytest.approx(-a.estimate, abs=1e-5) and b.delta == pytest.approx(a.delta, rel=1e-4)


def test_studies_that_are_all_significant_give_no_selection_model() -> None:
    found = small_study([1.0, 1.2, 0.9, 1.1, 1.3, 1.0, 0.95, 1.05, 1.15, 1.2], [0.01 + 0.002 * i for i in range(10)], 1.0)
    assert found.selection is None and "one side" in found.selection_problem and found.pet.se > 0


def test_in_the_analysis() -> None:
    b = _run("REML").publication_bias
    assert b.fail_safe_n == 598 and b.selection_side == "less" and 0 < b.selection_delta and b.pet_display > 0 and b.use_peese is False


def test_the_same_standard_errors_are_a_message_not_an_error() -> None:
    with pytest.raises(ValueError, match="same standard error"):
        small_study([1.0, 0.2, 0.5, 0.1], [0.04] * 4, 0.5)


def test_with_no_spread_left_the_standard_error_is_that_of_the_fixed_model() -> None:
    y = np.array([0.10, 0.35, 0.22, 0.05, 0.41, 0.18, 0.30, 0.12, 0.27, 0.20])
    v = np.array([0.020, 0.030, 0.015, 0.040, 0.025, 0.018, 0.035, 0.022, 0.028, 0.019])
    random, fixed = selection_model(y, v, "greater"), selection_model(y, v, "greater", fixed=True)
    if random.tau2 < 1e-6:
        assert random.se == pytest.approx(fixed.se, rel=1e-3) and random.estimate == pytest.approx(fixed.estimate, abs=1e-4)
