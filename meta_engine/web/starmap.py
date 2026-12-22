"""The papers as a map of stars: who cites whom, who shares authors, words and outcomes, and what may be missing.

Citations come from OpenAlex, which gets the DOIs and PubMed numbers of the papers and nothing else.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

import httpx
from starlette.requests import Request

from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.core.db import Database
from meta_engine.core.models import CanonicalStudy, ScreeningVerdict, utc_now_iso
from meta_engine.core.normalize import normalize_doi, normalize_pmid
from meta_engine.pipeline.extractor import ValueState, classify_value_state
from meta_engine.pipeline.fulltext import list_fulltext_items
from meta_engine.pipeline.screener import derive_screening_state
from meta_engine.web import keywords
from meta_engine.web.common import require_project, surname

_SAVED = "citation_map"
_AT_ONCE = 50
MOST_PAPERS = 2000
MOST_MISSED = 15


def _verdicts(db: Database, pid: str) -> dict[str, str]:
    """The latest decision about each paper: the one from the full text counts more than the one from the abstract."""
    from meta_engine.web.autopilot import _events

    found = {}
    for study_id, events in _events(db, pid).items():
        decision = derive_screening_state([e for e in events if e.source_type.value != "ai_proposal"]).effective_decision
        if decision:
            found[study_id] = "exclude" if decision == ScreeningVerdict.EXCLUDE else "screened"
    for item in list_fulltext_items(db, pid):
        decision = item.state.effective_decision
        if decision:
            found[item.study.study_id] = {"include": "include", "exclude": "exclude"}.get(decision.value, "screened")
    return found


def _person(name: str) -> str:
    """'Haddad, Rami' and 'Haddad R' are the same person here. Two people can share this, so it only draws a line."""
    last = surname(name)
    first = name.replace(last, "", 1).strip(" ,.")
    return f"{last.title()} {first[:1].upper()}".strip()


def _hubs(db: Database, pid: str, studies: list[CanonicalStudy]) -> list[dict[str, Any]]:
    """What several papers share. Each one becomes a small star between them."""
    hubs: dict[tuple[str, str], set[str]] = {}
    words = [(w, re.compile(rf"\b{re.escape(w)}(?:s|es)?\b", re.I)) for w in keywords.get(db, require_project(db, pid))["include"]]
    for s in studies:
        for author in s.authors:
            if author.strip():
                hubs.setdefault(("author", _person(author)), set()).add(s.study_id)
        text = f"{s.title} {s.abstract or ''}"
        for word, pattern in words:
            if pattern.search(text):
                hubs.setdefault(("word", word), set()).add(s.study_id)
        if s.journal:
            hubs.setdefault(("journal", s.journal.strip()), set()).add(s.study_id)
    values = db.map_effective_extraction_values(pid)
    outcomes = {f.field_id: f.name.rpartition(": ")[0] for f in db.list_extraction_fields(pid) if ": " in f.name}
    for item in list_fulltext_items(db, pid):
        for field_id, outcome in outcomes.items():
            v = values.get((item.report.report_id, field_id)) if item.report else None
            if v and classify_value_state(v.raw_value) == ValueState.PRESENT:
                hubs.setdefault(("outcome", outcome), set()).add(item.study.study_id)
    known = {s.study_id for s in studies}
    return [{"kind": k, "name": n, "papers": sorted(p & known)} for (k, n), p in sorted(hubs.items()) if len(p & known) > 1]


def get_map(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    studies, verdicts = db.list_canonical_studies(pid), _verdicts(db, pid)
    events = db.list_audit_events(pid, entity_type=_SAVED)
    saved = events[-1].payload if events else None
    known = {s.study_id for s in studies}
    return {
        "papers": [
            {"id": s.study_id, "title": s.title or "Untitled", "author": s.authors[0] if s.authors else "", "short": surname(s.authors[0]) if s.authors else "", "year": s.year, "verdict": verdicts.get(s.study_id, "open")}
            for s in studies
        ],
        "hubs": _hubs(db, pid, studies),
        "citations": saved and {
            "date": saved["date"], "links": [x for x in saved["links"] if x[0] in known and x[1] in known],
            "missed": [m for m in saved["missed"]], "unknown": saved["unknown"], "new": len(known - set(saved["asked"])),
        },
    }


def find_citations(db: Database, request: Request, body: Any) -> Any:
    """Ask OpenAlex for the reference lists, then keep the links between these papers and what they often cite."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    verdicts = _verdicts(db, pid)
    order = {"include": 0, "screened": 1, "open": 2, "exclude": 3}
    studies = sorted(db.list_canonical_studies(pid), key=lambda s: order[verdicts.get(s.study_id, "open")])[:MOST_PAPERS]
    ids = {"doi": {}, "pmid": {}}  # type: dict[str, dict[str, str]]
    for s in studies:
        if (doi := normalize_doi(s.doi)) and not re.search(r"[|,\s]", doi):
            ids["doi"][doi.lower()] = s.study_id
        elif pmid := normalize_pmid(s.pmid):
            ids["pmid"][pmid] = s.study_id
    work_of: dict[str, str] = {}
    cites: dict[str, list[str]] = {}
    client = OpenAlexClient()

    def works(condition: str, select: str) -> list[dict[str, Any]]:
        return client._get_with_retry(client._params(**{"filter": condition, "per-page": _AT_ONCE, "select": select})).get("results") or []

    try:
        for kind, mine in ids.items():
            keys = list(mine)
            for at in range(0, len(keys), _AT_ONCE):
                for w in works(f"{kind}:{'|'.join(keys[at : at + _AT_ONCE])}", "id,doi,ids,referenced_works"):
                    key = normalize_doi(w.get("doi")) if kind == "doi" else normalize_pmid((w.get("ids") or {}).get("pmid"))
                    study = mine.get((key or "").lower())
                    if study:
                        work_of[w["id"]] = study
                        cites[study] = w.get("referenced_works") or []
        links = sorted({(a, work_of[w]) for a, refs in cites.items() for w in refs if w in work_of and work_of[w] != a})
        base = [s for s in cites if verdicts.get(s) in ("include", "screened")]
        counts = Counter(w for s in base for w in set(cites[s]) if w not in work_of)
        least = 3 if len(base) >= 6 else 2
        often = [(w, n) for w, n in counts.most_common(MOST_MISSED) if n >= least]
        about = {}
        if often:
            about = {w["id"]: w for w in works("ids.openalex:" + "|".join(w.rsplit("/", 1)[-1] for w, _ in often), "id,title,doi,publication_year,type")}
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError("OpenAlex could not be reached, so the citations are not there yet. Check the internet connection and try again.") from exc
    finally:
        client.close()
    missed = [
        {"title": a["title"], "year": a.get("publication_year"), "doi": normalize_doi(a.get("doi")), "review": a.get("type") == "review", "count": n}
        for w, n in often if (a := about.get(w)) and a.get("title")
    ]
    db.append_audit_event(project_id=pid, entity_type=_SAVED, entity_id=pid, action="found", payload={
        "date": utc_now_iso(), "links": links, "missed": missed, "asked": [s.study_id for s in studies], "unknown": len(studies) - len(cites),
    })
    return get_map(db, request, None)
