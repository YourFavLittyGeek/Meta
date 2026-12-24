"""Turn a typed request into a suggested project setup.

These are plain text rules, not AI: nothing leaves the computer, and the person
confirms or edits every field before a project is created.
"""

from __future__ import annotations

import re
from datetime import date

from rapidfuzz import fuzz

_WORK = r"(?:(?:systematic|scoping|literature|umbrella|rapid)\s+)?(?:reviews?(?:\s+(?:and|with|&)\s+(?:a\s+)?meta-?\s?a?nalys[ei]s)?|meta-?\s?a?nalys[ei]s|studies|study|thesis|paper|research)"
_KIND_OF_PLAN = r"(?:(?:full|complete|detailed|short|good|pico[ts]?|peco|cocopop|prospero|prisma|research|study|review|search)\s+)*(?:protocol|plan|pico[ts]?|peco|cocopop|question|outline|proposal|search strategy|strategy)"
_MAKE = r"do|make|run|start|write|conduct|perform|build|create|work on|begin|formulate|develop|design|draft|prepare|generate|give me|show me|plan|set up|suggest|propose|construct|find|define"
_LEAD_IN = re.compile(
    r"^\s*(?:(?:please|hi|hello|hey|pls|plz)[\s,]+)*"
    r"(?:(?:i|we)(?:'d| would)? (?:want|like|need|plan|am going|are going) (?:you )?(?:to )?|(?:can|could|would|will) you (?:please )?|help me (?:to )?|let'?s )?"
    rf"(?:(?:{_MAKE})\s+)?(?:me\s+)?"
    r"(?:(?:a|an|the|my|new)\s+)*"
    rf"(?:{_KIND_OF_PLAN}(?:\s+(?:for|of|about|on|regarding))?\s+)?(?:(?:a|an|the|my|new)\s+)*"
    rf"(?:{_WORK}(?=\s|$))?"
    r"(?:\s+from scratch)?(?:\s*(?:\b(?:of|on|about|for|into|regarding|to (?:find|see|assess|estimate))\b))?\s*",
    re.I,
)
_WANTS_PLAN = re.compile(rf"\b(?:{_MAKE}|need|want|like)\b[^.?!\n]{{0,40}}\b(?:protocol|plan|pico[ts]?|peco|cocopop|proposal|outline|search strategy)\b", re.I)
# Words that decide what is asked, so a slip of the finger in them may not change the answer
_KNOWN_WORDS = (
    "prevalence", "incidence", "proportion", "frequency", "metaanalysis", "meta-analysis", "systematic", "protocol", "formulate", "sensitivity", "specificity", "accuracy", "diagnostic",
    "randomised", "randomized", "effectiveness", "efficacy", "treatment", "compared", "patients", "association", "mortality", "children", "adults",
)
# Right as they are, and close to a word above
_NEIGHBOURS = (
    "diagnosis", "diagnosed", "sensitive", "associated", "associate", "compare", "comparing", "comparison", "randomly", "treating", "treated", "accurate", "frequent", "frequently", "incident",
    "incidental", "effective", "efficient", "efficiency", "prevalent", "prevention", "preventive", "preventing", "systemic", "specific", "proportional", "metabolic", "metabolism", "metastasis", "metastatic",
    "childhood", "adulthood", "protein", "formula", "formulation", "metanalysis", "metaanalyses", "meta-analyses", "effector", "accuracies", "incidences",
)
_SHORT_SLIPS = {"jn": "in", "ib": "in", "teh": "the", "fo": "of", "wiht": "with", "wtih": "with", "abotu": "about", "abuot": "about", "amoung": "among", "vrs": "versus"}
_EMPTY_WORDS = set(
    """a an and any are about anything be can could do does for from give good have hello help hey hi how i in is it know like let lets make me meta analysis metaanalysis morning my need new of on ok okay or our paper
    please plan pico project protocol question research review reviews scoping search something start study studies systematic tell test testing thank thanks that the there this to topic us want we what which who why will with work would write you your""".split()
)


