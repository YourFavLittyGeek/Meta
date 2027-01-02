"""Does a value fit its own quote? The sign, the mean or its spread, the unit, the group, and the words of a text.

A quote that really stands in the paper does not prove that the right thing was taken from it. Nothing is changed here:
each doubt is a sentence for the reviewer, and a value with a doubt is not confirmed together with the others.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from meta_engine.core.models import ExtractionField, ExtractionValueVersion, FieldDataType
from meta_engine.pipeline.extractor import ONE_GROUP, ValueState, classify_value_state
from meta_engine.pipeline.pdf_parser import ParsedDocument

_NUMBER = re.compile(r"(?<![\d.,\u00b7])(?:\d{1,3}(?:,\d{3})+|\d+)?(?:[.\u00b7]\d+|(?<=\d))(?!\d)")
_CONTROL = re.compile(r"\b(?:controls?|placebo|sham|usual care|standard care|comparator|untreated|no treatment|wait(?:ing)?[- ]?list)\b", re.I)
_TOTAL = re.compile(r"^\W*(?:total|overall|all(?: (?:patients|participants|subjects))?|combined|p[- ]?value|p)\b", re.I)
_MEAN = re.compile(r"\b(?:mean|average)\b", re.I)
_SPREAD = re.compile(r"\bSD\b|\bstandard deviation", re.I)
_ERROR = re.compile(r"\bS\.?E\.?M?\b\.?(?!\w)|\b[Ss]tandard errors?\b")
_LESS = re.compile(r"\b(?:decreas|reduc|declin|drop|fell|fall|lower|lost|loss)\w*", re.I)
_CHANGE = re.compile(r"\b(?:change|difference)\b", re.I)

# One kind of measure in each line. Within it the same number means something else in another unit
_UNITS: list[dict[str, str]] = [
    {"years": r"years?|yrs?|y", "months": r"months?|mo", "weeks": r"weeks?|wks?", "days": r"days?", "hours": r"hours?|hrs?|h", "minutes": r"minutes?|mins?"},
    {"kg": r"kgs?|kilograms?", "lb": r"lbs?|pounds?"},
    {"cm": r"cm|centimet(?:er|re)s?", "m": r"m|met(?:er|re)s?", "mm": r"mm", "inches": r"inch(?:es)?"},
    {"g": r"g|grams?", "mg": r"mg|milligrams?", "\u00b5g": r"[\u00b5\u03bc]g|mcg|ug|micrograms?"},
    {"mg/dL": r"mg/dl", "mmol/L": r"mmol/l", "\u00b5mol/L": r"[\u00b5\u03bc]mol/l|umol/l", "g/L": r"g/l", "g/dL": r"g/dl"},
]


def unit_of(text: str) -> tuple[int, str] | None:
    """Which measure and which unit these words begin with."""
    text = text.lstrip(" \u00a0-\u2013")
    for kind, units in reversed(list(enumerate(_UNITS))):  # mg/dL before mg
        for name, pattern in units.items():
            if re.match(rf"(?:{pattern})(?![\w/])", text, re.I):
                return kind, name
    return None


def _value(text: str) -> float:
    return float(text.replace(",", "").replace("\u00b7", "."))


def _places(quote: str, number: float) -> list[tuple[int, int, str]]:
    """Where a number stands in the quote, without looking at its sign, and the sign there: '-', '' or '?' for a dash that may be 'to'."""
    found = []
    for m in _NUMBER.finditer(quote):
        if not m[0] or abs(_value(m[0]) - abs(number)) > 1e-9:
            continue
        before = quote[: m.start()].rstrip()
        sign = ""
        if before.endswith("\u2212"):
            sign = "-"
        elif before.endswith(("-", "\u2013")):
            earlier = before[:-1].rstrip()
            sign = "?" if earlier and (earlier[-1].isalnum() or earlier[-1] in ")%") else "-"
        found.append((m.start(), m.end(), sign))
    return found


def _sign(field: ExtractionField, number: float, quote: str, places: list[tuple[int, int, str]]) -> str:
    signs = {s for _, _, s in places}
    if number > 0 and signs == {"-"}:
        return f"The quote shows \u2212{number:g}, with a minus, but the value has none."
    if number < 0 and signs == {""} and not _LESS.search(quote):
        return f"The value is negative, but the quote shows {-number:g} without a minus."
    if number > 0 and signs == {""} and _CHANGE.search(field.name) and not _LESS.search(field.name) and _LESS.search(quote):
        return "The quote speaks of a decrease. Should this change be negative?"
    return ""


def _role(field: ExtractionField, quote: str, places: list[tuple[int, int, str]]) -> str:
    """A mean and its spread stand next to each other, as 58.3 \u00b1 9.1 or 58.3 (9.1), and are easily mixed up."""
    spread = bool(_SPREAD.search(field.name) or _ERROR.search(field.name))
    mean = bool(_MEAN.search(field.name)) and not spread
    first = [bool(re.match(r"\s*(?:\u00b1|\+/-|\+/\u2212)", quote[b:])) for _, b, _ in places]
    second = [bool(re.search(r"(?:\u00b1|\+/-|\+/\u2212)\s*$", quote[:a])) for a, _, _ in places]
    if all(second) and not spread:
        return "This number stands after \u00b1, so it is the spread (such as the SD) and not the value itself."
    if all(first) and spread:
        return "This number stands before \u00b1, so it looks like the mean and not the SD."
    opened = [bool(re.search(r"\d\s*\(\s*$", quote[:a])) and bool(re.match(r"\s*\)", quote[b:])) for a, b, _ in places]
    if mean and all(opened):
        return "This number stands in brackets after another one, so it may be the SD and not the mean."
    if spread and all(re.match(r"\s*\(\s*[\d.,\u00b7]+\s*\)", quote[b:]) for _, b, _ in places):
        return "This number stands before the brackets, so it looks like the mean and not the SD."
    return ""


def _plain(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).replace("|", "").split())


def _in_table(doc: ParsedDocument | None, page: int | None, quote: str) -> tuple[str, list[str], list[list[str]]] | None:
    """The table a quote stands in, the cells of its row, and the lines of headings above it."""
    wanted = _plain(quote)
    if doc is None or len(wanted) < 4:
        return None
    for p in doc.pages:
        for table in p.tables if p.page_number == page else ():
            rows = table.split("\n")
            for i, row in enumerate(rows):
                cells = [c.strip() for c in row.split("|")]
                if len(cells) < 3 or wanted not in _plain(row):
                    continue
                heads = []
                for line in rows[:i]:
                    parts = [c.strip() for c in line.split("|")]
                    if len(parts) != len(cells):
                        continue
                    if parts[0] and sum(bool(re.match(r"[<>\u2212-]?\s*\d", c)) for c in parts[1:]) >= 2:
                        break  # the first line with data
                    heads.append(parts)
                return table, cells, heads
    return None


def group_of(field: ExtractionField) -> str:
    """'control', 'treatment', or nothing for the whole study."""
    label = field.name.lower()
    said = field.description.partition(ONE_GROUP)[2].lower()
    for group in ("control", "treatment"):
        if label.endswith(f", {group}") or said.startswith(group):
            return group
    return ""


def _column(field: ExtractionField, number: float, place: tuple[str, list[str], list[list[str]]]) -> str:
    """Is this the column of the right group? Only said when the headings of the table make it clear."""
    group, (_, cells, heads) = group_of(field), place
    mine = [i for i, c in enumerate(cells) if i and _places(c, number)]
    if not group or len(mine) != 1:
        return ""
    names = [" ".join(h[i] for h in heads if h[i]) for i in range(len(cells))]
    here = names[mine[0]]
    if not here:
        return ""
    if _TOTAL.search(here):
        return f"This number stands under \u201c{here[:60]}\u201d, not under the {group} group."
    controls = [n for n in names[1:] if _CONTROL.search(n)]
    if group == "treatment" and _CONTROL.search(here) and len(controls) < len([n for n in names[1:] if n]):
        return f"This number stands under \u201c{here[:60]}\u201d, which looks like the control group."
    if group == "control" and controls and not _CONTROL.search(here):
        return f"This number stands under \u201c{here[:60]}\u201d, and the control group is another column."
    return ""


_SMALL = set("the and for with from was were are this that not all per its".split())
_SAME_PLACE = {"usa": "united states", "us": "united states", "uk": "united kingdom"}


def _stems(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    for short, long in _SAME_PLACE.items():
        text = re.sub(rf"\b{short[0]}\.?{short[1]}\.?{short[2:]}\b\.?", f"{short} {long}", text)
    return {w[:4] for w in re.findall(r"[^\W\d_]{2,}", text) if w not in _SMALL}


def same_text(one: str, two: str) -> bool:
    """Two readings of a text say the same when half the words of the shorter one are in the other."""
    yes, no = {"yes", "true", "y"}, {"no", "false", "n"}
    a, b = one.strip().lower(), two.strip().lower()
    if a == b or {a, b} <= yes or {a, b} <= no:
        return True
    if a in yes | no or b in yes | no:
        return False
    x, y = _stems(a), _stems(b)
    figures = [set(re.findall(r"\d+(?:\.\d+)?", t)) for t in (a, b)]
    if figures[0] and figures[1] and not figures[0] & figures[1]:
        return False
    return bool(x and y) and len(x & y) >= 0.5 * min(len(x), len(y)) or bool(figures[0] & figures[1]) and not (x and y)


def _words(value: str, quote: str) -> str:
    said, there = _stems(value), _stems(quote)
    if 0 < len(value.split()) <= 12 and said and not said & there:
        return f"The quote does not mention \u201c{value[:60]}\u201d. Check that it follows from it."
    for figure in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.]*\d)", value):
        if figure not in re.findall(r"\d+(?:\.\d+)?", quote.replace(",", "").replace("\u00b7", ".")):
            return f"{figure} does not appear in the quote."
    return ""


def unit_in(quote: str | None, normalized: str | None) -> tuple[int, str] | None:
    """The unit that the quote writes directly after the number."""
    try:
        places = _places(quote or "", float(normalized or ""))
    except ValueError:
        return None
    units = {u for _, b, _ in places if (u := unit_of((quote or "")[b:]))}
    return units.pop() if len(units) == 1 else None


def check_quotes(
    fields: list[ExtractionField], values: dict[str, ExtractionValueVersion], doc: ParsedDocument | None = None, elsewhere: dict[str, set[tuple[int, str]]] | None = None,
) -> dict[str, list[str]]:
    """What does not fit between each value and its quote, by field id. `elsewhere`: the units that this field has in other papers."""
    found: dict[str, list[str]] = {}
    pairs: dict[str, dict[str, tuple[ExtractionField, float, str]]] = {}
    for f in fields:
        v = values.get(f.field_id)
        quote = unicodedata.normalize("NFKC", v.source_quote or "") if v else ""
        if v is None or not quote.strip() or classify_value_state(v.raw_value) != ValueState.PRESENT:
            continue
        tell: list[str] = []
        if f.data_type in (FieldDataType.STRING, FieldDataType.LIST):
            if not v.is_human_verified:  # a person may well use other words
                tell.append(_words(v.raw_value or "", quote))
        elif f.data_type in (FieldDataType.INTEGER, FieldDataType.FLOAT) and v.normalized_value is not None:
            number = float(v.normalized_value)
            if not (places := _places(quote, number)):
                continue  # told elsewhere: the number is not in the quote
            tell += [_sign(f, number, quote, places), _role(f, quote, places)]
            table = _in_table(doc, v.page_number, quote)
            if _SPREAD.search(f.name) and any(_ERROR.search(t) and not _SPREAD.search(t) for t in (quote, *([table[0]] if table and not _SPREAD.search(quote) else []))):
                tell.append("This looks like a standard error (SE), not an SD. Calculate the SD from it.")
            if table:
                tell.append(_column(f, number, table))
            if here := unit_in(quote, v.normalized_value):
                own = unit_of(f.unit or "")
                others = {u for u in (elsewhere or {}).get(f.field_id, set()) if u[0] == here[0]}
                if own and own[0] == here[0] and own[1] != here[1]:
                    tell.append(f"The quote gives {here[1]}, and this value has to be in {f.unit}.")
                elif not own and others and here not in others:
                    tell.append(f"The quote gives {here[1]}, but another paper gives {sorted(others)[0][1]}. Use one unit for all papers.")
            if group := group_of(f):
                pairs.setdefault(re.sub(r", (?:control|treatment)$", "", f.name), {})[group] = (f, number, quote)
        if tell := [t for t in tell if t]:
            found[f.field_id] = tell
    for both in pairs.values():
        if len(both) == 2 and both["control"][1:] == both["treatment"][1:] and len({m[0] for m in _NUMBER.finditer(both["control"][2]) if m[0]}) > 1 and len(_places(both["control"][2], both["control"][1])) == 1:
            for f, _, _ in both.values():
                found.setdefault(f.field_id, []).append("Both groups got the same number from the same place in the quote.")
    return found


def units_elsewhere(fields: list[ExtractionField], values: dict[tuple[Any, str], ExtractionValueVersion], owner: str) -> dict[str, set[tuple[int, str]]]:
    """The unit each field without one of its own has in the quotes of the other papers."""
    found: dict[str, set[tuple[int, str]]] = {}
    plain = {f.field_id for f in fields if not f.unit and f.data_type in (FieldDataType.INTEGER, FieldDataType.FLOAT)}
    for (who, field_id), v in values.items():
        if field_id in plain and who != owner and (unit := unit_in(v.source_quote, v.normalized_value)):
            found.setdefault(field_id, set()).add(unit)
    return found
