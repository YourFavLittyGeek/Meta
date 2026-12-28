"""The questions behind each part of RoB 2, and the judgement its rules lead to.

The rules are those of the guidance of 22 August 2019 (tables 4, 6, 8, 10, 12 and 14, and its flow charts), for trials that randomise
people to parallel groups. The official text may not be changed or sold (CC BY-NC-ND 4.0), so it is not copied here: each question is a
short description in our own words, with its official number, and the page links to the guidance.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

LOW, SOME, HIGH = "low", "some concerns", "high"
GUIDANCE = "https://www.riskofbias.info/welcome/rob-2-0-tool/current-version-of-rob-2"
ANSWERS = {"Y": "Yes", "PY": "Probably yes", "PN": "Probably no", "N": "No", "NI": "No information", "NA": "Not applicable"}
EFFECTS = {"assignment": "Being assigned to the treatment (intention to treat)", "adherence": "Sticking to the treatment (per protocol)"}
Signals = Mapping[str, str]

# Its id in what is saved -> (number, short description). Part 2 has its own questions for each effect
QUESTIONS: dict[str, tuple[str, str]] = {
    "1.1": ("1.1", "Groups were formed by chance"),
    "1.2": ("1.2", "Nobody could foresee the next group before a person was enrolled"),
    "1.3": ("1.3", "Differences between the groups at the start point to a problem with the randomisation"),
    "2.1": ("2.1", "Participants knew their group during the trial"),
    "2.2": ("2.2", "Carers or those who gave the treatment knew the group"),
    "2.3": ("2.3", "The trial setting itself led to departures from the planned treatment"),
    "2.4": ("2.4", "These departures probably affected the outcome"),
    "2.5": ("2.5", "These departures were similar in both groups"),
    "2.6": ("2.6", "The analysis kept people in the group they were randomised to, or was suitable in another way"),
    "2.7": ("2.7", "Analysing people in the wrong group could have changed the result a lot"),
    "2.3a": ("2.3", "Other important treatments were similar in both groups"),
    "2.4a": ("2.4", "The treatment was not carried out as intended, in a way that could affect the outcome"),
    "2.5a": ("2.5", "People did not stick to their treatment, in a way that could affect the outcome"),
    "2.6a": ("2.6", "The analysis was suitable for the effect of sticking to the treatment"),
    "3.1": ("3.1", "The outcome is known for all, or nearly all, randomised people"),
    "3.2": ("3.2", "There is evidence that missing data did not bias the result"),
    "3.3": ("3.3", "Whether data are missing could depend on the outcome itself"),
    "3.4": ("3.4", "It is likely that it did depend on the outcome itself"),
    "4.1": ("4.1", "The way the outcome was measured was not suitable"),
    "4.2": ("4.2", "The groups could have been measured in different ways"),
    "4.3": ("4.3", "Those who assessed the outcome knew the group"),
    "4.4": ("4.4", "Knowing the group could have influenced the assessment"),
    "4.5": ("4.5", "It is likely that knowing the group did influence the assessment"),
    "5.1": ("5.1", "The analysis followed a plan that was final before the results could be seen"),
    "5.2": ("5.2", "This number was probably picked from several measurements because of its result"),
    "5.3": ("5.3", "This number was probably picked from several analyses because of its result"),
}
_ONLY_IF = {"2.3a", "2.4a", "2.5a"}  # asked only when the review looks at this kind of departure
_YES, _NO = ("Y", "PY"), ("N", "PN")


def options(question: str) -> list[str]:
    allowed = [a for a in ANSWERS if a != "NA" or question in _ONLY_IF]
    return [a for a in allowed if a != "NI"] if question == "3.2" else allowed


def _yes(s: Signals, *questions: str) -> bool:
    return any(s.get(q) in _YES for q in questions)


def _no(s: Signals, q: str) -> bool:
    return s.get(q) in _NO


def _open(s: Signals, q: str) -> bool:
    """Answered, but not with a clear "no"."""
    return s.get(q) in (*_YES, "NI")


def _bad(s: Signals, q: str) -> bool:
    """Answered, but not with a clear "yes"."""
    return s.get(q) in (*_NO, "NI")


def asked(domain: int, effect: str, s: Signals) -> list[str]:
    """The questions of a part that apply, given the answers so far."""
    if domain == 0:
        return ["1.1", "1.2", "1.3"]
    if domain == 1:
        aware = _open(s, "2.1") or _open(s, "2.2")
        if effect == "adherence":
            out = ["2.1", "2.2", *(["2.3a"] if aware else []), "2.4a", "2.5a"]
            return [*out, "2.6a"] if aware and _bad(s, "2.3a") or _open(s, "2.4a") or _open(s, "2.5a") else out
        out = ["2.1", "2.2"]
        if aware:
            out.append("2.3")
            if _yes(s, "2.3"):
                out.append("2.4")
                if _open(s, "2.4"):
                    out.append("2.5")
        return [*out, "2.6", *(["2.7"] if _bad(s, "2.6") else [])]
    if domain == 2:
        out = ["3.1"]
        for before, question, goes_on in (("3.1", "3.2", _bad), ("3.2", "3.3", _bad), ("3.3", "3.4", _open)):
            if not goes_on(s, before):
                break
            out.append(question)
        return out
    if domain == 3:
        out = ["4.1", "4.2"]
        if not _yes(s, "4.1", "4.2") and s.get("4.1") and s.get("4.2"):
            out.append("4.3")
            if _open(s, "4.3"):
                out.append("4.4")
                if _open(s, "4.4"):
                    out.append("4.5")
        return out
    return ["5.1", "5.2", "5.3"]


def _randomisation(s: Signals, effect: str) -> str:
    if _no(s, "1.2"):
        return HIGH
    if s["1.2"] == "NI":
        return HIGH if _yes(s, "1.3") else SOME
    return SOME if _no(s, "1.1") or _yes(s, "1.3") else LOW


def _deviations(s: Signals, effect: str) -> str:
    questions = asked(1, effect, s)
    if effect == "adherence":
        if "2.6a" not in questions:
            return LOW
        return SOME if _yes(s, "2.6a") else HIGH
    if "2.3" not in questions or _no(s, "2.3"):
        first = LOW
    elif s["2.3"] == "NI" or _no(s, "2.4") or _yes(s, "2.5"):
        first = SOME
    else:
        first = HIGH
    second = LOW if _yes(s, "2.6") else SOME if _no(s, "2.7") else HIGH
    return HIGH if HIGH in (first, second) else SOME if SOME in (first, second) else LOW


def _missing(s: Signals, effect: str) -> str:
    if _yes(s, "3.1") or _yes(s, "3.2") or _no(s, "3.3"):
        return LOW
    return SOME if _no(s, "3.4") else HIGH


def _measurement(s: Signals, effect: str) -> str:
    if _yes(s, "4.1", "4.2"):
        return HIGH
    if _no(s, "4.3") or _no(s, "4.4"):
        return SOME if s["4.2"] == "NI" else LOW
    return SOME if _no(s, "4.5") else HIGH


def _reporting(s: Signals, effect: str) -> str:
    if _yes(s, "5.2", "5.3"):
        return HIGH
    return LOW if _yes(s, "5.1") and _no(s, "5.2") and _no(s, "5.3") else SOME


_RULES: tuple[Callable[[Signals, str], str], ...] = (_randomisation, _deviations, _missing, _measurement, _reporting)


def clean(signals: Signals, effect: str) -> dict[str, str]:
    """Only the answers to questions that apply. An answer to one that no longer does is dropped."""
    out: dict[str, str] = {}
    for domain in range(len(_RULES)):
        for _ in range(6):  # each answer can open the next question
            out |= {q: signals[q] for q in asked(domain, effect, out) if signals.get(q) in options(q)}
    return out


def judge(domain: int, effect: str, signals: Signals) -> str | None:
    """What the rules lead to, or None while a question of this part is open."""
    return _RULES[domain](signals, effect) if all(q in signals for q in asked(domain, effect, signals)) else None


def view(signals: Signals, effect: str) -> dict[str, object]:
    kept = clean(signals, effect)
    return {"signals": kept, "asked": [asked(d, effect, kept) for d in range(len(_RULES))], "domains": [judge(d, effect, kept) for d in range(len(_RULES))]}
