"""Turn a typed request into a suggested project setup.

These are plain text rules, not AI: nothing leaves the computer, and the person
confirms or edits every field before a project is created.
"""

from __future__ import annotations

import re

_LEAD_IN = re.compile(
    r"^\s*(?:(?:please|hi|hello)[\s,]+)*"
    r"(?:(?:i|we)(?:'d| would)? (?:want|like|need|plan|am going|are going) to |(?:can|could) you |help me (?:to )?|let'?s )?"
    r"(?:(?:do|make|run|start|write|conduct|perform|build|create|work on|begin)\s+)?"
    r"(?:(?:a|an|the|my|new)\s+)*"
    r"(?:(?:systematic|scoping|literature)\s+)?(?:review(?:\s+and\s+meta-?\s?analysis)?|meta-?\s?analysis)?"
    r"(?:\s+from scratch)?(?:\s+(?:of|on|about|for|into|to (?:find|see|assess|estimate)))?\s*",
    re.I,
)
_ANALYSIS = re.compile(
    r"\b(?:forest plot|already have|have the (?:data|numbers|results)|my (?:own )?(?:data|numbers|spreadsheet|table)|analy[sz]e (?:my|the|these|this|numbers|data)|pool (?:my|the|these|this|numbers))\b",
    re.I,
)
_EXTRACTION = re.compile(r"\b(?:extract(?:ion|ing)?|data collection from|pull (?:the )?(?:data|numbers|values))\b", re.I)
_SINGLE = re.compile(r"\b(prevalence|incidence|proportion|frequency|seroprevalence|burden|how common|rate)\b", re.I)
_SINGLE_OF = re.compile(
    r"\b(?:sero)?(?:prevalence|incidence|proportion|frequency|burden|rate)s?\s+of\s+(?P<rest>.+)|\bhow common (?:is|are)\s+(?P<rest2>.+)", re.I
)
_EFFECT = re.compile(r"^(?:the\s+)?(?:effects?|efficacy|effectiveness|safety|impact|benefits?|role)(?:\s+and\s+(?:safety|efficacy|harms?))?\s+of\s+", re.I)
_SPLIT = re.compile(r"\s+(versus|vs\.?|compared\s+(?:with|to)|against|on|in|among|for)\s+", re.I)


def _clean(text: str) -> str:
    return text.strip(" \t\n.,;:?!\"'")


def _pico(text: str) -> dict[str, str]:
    parts = _SPLIT.split(_EFFECT.sub("", text))
    found = {"intervention": _clean(parts[0]), "comparison": "", "outcome": "", "population": ""}
    if len(parts) == 1:  # nothing says which part this is, so leave it to the person
        return {**found, "intervention": ""}
    last = "intervention"
    for word, chunk in zip(parts[1::2], parts[2::2]):
        word = word.lower()
        role = "outcome" if word == "on" else "population" if word in ("in", "among", "for") else "comparison"
        if found[role]:  # "in adults in Egypt" stays together
            found[last] = f"{found[last]} {word} {_clean(chunk)}"
        else:
            found[role] = _clean(chunk)
            last = role
    return found


def _cocopop(text: str) -> dict[str, str]:
    match = _SINGLE_OF.search(text)
    parts = re.split(r"\s+(among|in|at)\s+", (match["rest"] or match["rest2"]) if match else text, flags=re.I)
    found = {"condition": _clean(parts[0]), "population": "", "context": ""}
    for chunk in map(_clean, parts[2::2]):
        # Places are written with a capital: "in adults" is a population, "in Egypt" a context
        role = "context" if re.match(r"(?:the )?(?:[A-Z][a-z]|[A-Z.]+$)", chunk) or found["population"] else "population"
        found[role] = f"{found[role]}, {chunk}" if found[role] else chunk
    return found


def suggest_setup(text: str) -> dict[str, object]:
    """Suggest the kind of work, a title and the question for a typed request."""
    text = re.sub(r"\s+", " ", text).strip()
    kind = "analysis" if _ANALYSIS.search(text) else "extraction" if _EXTRACTION.search(text) else "review"
    topic = _clean(text if kind != "review" else _LEAD_IN.sub("", text, count=1)) or _clean(text)
    single = bool(_SINGLE.search(topic))
    elements = _cocopop(topic) if single else _pico(topic)
    if kind != "review" and not _SINGLE_OF.search(topic):
        elements = dict.fromkeys(elements, "")  # "extract data from my PDFs" is not a question
    if kind != "review" and not any(elements.values()):
        topic = ""  # "make a forest plot" describes the work, not the project
    title = topic[:1].upper() + topic[1:]
    return {"kind": kind, "framework": "cocopop" if single else "pico", "title": title[:200], "elements": elements}
