"""What a relative effect means for 1,000 people, given the risk without the intervention (Cochrane Handbook, chapters 14 and 15).

And the number needed to treat: one over the difference in risk, with its interval from the limits of the difference. When that
interval includes no difference, the interval of the number needed to treat goes through infinity, from one fewer event to one
more (Altman 1998, BMJ 317:1309).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from meta_engine.analysis.models import EffectMeasure, Estimator, MetaAnalysisResult

MEASURES = (EffectMeasure.RR, EffectMeasure.OR, EffectMeasure.RD, EffectMeasure.HR)


@dataclass(frozen=True)
class Baseline:
    events: int
    total: int
    lowest: float
    highest: float

    @property
    def risk(self) -> float:
        return self.events / self.total


@dataclass(frozen=True)
class Absolute:
    """All as shares of 1. `difference` is the risk with the intervention minus the risk without it."""

    without: float
    with_it: float
    with_low: float
    with_high: float
    difference: float
    low: float
    high: float
    stopped: bool  # a risk went past 0 or 1 and was held there


def control_risk(result: MetaAnalysisResult) -> Baseline | None:
    """The events of all comparison groups over their people. None where the studies were entered without counts."""
    rows = [(s.raw_inputs.get("events_ctrl"), s.raw_inputs.get("total_ctrl")) for s in result.included_studies]
    if not rows or any(e is None or not n for e, n in rows):
        return None
    risks = [e / n for e, n in rows]  # type: ignore[operator]
    return Baseline(int(sum(e for e, _ in rows)), int(sum(n for _, n in rows)), min(risks), max(risks))  # type: ignore[misc]


def _risk(measure: EffectMeasure, effect: float, base: float) -> float:
    if measure == EffectMeasure.RR:
        return base * effect
    if measure == EffectMeasure.OR:
        return base * effect / (1 - base + base * effect)
    if measure == EffectMeasure.HR:
        return 1 - (1 - base) ** effect
    return base + effect


def absolute(result: MetaAnalysisResult, base: float) -> Absolute | None:
    """The interval is that of the relative effect. The baseline risk is taken as known."""
    measure = result.config.effect_measure
    # Nothing can be fewer than none: a relative effect says nothing at a risk of 0, nor at a risk of 1
    if measure not in MEASURES or not 0 <= base <= 1 or (measure != EffectMeasure.RD and not 0 < base < 1):
        return None
    pooled = result.pooled_fixed if result.config.estimator == Estimator.FE else result.pooled_random
    plain = [_risk(measure, v, base) for v in (pooled.display_estimate, pooled.display_ci_lower, pooled.display_ci_upper)]
    held = [min(1.0, max(0.0, v)) for v in plain]
    return Absolute(base, held[0], held[1], held[2], held[0] - base, held[1] - base, held[2] - base, held != plain)


def _count(share: float, digits: int) -> str:
    return f"{abs(share) * 1000:,.{digits}f}"


def in_words(a: Absolute) -> dict[str, str]:
    """Whole people for each 1,000. A rare outcome keeps one decimal, or everything would be 0."""
    digits = 1 if a.without < 0.01 else 0

    def change(v: float) -> str:
        n = _count(v, digits)
        return f"{n} {'more' if v > 0 else 'fewer'}" if float(n.replace(",", "")) else "0"

    return {
        "without": _count(a.without, digits), "with_it": f"{_count(a.with_it, digits)} ({_count(a.with_low, digits)} to {_count(a.with_high, digits)})",
        "difference": f"{change(a.difference)} ({change(a.low)} to {change(a.high)})",
        "nnt": nnt(a) or "",
    }


def _whole_people(share: float) -> str:
    n = 1 / abs(share)
    return f"{math.ceil(n - 1e-9):,}" if n < 1e7 else "∞"


def nnt(a: Absolute) -> str | None:
    """The number needed to treat in words, rounded up as the Cochrane Handbook asks (15.4.4). None when there is no difference to speak of."""
    if a.difference == 0:
        return None
    fewer = a.difference < 0
    word = "fewer" if fewer else "more"
    near, far = (a.high, a.low) if fewer else (a.low, a.high)  # the limit nearer to no difference, and the one further away
    if near * a.difference > 0:  # the whole interval is on one side
        return f"{_whole_people(a.difference)} ({_whole_people(far)} to {_whole_people(near)}) treated for one {word} event"
    other = "more" if fewer else "fewer"
    return (f"{_whole_people(a.difference)} treated for one {word} event; the 95% CI goes from {_whole_people(far)} for one {word} through no difference "
            f"to {_whole_people(near)} for one {other}" if near else f"{_whole_people(a.difference)} ({_whole_people(far)} to ∞) treated for one {word} event")
