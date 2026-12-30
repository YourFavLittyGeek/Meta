"""Numbers that are read from a figure by clicking on it: a mean and SD from bars or a box plot, and a hazard ratio from two survival curves.

The curves are turned back into single people with the method of Guyot 2012 (BMC Medical Research Methodology 12:9): the drop at every step gives
the deaths, and the numbers at risk under the figure give those who left the study. A Cox model with one group variable then gives the hazard ratio.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from meta_engine.analysis.engine import t_crit

Point = tuple[float, float]
BARS = {"sd": "SD", "se": "SE", "ci": "95% CI"}


@dataclass(frozen=True)
class Axis:
    """Two places on an axis and the numbers that stand there."""

    at0: float
    value0: float
    at1: float
    value1: float
    log: bool = False

    def __post_init__(self) -> None:
        if not all(math.isfinite(x) for x in (self.at0, self.value0, self.at1, self.value1)):
            raise ValueError("Enter a number for both marks of the axis.")
        if abs(self.at1 - self.at0) < 2 or self.value0 == self.value1:
            raise ValueError("The two marks of an axis must be apart, with two different numbers.")
        if self.log and min(self.value0, self.value1) <= 0:
            raise ValueError("The numbers of a logarithmic axis must be above 0.")

    def read(self, at: float) -> float:
        share = (at - self.at0) / (self.at1 - self.at0)
        if self.log:
            return math.exp(math.log(self.value0) + share * (math.log(self.value1) - math.log(self.value0)))
        return self.value0 + share * (self.value1 - self.value0)

    def step(self, at: float) -> float:
        """How much the value changes for one point of the page (1/72 inch), so nobody expects more than the figure can give."""
        return abs(self.read(at + 0.5) - self.read(at - 0.5))


def mean_sd(mean: float, end: float, bar: str, n: int) -> tuple[float, float]:
    """From the middle and one end of an error bar."""
    if bar not in BARS:
        raise ValueError("Choose what the error bars show.")
    half = abs(end - mean)
    if half == 0:
        raise ValueError("The end of the error bar is at the mean. Click the end of the bar.")
    if bar == "sd":
        return mean, half
    if n < 2:
        raise ValueError("The group needs at least 2 people.")
    return mean, half * math.sqrt(n) / (1 if bar == "se" else t_crit(0.05, n - 1))


# --- Survival curves ---------------------------------------------------------------------------


def tidy_curve(points: Sequence[Point]) -> list[Point]:
    """Clicked points as a curve that starts at 1 and never rises. Small slips of the hand are evened out, large ones are refused.

    Both corners of a drop are often clicked at one time, or the upper one a hair to the right: points closer in time than
    0.5% of the curve's length count as one time, and at one time the higher point comes first.
    """
    raw = [(float(t), float(s)) for t, s in points]
    if any(not math.isfinite(t) or not math.isfinite(v) for t, v in raw):
        raise ValueError("A point of the curve is not a number. Check the axis and the points.")
    raw = sorted((max(0.0, t), v) for t, v in raw)
    near = 0.005 * max(raw[-1][0], 1e-12) if raw else 0.0
    snapped: list[tuple[float, float, float]] = []  # time of the group, share, time as clicked
    start: float | None = None
    for t, v in raw:
        if start is None or t - start > near:
            start = t
        snapped.append((start, v, t))
    snapped.sort(key=lambda p: (p[0], -p[1]))
    curve: list[Point] = [(0.0, 1.0)]
    clicked_at = 0.0
    for time, share, at in snapped:
        if not -0.03 <= share <= 1.03:
            raise ValueError("A point of the curve lies outside 0 to 100%. Check the axis and the points.")
        share = min(1.0, max(0.0, share))
        # the upper corner of a drop just right of the lower one, across the edge of a group: evened out, not refused
        if share > curve[-1][1] + 0.05 and abs(at - clicked_at) > near:
            raise ValueError("A survival curve cannot rise. Look for a point on the wrong curve, or a figure that shows events instead of survival.")
        curve.append((time, min(share, curve[-1][1])))
        clicked_at = at
    if len(curve) < 4 or curve[-1][0] <= 0:
        raise ValueError("Click at least 3 points along each curve. More points give a better answer.")
    return curve


def _with_risk_times(curve: list[Point], times: Sequence[float]) -> list[Point]:
    """A point at each time with a number at risk, at the height of the curve there, so each number belongs to its own time.

    The height is read between the clicks on both sides of it. Between the two corners of a step that is the step itself.
    """
    have = {t for t, _ in curve}
    added = list(curve)
    for time in times:
        if 0 < time < curve[-1][0] and time not in have:
            k = next(i for i, (t, _) in enumerate(curve) if t > time)
            (t0, s0), (t1, s1) = curve[k - 1], curve[k]
            # where the curve has two points at t0, the lower one is the height after it
            s0 = min(v for t, v in curve if t == t0)
            added.append((time, s0 + (s1 - s0) * (time - t0) / (t1 - t0)))
    return sorted(added, key=lambda p: (p[0], -p[1]))


@dataclass(frozen=True)
class People:
    """One group, person by person: the time, and whether the event happened."""

    times: tuple[float, ...]
    events: tuple[bool, ...]
    risk_used: int = 0  # how many of the numbers at risk could be used
    check: str = ""  # what does not fit what was clicked or typed


def _spread(t: list[float], left: int, start: int, end: int) -> list[int]:
    """`left` people who leave evenly between the times `start` and `end`, counted for each step between them."""
    counts = [0] * (end - start)
    for j in range(1, left + 1):
        when = t[start] + j * (t[end] - t[start]) / (left + 1)
        for k in range(start, end):
            if when <= t[k + 1] or k == end - 1:
                counts[k - start] += 1
                break
    return counts


def people_from_curve(points: Sequence[Point], at_risk: Sequence[Point], events: int | None = None) -> People:
    """Guyot's algorithm. `at_risk`: (time, people), the first one at time 0. `events`: all deaths of the group, if the paper gives them."""
    curve = tidy_curve(points)
    risk = sorted((float(t), int(n)) for t, n in at_risk)
    if not risk or risk[0][0] != 0 or risk[0][1] < 1:
        raise ValueError("Enter how many people were at risk at the start (time 0).")
    if any(b > a for (_, a), (_, b) in zip(risk, risk[1:], strict=False)) or len({t for t, _ in risk}) != len(risk):
        raise ValueError("The numbers at risk must fall with time, with one number for each time.")
    if events is not None and not 0 <= events <= risk[0][1]:
        raise ValueError("There cannot be more events than people.")
    risk = [r for r in risk if r[0] < curve[-1][0]]
    clicked = curve
    curve = _with_risk_times(curve, [time for time, _ in risk])
    t, s = [p[0] for p in curve], [p[1] for p in curve]
    lower = [next(k for k in range(len(t)) if t[k] >= time) for time, _ in risk]
    # Two numbers at risk between the same two clicks: only the first can be used
    use = [i for i in range(len(risk)) if i == 0 or lower[i] > lower[i - 1]]
    lower, n_risk = [lower[i] for i in use], [risk[i][1] for i in use]
    parts, last_step = len(lower), len(t) - 1
    upper = [*(x - 1 for x in lower[1:]), last_step]
    died, gone, there, km = [0] * len(t), [0] * len(t), [n_risk[0] + 1] * (len(t) + 1), [1.0] * len(t)
    last_of, left = [0] * parts, [0] * parts

    def follow(part: int) -> int:
        """Deaths at each step of a part, so that the curve comes out as it was clicked. Gives the last step with a death."""
        last = last_of[part]
        there[lower[part]] = n_risk[part]
        for k in range(lower[part], upper[part] + 1):
            died[k] = 0
            if k > 0 and km[last] > 0 and there[k] > 0:
                died[k] = min(there[k], max(0, round(there[k] * (1 - s[k] / km[last]))))
            km[k] = km[last] * (1 - died[k] / there[k]) if there[k] > 0 else km[last]
            there[k + 1] = there[k] - died[k] - gone[k]
            if there[k + 1] < 0:
                there[k + 1], gone[k] = 0, there[k] - died[k]
            if died[k]:
                last = k
        return last

    for i in range(parts - 1):
        a, b = lower[i], lower[i + 1]
        left[i] = round(n_risk[i] * s[b] / s[a] - n_risk[i + 1]) if s[a] > 0 else 0
        last = last_of[i]
        for _ in range(200):
            left[i] = max(0, left[i])
            gone[a:b] = _spread(t, left[i], a, b)
            last = follow(i)
            off = there[b] - n_risk[i + 1]
            if off == 0 or (off < 0 and left[i] == 0):
                break
            left[i] += off
        n_risk[i + 1] = min(n_risk[i + 1], there[b])
        last_of[i + 1] = last
    end = parts - 1
    a = lower[end]
    if parts > 1 and t[upper[end - 1]] > t[0]:  # after the last number at risk, people leave as fast as before
        left[end] = min(round(sum(left[:-1]) * (t[last_step] - t[a]) / (t[upper[end - 1]] - t[0])), n_risk[end])
    before = sum(died[:a])
    if events is not None and before >= events:
        for k in range(a, len(t)):
            died[k], gone[k] = 0, 0
    else:
        for _ in range(200):
            left[end] = min(max(0, left[end]), n_risk[end])
            if last_step > a:
                gone[a:last_step] = _spread(t, left[end], a, last_step)
            follow(end)
            off = 0 if events is None else sum(died) - events
            if off == 0 or (off < 0 and left[end] == 0) or (off > 0 and left[end] == n_risk[end]):
                break
            left[end] += off
    times: list[float] = []
    happened: list[bool] = []
    for k in range(len(t)):
        times += [t[k]] * died[k]
        happened += [True] * died[k]
        times += [(t[k] + t[min(k + 1, last_step)]) / 2] * gone[k]
        happened += [False] * gone[k]
    rest = max(0, n_risk[0] - len(times))
    times += [t[last_step]] * rest
    happened += [False] * rest
    return People(tuple(times), tuple(happened), len(use), _misfit(clicked, risk, times, happened, events))


