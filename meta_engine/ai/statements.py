"""What a person wrote, taken apart into statements: the question, what to include, what to leave out, and headings.

Plain rules and no AI. A contradiction is found here, and every way to settle it is a small change of the text,
so the rest of the app reads a text that no longer contradicts itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_HEADINGS = {
    "population": r"populations?|participants?|patients|people|sample", "intervention": r"interventions?|exposures?|index tests?|treatments?|concept|phenomenon(?: of interest)?",
    "comparison": r"comparators?|comparisons?|controls?|reference(?: standard| test)?", "outcome": r"(?:primary |main )?outcomes?(?: measures?)?|diagnosis|target condition",
    "condition": r"conditions?|diseases?", "context": r"contexts?|settings?|country|countries|region", "study_design": r"(?:study )?designs?|(?:types? of )?studies|study types?",
    "years": r"(?:publication )?(?:years?|dates?|period)|published|date limits?", "include": r"inclusion(?: criteria)?|include(?: if)?|eligibility(?: criteria)?", "exclude": r"exclusions?(?: criteria)?|exclude(?: if)?",
    "question": r"(?:(?:research |review )?questions?|objectives?|aims?|purpose|title|topic)", "other": r"background|rationale|introduction|sub-?groups?(?: analys[ei]s)?|language|methods?|databases?|search|analysis|secondary outcomes?|notes?|sensitivity analys[ei]s",
}
_HEADING = re.compile(r"^\W{0,4}(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _HEADINGS.items()) + r")\s*:\s*", re.I)
_ANY_HEADING = "|".join(_HEADINGS.values())
# Where one statement ends: a full stop, a new line, or the next "include" or "exclude"
_END = re.compile(
    r"(?<!\bvs)(?<!\be\.g)(?<!\bi\.e)(?<!\bapprox)(?<!\bca)[.;?!]+(?=\s|$)|\n+"
    r"|(?:,\s*|\s+)(?:and\s+|but\s+)?(?=(?:only\s+)?(?:exclude|excluding|include only|but not include|do not include|don.t include)\b)|,\s*(?=(?:but\s+)?only\b)",
    re.I,
)
_START = r"^\W*(?:please\s+|and\s+|but\s+|also\s+|then\s+)*(?:(?:we|i)\s+(?:also\s+)?(?:will\s+|want(?:\s+to)?\s+|would like(?:\s+to)?\s+|shall\s+|need\s+)?)?"
_NOT_THESE = re.compile(_START + r"(?:exclud\w+|(?:do |will |should |shall )?not (?:to )?includ\w+|don.t includ\w+|never includ\w+|leave out|omit|skip|without|no(?=\s+\w+ (?:studies|trials|reviews|reports)))\b[\s:]*", re.I)
_ONLY_THESE = re.compile(_START + r"(?:only\s+includ\w+|includ\w+|only|(?:limit(?:ed)?|restrict(?:ed)?)(?:\s+(?:it|this|the (?:review|search)))?\s+to)\b[\s:]*(?:only\b\s*)?", re.I)

_MUST = re.compile(r"^\W*(?:the\s+)?(?:participants?|patients|people|studies|subjects|populations?)\s+(?:must|should|have to|need to)\s+(?:only\s+)?(?:be|have|include)\b\s*", re.I)


@dataclass
class Statement:
    text: str  # as written, a part of the message
    kind: str  # question, include, exclude, or the name of a heading
    body: str  # without "include only" or the heading
    headed: bool = False

    @property
    def limits(self) -> bool:
        """Says who or what counts, and is not just the topic."""
        return self.kind in ("include", "population", "study_design")


def take_apart(text: str) -> list[Statement]:
    found: list[Statement] = []
    under = ""  # a heading alone on its line speaks for the list under it
    at = 0
    for m in [*_END.finditer(text), None]:
        raw = text[at : m.start() if m else len(text)]
        broken = bool(m and "\n" in m[0])
        blank = bool(m and re.search(r"\n\s*\n", m[0]))
        at = m.end() if m else len(text)
        if not (words := raw.strip()):
            continue
        if h := _HEADING.match(words):
            kind = str(h.lastgroup)
            body = words[h.end() :].strip()
            if not body:
                under = kind
                continue
            under = ""
        elif n := _NOT_THESE.match(words):
            kind, body = "exclude", words[n.end() :].strip()
        elif (o := _ONLY_THESE.match(words)) and words[o.end() :].strip():
            kind, body = "include", words[o.end() :].strip()
        elif any(f.kind == "question" for f in found) and (_MUST.match(words) or len(words.split()) <= 10 and re.search(r"\bonly\b", words, re.I)):
            kind, body = "include", re.sub(r"\s*\bonly\b", "", words, flags=re.I).strip()
        elif not under and re.fullmatch(r"(?:\S+\s+){1,5}only", words, re.I) and re.match(_START + r"(?=\S)", words) and designs(words)[1]:
            kind, body = "include", words[:-4].strip()
        else:
            kind, body = under or "question", re.sub(r"^(?:[-*•–]|\d+[.)])\s*", "", words)
        found.append(Statement(words, kind, body.strip(" ."), bool(h) or bool(under and kind == under)))
        if blank or not broken and not under:
            under = "" if blank else under
    return found


def heading_values(parts: list[Statement]) -> dict[str, str]:
    """ "Population: adults with asthma" and the like. The first of each counts."""
    values: dict[str, str] = {}
    for p in parts:
        if p.headed and p.kind not in ("question", "other", "include", "exclude") and p.body:
            values[p.kind] = f"{values[p.kind]}, {p.body}" if p.kind in values else p.body
    return values


def question_of(parts: list[Statement]) -> str:
    """The topic itself, without limits and background."""
    own = [p for p in parts if p.kind == "question"]
    aim = [p for p in own if p.headed]
    return ". ".join(p.body for p in (aim or own))


def rules_of(parts: list[Statement], kind: str) -> list[str]:
    """What the person wants in or out, one rule each."""
    out = []
    for p in parts:
        if p.kind == kind:
            pieces = re.split(r",\s*(?:and\s+|or\s+)?|;\s*|\s+and\s+(?=(?:case|editorials?|letters?|reviews?|conference|crossover|animal)\b)", p.body) if "(" not in p.body else [p.body]
            out += [r[:1].upper() + r[1:] for r in (x.strip(" .") for x in pieces) if len(r) > 2]
    return list(dict.fromkeys(out))[:20]


# --- Who and what a statement is about ------------------------------------------------------------

_WHO = r"(?:infants?|bab(?:y|ies)|newborns?|neonates?|toddlers?|children|child|kids|pa?ediatric(?: patients)?|adolescents?|teenagers?|adults?|elderly(?: people)?|seniors?|older (?:people|adults|persons)|people|persons|patients?|participants?|women|men|females?|males?|those|aged?|ages|individuals|subjects)"
_AGE_WORDS = (
    (r"(?:newborns?|neonates?)", 0, 0.1), (r"(?:infants?|bab(?:y|ies))", 0, 2), (r"toddlers?", 1, 4), (r"(?:children|child|kids|pa?ediatric(?: patients)?)", 0, 18), (r"(?:adolescents?|teenagers?)", 10, 20),
    (r"(?:older (?:people|adults|persons|patients|women|men)|elderly(?: people| patients)?|seniors?|geriatric patients)", 60, 150), (r"(?<!older )adults?", 18, 150),
)
_NOT_AGE = r"(?!\s*(?:%|mg|kg|g\b|ml|mm|weeks?|months?|days?|hours?|minutes?|years? (?:of )?(?:follow|treatment|duration)|patients|participants|people|studies|trials))"
_UNDER = re.compile(rf"\b({_WHO})\s+(?:who are\s+|of\s+|aged\s+|age\s+)*(?:under|below|younger than|less than|<|up to|≤)\s*(?:the age of\s+)?(\d{{1,3}})\b{_NOT_AGE}(?:\s*(?:years?(?: old| of age)?|y\b))?", re.I)
_OVER = re.compile(rf"\b({_WHO})\s+(?:who are\s+|of\s+|aged\s+|age\s+)*(?:over|above|older than|more than|>|≥|at least|from)\s*(?:the age of\s+)?(\d{{1,3}})\b{_NOT_AGE}(?!\s*(?:to|-|–)\s*\d)(?:\s*(?:years?(?: old| of age)?|y\b)(?:\s*(?:and|or) (?:older|over|above))?)?", re.I)
_BARE = re.compile(r"(under|below|younger than|less than|over|above|older than|more than|at least)\s+(\d{1,3})\s+(?:years?|y)\s+(?:old|of age)\b", re.I)
_BETWEEN = re.compile(rf"\b(?:({_WHO})\s+)?(?:aged?|ages|between|from)\s+(?:between\s+|from\s+)?(\d{{1,3}})\s*(?:to|-|–|and)\s*(\d{{1,3}})\b{_NOT_AGE}(?:\s*years?(?: old| of age)?)?", re.I)
_PLUS = re.compile(rf"\b(?:({_WHO})\s+)?(?:aged?\s+)?(\d{{1,3}})\s*(?:\+|years?(?: old| of age)? (?:and|or) (?:older|over|above)|(?:and|or) (?:older|over|above))", re.I)


# "Birth weight of newborns" and "caregivers of children" are not about newborns and children as participants
_OF_OTHERS = re.compile(r"\b(?:(?:care ?givers?|parents?|mothers?|fathers?|carers?|famil(?:y|ies)|teachers?|siblings) of|(?:weight|development|outcomes?|behaviou?r|health|growth|mortality|survival) of) (?:their )?(?:\w+ )?$", re.I)


def ages(text: str) -> tuple[list[tuple[float, float]], str]:
    """The ages a text is about, and the words that say so. "Children and adults" gives both."""
    spans: list[tuple[int, int, float, float]] = []
    for m in _BETWEEN.finditer(text):
        if int(m[2]) < int(m[3]) <= 120:
            spans.append((m.start(), m.end(), int(m[2]), int(m[3])))
    for pattern, low in ((_UNDER, False), (_OVER, True), (_PLUS, True)):
        for m in pattern.finditer(text):
            if int(m[2]) <= 120 and not any(a < m.end() and m.start() < b for a, b, _, _ in spans):
                spans.append((m.start(), m.end(), *((int(m[2]), 150) if low else (0, int(m[2])))))
    for m in _BARE.finditer(text):
        if int(m[2]) <= 120 and not any(a < m.end() and m.start() < b for a, b, _, _ in spans):
            spans.append((m.start(), m.end(), *((0, int(m[2])) if m[1].lower() in ("under", "below", "younger than", "less than") else (int(m[2]), 150))))
    for words, a, b in _AGE_WORDS:
        for m in re.finditer(rf"\b{words}\b", text, re.I):
            if not any(s < m.end() and m.start() < e for s, e, _, _ in spans) and not _OF_OTHERS.search(text[: m.start()]):
                spans.append((m.start(), m.end(), a, b))
    if not spans:
        return [], ""
    spans.sort()
    return [(a, b) for _, _, a, b in spans], text[spans[0][0] : spans[-1][1]]


_SEX = {"f": r"(?:wom[ae]n|females?|girls|mothers)", "m": r"(?:m[ae]n|males?|boys|fathers)"}


def sexes(text: str) -> tuple[set[str], str]:
    found = [(m, s) for s, p in _SEX.items() for m in re.finditer(rf"\b{p}\b", text, re.I)]
    found.sort(key=lambda f: f[0].start())
    return {s for _, s in found}, text[found[0][0].start() : found[-1][0].end()] if found else ""


_RANDOM = r"(?:randomi[sz]ed(?:[\s-]+controlled|[\s-]+clinical)*[\s-]+(?:trials?|studies|study)|rcts?|randomi[sz]ed trials?)"
_DESIGNS = {
    "randomised trials": (_RANDOM, {"rct"}), "cohort studies": (r"(?:(?:prospective|retrospective)[\s-]+)?cohort(?:[\s-]+(?:studies|study))?s?", {"cohort"}),
    "case-control studies": (r"case[\s-]control(?:[\s-]+(?:studies|study))?", {"cc"}), "cross-sectional studies": (r"cross[\s-]?sectional(?:[\s-]+(?:studies|study|surveys?))?", {"cs"}),
    "observational studies": (r"(?:observational|non[\s-]?randomi[sz]ed)(?:[\s-]+(?:studies|study|trials?))?", {"cohort", "cc", "cs"}), "case reports": (r"case (?:reports?|series)", {"report"}),
}


def designs(text: str, whole: bool = False) -> tuple[set[str], str]:
    """The study designs a text names. `whole`: only when nothing narrows them, so "crossover trials" or "trials with fewer than 50 people" do not count."""
    found: set[str] = set()
    names = []
    for piece in re.split(r",\s*|;\s*|\s+(?:and|or)\s+", text) if whole else [text]:
        rest = re.sub(r"^(?:all|any|the)\s+|\s+(?:only)$", "", piece.strip(), flags=re.I)
        for name, (pattern, kinds) in _DESIGNS.items():
            if re.fullmatch(pattern, rest, re.I) if whole else re.search(rf"(?<!non-)(?<!non )(?<!quasi-)\b{pattern}\b", rest, re.I):
                found |= kinds
                names.append(name)
    return found, " and ".join(names)


_FILL = set("a an the all any only of with who have has having in on for to are is be were was and or studies study trials trial patients patient people persons person participants participant subjects individuals reports reporting that which about report papers paper those".split())
_WITHOUT = re.compile(r"\b(?:without|no|not|never|non|free of|except|other than)\b", re.I)


def _core(text: str) -> frozenset[str]:
    return frozenset(w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _FILL)


# --- Contradictions -------------------------------------------------------------------------------

Edit = tuple[str, str]


def _option(label: str, *edits: Edit) -> dict[str, Any]:
    return {"label": label[:1].upper() + label[1:], "edits": [list(e) for e in edits]}


def _gone(p: Statement) -> Edit:
    return p.text, ""


def _overlap(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> bool:
    return any(x[0] < y[1] and y[0] < x[1] for x in a for y in b)


def _within(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> bool:
    return all(any(y[0] <= x[0] and x[1] <= y[1] for y in b) for x in a)


def _says_who(parts: list[Statement]) -> list[Statement]:
    return [p for p in parts if p.kind in ("question", "include", "population")]


def _two_groups(kind: str, a: Statement, b: Statement, word_a: str, word_b: str) -> dict[str, Any]:
    """Two statements that name different people. The one that only sets a limit goes, or its words take the other's place."""

    def keep(p: Statement, q: Statement, mine: str, other: str) -> list[Edit]:
        return [_gone(q)] if q.kind == "include" else [(q.text, q.text.replace(other, mine, 1)), *([_gone(p)] if p.kind == "include" else [])]

    both = f"{word_a} and {word_b}"
    first = a if a.kind != "include" else b
    joined = [(first.text, first.text.replace(word_a if first is a else word_b, both, 1)), *([_gone(b if first is a else a)] if (b if first is a else a).kind == "include" else [])]
    return {
        "kind": kind, "ask": f"You ask for {word_a}, and also for {word_b}. Nobody can be both. Who should the studies be about?",
        "words": [a.text, b.text],
        "options": [_option(word_a, *keep(a, b, word_a, word_b)), _option(word_b, *keep(b, a, word_b, word_a)), _option("Both, as two groups", *joined)],
    }


