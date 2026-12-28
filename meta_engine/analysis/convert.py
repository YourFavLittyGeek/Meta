"""The mean and SD of one group, from what a paper gives instead of them.

Medians: the methods of Luo 2018 (mean), Wan 2014 and Shi 2020 (SD), with the test of Shi 2023 for data too skewed for them. These are the
defaults of `conv.fivenum` in the R package metafor. Standard errors and confidence intervals: chapter 6.5.2 of the Cochrane Handbook.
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
}
NAMES = {
    "min": "Lowest value", "q1": "Lower quartile (Q1)", "median": "Median", "q3": "Upper quartile (Q3)", "max": "Highest value",
    "mean": "Mean", "se": "SE", "low": "Lower limit", "high": "Upper limit",
}
METHODS = {
    "iqr": "Luo 2018 for the mean, Wan 2014 for the SD", "range": "Luo 2018 for the mean, Wan 2014 for the SD", "five": "Luo 2018 for the mean, Shi 2020 for the SD",
    "se": "SD = SE × √n", "ci": "SD = √n × width / (2 × t), Cochrane Handbook 6.5.2",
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
