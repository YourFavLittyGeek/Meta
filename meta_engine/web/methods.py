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
    "correlation": ("Correlations", "Correlations from several studies, pooled with Fisher's z. Adds a type of result to extraction and analysis."),
    "plots": ("More plots", "Baujat and Galbraith plots, which show the studies behind the differences, and the L'Abbé plot for events in two groups."),
    "designs": ("Cluster and crossover trials", "Adds columns for trials that randomised groups of people, such as schools, or that gave everybody both treatments, and corrects their weight."),
    "network": ("Network meta-analysis", "Compares three or more treatments at once, also those that no trial compared directly."),
    "several": ("Several results from one study", "Uses all results of a study, and keeps a study with many results from counting too much."),
    "dose": ("Dose-response", "How the risk changes with the dose, as a line or a curve, from studies with several dose groups."),
    "accuracy": ("Accuracy of a test", "Sensitivity and specificity pooled together with the bivariate model, and a summary ROC plot. Adds a type of result to extraction and analysis."),
}


def setting(name: str) -> str:
    return f"method_{name}_enabled"


def is_on(name: str) -> bool:
    return bool(getattr(get_settings(), setting(name)))


def need(name: str) -> None:
    if not is_on(name):
        raise ValueError(f"{METHODS[name][0]} is turned off. Turn it on in Settings, under Advanced methods.")


def behind(kind: OutcomeType) -> str:
    """The method that a type of result needs, or nothing."""
    return "rates" if kind in RATES else {OutcomeType.ACCURACY: "accuracy", OutcomeType.CORRELATION: "correlation"}.get(kind, "")


def offered(kind: OutcomeType) -> bool:
    """Whether new results of this type can be made. Saved ones always stay readable."""
    return not behind(kind) or is_on(behind(kind))


def need_for(kind: OutcomeType) -> None:
    if method := behind(kind):
        need(method)