def _people(parts: list[Statement]) -> list[dict[str, Any]]:
    found = []
    who = _says_who(parts)
    for i, a in enumerate(who):
        for b in who[i + 1 :]:
            if not a.limits and not b.limits:
                continue
            (in_a, word_a), (in_b, word_b) = ages(a.body), ages(b.body)
            if in_a and in_b and not _overlap(in_a, in_b):
                found.append(_two_groups("ages", a, b, word_a, word_b))
                continue
            (sex_a, name_a), (sex_b, name_b) = sexes(a.body), sexes(b.body)
            if sex_a and sex_b and not sex_a & sex_b:
                found.append(_two_groups("sex", a, b, name_a, name_b))
    for a in who:
        for b in (p for p in parts if p.kind == "exclude"):
            in_a, word_a = ages(a.body)
            for piece in re.split(r",\s*|;\s*", b.body):
                out, word_b = ages(piece)
                if in_a and out and _within(in_a, out) and not _core(piece) - _core(word_b):
                    found.append(_in_and_out("ages", a, b, word_a, piece))
                    break
    return found


def _without(p: Statement, piece: str) -> Edit:
    """The statement without one item of its list."""
    if piece.strip(" .") == p.body:
        return _gone(p)
    rest = [x for x in re.split(r",\s*|;\s*|\s+and\s+|\s+or\s+", p.body) if x.strip() and x.strip().lower() != piece.strip().lower()]
    return (p.text, f"Exclude {', '.join(rest)}") if rest else _gone(p)


