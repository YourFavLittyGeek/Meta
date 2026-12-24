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


def ama(r: Citation) -> str:
    s, d, year = r.study, r.details, str(r.study.year or "")
    people = [" ".join(filter(None, (last, "".join(first)))) for last, first in map(_parts, s.authors)]
    who = _end(", ".join(people[:3]) + ", et al" if len(people) > 6 else ", ".join(people))
    doi = f"doi:{s.doi}" if s.doi else ""
    if d["kind"] in ("", "article") and s.journal:
        where = d["volume"] + (f"({d['number']})" if d["number"] else "")
        return _join(who, _end(s.title), _end(s.journal), _end(year + (f";{where}" if where else "") + (f":{d['pages']}" if d["pages"] else "")), doi)
    if d["kind"] in ("chapter", "conference") and s.journal:
        editors = [" ".join(filter(None, (last, "".join(first)))) for last, first in map(_parts, [e for e in d["editors"].split("; ") if e])]
        within = "In: " + (f"{', '.join(editors)}, ed{'s' if len(editors) > 1 else ''}. " if editors else "") + _end(s.journal)
        return _join(who, _end(s.title), within, _end("; ".join(filter(None, (d["publisher"], year))) + (f":{d['pages']}" if d["pages"] else "")), doi)
    title = f"{s.title.rstrip('.')} [dissertation]" if d["kind"] == "thesis" else s.title
    return _join(who, _end(title), _end("; ".join(filter(None, (d["publisher"], year)))), doi)


def _and(people: list[str], most: int = 3) -> str:
    if len(people) > most:
        return f"{people[0]} et al."
    return " and ".join(filter(None, (", ".join(people[:-1]), people[-1]))) if people else ""


def harvard(r: Citation) -> str:
    s, d = r.study, r.details
    year, title = f"({s.year or 'no date'})", s.title.rstrip(".")
    who = _and([f"{last}, {''.join(f'{x}.' for x in first)}" if first else last for last, first in map(_parts, s.authors)])
    pages = re.sub(r"(?<=\w)-(?=\w)", "–", d["pages"])
    paged = (f"pp. {pages}" if re.search(r"\D", pages) else f"p. {pages}") if pages else ""
    link = f"Available at: https://doi.org/{s.doi}." if s.doi else ""
    if d["kind"] in ("", "article") and s.journal:
        volume = d["volume"] + (f"({d['number']})" if d["number"] else "")
        return _join(who, year, f"‘{title}’,", _end(", ".join(filter(None, (s.journal, volume, paged)))), link)
    if d["kind"] in ("chapter", "conference") and s.journal:
        return _join(who, year, f"‘{title}’,", f"in {_end(', '.join(filter(None, (s.journal, d['publisher'], paged))))}", link)
    if d["kind"] == "thesis":
        return _join(who, year, _end(title), "Thesis.", _end(d["publisher"]), link)
    return _join(who, year, _end(title), _end(": ".join(filter(None, (d["place"], d["publisher"])))), link)


def in_text(style: str, cites: list[Citation]) -> str:
    """How the papers are cited inside a sentence: (Smith & Doe, 2020; Lee et al., 2019), or numbers."""
    if style not in ("apa", "harvard"):
        return f"[{1 if len(cites) == 1 else f'1-{len(cites)}' if len(cites) > 2 else '1,2'}]"
    seen, some = set(), []
    for c in cites:
        names = [_parts(a)[0] for a in c.study.authors]
        joint = " & " if style == "apa" else " and "
        two = 2 if style == "apa" else 3
        who = f"{names[0]} et al." if len(names) > two else (", ".join(names[:-1]) + joint + names[-1] if len(names) > 1 else names[0] if names else f"“{c.study.title.rstrip('.')}”")
        text = f"{who}, {c.study.year or ('n.d.' if style == 'apa' else 'no date')}"
        if text not in seen:
            seen.add(text)
            some.append(text)
    return f"({'; '.join(sorted(some, key=str.lower) if style == 'apa' else some)})"


STYLES = {"vancouver": vancouver, "apa": apa, "ama": ama, "harvard": harvard}
