"""Numbers that are possible but look like a mistake, and choices that do not fit the numbers. Fixed rules, so they need no AI.

Nothing here changes a number or stops an analysis. No rule looks at whether a result is significant, and no finding asks to
change a number because it does not fit the others: only the paper can say what is right.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from statistics import median

from meta_engine.analysis.models import EffectMeasure, OutcomeType, StudyInput

Effects = Mapping[str, tuple[float, float]]  # by study: the effect on the scale it is pooled on, and its standard error
_ARMS = (("mean_treat", "sd_treat", "n_treat"), ("mean_ctrl", "sd_ctrl", "n_ctrl"), ("mean", "sd", "n"))
_NAMES = {"mean_treat": "mean of the treatment group", "mean_ctrl": "mean of the control group", "mean": "mean"}


@dataclass(frozen=True)
class Finding:
    study: str  # its name, or several
    text: str
    sure: bool = True  # False for something to think about that is often fine

    @property
    def line(self) -> str:
        return f"{self.study}: {self.text}"


@dataclass(frozen=True)
class Advice:
    text: str
    why: str
    use: dict[str, str]  # the settings to change on the page of a new analysis


def _g(x: float) -> str:
    return f"{x:,.4g}" if abs(x) < 1e4 else f"{x:,.0f}"


def _others(studies: list[StudyInput], me: StudyInput, role: str) -> list[float]:
    return [float(v) for s in studies if s is not me and (v := getattr(s, role)) is not None]


def _alike(values: list[float], factor: float) -> bool:
    return min(values) > 0 and max(values) / min(values) <= factor


def _hazard(s: StudyInput) -> Finding | None:
    if s.hr and s.ci_lower_hr and s.ci_upper_hr:
        middle, width = (math.log(s.ci_lower_hr) + math.log(s.ci_upper_hr)) / 2, math.log(s.ci_upper_hr / s.ci_lower_hr)
        if abs(math.log(s.hr) - middle) > 0.12 * width + 0.02:
            return Finding(s.label, "the interval is not centred on the hazard ratio. Check all three numbers.")
    return None


def off_scale(studies: list[StudyInput], s: StudyInput) -> float | None:
    """How many times larger or smaller the means and SDs of a study are, when all of them are off together."""
    ratios = []
    for mean, sd, _ in _ARMS:
        for role in (mean, sd):
            value = getattr(s, role)
            if value is None:
                continue
            others = _others(studies, s, role)
            if len(others) < 2 or value <= 0 or not _alike(others, 3):
                return None
            ratios.append(value / median(others))
    if ratios and (min(ratios) >= 4 or max(ratios) <= 1 / 4):
        return median(ratios)
    return None


def _means(studies: list[StudyInput], s: StudyInput) -> list[Finding]:
    if times := off_scale(studies, s):
        size = f"{times:.0f} times larger" if times > 1 else f"{1 / times:.0f} times smaller"
        return [Finding(s.label, f"its means and SDs are about {size} than in the other studies. It may use another scale or another unit.")]
    found = []
    for _, sd_name, n_name in _ARMS:
        sd, n = getattr(s, sd_name), getattr(s, n_name)
        rest = _others(studies, s, sd_name)
        # A standard error is the SD divided by the square root of n
        if sd and n and len(rest) > 1 and sd < (usual := median(rest)) / 3 and usual / 2 <= sd * math.sqrt(n) <= usual * 2:
            found.append(Finding(s.label, f"{sd:g} is much smaller than the SD of the other studies and may be a standard error. Check it in the paper."))
    if found:
        return found
    for mean, sd_name, _ in _ARMS:
        value, rest = getattr(s, mean), _others(studies, s, mean)
        if value is None or len(rest) < 2 or not _alike([abs(v) or 1e-9 for v in rest], 3):
            continue
        usual = median(rest)
        if value < 0 < min(rest):
            found.append(Finding(s.label, f"the {_NAMES[mean]} is below 0, and in no other study. Look for a wrong minus sign."))
            continue
        times = abs(value / usual)
        spread = median(_others(studies, s, sd_name) or [0])
        if (times >= 5 or times <= 1 / 5) and spread and abs(value - usual) > 4 * spread:
            found.append(Finding(s.label, f"the {_NAMES[mean]} is {_g(value)}, but about {_g(usual)} in the other studies. Look for a misplaced decimal point."))
    if not found and s.mean_treat is not None and s.mean_ctrl is not None and s.sd_treat and s.sd_ctrl:
        apart = abs(s.mean_treat - s.mean_ctrl) / math.sqrt((s.sd_treat**2 + s.sd_ctrl**2) / 2)
        if apart > 4:
            found.append(Finding(s.label, f"the two groups are {apart:.0f} standard deviations apart, which hardly ever happens. Check both means, and that the SDs are not standard errors."))
    return found


def _shares(s: StudyInput) -> list[float]:
    """The share of people with the event in each group, or the events for each year of follow-up."""
    pairs = ((s.events_treat, s.total_treat or s.time_treat), (s.events_ctrl, s.total_ctrl or s.time_ctrl), (s.events, s.total or s.time))
    return [e / n for e, n in pairs if e is not None and n]


def _events(studies: list[StudyInput], s: StudyInput) -> list[Finding]:
    mine = _shares(s)
    rest = [p for o in studies if o is not s and (shares := _shares(o)) for p in [sum(shares) / len(shares)]]
    if not mine or len(rest) < 3 or min(rest) <= 0:
        return []
    own, usual, timed = sum(mine) / len(mine), median(rest), bool(s.time or s.time_treat)
    if not timed and usual < 0.4 and max(rest) < 0.5 and own > 0.6 and abs(1 - own - usual) < 0.12:
        return [Finding(s.label, f"{own:.0%} had the event, but about {usual:.0%} in the other studies. The people without the event may have been entered, for example survivors instead of deaths.")]
    if not own or not _alike(rest, 4):
        return []
    times = own / usual
    if 1 / 8 < times < 8:
        return []
    how = f"{times:.0f} times as many" if times > 1 else f"{1 / times:.0f} times fewer"
    why = "Check the unit of the follow-up time: it has to be person-years." if timed else "Check the counts: a percentage may have been entered as a number of people."
    return [Finding(s.label, f"{how} events for each {'year' if timed else 'person'} than in the other studies. {why}")]


def _swapped(s: StudyInput, effects: Effects, names: str) -> Finding | None:
    if s.study_id not in effects:
        return None
    y, se = effects[s.study_id]
    rest = [e for k, e in effects.items() if k != s.study_id]
    if len(rest) < 3 or not se or any(not e for _, e in rest) or not (all(v < 0 for v, _ in rest) or all(v > 0 for v, _ in rest)):
        return None
    weight = sum(1 / e**2 for _, e in rest)
    middle, wide = sum(v / e**2 for v, e in rest) / weight, math.sqrt(1 / weight + se**2)
    if y * middle < 0 and abs(y - middle) > 3 * wide and abs(-y - middle) < 2 * wide:
        return Finding(s.label, f"its effect points the other way than in all other studies, and is about as large. Check that {names}. If the paper says the same, keep it: it is a real difference.")
    return None


def check(studies: list[StudyInput], effects: Effects) -> list[Finding]:
    """What looks like a mistake, study by study."""
    found: list[Finding] = []
    seen: dict[tuple[object, ...], str] = {}
    skewed = []
    numbers = ("events_treat", "total_treat", "events_ctrl", "total_ctrl", "mean_treat", "sd_treat", "n_treat", "mean_ctrl", "sd_ctrl", "n_ctrl", "events", "total", "mean", "sd", "n", "r", "time", "time_treat", "time_ctrl", "tp", "fp", "fn", "tn", "hr", "ci_lower_hr", "ci_upper_hr")
    below = sum(any(getattr(s, m) is not None and getattr(s, m) <= 0 for m, _, _ in _ARMS) for s in studies)
    changes = below > 0 and not (below == 1 and len(studies) > 3)  # changes since the start, whose SD is often large. One alone is a slip
    for s in studies:
        mine: list[Finding] = [f for f in (_hazard(s),) if f] + ([] if changes else _means(studies, s)) + _events(studies, s)
        if changes and s.mean_treat is not None:
            mine += [f for f in _means([s], s)]
        if not mine and (swap := _swapped(s, effects, "the groups are not swapped" + (", and that a higher score means the same here" if s.mean_treat is not None else ""))):
            mine.append(swap)
        key = tuple(getattr(s, n) for n in numbers)
        if sum(v is not None for v in key) >= 3 or (s.total or 0) >= 50:
            if key in seen:
                mine.append(Finding(f"{seen[key]} and {s.label}", "exactly the same numbers. It may be one study that is there twice, or a row that was copied."))
            seen.setdefault(key, s.label)
        if not mine and not changes and any(getattr(s, m) is not None and getattr(s, sd) and getattr(s, sd) > getattr(s, m) for m, sd, _ in _ARMS):
            skewed.append(s.label)
        found += mine
    if skewed:
        found.append(Finding(", ".join(skewed), "the SD is larger than the mean. If the values cannot be below 0, most people are far under the mean, and a mean describes them poorly. See if the paper gives a median.", sure=False))
    return list(dict.fromkeys(found))


def advise(studies: list[StudyInput], kind: OutcomeType, measure: str, model: str, method: str, interval: str, zero: str, i2: float | None) -> list[Advice]:
    """Settings that fit these numbers better. None of these rules knows the result."""
    out: list[Advice] = []
    k, fixed = len(studies), model == "fixed"
    if k < 2 or kind == OutcomeType.ACCURACY:
        return out
    rare = False
    if kind == OutcomeType.BINARY:
        events = sum((s.events_treat or 0) + (s.events_ctrl or 0) for s in studies)
        people = sum((s.total_treat or 0) + (s.total_ctrl or 0) for s in studies)
        control = [s.events_ctrl / s.total_ctrl for s in studies if s.events_ctrl is not None and s.total_ctrl]
        rare = bool(people) and events / people < 0.01
        if rare and (not fixed or method == "FE"):
            out.append(Advice("Use the Mantel-Haenszel method for rare events", f"Only {events:,} of {people:,} people had the event. The usual method is unsteady with so few, because it needs a standard error from each study.", {"model": "fixed", "fixed_method": "MH"}))
        if measure == "OR" and control and median(control) >= 0.2:
            out.append(Advice("Use the risk ratio", f"The event is common: {median(control):.0%} of the control group had it. Readers take an odds ratio for a risk ratio, and here it looks much stronger than the change in risk. Keep the odds ratio for case-control studies.", {"measure": "RR"}))
        if measure == "RD" and control and max(control) > 3 * max(min(control), 0.005):
            out.append(Advice("Use the risk ratio", f"The risk without treatment goes from {min(control):.0%} to {max(control):.0%}. A risk difference depends on it, a risk ratio much less.", {"measure": "RR"}))
    if kind == OutcomeType.CONTINUOUS:
        other = [s.label for s in studies if off_scale(studies, s)]
        if measure == "MD" and other:
            out.append(Advice("Use Hedges' g if the studies used different scales", f"{', '.join(other)} may use another scale. Points of different scales cannot be averaged. If only the unit differs, convert the numbers instead.", {"measure": "HEDGES_G"}))
        if measure == "SMD" and any((s.n_treat or 99) + (s.n_ctrl or 99) < 40 for s in studies):
            out.append(Advice("Use Hedges' g", "The plain standardized difference is too large in small studies, and some here have fewer than 40 people. Hedges' g corrects for that.", {"measure": "HEDGES_G"}))
    if kind == OutcomeType.PROPORTION and measure == "PFT":
        out.append(Advice("Use the logit model for percentages", "The Freeman-Tukey method can give misleading percentages when studies differ in size.", {"measure": "PLOGIT"}))
    if fixed and not rare and i2 is not None and i2 >= 50:
        out.append(Advice("Use the random-effects model", f"The fixed-effect model says that all studies share one true effect. Here I² is {i2:.0f}%, so that is hard to defend.", {"model": "random"}))
    if not fixed and not rare and interval == "normal" and 2 < k < 20 and measure != EffectMeasure.PLOGIT.value:
        out.append(Advice("Use the Hartung-Knapp interval", f"With {k} studies, the standard interval is often too narrow. Say in your methods which one you planned.", {"interval": "hksj"}))
    empty = [s.label for s in studies if 0 in (s.events_treat, s.events_ctrl, s.events)]
    if empty and zero == "exclude" and method == "FE" and kind in (OutcomeType.BINARY, OutcomeType.RATE, OutcomeType.RATE_RATIO):
        out.append(Advice("Keep the studies with no events", f"Leaving out {', '.join(empty)} loses what they show: that the event did not happen.", {"zero": "continuity_0.5"}))
    return out