def _in_and_out(kind: str, a: Statement, b: Statement, wanted: str, piece: str) -> dict[str, Any]:
    leave = [_gone(a)] if a.kind in ("include", "study_design") else [(a.text, a.text.replace(wanted, "", 1).replace(" in  ", " ").rstrip())]
    return {
        "kind": kind, "ask": f"You include {wanted} and you also exclude {piece.strip()}, so nothing would be left. Which is right?", "words": [a.text, b.text],
        "options": [_option(f"Include {wanted}", _without(b, piece)), _option(f"Exclude {piece.strip()}", *leave)],
    }


def _study_designs(parts: list[Statement]) -> list[dict[str, Any]]:
    found = []
    wanted = [(p, *designs(p.body)) for p in parts if p.kind in ("include", "study_design")]
    wanted = [w for w in wanted if w[1]]
    for i, (a, set_a, name_a) in enumerate(wanted):
        for b, set_b, name_b in wanted[i + 1 :]:
            if not set_a & set_b and re.search(r"\bonly\b", f"{a.text} {b.text}", re.I):
                found.append({
                    "kind": "design", "ask": f"You ask for {name_a} only, and also for {name_b}. Which studies count?", "words": [a.text, b.text],
                    "options": [_option(f"Only {name_a}", _gone(b)), _option(f"Only {name_b}", _gone(a)), _option("Both", (a.text, f"Include {name_a} and {name_b}"), _gone(b))],
                })
    said = wanted + [(p, *designs(p.body)) for p in parts if p.kind == "question" and designs(p.body)[0]]
    for a, set_a, name_a in said:
        for b in (p for p in parts if p.kind == "exclude"):
            pieces = re.split(r",\s*|;\s*|\s+and\s+|\s+or\s+", b.body)
            for piece in [*pieces, b.body] if len(pieces) > 1 else pieces:  # also all of them together
                out, _ = designs(piece, whole=True)
                if out and set_a <= out:
                    found.append(_in_and_out("design", a, b, name_a, piece) if a.kind != "question" else {
                        "kind": "design", "ask": f"You ask for {name_a} and you also exclude {piece.strip()}. Which is right?", "words": [a.text, b.text],
                        "options": [_option(f"Include {name_a}", _without(b, piece)), _option(f"Exclude {piece.strip()}", (a.text, re.sub(_DESIGNS[name_a.split(" and ")[0]][0], "studies", a.text, count=1, flags=re.I)))],
                    })
                    break
    return found