def tidy(text: str) -> str:
    """The message with slips of the finger mended in the words that matter: "prevelancd of ad jn caa". Names and abbreviations stay."""

    def mend(m: re.Match[str]) -> str:
        word = m[0]
        low = word.lower()
        if low in _SHORT_SLIPS and word != word.upper():
            return _SHORT_SLIPS[low]
        if len(word) < 7 or low.rstrip("s") in _KNOWN_WORDS or low in _KNOWN_WORDS:
            return word
        best = max((*_KNOWN_WORDS, *_NEIGHBOURS), key=lambda k: fuzz.ratio(low, k))
        near = best in _KNOWN_WORDS and abs(len(low) - len(best)) <= 2 and fuzz.ratio(low, best) >= (70 if low[:4] == best[:4] else 80 if low[0] == best[0] else 101)
        return (best.capitalize() if word[0].isupper() else best) if near else word

    return re.sub(r"[A-Za-z][A-Za-z-]*", mend, text)


def wants_plan(text: str) -> bool:
    """The person asks for the protocol itself, so it comes at once instead of questions."""
    return bool(_WANTS_PLAN.search(tidy(text)))


def content_words(text: str) -> list[str]:
    """The words of a message that can be a topic. None for a greeting or "help me start a review"."""
    return [w for w in re.findall(r"[A-Za-z][\w-]*", text) if w.lower() not in _EMPTY_WORDS]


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
    text = tidy(re.sub(r"\s+", " ", text).strip())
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


_NUMBER = r"(?:\d+|one|two|three|four|six|twelve)"
_TIME = re.compile(rf"\b(?:within|after|at|over|for)\s+(?!(?:the\s+)?(?:last|past))({_NUMBER}[\s-](?:day|week|month|year)s?)\b(?!\s+(?:old|of age|and older|or older))", re.I)
_DESIGN = re.compile(r"\b(?:(?:only\s+)?(randomi[sz]ed(?:\s+(?:controlled|clinical))?\s+(?:trials?|studies)|rcts?|cohort studies|case-control studies|observational studies|cross-sectional studies))\b", re.I)
_TYPES = (
    ("pcc", r"\bscoping\b|\bwhat is known about\b"),
    ("pird", r"\bsensitivity\b|\bspecificity\b|\b(?:diagnostic|test) accuracy\b|\bhow accurate\b|\baccuracy of\b"),
    ("pico_qual", r"\bexperiences?\b|\bperceptions?\b|\battitudes?\b|\bviews of\b|\bbarriers\b|\bqualitative\b|\blived\b"),
)
_LATER = (
    ("pfo", r"\bpredict\w*\b|\bprognos\w+\b"),
    ("peco", r"\brisk factors?\b|\bassociat\w+\b|\bexpos\w+\b|\blinked (?:to|with)\b|\bcauses?\b|\brisk of\b"),
    ("cocopop", r"\b(?:sero)?prevalence\b|\bincidence\b|\bproportion of\b|\bburden of\b|\bfrequency of\b|\brates? of\b|\bhow (?:common|many|frequent|often)\b"),
)
_COMPARES = re.compile(r"\beffects?\b|\befficacy\b|\beffective\w*\b|\bversus\b|\bvs\b|\bcompared? (?:with|to)\b|\btreat(?:s|ing|ment)?\b|\b(?:does|do|can|will)\b.*\b(?:help|improve|reduce|increase|prevent|work|lower|affect)", re.I)
_OPEN = re.compile(r"^(?:any\b|all\b|at any\b|every(?:one|where)\b|anywhere\b|worldwide\b|not sure\b|no limit\b|(?:it )?doesn.?t matter\b|does not matter\b|don.?t know\b)", re.I)