def _misfit(clicked: list[Point], risk: list[tuple[float, int]], times: list[float], happened: list[bool], events: int | None) -> str:
    """Whether the people found give back the curve, the numbers at risk and the events: a warning when they don't."""
    order = sorted(zip(times, happened, strict=True))
    said = []
    at, alive, i, shares = len(order), 1.0, 0, []
    after: dict[float, float] = {}  # at a time with two clicks, the lower one is the curve after the drop
    for time, share in clicked:
        after[time] = min(share, after.get(time, share))
    for time, share in sorted(after.items()):  # the curve of the people found, at each click, while 10 or more are at risk
        while i < len(order) and order[i][0] <= time:
            j, dead, now = i, 0, 0
            while j < len(order) and order[j][0] == order[i][0]:
                dead, now, j = dead + order[j][1], now + 1, j + 1
            alive *= 1 - dead / at if at else 1
            at, i = at - now, j
        if at >= 10:
            shares.append(abs(alive - share))
    gap = max(shares, default=0.0)
    if gap > 0.08:
        said.append(f"the curve of the people found is up to {gap:.0%} away from the clicks")
    for when, typed in risk[1:]:
        found = sum(1 for x in times if x >= when)
        if typed and abs(found - typed) > max(2, 0.1 * typed):
            said.append(f"at time {when:g}, {found} are at risk against {typed} typed")
            break
    if events is not None and abs(sum(happened) - events) > max(2, 0.1 * events):
        said.append(f"{sum(happened)} events come out against {events} given")
    return "; ".join(said)