_YEAR = r"((?:19|20)\d\d)"
_RANGE = re.compile(rf"\b(?:published\s+|from\s+|between\s+|since\s+|after\s+)*{_YEAR}\s*(?:to|-|–|and|until|till|up to|through|before)\s*{_YEAR}\b", re.I)
_BOUND = re.compile(rf"\b(since|from|after|before|until|up to|not later than|not older than)\s+{_YEAR}\b", re.I)


def _dates(parts: list[Statement]) -> list[dict[str, Any]]:
    first: tuple[int, Statement, str] | None = None
    last: tuple[int, Statement, str] | None = None
    for p in parts:
        if p.kind == "other":
            continue
        for m in _RANGE.finditer(p.text):
            a, b = int(m[1]), int(m[2])
            if a > b:
                return [{
                    "kind": "years", "ask": f"You ask for papers from {a} to {b}, but {a} is after {b}. Which years do you mean?", "words": [p.text],
                    "options": [_option(f"{b} to {a}", (p.text, p.text.replace(m[0], f"from {b} to {a}", 1))), _option("Any year", (p.text, p.text.replace(m[0], "", 1)))],
                }]
        for m in _BOUND.finditer(_RANGE.sub(lambda m: " " * len(m[0]), p.text)):
            early = (m[1].lower() in ("since", "from", "after", "not older than")) != (p.kind == "exclude")
            bound = (int(m[2]), p, m[0])
            if early and (not first or bound[0] > first[0]):
                first = bound
            if not early and (not last or bound[0] < last[0]):
                last = bound
    if first and last and first[0] > last[0]:
        a, b = first, last
        return [{
            "kind": "years", "ask": f"You ask for papers “{a[2]}” and also “{b[2]}”, so no year is left. Which is right?", "words": [a[1].text, b[1].text],
            "options": [_option(a[2], (b[1].text, b[1].text.replace(b[2], "", 1))), _option(b[2], (a[1].text, a[1].text.replace(a[2], "", 1)))],
        }]
    return []


