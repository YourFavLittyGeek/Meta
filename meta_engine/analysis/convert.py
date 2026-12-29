"""The mean and SD of one group, from what a paper gives instead of them.

Medians: the methods of Luo 2018 (mean), Wan 2014 and Shi 2020 (SD), with the test of Shi 2023 for data too skewed for them. These are the
defaults of `conv.fivenum` in the R package metafor. Standard errors, confidence intervals, p values, changes from baseline and groups that
are put together: chapters 6.5.2.2 to 6.5.2.10 of the Cochrane Handbook.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from meta_engine.analysis.engine import norm_ppf, t_crit

# What the paper gives -> (its name, the numbers it needs, in the order they must rise where they are quantiles)
KINDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "iqr": ("Median and quartiles (IQR)", ("q1", "median", "q3")),
    "range": ("Median and range", ("min", "median", "max")),
    "five": ("Median, quartiles and range", ("min", "q1", "median", "q3", "max")),
    "se": ("Mean and standard error (SE)", ("mean", "se")),
    "ci": ("Mean and 95% confidence interval", ("low", "mean", "high")),
    "p": ("Two means and a p value (t test)", ("mean", "other_mean", "p", "other_n")),
    "change": ("Mean and SD before and after", ("mean_before", "sd_before", "mean_after", "sd_after", "r")),
    "join": ("Two groups to put together", ("n1", "mean1", "sd1", "n2", "mean2", "sd2")),
}
# Not in the quote: a correlation is nearly always an assumption, and the size of the other group often stands somewhere else
NOT_QUOTED = {"r", "other_n"}
NAMES = {
    "min": "Lowest value", "q1": "Lower quartile (Q1)", "median": "Median", "q3": "Upper quartile (Q3)", "max": "Highest value",
    "mean": "Mean", "se": "SE", "low": "Lower limit", "high": "Upper limit", "other_mean": "Mean of the other group", "p": "P value", "other_n": "People in the other group",
    "mean_before": "Mean before", "sd_before": "SD before", "mean_after": "Mean after", "sd_after": "SD after", "r": "Correlation of before and after (assumed)",
    "n1": "People, first group", "mean1": "Mean, first group", "sd1": "SD, first group", "n2": "People, second group", "mean2": "Mean, second group", "sd2": "SD, second group",
}
METHODS = {
    "iqr": "Luo 2018 for the mean, Wan 2014 for the SD", "range": "Luo 2018 for the mean, Wan 2014 for the SD", "five": "Luo 2018 for the mean, Shi 2020 for the SD",
    "se": "SD = SE × √n", "ci": "SD = √n × width / (2 × t), Cochrane Handbook 6.5.2",
    "p": "SD = difference of the means / (t × √(1/n1 + 1/n2)), one SD for both groups, Cochrane Handbook 6.5.2.3",
    "change": "The mean and SD of the change from baseline, Cochrane Handbook 6.5.2.8. The correlation is an assumption: repeat the analysis with another one",
    "join": "Cochrane Handbook 6.5.2.10",
}


@dataclass(frozen=True)
class Converted:
    mean: float
    sd: float
    skewed: bool = False  # the test says that the data are too skewed for these methods


def to_mean_sd(kind: str, x: Mapping[str, float], n: int) -> Converted:
    if kind not in KINDS:
        raise ValueError("Choose what the paper gives.")
    needed = KINDS[kind][1]
    if missing := [NAMES[k] for k in needed if k not in x or not math.isfinite(x[k])]:
        raise ValueError(f"Enter a number for: {', '.join(missing)}.")
    if kind == "se":
        if n < 2:
            raise ValueError("The group needs at least 2 people.")
        if x["se"] <= 0:
            raise ValueError("The SE must be above 0.")
        return Converted(x["mean"], x["se"] * math.sqrt(n))
    if kind == "p":
        return _from_p(x, n)
    if kind == "change":
        return _change(x)
    if kind == "join":
        return _join(x, n)
    values = [x[k] for k in needed]
    if values != sorted(values) or values[0] == values[-1]:
        raise ValueError(f"These numbers must rise in this order: {', '.join(NAMES[k] for k in needed)}.")
    if kind == "ci":
        if n < 2:
            raise ValueError("The group needs at least 2 people.")
        return Converted(x["mean"], math.sqrt(n) * (x["high"] - x["low"]) / (2 * t_crit(0.05, n - 1)))
    if n < 5:
        raise ValueError("With fewer than 5 people a median cannot be turned into a mean.")
    median = x["median"]
    outer = 2 * norm_ppf((n - 0.375) / (n + 0.25))
    inner = 2 * norm_ppf((0.75 * n - 0.125) / (n + 0.25))
    if kind == "range":
        low, high = x["min"], x["max"]
        weight = 4 / (4 + n**0.75)
        skewed = abs((low + high - 2 * median) / (high - low)) >= 1 / math.log(n + 9) + 2.5 / (n + 1)
        return Converted(weight * (low + high) / 2 + (1 - weight) * median, (high - low) / outer, skewed)
    q1, q3 = x["q1"], x["q3"]
    # Half of the people share one value: the quartiles say nothing about the spread
    if q1 == q3:
        raise ValueError("The quartiles are the same, so they do not show the spread.")
    bend = abs((q1 + q3 - 2 * median) / (q3 - q1))
    if kind == "iqr":
        weight = 0.7 + 0.39 / n
        return Converted(weight * (q1 + q3) / 2 + (1 - weight) * median, (q3 - q1) / inner, bend >= 2.65 / math.sqrt(n) - 6 / n**2)
    low, high = x["min"], x["max"]
    a, b, c = 2.2 / (2.2 + n**0.75), 0.7 - 0.72 / n**0.55, 1 / (1 + 0.07 * n**0.6)
    bend = max(2.65 * math.log(0.6 * n) / math.sqrt(n) * abs((low + high - 2 * median) / (high - low)), bend)
    return Converted(
        a * (low + high) / 2 + b * (q1 + q3) / 2 + (1 - a - b) * median, c * (high - low) / outer + (1 - c) * (q3 - q1) / inner, bend >= 3 / math.sqrt(n) - 40 / n**3,
    )


def _whole(value: float, name: str) -> int:
    if not float(value).is_integer() or value < 1:
        raise ValueError(f"{name} must be a whole number of people.")
    return int(value)


def _from_p(x: Mapping[str, float], n: int) -> Converted:
    other = _whole(x["other_n"], NAMES["other_n"])
    gap = abs(x["mean"] - x["other_mean"])
    if not 0 < x["p"] < 1:
        raise ValueError("The p value must lie between 0 and 1.")
    if gap == 0:
        raise ValueError("The two means are the same, so the p value does not show the spread.")
    if n + other < 3:
        raise ValueError("The groups are too small.")
    return Converted(x["mean"], gap / (t_crit(x["p"], n + other - 2) * math.sqrt(1 / n + 1 / other)))


def _change(x: Mapping[str, float]) -> Converted:
    a, b, r = x["sd_before"], x["sd_after"], x["r"]
    if a <= 0 or b <= 0:
        raise ValueError("An SD must be above 0.")
    if not -1 < r < 1:
        raise ValueError("The correlation must lie between -1 and 1.")
    return Converted(x["mean_after"] - x["mean_before"], math.sqrt(a * a + b * b - 2 * r * a * b))


def _join(x: Mapping[str, float], n: int) -> Converted:
    n1, n2 = _whole(x["n1"], NAMES["n1"]), _whole(x["n2"], NAMES["n2"])
    if n1 + n2 != n:
        raise ValueError(f"The two groups have {n1 + n2} people together, not {n}.")
    if n < 3 or x["sd1"] < 0 or x["sd2"] < 0:
        raise ValueError("The groups are too small, or an SD is below 0.")
    gap = x["mean1"] - x["mean2"]
    spread = (n1 - 1) * x["sd1"] ** 2 + (n2 - 1) * x["sd2"] ** 2 + n1 * n2 / n * gap * gap
    return Converted((n1 * x["mean1"] + n2 * x["mean2"]) / n, math.sqrt(spread / (n - 1)))