def find_framework(text: str, guess: str) -> str:
    """The type of question from plain rules, because small models get it wrong and everything hangs on it.

    `guess` is the AI's choice, used where the words do not settle it.
    """
    text = tidy(text)
    for name, pattern in _TYPES:
        if re.search(pattern, text, re.I):
            return name
    compares = bool(_COMPARES.search(text))
    if compares:  # "effect of smoking on cancer" is an exposure, which only the topic can tell
        return "peco" if guess == "peco" else "pico"
    return next((name for name, pattern in _LATER if re.search(pattern, text, re.I)), guess)


def find_time(text: str) -> str:
    return m[1].lower() if (m := _TIME.search(text)) else ""


def find_design(text: str) -> str:
    if not (m := _DESIGN.search(text)):
        return ""
    return "randomised controlled trials" if re.match(r"randomi|rct", m[1], re.I) else m[1].lower()


def find_diagnosis(text: str) -> str:
    """The disease a test looks for, from "ultrasound for appendicitis in children"."""
    m = re.search(r"\b(?:for|to (?:detect|diagnose|find|identify)|(?:in )?(?:detecting|diagnosing|identifying)|diagnosis of|detection of)\s+(?:the\s+)?(?:diagnosis of\s+|detecting\s+|diagnosing\s+)?([^.,;?!\n]+?)(?=\s+(?:in|among|versus|vs|compared|using|with|by|within)\b|[.,;?!\n]|$)", text, re.I)
    return m[1].strip() if m and len(m[1].split()) <= 6 else ""


def find_years(text: str) -> tuple[int | None, int | None]:
    """Publication years: "the last 10 years", "since 2015", "2010 to 2020", "before 2000". The last mention counts."""
    this, found = date.today().year, (None, None)
    year = r"((?:19|20)\d\d)"
    pattern = rf"\b(?:last|past) (\d+|five|ten|twenty) years\b|\b(?:from |between )?{year}\s*(?:to|-|–|and|until)\s*{year}\b|\b(since|from|after|before|until|up to)\s+{year}\b"
    for m in re.finditer(pattern, text, re.I):
        if m[1]:
            found = (this - int({"five": 5, "ten": 10, "twenty": 20}.get(m[1].lower(), m[1])), None)
        elif m[2]:
            found = (min(int(m[2]), int(m[3])), max(int(m[2]), int(m[3])))
        else:
            word, y = m[4].lower(), int(m[5])
            found = {"since": (y, None), "from": (y, None), "after": (y + 1, None), "before": (None, y - 1)}.get(word, (None, y))
    return found if (found[0] or 1800) >= 1800 else (None, None)


def find_wanted(text: str) -> list[str]:
    """What to collect, from "I need age, BMI and dose from each paper"."""
    m = re.search(r"\b(?:need|collect|extract|want|get|record)\s+(?:the\s+)?([^.?!\n]+?)(?:\s+(?:from|of|in) (?:each|every|the|all|these|my)\b[^.?!\n]*)?(?:[.?!\n]|$)", text, re.I)
    if not m or re.match(r"(?:to|a|an|you)\b", m[1], re.I):
        return []
    return [p for p in (_clean(p) for p in re.split(r",|;|\s+and\s+", m[1])) if p and len(p.split()) <= 6][:60]


def is_open(answer: str) -> bool:
    """An answer that sets no limit."""
    return bool(_OPEN.match(answer.strip()))


def plain_terms(text: str) -> list[str]:
    return [t for t in (_clean(p) for p in re.split(r",|;|\s+or\s+", text)) if t]


def quick_name(text: str) -> str:
    """A name until the AI finds a better one."""
    topic = str(suggest_setup(text[:2000].split("\n")[0])["title"]) or _clean(text.split("\n")[0])
    topic = re.split(r"[.?!;]\s|[.?!;]$", topic)[0].strip() or "New project"
    if len(topic) > 60:
        topic = topic[:60].rsplit(" ", 1)[0]
    return topic[:1].upper() + topic[1:]
