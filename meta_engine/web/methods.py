"""Advanced methods, each behind its own switch in Settings. All are off until somebody turns them on."""

from __future__ import annotations

from meta_engine.analysis.models import RATES, OutcomeType
from meta_engine.core.config import get_settings

# id -> name, and what it is for
METHODS: dict[str, tuple[str, str]] = {
    "small_study": ("More tests for small-study effects", "Harbord's and Peters' tests, for odds ratios, and a funnel plot that shows which areas would be significant."),
    "influence": ("Influence of single studies", "Which study changes the result most when it is left out."),
    "cumulative": ("Cumulative result", "The result as it stood after each year of publication."),
    "regression": ("Meta-regression", "Whether a feature of the studies, such as the mean age, explains why their results differ."),
    "rates": ("Rates with person-years", "Events for each 1,000 person-years in one group, or the rate ratio of two groups. Adds two types of result to extraction and analysis."),
}


def setting(name: str) -> str:
    return f"method_{name}_enabled"


def is_on(name: str) -> bool:
    return bool(getattr(get_settings(), setting(name)))


def need(name: str) -> None:
    if not is_on(name):
        raise ValueError(f"{METHODS[name][0]} is turned off. Turn it on in Settings, under Advanced methods.")


def offered(kind: OutcomeType) -> bool:
    """Whether new results of this type can be made. Saved ones always stay readable."""
    return kind not in RATES or is_on("rates")
