"""What Murph can and cannot calculate. Code says it, because a small AI denies or promises too much."""

from __future__ import annotations

import re

from meta_engine.core.config import get_settings

_HOW = "Start it on the Analysis page once the values are verified."
_CAN = (
    (r"\brisk ratios?\b|\brelative risks?\b|\bRRs?\b", "risk ratios"), (r"\bodds ratios?\b|\bORs\b", "odds ratios"), (r"\brisk differences?\b", "risk differences"),
    (r"\bhazard ratios?\b|\bHRs\b", "hazard ratios"), (r"\bmean differences?\b|\bSMDs?\b|\bhedges\b", "mean differences"),
    (r"\bsub-?group (?:meta-?)?anal[a-z]+", "subgroup analyses"), (r"\b(?:pool\w*|meta-?analy\w+) (?:of |the |a )*(?:proportions?|percentages?|prevalences?)\b", "pooled percentages"),
)
_CANNOT = (
    (r"\bindividual[\s-]+(?:patient|participant)s?[\s-]+data\b|\bIPD\b", "an analysis of individual participant data", "a statistics program such as R"),
    (r"\bumbrella review|\b(?:over|re)views? of (?:systematic )?reviews\b", "a pooled result from several reviews", "no program does it for you: use the original studies"),
)
# Behind a switch each: the last part is its name in the settings
_ADVANCED = (
    (r"\bbivariate\b|\bHSROC\b|\bsummary ROC\b|\b(?:pool\w*|meta-?analy\w+)\b.{0,30}\b(?:sensitivity|specificity|test accuracy|diagnostic accuracy)\b", "a joint model of test accuracy", "accuracy"),
    (r"\bmeta-?regressions?\b", "a meta-regression", "regression"), (r"\b(?:person|patient)[\s-]?years?\b|\bincidence rates?\b", "pooled rates per person-years", "rates"),
    (r"\bcumulative meta-?analys[ie]s\b", "a cumulative meta-analysis", "cumulative"), (r"\b(?:Harbord|Peters)(?:'s?)?\b|\bcontour[\s-]+(?:enhanced )?funnel\b", "Harbord's and Peters' tests", "small_study"),
    (r"\b(?:pool\w*|meta-?analy\w+)\b.{0,20}\bcorrelations?\b|\bFisher'?s? z\b", "pooled correlations", "correlation"),
    (r"\bnetwork[\s-]+meta|\bNMA\b", "a network meta-analysis", "network"), (r"\bdose[\s-]+response\b", "a dose-response meta-analysis", "dose"),
    (r"\b(?:three|multi)[\s-]?level\b|\bdependent effect|\bseveral (?:results|effects?(?: sizes?)?) (?:from|of|per) (?:one|the same|a|each) (?:study|trial|paper)", "an analysis of several results from one study", "several"),
    (r"\bcluster[\s-]+(?:randomi[sz]ed|trials?)\b|\bcross-?over (?:trials?|stud)", "the correction for cluster and crossover trials", "designs"),
    (r"\b(?:Baujat|Galbraith|L'?Abb[eé])\b", "Baujat, Galbraith and L'Abbé plots", "plots"),
)
# "Can you do ...", "Run ... for me". Not "why", "should I", or a request for one of the assistant's own actions
_REQUEST = re.compile(r"^(?:(?:please|now|hi|hello|ok|then|murph|dalil)[\s,.]+)*(?:can|could|does|will|is (?:it|murph|dalil)|are you able|run|do (?:a|an|the)|start|perform|calculate|pool|make|i (?:want|need)|i'd like)\b", re.I)
_OTHER = re.compile(r"\b(?:why|how|what|which|when|should|explain|mean by|difference between|add|suggest|find|search|read|open|write|check|if|instead)\b|\bdo i\b", re.I)


def facts(question: str) -> str:
    """The true sentences about the methods named in a question, or nothing."""
    cannot = [(what, use) for words, what, use in _CANNOT if re.search(words, question, re.I)]
    can = [what for words, what in _CAN if re.search(words, question, re.I)]
    told = [f"Murph cannot do {what}. " + (f"{use[0].upper()}{use[1:]}." if use.startswith("no ") else f"Use {use}.") for what, use in cannot]
    for words, what, name in _ADVANCED:
        if re.search(words, question, re.I):
            on = getattr(get_settings(), f"method_{name}_enabled")
            told.append(f"Murph can do {what}. " + ("It is turned on. " if on else "Turn it on first in Settings, under Advanced methods. ") + "No biostatistician has reviewed it yet.")
    return " ".join(told + ([f"Murph can do {', '.join(can[:-1])}{' and ' if can[1:] else ''}{can[-1]}. {_HOW}"] if can else []))


def answer(question: str) -> str:
    """The whole answer when a short question only asks for a method. No AI is needed for it, so none can get it wrong."""
    asks = len(question.split()) <= 25 and _REQUEST.search(question) and not _OTHER.search(question)
    return facts(question) if asks else ""
