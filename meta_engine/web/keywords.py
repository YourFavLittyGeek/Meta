"""Words to colour in titles and abstracts: green speaks for including a paper, red against it.

They come from the question and the rules, and the reviewer can change them. They only help
the eye: nothing is included or excluded because of a word.
"""

from __future__ import annotations

import re
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.core.frameworks import fields_of
from meta_engine.core.models import Project
from meta_engine.web.common import require_project

# What a rule names, and how abstracts write it
_KNOWN = {
    r"review": ["systematic review", "literature review", "narrative review", "scoping review", "this review", "we reviewed"], r"meta-?\s?analys": ["meta-analysis"],
    r"editorial": ["editorial"], r"case (?:report|series)|case[- ]stud": ["case report", "case series"], r"letter": ["letter to the editor"],
    r"comment": ["commentary"], r"protocol": ["study protocol", "trial protocol"], r"conference|abstract only": ["conference abstract"],
    r"animal|non-?human|preclinical": ["animal", "mice", "mouse", "rats", "rabbits", "murine"], r"in[ -]vitro|cell (?:line|culture)": ["in vitro", "cell line"],
    r"randomi[sz]ed|\brcts?\b": ["randomised", "randomized", "randomly", "RCT"], r"placebo": ["placebo"], r"cohort": ["cohort"],
    r"cross-?\s?sectional": ["cross-sectional"], r"case-?\s?control": ["case-control"], r"qualitative": ["qualitative", "interviews", "focus group"],
    r"\bchild|p(?:a)?ediatric": ["children", "paediatric", "pediatric", "infants", "adolescents"], r"pregnan": ["pregnant", "pregnancy"],
    r"\badults?\b": ["adults"], r"prevalence|how many|number with": ["prevalence"],
}
_NOTE = "keywords"


def _join_plain(text: str) -> list[str]:
    return [t for t in (" ".join(re.sub(r'["()]', " ", p).split()) for p in re.split(r"[,;]| OR ", text)) if 2 <= len(t) <= 60]


def _from_rules(texts: list[str]) -> list[str]:
    return [word for text in texts for pattern, words in _KNOWN.items() if re.search(pattern, text, re.I) for word in words]


def suggested(project: Project) -> dict[str, list[str]]:
    parts = [getattr(project.pico, f) for f in fields_of(project.pico.framework)]
    include = [t for p in parts for t in _join_plain(p)] + _from_rules([c.description for c in project.criteria.inclusion] + [project.pico.study_design])
    include = list({t.lower(): t for t in include}.values())
    known = {t.lower() for t in include}
    # A rule such as "Not randomised" names what is wanted, so its words stay green
    exclude = [t for t in _from_rules([c.description for c in project.criteria.exclusion if not re.match(r"(?:not|no|non|without)\b", c.description, re.I)]) if t.lower() not in known]
    return {"include": include[:60], "exclude": list(dict.fromkeys(exclude))[:60]}


def get(db: Database, project: Project) -> dict[str, list[str]]:
    """The suggestions, with the reviewer's additions and removals on top, so later changes to the plan still count."""
    words = suggested(project)
    for event in db.list_audit_events(project.project_id, entity_type=_NOTE):
        side, word = event.payload["side"], event.payload["word"]
        for s in ("include", "exclude"):  # a word has one colour
            words[s] = [w for w in words[s] if w.lower() != word.lower()]
        if event.action == "added":
            words[side].append(word)
    return words


def change(db: Database, request: Request, body: Any) -> Any:
    project = require_project(db, request.path_params["pid"])
    side, word, on = body.get("side"), " ".join(str(body.get("word") or "").split())[:60], body.get("on")
    if side not in ("include", "exclude") or not isinstance(on, bool) or len(word) < 2:
        raise ValueError("Type a word of at least two letters.")
    db.append_audit_event(
        project_id=project.project_id, entity_type=_NOTE, entity_id=project.project_id, action="added" if on else "removed", payload={"side": side, "word": word}
    )
    return get(db, project)
