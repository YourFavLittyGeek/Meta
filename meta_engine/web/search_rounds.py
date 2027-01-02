"""Improving a search step by step: count what it finds, change it, count again.

One request is one step, so the page can show each step and stop. Nothing is saved as a search: a person chooses which one to run.
Without an AI, or when its answer cannot be used, a fixed rule makes the change.
"""

from __future__ import annotations

import re
from typing import Any

import httpx
from pydantic import BaseModel
from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import translate_raw_query
from meta_engine.core import network
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import SOURCE_NAMES, SourceDB
from meta_engine.web import known
from meta_engine.web.common import require_project

FEW, MANY = 50, 5_000  # between these, a search is usually neither too narrow nor too wide to read through
STEPS = 5
_EVERYWHERE = {"with", "from", "that", "than", "treatment", "therapy", "disease", "effect", "effects"}
_SYNTAX = {
    SourceDB.PUBMED: 'Words have tags: "heart failure"[tiab], exerc*[tiab], "Heart Failure"[Mesh], and ("2015"[dp] : "2024"[dp]) for the years.',
    SourceDB.OPENALEX: 'Words or "exact phrases" with AND, OR, NOT and brackets. No tags. The years stand at the end, as publication_year:2015-2024.',
    SourceDB.EUROPEPMC: 'Words have a field in front: TITLE_ABS:"heart failure". The years are PUB_YEAR:[2015 TO 2024]. Keep NOT SRC:MED when it is there.',
    SourceDB.CTGOV: 'Words or "exact phrases" with AND, OR, NOT and brackets. No tags.',
    SourceDB.SEMANTIC: 'Words or "exact phrases", with + for AND, | for OR, - for NOT, and brackets. The years stand at the end, as year:2015-2024.',
    SourceDB.ARXIV: 'Words have a field in front: all:"heart failure", ti:exercise. AND, OR, ANDNOT and brackets.',
    SourceDB.DATACITE: 'Words or "exact phrases" with AND, OR, NOT and brackets. The years are publicationYear:[2015 TO 2024].',
}


class Step(BaseModel):
    query: str
    why: str = ""


def _count(client: Any, source: SourceDB, query: str, papers: list[dict[str, Any]]) -> tuple[int, int | None]:
    """How many papers it finds, and how many of the papers that the reviewer knows it misses (PubMed and OpenAlex only).

    One client for all questions of a step, because it is the client that keeps to the speed that a database allows.
    """
    missed = None
    if isinstance(client, PubMedClient):
        total = client.esearch(query, retmax=1)[0]
        if papers:
            known._pubmed(client, query, papers)
    elif isinstance(client, OpenAlexClient):
        total = client.search_works(query, max_records=1)[0]
        if papers and total:
            known._openalex(client, query, papers)
    else:
        return int(client.search(query, max_records=1)[0]), None
    if papers:
        missed = sum(p["sources"].get(source.value) == "missed" for p in papers) if total else len(papers)
    return int(total), missed


def _known(db: Database, pid: str) -> list[dict[str, Any]]:
    return [{**known.parse_paper(line), "sources": {}, "because": []} for line in known.saved(db, pid)["text"].splitlines() if line.strip()][: known.MOST]


def _by_rule(client: Any, source: SourceDB, tried: list[dict[str, Any]], topic: str) -> tuple[str, str]:
    """Too few: without one part, but never the one that the review is about. Too many: one part only in the title."""
    last = tried[-1]
    join = " + " if source == SourceDB.SEMANTIC else " AND "
    parts = known.split_parts(last["query"].replace(" + ", " AND ")) if source == SourceDB.SEMANTIC else known.split_parts(last["query"])
    years = [p for p in parts if any(y in p for y in ("[dp]", "PUB_YEAR", "publicationYear", "submittedDate", "publication_year"))]
    words = [p for p in parts if p not in years]
    if last["count"] < FEW and len(words) > 1:
        found = []
        core = {w for w in re.findall(r"\w+", topic.lower()) if len(w) > 3 and w not in _EVERYWHERE}
        for left in words:
            if any(w in left.lower() for w in core):
                continue
            query = join.join(p for p in parts if p != left)
            if query not in {t["query"] for t in tried} and (count := _count(client, source, query, [])[0]) > last["count"]:
                found.append((count, query, left))
        if found:  # the smallest change that gives enough, so that the heart of the question stays
            _, query, left = min((f for f in found if f[0] >= FEW), default=max(found))
            return query, f"Without this part: {left[:160]}. You will see papers that do not fit it, so you sort those out while screening."
    if last["count"] > MANY and source == SourceDB.PUBMED:
        for part in words:
            if "[tiab]" in part:
                only = part.replace("[tiab]", "[ti]")
                return join.join(only if p == part else p for p in parts) or last["query"].replace("[tiab]", "[ti]"), f"These words now have to be in the title: {part[:160]}"
        if "[tiab]" in last["query"]:
            return last["query"].replace("[tiab]", "[ti]"), "The words now have to be in the title."
    return "", ""


