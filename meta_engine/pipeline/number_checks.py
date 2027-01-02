"""Do the numbers that a paper prints fit together? Counts and percentages, intervals and p values, test statistics.

Everything is calculated again from the printed text by fixed rules. A doubt is no proof of a mistake: rounding, missing people, weights,
adjusted or one-sided tests can explain it. So each rule allows for rounding, and stays silent where the text can be read in two ways.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any

from meta_engine.analysis.engine import chi2_sf, norm_sf_two_sided, t_sf_two_sided
from meta_engine.analysis.further import _f_sf
from meta_engine.pipeline.pdf_parser import ParsedDocument

MOST = 20
_N = r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)(?![\d,]*\d|\.\d)"
_PERCENT = r"(\d{1,3}(?:[.\u00b7]\d+)?)\s?%(?!\s*(?:CI|conf|cred|interval))"
_NOUNS = r"(?:\s+[a-z][a-z-]+){0,3}"
_OF = r"\s*(?:/|(?:out\s+)?of(?:\s+(?:the|all|a\s+total\s+of))?)\s*"
_SHARES = (
    re.compile(rf"{_N}{_OF}{_N}{_NOUNS}\s*[(\[]\s*{_PERCENT}", re.I),  # 12 of 100 patients (12%)
    re.compile(rf"{_N}\s*[(\[]\s*{_PERCENT}\s*[)\]]{_OF}{_N}", re.I),  # 12 (12%) of 100
    re.compile(rf"(?<![\d.]){_PERCENT}\s*[(\[]\s*(?:n\s*=\s*)?{_N}{_OF}{_N}\s*[)\],;]", re.I),  # 12% (12/100)
)
_V = r"([-\u2212\u2013]?\s?\d*[.\u00b7]?\d+)"
_RATIO = re.compile(
    r"\b(a?ORs?|a?RRs?|a?HRs?|odds\s+ratios?|risk\s+ratios?|relative\s+risks?|rate\s+ratios?|hazards?\s+ratios?)\b[^\d;]{0,25}?" + _V
    + r"\s*[,;:(\[]*\s*(95)\s?%\s*(?:CI|confidence\s+intervals?)\b\s*[,;:=(\[]*\s*" + _V + r"\s*(?:-|\u2013|\u2014|\u2212|to|,|;)\s*" + _V
    + r"(?:\s*[)\],;]*\s*(?:and\s+)?p(?:[\s-]*value)?\s*([=<>\u2264\u2265])\s*(0?[.\u00b7]\d+))?",
    re.I,
)
_P = r"\s*[,;]\s*p\s*([=<>\u2264\u2265])\s*(0?[.\u00b7]\d+)"
_WHOLE, _TO = r"\(\s*(\d+)\s*\)", r"\s*=\s*" + _V
_TESTS: tuple[tuple[str, re.Pattern[str], Callable[[float, list[int]], float]], ...] = (
    ("t", re.compile(rf"(?<![A-Za-z])t\s*{_WHOLE}{_TO}{_P}"), lambda x, d: t_sf_two_sided(x, d[0])),
    ("F", re.compile(rf"(?<![A-Za-z])F\s*\(\s*(\d+)\s*,\s*(\d+)\s*\){_TO}{_P}"), lambda x, d: _f_sf(x, d[0], d[1])),
    ("chi-square", re.compile(rf"(?:\u03c7|\u03a7|[Cc]hi|X)\s*-?\s*(?:2|\u00b2|squared?)?\s*\(\s*(\d+)\s*(?:,\s*[Nn]\s*=\s*[\d,]+\s*)?\){_TO}{_P}"), lambda x, d: chi2_sf(x, d[0])),
    ("z", re.compile(rf"(?<![A-Za-z])[zZ]{_TO}{_P}"), lambda x, d: norm_sf_two_sided(x)),
)


def _number(text: str) -> float:
    return float(re.sub(r"[\s,]", "", text).replace("\u00b7", ".").replace("\u2212", "-").replace("\u2013", "-"))


def _step(text: str) -> float:
    """One unit of the last printed digit."""
    digits = re.search(r"[.\u00b7](\d+)", text)
    return 10.0 ** -(len(digits[1]) if digits else 0)


def _p_fits(sign: str, printed: str, low: float, high: float) -> bool:
    """Whether the printed p value can come from a true one between low and high. Half of it is a one-sided test."""
    p, half = _number(printed), _step(printed) / 2
    for lo, hi in ((low, high), (low / 2, high / 2)):
        if sign == "=" and lo <= p + half and hi >= p - half or sign in "<\u2264" and lo <= p or sign in ">\u2265" and hi >= p:
            return True
    return False


def _worth(sign: str, printed: str, low: float, high: float) -> bool:
    """A small difference on the same side of 0.05 changes nothing for anybody."""
    p = _number(printed)
    if sign != "=" or (p < 0.05) != (high < 0.05) and (p < 0.05) != (low < 0.05):
        return True
    return bool(p > 2 * high or 2 * p < low)


def _show_p(low: float, high: float) -> str:
    def one(p: float) -> str:
        return "below 0.001" if p < 0.001 else f"{p:.3f}" if p < 0.1 else f"{p:.2f}"

    middle = one((low * high) ** 0.5 if low else high)
    return middle if middle.startswith("below") else f"about {middle}"


def _share(a: str, b: str, percent: str) -> str | None:
    part, whole, said = _number(a), _number(b), _number(percent)
    if not whole or part > whole or said > 100 or re.fullmatch(r"(?:19|20)\d\d", b):
        return None  # more likely two numbers that do not belong together, or a year
    true, room = 100 * part / whole, _step(percent) * 1.001  # also fits when the paper cut the last digit off
    if abs(true - said) <= max(room, 0.3):
        return None
    digits = max(1, len(percent.partition(".")[2] or percent.partition("\u00b7")[2]))
    return f"{a} of {b} is {true:.{digits}f}%, but the paper says {percent}%."


def _ratio(m: re.Match[str]) -> str | None:
    kind, value, _, low, high, sign, p = (" ".join(g.split()) if g else g for g in m.groups())
    est, lo, hi = _number(value), _number(low), _number(high)
    if min(est, lo, hi) <= 0 or lo > hi:
        return None
    if est < lo - _step(low) or est > hi + _step(high):
        return f"The {kind} {value} lies outside its own interval, {low} to {high}."
    if not sign:
        return None
    rooms = [_step(x) / 2 for x in (value, low, high)]
    if est - rooms[0] <= 0 or lo - rooms[1] <= 0 or hi - rooms[2] <= lo + rooms[1]:
        return None
    # An interval that is far from even around its estimate was not made with the usual formula
    if not math.sqrt(max(lo - rooms[1], 1e-9) * (hi - rooms[2])) * 0.94 <= est <= math.sqrt((lo + rooms[1]) * (hi + rooms[2])) * 1.06:
        return None
    found = []
    for e in (est - rooms[0], est + rooms[0]):
        for a, b in ((lo - rooms[1], hi + rooms[2]), (lo + rooms[1], hi - rooms[2])):
            found.append(norm_sf_two_sided(math.log(e) / (math.log(b / a) / 3.919928)))
    weakest = 1.0 if (est - rooms[0] - 1) * (est + rooms[0] - 1) <= 0 else max(found)
    least, most = min(found) / 1.6, min(1.0, weakest * 1.6)  # another test or a small group moves p a little
    if _p_fits(sign, p, least, most) or not _worth(sign, p, least, most):
        return None
    return f"The {kind} {value} (95% CI {low} to {high}) gives p {_show_p(min(found), weakest)}, but the paper says p {sign} {p}."


def _test(name: str, m: re.Match[str], tail: Callable[[float, list[int]], float]) -> str | None:
    *whole, value, sign, p = m.groups()
    degrees = [int(d) for d in whole]
    if any(not 0 < d <= 1_000_000 for d in degrees):
        return None
    x, room = abs(_number(value)), _step(value) / 2
    high, low = tail(max(0.0, x - room), degrees), tail(x + room, degrees)
    if _p_fits(sign, p, low, high) or not _worth(sign, p, low, high) or (name == "z" and _p_fits(sign, p, low / 2, high / 2)):
        return None
    said = f"{name}({', '.join(whole)})" if whole else name
    return f"{said} = {value.strip()} gives p {_show_p(low, high)}, but the paper says p {sign} {p}."


_GROUP = re.compile(r"\(?\b[nN]\s*=\s*(\d{1,3}(?:,\d{3})+|\d+)\)?")
_CELL = re.compile(r"(\d{1,3}(?:,\d{3})+|\d+)\s*\((\d{1,3}(?:[.\u00b7]\d+)?)\s?(%?)\)")

_NO_COUNT = re.compile(r"\b(?:mean|sd|median|age|years|score|scale|index)\b", re.I)  # 54 (10.8) is a mean with its SD there


def _table(table: str) -> list[tuple[str, str]]:
    """Cells such as 20 (40) under a group of n = 45. Missing people make a percentage larger, never smaller, so only a smaller one is a doubt.

    Most other cells of the column have to fit, which shows that the column was read rightly and holds counts with percentages.
    """
    people: list[str | None] = []
    columns: dict[int, list[tuple[bool, str, str, str]]] = {}
    for line in table.split("\n"):
        cells = [c.strip() for c in line.split("|")]
        groups = [_GROUP.search(c) for c in cells]
        if sum(g is not None for g in groups) >= 2:
            people, columns = [g[1] if g else None for g in groups], columns if not people else {}
            continue
        if len(cells) != len(people):
            continue
        for i, cell in enumerate(cells[1:] if not _NO_COUNT.search(cells[0]) else [], 1):
            if (n := people[i]) and (m := _CELL.fullmatch(cell)) and _number(m[1]) <= _number(n):
                true, room = 100 * _number(m[1]) / _number(n), max(_step(m[2]) * 1.001, 1.0)
                fits = abs(true - _number(m[2])) <= room
                said = "" if fits or _number(m[2]) > true or _number(m[2]) < 0.6 * true else f"{m[1]} of {n} is {true:.1f}%, but the table says {m[2]}%."
                columns.setdefault(i, []).append((fits, said, line, cells[0]))
    out = []
    for cells_ in columns.values():
        if sum(c[0] for c in cells_) >= max(3, 0.7 * len(cells_)):
            out += [(f"{name + ': ' if name else ''}{said}", line) for _, said, line, name in cells_ if said]
    # Many of them have one cause, such as another number of people behind the whole table
    return [(f"{out[0][0]} The same table has {len(out) - 1} more like this, so its percentages may be of another number of people.", out[0][1])] if len(out) > 2 else out


def about_quote(found: list[dict[str, Any]], quote: str | None, page: int | None) -> list[str]:
    """The doubts that are about the passage a value was taken from."""
    def plain(text: str) -> str:
        return re.sub(r"[\s|]", "", text)

    mine = plain(quote or "")
    return [x["text"] for x in found if x["page"] == page and len(mine) > 5 and (plain(x["quote"]) in mine or mine in plain(x["quote"]))]


def check_printed_numbers(doc: ParsedDocument) -> list[dict[str, Any]]:
    """Every pair of printed numbers that does not fit, with its passage and page."""
    found: list[dict[str, Any]] = []
    for page in doc.pages:
        text = page.markdown

        def add(m: re.Match[str], said: str | None) -> None:
            quote = " ".join(m[0].split())
            if said and all(x["quote"] != quote for x in found):
                found.append({"text": said, "quote": quote, "page": page.page_number})  # noqa: B023

        for m in _SHARES[0].finditer(text):
            add(m, _share(m[1], m[2], m[3]))
        for m in _SHARES[1].finditer(text):
            add(m, _share(m[1], m[3], m[2]))
        for m in _SHARES[2].finditer(text):
            add(m, _share(m[2], m[3], m[1]))
        for m in _RATIO.finditer(text):
            add(m, _ratio(m))
        for name, pattern, tail in _TESTS:
            for m in pattern.finditer(text):
                add(m, _test(name, m, tail))
        for table in page.tables:
            for said, line in _table(table):
                if all(x["text"] != said for x in found):
                    found.append({"text": said, "quote": " ".join(line.split()), "page": page.page_number})
    return found[:MOST]