def _same_words(parts: list[Statement], population: str) -> list[dict[str, Any]]:
    found = []
    wanted = [(p, x) for p in parts if p.kind in ("include", "population") for x in re.split(r",\s*|;\s*", p.body)]
    if population:
        wanted += [(p, population) for p in parts if p.kind == "question" and population in p.text][:1]
    for b in (p for p in parts if p.kind == "exclude"):
        for piece in re.split(r",\s*|;\s*|\s+or\s+", b.body):
            out = _core(piece)
            if not out or _WITHOUT.search(piece) or designs(piece)[0]:
                continue
            for a, item in wanted:
                if out <= _core(item) and not _WITHOUT.search(item):
                    found.append(_in_and_out("same words", a, b, item.strip(), piece))
                    break
    return found


def contradictions(text: str, population: str = "") -> list[dict[str, Any]]:
    """Statements that cannot both hold, each with ways to settle it. At most one for the same two sentences."""
    parts = take_apart(text)
    kept: list[dict[str, Any]] = []
    for c in [*_people(parts), *_study_designs(parts), *_dates(parts), *_same_words(parts, population)]:
        if not any(set(c["words"]) == set(k["words"]) for k in kept):
            kept.append(c)
    return kept


def settle(text: str, edits: list[list[str]]) -> str:
    """The message after the person chose. Only what they decided against changes."""
    for old, new in edits:
        if old in text:
            text = text.replace(old, new, 1)
    return re.sub(r"(?:(?<=[.;?!])|^)[ \t]*[.;,]+(?=\s|$)", "", text).strip()