def step(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.setup import _CLIENTS

    project = require_project(db, request.path_params["pid"])
    pid, source, settings = project.project_id, SourceDB(body.get("source")), get_settings()
    if source not in _SYNTAX:
        raise ValueError("This database cannot be counted from here.")
    tried = [{"query": str(t.get("query") or ""), "count": int(t.get("count") or 0)} for t in body.get("tried") or []][:STEPS]
    query, why, by = str(body.get("query") or "").strip(), "", ""
    try:
        with _CLIENTS[source](settings=settings) as client:
            if tried:
                if len(tried) >= STEPS:
                    raise ValueError("That is enough steps for one search. Use the best one, or change it yourself.")
                query = ""
                if settings.llm_ready and (settings.llm_stays_local or body.get("consent") is True):
                    query, why = _by_ai(client, source, project, tried, body.get("consent") is True)
                    by = "ai" if query else ""
                    if query:
                        db.append_audit_event(project_id=pid, entity_type="search_rounds", entity_id=pid, action="suggested", payload={
                            "source": source.value, "query": query, "why": why, "made_by": prompts.made_by(settings, "search_rounds")})
                if not query:
                    query, why = _by_rule(client, source, tried, f"{project.pico.intervention or ''} {project.pico.condition or ''}")
                    by = "rule"
                if not query:
                    return {"done": True}
            checked = translate_raw_query(query, source)
            if not checked.translated_query or not checked.is_valid:
                raise ValueError("The search is empty." if not query else f"The search has a mistake: {'; '.join(checked.errors)}")
            papers = _known(db, pid)
            count, missed = _count(client, source, query, papers)
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"{SOURCE_NAMES[source]} refused the search (error {exc.response.status_code}). Check the search, or try again later.") from exc
    except httpx.HTTPError as exc:
        raise ValueError(f"{SOURCE_NAMES[source]} could not be reached. {network.explain(exc)}") from exc
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc
    return {
        "done": False, "query": query, "count": count, "why": why, "by": by, "known": len(papers) if missed is not None else 0, "missed": missed or 0,
        "size": "few" if count < FEW else "many" if count > MANY else "fine",
    }


def _by_ai(client: Any, source: SourceDB, project: Any, tried: list[dict[str, Any]], consent: bool) -> tuple[str, str]:
    from meta_engine.web.autopilot import _ai_call

    last = tried[-1]["count"]
    prompt = prompts.text(
        "search_rounds", wanted="more" if last < FEW else "fewer" if last > MANY else "about as many, but better fitting,", database=SOURCE_NAMES[source], syntax=_SYNTAX[source],
        question=" ".join((project.research_question or project.title).split())[:1500], tried="\n".join(f"{t['count']:,} papers: {t['query'][:3000]}" for t in tried),
    )
    try:
        answer = _ai_call(get_settings(), consent, prompt, Step)
    except ValueError:
        return "", ""
    query = " ".join(answer.query.strip().strip("`").split())
    checked = translate_raw_query(query, source)
    if not query or not checked.is_valid or query in {t["query"] for t in tried} or len(query) > 8000:
        return "", ""
    try:
        found = _count(client, source, query, [])[0]
    except (httpx.HTTPError, RuntimeError):
        return "", ""
    # A change in the wrong direction helps nobody
    if not found or (last < FEW and found <= last) or (last > MANY and found >= last):
        return "", ""
    return query, " ".join(answer.why.split())[:300]
