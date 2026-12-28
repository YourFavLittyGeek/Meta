"""The suggested search of a project: other names from MeSH, how many papers each part finds, and what the reviewer chose.

Looked up once and kept in the audit log, so the suggested search stays the same until someone changes the protocol or looks again.
Searches that were already run keep their exact text.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
from starlette.requests import Request

from meta_engine.connectors.mesh import look_up
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import build_query_translation
from meta_engine.connectors.search_builder import Names, loose_parts, suggest, terms_of
from meta_engine.core import network
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import Project, SourceDB
from meta_engine.web.common import require_project

WORDS, CHOICE = "search_words", "search_choice"


def _saved(db: Database, pid: str) -> tuple[Names, dict[str, int], str]:
    """The names by term, the number of papers by search text, and the day they were looked up."""
    names: Names = {}
    counts: dict[str, int] = {}
    day = ""
    for event in db.list_audit_events(pid, entity_type=WORDS):
        names |= event.payload["names"]
        counts |= event.payload["counts"]
        day = event.payload["date"]
    return names, counts, day


def _choice(db: Database, pid: str) -> dict[str, Any]:
    events = db.list_audit_events(pid, entity_type=CHOICE)
    return events[-1].payload if events else {"narrow": False, "skip": None}


def _skip(project: Project, names: Names, counts: dict[str, int], choice: dict[str, Any]) -> list[str]:
    if choice["skip"] is not None:
        return list(choice["skip"])
    by_part = {b["part"]: counts.get(b["text"], 0) for b in suggest(project.pico, SourceDB.PUBMED, names)["blocks"]}
    return loose_parts(project.pico, names, by_part)


def suggested(db: Database, project: Project, source: SourceDB) -> str:
    choice = _choice(db, project.project_id)
    if choice["narrow"]:
        return build_query_translation(project.pico, source, include_controlled_vocab=False).translated_query
    names, counts, _ = _saved(db, project.project_id)
    return str(suggest(project.pico, source, names, _skip(project, names, counts, choice))["query"])


def view(db: Database, project: Project) -> dict[str, Any]:
    names, counts, day = _saved(db, project.project_id)
    choice = _choice(db, project.project_id)
    skip = _skip(project, names, counts, choice)
    everything = suggest(project.pico, SourceDB.PUBMED, names)
    terms = terms_of(project.pico)
    missing = [t for t in terms if t.lower() not in names]
    query = suggest(project.pico, SourceDB.PUBMED, names, skip)["query"]
    return {
        "narrow": choice["narrow"], "looked_up": day,
        "wanted": bool(missing or (terms and query not in counts)) and not choice["narrow"] and get_settings().is_connector_active("pubmed"),
        "blocks": [{"part": b["part"], "count": counts.get(b["text"]), "used": b["part"] not in skip} for b in everything["blocks"]],
        "total": counts.get(query), "left_out": everything["left_out"],
        "unknown": [t for t in terms if t.lower() in names and names[t.lower()] is None],
    }


def change(db: Database, request: Request, body: Any) -> Any:
    """Look up what is missing, or choose which parts are searched for, or go back to the narrow search of earlier versions."""
    from meta_engine.web.setup import get_search

    project = require_project(db, request.path_params["pid"])
    pid = project.project_id
    choice = _choice(db, pid)
    if "narrow" in body or "skip" in body:
        parts = [b["part"] for b in suggest(project.pico, SourceDB.PUBMED)["blocks"]]
        skip = body.get("skip", choice["skip"])
        if skip is not None and (not isinstance(skip, list) or not set(skip) <= set(parts) or len(set(skip)) >= len(parts) > 0):
            raise ValueError("Search for at least one part of the question.")
        choice = {"narrow": body.get("narrow", choice["narrow"]) is True, "skip": skip}
        db.append_audit_event(project_id=pid, entity_type=CHOICE, entity_id=pid, action="chosen", payload=choice)
    if view(db, project)["wanted"]:
        names, counts, _ = _saved(db, pid)
        new_names: Names = {}
        new_counts: dict[str, int] = {}
        try:
            with PubMedClient(settings=get_settings()) as client:
                for term in terms_of(project.pico):
                    if term.lower() not in names:
                        new_names[term.lower()] = look_up(client, term)
                names |= new_names

                def count(text: str) -> None:
                    if text and text not in counts:
                        counts[text] = new_counts[text] = client.esearch(text, retmax=1)[0]

                for block in suggest(project.pico, SourceDB.PUBMED, names)["blocks"]:
                    count(block["text"])
                count(str(suggest(project.pico, SourceDB.PUBMED, names, _skip(project, names, counts, choice))["query"]))
        except httpx.HTTPStatusError as exc:
            raise ValueError(f"PubMed refused to look up other names (error {exc.response.status_code}). Try again later.") from exc
        except httpx.HTTPError as exc:
            raise ValueError(f"Other names could not be looked up. {network.explain(exc)}") from exc
        finally:
            if new_names or new_counts:  # what was found before a failure is kept
                db.append_audit_event(
                    project_id=pid, entity_type=WORDS, entity_id=pid, action="looked_up",
                    payload={"names": new_names, "counts": new_counts, "date": date.today().isoformat()},
                )
    return get_search(db, request, None)
