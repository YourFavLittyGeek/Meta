"""The suggested search: few blocks, each with many names for the same thing, so that it misses as little as possible.

Follows the Cochrane Handbook, chapter 4: search for the population and the intervention, not for the outcome or the
comparison, which abstracts often leave out. The older, narrower search is in `query_builder` and can be switched back on.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from typing import Any

from meta_engine.connectors.mesh import plain
from meta_engine.connectors.query_builder import (
    _contains_boolean_group,
    _escape_single_quoted,
    _split_terms,
)
from meta_engine.core.frameworks import FRAMEWORKS
from meta_engine.core.models import PICO, REGISTERS, SourceDB

Names = dict[str, dict[str, Any] | None]  # by lower-case term, what MeSH says about it
FEW = 2_000  # a part that finds fewer papers than this is searched alone: reading them all is safer than narrowing
ENOUGH = 10_000  # a part that finds fewer papers than this needs no help from words that MeSH does not know
MOST_NAMES = 25  # in one block, for databases that take a long search
_PEOPLE = r"(?:patients?|people|persons?|individuals?|subjects?|participants?|adults?|men|women|males?|females?|survivors?|those|humans?|populations?|cases)"
_BEFORE = re.compile(
    rf"^(?:(?:the|adult|older|elderly|young|human|general|hospitali[sz]ed|healthy|suspected)\s+)*{_PEOPLE}\s+(?:(?:who|that)\s+(?:have|had|are|were)\s+|(?:diagnosed|living|presenting|affected|suffering|treated)\s+(?:with|by|from|for)\s+|with\s+|having\s+|of\s+|on\s+)+"
    r"(?:(?:a|an|the|suspected|confirmed|known)\s+)*", re.IGNORECASE,
)
_ANYONE = re.compile(rf"^(?:(?:the|any|all|adult|older|general|healthy|human)\s+)*{_PEOPLE}$", re.IGNORECASE)
# Groups that change which studies fit, and that abstracts name
_GROUPS: dict[str, tuple[re.Pattern[str], list[str], str]] = {
    "children": (re.compile(r"\b(?:child(?:ren)?|p(?:a)?ediatrics?|infants?|adolescents?|teenagers?|newborns?|neonates?|boys|girls)\b", re.I),
                 ["child", "children", "pediatric", "paediatric", "infant", "adolescent", "neonate", "newborn", "youth"], "Child OR Infant OR Adolescent"),
    "pregnancy": (re.compile(r"\bpregnan(?:t|cy|cies)\b", re.I), ["pregnant", "pregnancy", "pregnancies", "prenatal", "antenatal", "gestational"], "Pregnancy"),
}


def core(term: str) -> tuple[str, list[str]]:
    """ "Children with asthma" -> asthma, and the group children. "Adults" -> nothing: papers rarely say so in the abstract."""
    term = " ".join(term.split())
    found = [name for name, (words, _, _) in _GROUPS.items() if words.search(term)]
    if found and (m := re.match(r"^.*?\b(?:with|who have|having|diagnosed with|affected by|on|treated with)\s+(.+)$", term, re.I)):
        return m[1], found
    if found and all(_ANYONE.match(w) or any(p.fullmatch(w) for p, _, _ in _GROUPS.values()) for w in term.split()):
        return "", found
    if _ANYONE.match(term):
        return "", []
    return _BEFORE.sub("", term), []


def blocks(pico: PICO) -> tuple[list[dict[str, Any]], list[str]]:
    """What is searched, and the parts that are left to screening. Each block: the part, its terms, and a group if it is one."""
    searched = [f for f in FRAMEWORKS[pico.framework]["searched"] if f != "study_design"]
    names = {e["field"]: e["label"] for e in FRAMEWORKS[pico.framework]["elements"]}
    found: list[dict[str, Any]] = []
    left: list[str] = []
    groups: list[str] = []
    for field in searched:
        terms = []
        for raw in _split_terms(getattr(pico, field)):
            term, who = (raw, []) if _contains_boolean_group(raw) or field not in ("population", "condition", "outcome") else core(raw)
            groups += who
            if term and plain(term) not in {plain(t) for t in terms}:
                terms.append(term)
        if not terms:
            continue
        if field == "outcome" and len(found) >= 2:  # the outcome is often only in the full text
            left.append(names.get(field, field))
        else:
            found.append({"part": names.get(field, field), "terms": terms, "group": None})
    for who in dict.fromkeys(groups):
        found.append({"part": who.capitalize(), "terms": [], "group": who})
    return found, left


def terms_of(pico: PICO) -> list[str]:
    """What to look up in MeSH."""
    return list(dict.fromkeys(t for b in blocks(pico)[0] for t in b["terms"] if not _contains_boolean_group(t)))


def _names(terms: list[str], names: Names) -> tuple[list[str], list[str], list[str]]:
    """Every name for these terms without repeats, the headings, and the terms that MeSH does not know."""
    phrases, headings, unknown = [], [], []
    for term in terms:
        entry = names.get(term.lower())
        if entry:
            headings.append(f'"{entry["heading"]}"[{"Supplementary Concept" if entry["supplement"] else "Mesh"}]')
            if entry.get("action"):  # also finds papers that only name the drug
                headings.append(f'"{entry["heading"]}"[Pharmacological Action]')
        if not entry or plain(term) not in {plain(n) for n in entry["names"]}:
            unknown.append(term)
    kept: list[str] = []
    seen: list[str] = []
    everything = [*terms, *(n for t in terms if (e := names.get(t.lower())) for n in e["names"])]
    for name in sorted(everything, key=lambda n: len(plain(n).split())):  # "heart failure" also finds "congestive heart failure"
        p = f" {plain(name)} "
        if p.strip() and not any(s in p for s in seen):
            seen.append(p)
            kept.append(name)
    phrases = sorted(kept, key=lambda n: (n not in terms, everything.index(n)))
    return phrases[:MOST_NAMES], list(dict.fromkeys(headings)), unknown


def _ending(phrase: str) -> str:
    """A PubMed phrase that also finds the plural."""
    phrase = " ".join(phrase.replace('"', " ").replace("\\", " ").replace("*", " ").split())
    last = phrase.split()[-1]
    if len(last) < 5 or not last.isalpha() or last.isupper():
        return f'"{phrase}"' if re.search(r"[^\w]", phrase) else phrase
    root = phrase[:-3] if last.endswith("ies") else phrase[:-1] if last.endswith("y") or (last.endswith("s") and not last.endswith(("ss", "us", "is"))) else phrase
    return f'"{root}*"' if re.search(r"[^\w]", root) else f"{root}*"


def _pubmed(terms: list[str], names: Names) -> list[str]:
    phrases, headings, unknown = _names(terms, names)
    near = []
    for t in unknown:
        words = re.findall(r"[\w'’-]+", t)
        if 2 <= len(words) <= 5:  # the words may stand in another order or have one between them
            near.append(f'"{" ".join(words)}"[tiab:~2]')
    return [*(f"{_ending(p)}[tiab]" for p in phrases), *near, *headings]


def _quoted(phrase: str) -> str:
    phrase = " ".join(phrase.replace('"', " ").replace("\\", " ").split())
    return f'"{phrase}"' if re.search(r"[^\w]", phrase) else phrase


def loose_parts(pico: PICO, names: Names, counts: dict[str, int]) -> list[str]:
    """Parts to leave to screening, because another part alone finds few papers.

    With very few, such as for a new drug, all other parts. Else those of which MeSH knows no word, such as "inflammatory diseases".
    """
    found = [b for b in blocks(pico)[0] if not b["group"]]
    known = [b["part"] for b in found if any(names.get(t.lower()) for t in b["terms"])]
    if few := [p for p in known if 0 < counts.get(p, 0) <= FEW]:
        best = min(few, key=lambda p: counts[p])
        return [b["part"] for b in found if b["part"] != best]
    if not any(0 < counts.get(p, 0) <= ENOUGH for p in known):
        return []
    return [b["part"] for b in found if b["part"] not in known and not any(_contains_boolean_group(t) for t in b["terms"])]


def _symbols(query: str) -> str:
    """AND, OR and NOT as Semantic Scholar writes them. Words in quotes stay as they are."""
    pieces = re.split(r'("[^"]*")', query)
    for at in range(0, len(pieces), 2):
        pieces[at] = re.sub(r"\s+NOT\s+", " -", re.sub(r"\s+AND\s+", " + ", re.sub(r"\s+OR\s+", " | ", pieces[at])))
    return "".join(pieces)


def suggest(pico: PICO, source: SourceDB, names: Names | None = None, skip: Collection[str] = ()) -> dict[str, Any]:
    """The search for one database, its blocks one by one, and the parts it leaves out. `skip`: parts not to search for."""
    names = names or {}
    found, left = blocks(pico)
    if len([b for b in found if b["part"] not in skip]) > 0:
        left = [*(b["part"] for b in found if b["part"] in skip), *left]
        found = [b for b in found if b["part"] not in skip]
    parts = []
    for block in found:
        ready = [t.strip() for t in block["terms"] if _contains_boolean_group(t)]
        terms = [t for t in block["terms"] if not _contains_boolean_group(t)]
        if block["group"]:
            _, terms, heading = _GROUPS[block["group"]]
            phrases = terms
            headings = [f'"{h}"[Mesh]' for h in heading.split(" OR ")]
        else:
            phrases, headings, _ = _names(terms, names)
        if source == SourceDB.PUBMED:
            words = [f"{_ending(t)}[tiab]" for t in dict.fromkeys(terms)] + headings if block["group"] else _pubmed(terms, names)
        elif source == SourceDB.EUROPEPMC:
            words = [f"TITLE_ABS:{_quoted(p)}" for p in phrases]
        elif source == SourceDB.ARXIV:
            words = [f"all:{_quoted(p)}" for p in phrases]
        elif source == SourceDB.EMBASE:
            words = [f"'{_escape_single_quoted(p)}':ti,ab,kw" for p in phrases]
        elif source == SourceDB.CENTRAL:
            words = [f"{_quoted(p)}:ti,ab,kw" for p in phrases]
        elif source in (SourceDB.CINAHL, SourceDB.PSYCINFO):  # EBSCOhost: in the title or the abstract
            words = [f"TI {_quoted(p)} OR AB {_quoted(p)}" for p in phrases]
        else:
            words = [_quoted(p) for p in phrases]
        text = "(" + " OR ".join(dict.fromkeys([*ready, *words])) + ")"
        parts.append({"part": block["part"], "text": text})
    query = " AND ".join(p["text"] for p in parts)
    if source == SourceDB.ICTRP:  # its search has no brackets and looks for synonyms itself
        query = " AND ".join(_quoted(b["terms"][0]) for b in found if b["terms"])
    if source == SourceDB.LILACS and query:  # the BVS portal: tw searches title, abstract and subject
        query = " AND ".join(f"tw:{p['text']}" for p in parts) + ' AND db:("LILACS")'
    if source == SourceDB.SCHOLAR:  # Google Scholar reads at most 256 characters and no nested brackets: a few words for each part
        query = " ".join("(" + " OR ".join(t if _contains_boolean_group(t) else _quoted(t) for t in b["terms"][:3]) + ")" for b in found if b["terms"])
        query = query if len(query) <= 256 else " ".join("(" + _quoted(b["terms"][0]) + ")" for b in found if b["terms"])[:256]
    if source == SourceDB.CROSSREF:  # no brackets and no AND: a few plain words, and the best matches come first
        words = re.sub(r"\b(?:and|or|not)\b|[()\"]", " ", " ".join(plain(t) for b in found for t in b["terms"][:2]), flags=re.I)
        query = " ".join(dict.fromkeys(words.split()))
    if source in REGISTERS:  # without the years of the protocol: a trial is registered long before its paper
        return {"query": query, "blocks": parts, "left_out": left}
    start, end = pico.start_year, pico.end_year
    years = bool(query) and (start is not None or end is not None)
    if source == SourceDB.PUBMED:
        query += f' AND ("{start or 1900}"[dp] : "{end or 3000}"[dp])' if years else ""
    elif source == SourceDB.OPENALEX:
        query += f" AND publication_year:{start or ''}-{end or ''}" if years else ""
    elif source == SourceDB.EUROPEPMC and query:
        query += (f" AND PUB_YEAR:[{start or 1800} TO {end or 2100}]" if years else "") + " NOT SRC:MED"
    elif source == SourceDB.SCOPUS and query:
        query = f"TITLE-ABS-KEY({query})" + (f" AND PUBYEAR > {start - 1}" if start is not None else "") + (f" AND PUBYEAR < {end + 1}" if end is not None else "")
    elif source == SourceDB.WOS and query:
        query = f"TS=({query})" + (f" AND PY=({start or 1900}-{end or 2100})" if years else "")
    elif source == SourceDB.EMBASE:
        query += f" AND [{start or 1900}-{end or 2100}]/py" if years else ""
    elif source in (SourceDB.CINAHL, SourceDB.PSYCINFO):
        query += f" AND DT {start or 1900}-{end or 2100}" if years else ""
    elif source == SourceDB.LILACS:
        query += f" AND year_cluster:[{start or 1900} TO {end or 2100}]" if years else ""
    elif source == SourceDB.DATACITE:
        query += f" AND publicationYear:[{start or 1900} TO {end or 2100}]" if years else ""
    elif source == SourceDB.ARXIV:
        query += f" AND submittedDate:[{start or 1900}01010000 TO {end or 2100}12312359]" if years else ""
    elif source in (SourceDB.SEMANTIC, SourceDB.CROSSREF):
        if source == SourceDB.SEMANTIC:
            query = _symbols(query)
        query += f" year:{start or ''}-{end or ''}" if years else ""
    # CENTRAL and Google Scholar take the years in their own date boxes
    return {"query": query, "blocks": parts, "left_out": left}
