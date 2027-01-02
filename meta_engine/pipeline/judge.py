"""How much each criterion counts, and whether a sentence of an AI stands in the paper.

The reviewer gives each criterion a level. What that means for a suggestion:

                 clearly against                          not mentioned
    must         exclude, if the AI's own opinion agrees  look at it yourself
    important    look at it yourself                      does not matter
    nice         does not matter                          does not matter

There is no sum of points: a study of children must not come in because everything else about it fits.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from meta_engine.core.db import Database
from meta_engine.core.models import Project

MUST, IMPORTANT, NICE = "must", "important", "nice"
LEVELS = (MUST, IMPORTANT, NICE)
LOG = "criteria_weights"
# What a paper often does not say about itself, so that its silence must not hold it back
_SAID_BY_NOBODY = re.compile(r"\benglish\b|\blanguages?\b|\bpublish|\bfull[- ]?text\b|\bpeer[- ]?review|\bsince (19|20)\d\d\b", re.IGNORECASE)


def _tidy(text: str) -> str:
    return " ".join(text.lower().split())


def criteria(project: Project) -> list[dict[str, str]]:
    """Everything that can be weighed. `key` is short, for lists. `mark` is its wording, so that a new rule never gets the level of an old one."""
    return [
        *({"kind": "part", "key": name, "name": name, "text": value, "mark": f"part {_tidy(name)}"} for name, value in project.pico.elements() if value),
        *({"kind": "include", "key": c.code, "name": "Include", "text": c.description, "mark": f"include {_tidy(c.description)}"} for c in project.criteria.inclusion),
        *({"kind": "exclude", "key": c.code, "name": "Exclude", "text": c.description, "mark": f"exclude {_tidy(c.description)}"} for c in project.criteria.exclusion),
    ]


def usual(criterion: dict[str, str]) -> str:
    name = criterion["name"].lower()
    if criterion["kind"] == "part":  # abstracts and papers often leave the outcome out, although it was measured
        return IMPORTANT if name.startswith(("outcome", "compar")) else MUST
    return IMPORTANT if criterion["kind"] == "include" and _SAID_BY_NOBODY.search(criterion["text"]) else MUST


def levels(db: Database, project: Project, until: str | None = None) -> dict[str, str]:
    """The level of each criterion by its key, as it was at that time."""
    chosen: dict[str, str] = {}
    for e in db.list_audit_events(project.project_id, entity_type=LOG):
        if until is None or e.created_at <= until:
            chosen = e.payload["levels"]
    return {c["key"]: chosen.get(c["mark"], usual(c)) for c in criteria(project)}


def usual_levels(project: Project) -> dict[str, str]:
    return {c["key"]: usual(c) for c in criteria(project)}


def changed_at(db: Database, pid: str) -> str:
    events = db.list_audit_events(pid, entity_type=LOG)
    return events[-1].created_at if events else ""


# --- Sentences -----------------------------------------------------------------------------------

_NOT = {"not", "no", "never", "without", "neither", "nor", "none", "excluded", "except"}


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def near_quote(text: str, said: str) -> str | None:
    """The paper's own sentence for a quote that an AI copied with small mistakes, shortened, or joined from two sentences.

    Every number has to be in that sentence, and it must not say "not" where the quote does not.
    """
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])|\n\s*\n", text) if s.strip()]
    first = None
    for piece in re.split(r"\s*(?:\.{3}|…|\[\.\.\.\])\s*", said.strip().strip("\"“”")):
        words = _words(piece)
        if not words:
            continue
        found = []
        for s in sentences:
            there = _words(s)
            if len(words) < 4:  # too short to allow any mistake
                hit = any(there[i : i + len(words)] == words for i in range(len(there))) and len(words) > 1
            else:
                same = [b for b in SequenceMatcher(None, words, there, autojunk=False).get_matching_blocks() if b.size]
                part = there[same[0].b : same[-1].b + same[-1].size] if same else []
                hit = (
                    sum(b.size for b in same) >= 0.85 * len(words) and len(part) <= 1.3 * len(words) + 1
                    and {w for w in words if w.isdigit()} == {w for w in part if w.isdigit()}
                )
            if hit and not (_NOT & set(there)) - set(words):
                found.append(s)
        if len(found) != 1:  # not there, or nobody knows which one is meant
            return None
        first = first or found[0]
    return first
