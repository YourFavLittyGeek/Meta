"""How easily a result would change: the fragility index of a meta-analysis, and a permutation test for meta-regression.

Fragility index (Atal 2019, J Clin Epidemiol 111:32, as the R package fragility by Lin 2021): the fewest people whose outcome
would have to be the other one, in one group of one study after another, for a significant pooled result to stop being
significant, or for one that is not to become so. At each step Murph tries one more or one fewer event in each group of each
study, with the same model and settings as the analysis, and keeps the change that moves the p value furthest toward the line.
A small number means that a few people decide the result. It says nothing about bias.

Permutation test (Higgins & Thompson 2004, Stat Med 23:1663, as metafor's permutest): the covariates are shuffled between the
studies, the meta-regression is fitted again, and the p value is the share of shuffles that fit at least as well as the real
order. Every order is tried when there are few enough; otherwise 1,000 shuffles with a fixed seed.
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Mapping
from dataclasses import dataclass, field

from meta_engine.analysis.engine import _peto_effect, _pool_effects, compute_study_effect
from meta_engine.analysis.models import Estimator, MetaAnalysisResult, ModelType, OutcomeType, StudyInput, ZeroEventMethod

_MOST_STEPS = 300


@dataclass
class Change:
    study: str
    group: str  # "treatment" or "control"
    events: int  # the events of that group after the change


@dataclass
class Fragility:
    index: int | None  # None: no change of up to the limit was enough
    significant: bool  # before any change
    p_before: float
    p_after: float | None
    changes: list[Change] = field(default_factory=list)
    limit: int = _MOST_STEPS


def _effect(row: list[int], label: str, result: MetaAnalysisResult) -> object | None:
    c = result.config
    zero = ZeroEventMethod.CONTINUITY_0_5 if c.fixed_method == Estimator.MH else c.zero_event_method
    e1, n1, e2, n2 = row
    s = StudyInput(study_id=label, label=label, human_verified=True, events_treat=e1, total_treat=n1, events_ctrl=e2, total_ctrl=n2)
    return _peto_effect(s, c.alpha)[0] if c.fixed_method == Estimator.PETO else compute_study_effect(s, c.effect_measure, zero_event_method=zero, alpha=c.alpha)[0]


def _pooled(effects: list[object | None], result: MetaAnalysisResult) -> tuple[float, float] | None:
    """The p value and the estimate, with the model and settings of the analysis."""
    c = result.config
    kept = [e for e in effects if e is not None]
    if not kept:
        return None
    if c.estimator == Estimator.FE:
        pooled = _pool_effects(kept, model=ModelType.FIXED, estimator=c.fixed_method, alpha=c.alpha)[0]  # type: ignore[arg-type]
    else:
        pooled = _pool_effects(kept, model=ModelType.RANDOM, estimator=c.estimator, alpha=c.alpha, ci_method=c.ci_method)[0]  # type: ignore[arg-type]
    return (pooled.p_value, pooled.estimate) if pooled.p_value is not None else None


def fragility(result: MetaAnalysisResult) -> Fragility:
    if result.config.outcome_type != OutcomeType.BINARY:
        raise ValueError("The fragility index counts people with and without an event, so it needs events in two groups")
    studies = result.included_studies
    if any(s.raw_inputs.get(k) is None for s in studies for k in ("events_treat", "total_treat", "events_ctrl", "total_ctrl")):
        raise ValueError("Some studies were entered without their counts")
    labels = [s.label for s in studies]
    counts = [[s.raw_inputs[k] for k in ("events_treat", "total_treat", "events_ctrl", "total_ctrl")] for s in studies]
    if any(not float(v).is_integer() for row in counts for v in row) or any(s.raw_inputs.get("people") for s in studies):
        raise ValueError("Cluster trials count fewer than their people, so their events cannot be changed one by one")
    counts = [[int(v) for v in row] for row in counts]
    alpha = result.config.alpha
    effects = [_effect(r, label, result) for r, label in zip(counts, labels)]
    first = _pooled(effects, result)
    if first is None:
        raise ValueError("The result has no p value")
    p0, estimate = first
    significant = p0 < alpha
    # Toward no difference when the result is significant, away from it when it is not: more events in the group that has fewer, or fewer in the other
    above = estimate > 0  # the log of a ratio, or a difference
    toward = ((0, -1), (2, 1)) if above == significant else ((0, 1), (2, -1))
    changes: list[Change] = []
    p_now = p0
    for _ in range(_MOST_STEPS):
        best: tuple[float, int, int, int, object | None] | None = None
        for i, row in enumerate(counts):
            for col, step in toward:
                new = row[col] + step
                if not 0 <= new <= row[col + 1]:
                    continue
                changed = row[:]
                changed[col] = new
                one = _effect(changed, labels[i], result)
                got = _pooled([*effects[:i], one, *effects[i + 1:]], result)
                if got is None:
                    continue
                score = got[0] if significant else -got[0]
                if best is None or score > best[0] + 1e-15:
                    best = (score, i, col, new, one)
        if best is None:
            break
        _, i, col, new, one = best
        counts[i][col] = new
        effects[i] = one
        changes.append(Change(labels[i], "treatment" if col == 0 else "control", new))
        p_now = best[0] if significant else -best[0]
        if (p_now >= alpha) == significant:
            return Fragility(len(changes), significant, p0, p_now, changes)
    return Fragility(None, significant, p0, p_now, changes)


@dataclass
class Permutation:
    p: float  # of all covariates together
    coefficients: dict[str, float]  # p of each coefficient but the intercept
    shuffles: int
    exact: bool


def permutation_test(result: MetaAnalysisResult, covariates: Mapping[str, Mapping[str, float | str]], made: object, most: int = 1000, seed: int = 20040501) -> Permutation:
    """`made`: the regression as fitted (further.Regression). The same covariates are shuffled together, so that they keep their relation."""
    from meta_engine.analysis.further import regression

    used = [s.study_id for s in result.included_studies if all(v.get(s.study_id) not in (None, "") for v in covariates.values())]
    rows = [{name: values[sid] for name, values in covariates.items()} for sid in used]
    k = len(used)
    exact = math.factorial(k) <= most
    orders = itertools.permutations(range(k)) if exact else None
    rng = random.Random(seed)
    observed_f = made.f  # type: ignore[attr-defined]
    observed_t = {c.name: abs(c.t) for c in made.coefficients[1:]}  # type: ignore[attr-defined]
    as_large, each, count = 0, dict.fromkeys(observed_t, 0), 0
    for n in range(math.factorial(k) if exact else most):
        order = next(orders) if orders is not None else (tuple(range(k)) if n == 0 else tuple(rng.sample(range(k), k)))
        shuffled = {name: {sid: rows[j][name] for sid, j in zip(used, order)} for name in covariates}
        try:
            again = regression(result, shuffled)
        except ValueError:  # this order makes the covariates fit exactly, or say the same thing: it is as extreme as can be
            as_large += 1
            for name in each:
                each[name] += 1
            count += 1
            continue
        count += 1
        as_large += again.f >= observed_f - 1e-10
        for c in again.coefficients[1:]:
            if c.name in each:
                each[c.name] += abs(c.t) >= observed_t[c.name] - 1e-10
    # the real order is one of the shuffles: it is always counted, so the p value is never 0
    return Permutation(as_large / count, {name: v / count for name, v in each.items()}, count, exact)
