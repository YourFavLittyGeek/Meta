"""One reference as text, in Vancouver or APA style."""

from __future__ import annotations

import re

from meta_engine.export.citations import Citation, is_group, last_first


def _parts(name: str) -> tuple[str, list[str]]:
    """'Smith, John P' and 'Smith JP' give ('Smith', ['J', 'P'])."""
    name = " ".join(name.split()).rstrip(",")
    if is_group(name) or "," not in (turned := last_first(name)):
        return name, []
    last, _, given = turned.partition(",")
    letters = given.replace(".", " ").replace("-", " ").split()
    if len(letters) == 1 and letters[0].isupper() and len(letters[0]) <= 4:
        letters = list(letters[0])
    return last.strip(), [w[0].upper() for w in letters]


def _short(names: list[str]) -> str:
    people = [" ".join(filter(None, (last, "".join(first)))) for last, first in map(_parts, names)]
    return ", ".join(people[:6]) + (", et al" if len(people) > 6 else "")


def _apa_names(names: list[str], *, given_first: bool = False) -> str:
    people = []
    for last, first in map(_parts, names):
        dots = " ".join(f"{x}." for x in first)
        people.append((f"{dots} {last}" if given_first else f"{last}, {dots}") if dots else last)
    if len(people) > 20:
        return ", ".join(people[:19]) + ", … " + people[-1]
    if len(people) < 2:
        return "".join(people)
    return ", ".join(people[:-1]) + (" & " if given_first and len(people) == 2 else ", & ") + people[-1]


def _end(text: str) -> str:
    text = " ".join(text.split())
    return text if not text or text[-1] in ".?!" else text + "."


def _join(*parts: str) -> str:
    return " ".join(p for p in parts if p)


def vancouver(r: Citation) -> str:
    s, d, year = r.study, r.details, str(r.study.year or "")
    who, title, editors = _end(_short(s.authors)), s.title, [e for e in d["editors"].split("; ") if e]
    house = "; ".join(filter(None, (": ".join(filter(None, (d["place"], d["publisher"]))), year)))
    doi = f"doi: {s.doi}" if s.doi else ""
    if d["kind"] in ("chapter", "conference") and s.journal:
        within = "In: " + (f"{_short(editors)}, editor{'s' if len(editors) > 1 else ''}. " if editors else "") + _end(s.journal)
        return _join(who, _end(title), within, _end(house), _end(f"p. {d['pages']}") if d["pages"] else "", doi)
    if d["kind"] in ("", "article") and s.journal:
        where = (f"{d['volume']}" if d["volume"] else "") + (f"({d['number']})" if d["number"] else "")
        numbers = year + (f";{where}" if where else "") + (f":{d['pages']}" if d["pages"] else "")
        return _join(who, _end(title), _end(s.journal), _end(numbers), doi)
    if d["kind"] == "thesis":
        title = f"{title.rstrip('.')} [dissertation]"
    return _join(who, _end(title), _end(house), doi)


def apa(r: Citation) -> str:
    s, d = r.study, r.details
    year, title, editors = f"({s.year or 'n.d.'}).", s.title.rstrip("."), [e for e in d["editors"].split("; ") if e]
    pages = re.sub(r"(?<=\w)-(?=\w)", "–", d["pages"])
    who = _end(_apa_names(s.authors))
    link = f"https://doi.org/{s.doi}" if s.doi else ""
    house = "" if s.authors and d["publisher"] == s.authors[0] else _end(d["publisher"])
    if d["kind"] in ("chapter", "conference") and s.journal:
        book = f"{s.journal.rstrip('.')}" + (f" (pp. {pages})" if pages else "")
        within = f"In {_apa_names(editors, given_first=True)} (Ed{'s' if len(editors) > 1 else ''}.), {book}." if editors else f"In {book}."
        return _join(who, year, _end(title), within, house, link)
    if d["kind"] in ("", "article") and s.journal:
        volume = d["volume"] + (f"({d['number']})" if d["number"] else "")
        return _join(who, year, _end(title), _end(", ".join(filter(None, (s.journal, volume, pages)))), link)
    if d["kind"] == "thesis":
        return _join(who, year, f"{title} [Doctoral dissertation" + (f", {d['publisher']}" if d["publisher"] else "") + "].", link)
    return _join(who, year, _end(title), house, link) if who else _join(_end(title), year, house, link)


STYLES = {"vancouver": vancouver, "apa": apa}