def cox(treated: People, control: People) -> tuple[float, float]:
    """The log hazard ratio of the treated against the control group and its standard error, with Efron's way to handle ties, as in R."""
    rows = sorted([(t, e, 1) for t, e in zip(treated.times, treated.events, strict=True)] + [(t, e, 0) for t, e in zip(control.times, control.events, strict=True)])
    if not any(treated.events) or not any(control.events):
        raise ValueError("Each group needs at least one event for a hazard ratio.")
    groups = []  # for each time with an event: people at risk and events, in both groups
    risk = [len(control.times), len(treated.times)]
    i = 0
    while i < len(rows):
        j, now, dead = i, [0, 0], [0, 0]
        while j < len(rows) and rows[j][0] == rows[i][0]:
            now[rows[j][2]] += 1
            dead[rows[j][2]] += rows[j][1]
            j += 1
        if sum(dead):
            groups.append((risk[1], risk[0], dead[1], dead[0]))
        risk = [risk[0] - now[0], risk[1] - now[1]]
        i = j
    b = 0.0
    for _ in range(100):
        slope = information = 0.0
        for r1, r0, d1, d0 in groups:
            d, e = d1 + d0, math.exp(b)
            slope += d1
            for k in range(d):
                top = e * (r1 - k / d * d1)
                p = top / (top + r0 - k / d * d0)
                slope -= p
                information += p * (1 - p)
        if information <= 1e-12:
            break
        change = max(-2.0, min(2.0, slope / information))
        b += change
        if abs(change) < 1e-10:
            return b, 1 / math.sqrt(information)
    raise ValueError("These two curves give no hazard ratio.")


@dataclass(frozen=True)
class Hazard:
    hr: float
    low: float
    high: float
    events: tuple[int, int]  # treated, control


def hazard_ratio(treated: People, control: People) -> Hazard:
    b, se = cox(treated, control)
    return Hazard(math.exp(b), math.exp(b - 1.959963984540054 * se), math.exp(b + 1.959963984540054 * se), (sum(treated.events), sum(control.events)))
