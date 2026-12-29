"""The project assistant. It answers and suggests; it never writes anything by itself.

The model returns a reply and a list of suggested actions. Each one is checked here, shown
to the person as a card, and checked again when they approve it. Approved actions run the same
functions as the screens. There is deliberately no action that includes or excludes a
study, verifies a value, or settles a duplicate: those decisions belong to the reviewer.
"""

from __future__ import annotations

import json
import queue
import re
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import StreamingResponse

from meta_engine.ai import abilities
from meta_engine.ai import loader as prompts
from meta_engine.analysis.dataset import OUTCOME_ROLES, create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.web.methods import offered
from meta_engine.connectors.query_builder import translate_raw_query
from meta_engine.core import network
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.frameworks import fields_of
from meta_engine.core.logging_utils import redact_secrets
from meta_engine.core.models import Project, SourceDB
from meta_engine.core.normalize import strip_code_fences
from meta_engine.pipeline.extractor import build_extraction_backend
from meta_engine.pipeline.screener import _call_with_retries, screen_abstracts
from meta_engine.web import analysis, conversations, screen, search_words, setup
from meta_engine.web.common import require_project

MAX_TURNS = 12
MAX_PAPERS = 60
SEARCH_LIMIT = 2000
SCREEN_AT_ONCE = 48
VIEWS = {
    "protocol": "Protocol", "search": "Search", "screen": "Screening", "fulltext": "Full text",
    "extract": "Extraction", "rob": "Risk of bias", "analysis": "Analysis", "prisma": "PRISMA",
}
SOURCES = {"pubmed": "PubMed", "openalex": "OpenAlex", "europepmc": "Europe PMC"}


# Work in the background: what it starts, its name, and what the reviewer should know
PREPARE = {
    "find_pdfs": ("pdfs", "Look for free PDFs", "Asks the services in Plugins for the papers without a PDF."),
    "fill_papers": ("fill", "Fill in the values of all papers", "Reads every paper that nobody has begun with. You still check every value."),
    "draft_bias": ("bias", "Draft the risk of bias", "Reads every paper that nobody has judged. Each answer comes with its sentence. You still judge every study."),
}


class Action(BaseModel):
    """Flat on purpose: small local models and the Gemini schema format handle it best."""

    type: Literal["open", "set_terms", "set_years", "add_rule", "add_outcome", "search", "read_paper", "suggest_screening", "find_pdfs", "fill_papers", "draft_bias", "bring_in", "compare", "run_analysis"]
    view: str | None = None
    element: str | None = None
    terms: list[str] | None = None
    start_year: int | None = None
    end_year: int | None = None
    rule: str | None = None
    text: str | None = None
    outcome: str | None = None
    outcome_type: str | None = None
    source: str | None = None
    query: str | None = None
    paper: int | None = None
    measure: str | None = None
    model: str | None = None


class Reply(BaseModel):
    reply: str
    actions: list[Action] = Field(default_factory=list)


def _elements(project: Project) -> tuple[str, ...]:
    return fields_of(project.pico.framework)


def _facts(db: Database, request: Request, project: Project, info: dict[str, Any], body: Any) -> str:
    """Everything the model is told. The abstract of the open paper is part of it only when the reviewer agreed to that."""
    from meta_engine.analysis.appraisal import list_grades, list_risk_of_bias
    from meta_engine.analysis.engine import list_analysis_history
    from meta_engine.web import advice, appraisal, final_check

    pid = project.project_id
    judged, graded = list_risk_of_bias(db, pid), list_grades(db, pid)  # only judgements that are open to everybody
    numbers = analysis.get_analysis(db, request, None)
    lines = [
        f"Title: {project.title}", f"Question: {project.research_question}",
        *(f"{name}: {getattr(project.pico, name) or 'not set'}" for name in _elements(project)),
        f"Years: {project.pico.start_year or 'any'} to {project.pico.end_year or 'any'}",
        *(f"Include if: {c.description}" for c in project.criteria.inclusion),
        *(f"Exclude if: {c.description}" for c in project.criteria.exclusion),
        *(f"Stage {s['name']}: {s['info']}" for s in info["stages"]),
        *(f"Search in {r.source_db.value}: {r.raw_hit_count} found, query {r.query_string or 'from a file'}" for r in db.list_search_runs(pid)),
        *(f"Outcome to extract: {o['name']} ({o['type']})" for o in numbers["outcomes"]),
        *(f"Saved analysis: {h['outcome']}, {h['studies']} studies, {h['estimate']}" for h in numbers["history"]),
    ]
    latest = {r.config.outcome_name: r for r in list_analysis_history(db, pid)}
    for name, r in list(latest.items())[:8]:
        pooled = r.pooled_fixed if r.config.estimator.value == "FE" else r.pooled_random
        lines.append(
            f"About the latest analysis of {name}: {r.config.effect_measure.value}, {'fixed effect' if r.config.estimator.value == 'FE' else 'random effects'}, I2 {pooled.heterogeneity.i2:.0f}%, "
            f"{appraisal.participants(r) or 'unknown number of'} people, {'with' if r.sensitivity_rob else 'without'} an analysis that leaves out studies at high risk of bias, "
            f"{'with' if r.subgroups else 'without'} subgroups, certainty {graded[r.analysis_id].certainty.lower() if r.analysis_id in graded else 'not rated'}"
        )
    papers = info["papers"]
    known = []
    for group in final_check.get(db, request, None)["groups"]:
        # Before there are papers, what is still open is simply the next step
        found = [i for i in group["items"] if papers or i["must"]][:6]
        known += [i["text"] for i in found]
        lines += [f"CHECK, {'to fix' if i['must'] else 'to think about'}: {i['text']}. {i['why']}" for i in found]
    if body.get("view"):  # the same advice that the reviewer sees on the page
        lines += [f"ADVICE SHOWN, on {VIEWS.get(i['view'], 'Final check')}: {i['text']}. {i['why']}" for i in [a for a in advice.collect(db, request, everything=True) if a["text"] not in known][:12]]
    for n, paper in enumerate(papers[:MAX_PAPERS], 1):
        state = f"{paper['verified']} of {info['field_count']} values verified" if paper["has_pdf"] else "no PDF"
        here = " (open on screen)" if paper["key"] == body.get("item") else ""
        bias = judged.get(appraisal._subject(paper))
        state += f", risk of bias {bias.overall}" if bias else ", risk of bias not judged" if paper["retrieval"] != "not_retrieved" else ", not available"
        lines.append(f"Paper {n}{here}: {paper['title']} ({paper['year'] or 'no year'}), {state}")
    if len(papers) > MAX_PAPERS:
        lines.append(f"and {len(papers) - MAX_PAPERS} more papers")
    lines.append(f"The reviewer is on the page: {(VIEWS | {'auto': 'Automatic mode', 'pdfs': 'Add PDFs', 'map': 'Star map', 'check': 'Final check', 'files': 'Files'}).get(str(body.get('view')), 'unknown')}")
    lines += screen.lines(db, project, body, advice.may_send(db, pid))
    return "\n".join(lines)


def _join(terms: list[str]) -> str:
    seen = dict.fromkeys(" ".join(str(t).replace(",", " ").split()) for t in terms)
    return ", ".join(t for t in seen if t)


def _card(db: Database, project: Project, papers: list[dict[str, Any]], n_fields: int, raw: dict[str, Any]) -> dict[str, Any]:
    """Check one suggestion and describe exactly what approving it does. Raises ValueError if it cannot be done."""
    a = Action.model_validate(raw)
    pico = project.pico
    provider = provider_name()
    if a.type == "open":
        if a.view not in VIEWS:
            raise ValueError("This page does not exist.")
        return {"type": a.type, "view": a.view, "title": f"Open {VIEWS[a.view]}", "detail": "", "button": "Open"}
    if a.type == "set_terms":
        if a.element not in _elements(project):
            raise ValueError("This part of the question does not exist.")
        before, after = getattr(pico, a.element), _join(a.terms or [])
        if not after or after == before:
            raise ValueError("This changes nothing.")
        return {
            "type": a.type, "element": a.element, "terms": after.split(", "), "before": before,
            "title": f"Change {a.element} in the protocol", "detail": f"From: {before or 'not set'}\nTo: {after}", "button": "Save",
        }
    if a.type == "set_years":
        start, end = setup._year(a.start_year, "The first year"), setup._year(a.end_year, "The last year")
        if start and end and start > end:
            raise ValueError("The first year is after the last year.")
        if (start, end) == (pico.start_year, pico.end_year):
            raise ValueError("This changes nothing.")
        return {
            "type": a.type, "start_year": start, "end_year": end, "title": "Change the years in the protocol",
            "detail": f"From: {pico.start_year or 'any year'} to {pico.end_year or 'any year'}\nTo: {start or 'any year'} to {end or 'any year'}", "button": "Save",
        }
    if a.type == "add_rule":
        text = " ".join((a.text or "").split())
        rules = project.criteria.inclusion if a.rule == "include" else project.criteria.exclusion
        if a.rule not in ("include", "exclude") or not text or text.lower() in (c.description.lower() for c in rules):
            raise ValueError("This rule is empty or already there.")
        return {"type": a.type, "rule": a.rule, "text": text, "title": f"Add a rule to the protocol: {a.rule} if", "detail": text, "button": "Save"}
    if a.type == "add_outcome":
        outcome, kind = " ".join((a.outcome or "").split()), next((o for o in OUTCOME_ROLES if o.value == a.outcome_type and offered(o)), None)
        if not outcome or kind is None:
            raise ValueError("The outcome has no name or type.")
        labels = "; ".join(label for label, _ in OUTCOME_ROLES[kind].values())
        return {
            "type": a.type, "outcome": outcome, "outcome_type": kind.value, "title": f"Add the outcome {outcome}",
            "detail": f"Adds to every paper: {labels}", "button": "Add",
        }
    if a.type == "search":
        if a.source not in SOURCES or not get_settings().is_connector_active(a.source):
            raise ValueError("This database cannot be searched from here.")
        source = SourceDB(a.source)
        own = (a.query or "").strip()
        query = own or search_words.suggested(db, project, source)
        checked = translate_raw_query(query, source)
        if not checked.translated_query or not checked.is_valid:
            raise ValueError("The search is empty or has a mistake.")
        return {
            "type": a.type, "source": a.source, "query": checked.translated_query, "from_protocol": not own, "title": f"Search {SOURCES[a.source]}",
            "detail": f"{checked.translated_query}\nSaves up to {SEARCH_LIMIT:,} records.", "button": "Search",
        }
    if a.type == "read_paper":
        if a.paper is None or not 1 <= a.paper <= len(papers):
            raise ValueError("This paper is not in the list.")
        paper = papers[a.paper - 1]
        if not paper["has_pdf"]:
            raise ValueError(f"“{paper['title']}” has no PDF yet. Add it first.")
        if not n_fields:
            raise ValueError("Add an outcome first, so there is something to extract.")
        sends = "" if get_settings().llm_stays_local else f"\nSends the text of this paper to {provider}."
        return {
            "type": a.type, "paper": a.paper, "key": paper["key"], "title": "Propose values from this paper",
            "detail": f"{paper['title']}{sends}\nYou still check every value.", "button": "Read the paper",
        }
    from meta_engine.web import bring  # it imports this module

    if a.type == "bring_in":
        if db.double_screening(project.project_id):
            raise ValueError("Two people decide independently in this project, so decisions cannot be brought in from a file.")
        return {"type": a.type, "title": "Bring in work you did outside DALIL", "detail": "Papers, decisions and data from Excel, EndNote, Zotero or a table you paste. You see everything before it is saved.", "button": "Start"}
    if a.type == "compare":
        if not bring.cells(db, project.project_id):
            raise ValueError("There are no numbers from a file in this project.")
        return {"type": a.type, "view": "compare", "title": "Look for your numbers in the PDFs", "detail": "DALIL shows where each number from your file stands in its paper. You confirm each one.", "button": "Open"}
    if a.type == "run_analysis":
        return _analysis_card(db, project, a)
    if a.type in PREPARE:
        if db.double_screening(project.project_id):
            raise ValueError("Two people work independently in this project, so DALIL prepares nothing that could sway them.")
        from meta_engine.web import autopilot

        what, title, detail = PREPARE[a.type]
        if a.type != "find_pdfs" and not autopilot._preparing(db, project.project_id, what, False)[1]:
            raise ValueError("There is nothing left to prepare.")
        sends = "" if a.type == "find_pdfs" or get_settings().llm_stays_local else f"\nSends the text of these papers to {provider}."
        return {"type": a.type, "what": what, "title": title, "detail": f"{detail}{sends}", "button": "Start"}
    waiting = _unscreened(db, project.project_id)
    if not waiting:
        raise ValueError("No abstracts are waiting for a suggestion.")
    count = min(waiting, SCREEN_AT_ONCE)
    sends = "" if get_settings().llm_stays_local else f"\nSends these titles and abstracts to {provider}."
    return {
        "type": a.type, "title": f"Suggest decisions for {count} abstracts",
        "detail": f"{waiting:,} have no decision or suggestion yet.{sends}\nYou still decide on every record.", "button": "Suggest",
    }


_RUN = re.compile(r"^\s*(?:please\s+|now\s+|can you\s+)*(?:run|calculate|do|start)\s+(?:the\s+|a\s+)?(?:(?:meta-?)?analysis(?:\s+(?:of|for)\s+(.+?))?)(?:\s+(?:now|please))*\s*[.?!]*\s*$", re.I)
_BRING_IN = re.compile(r"^\s*(?:please\s+|i want to\s+|can you\s+|can i\s+)*(?:start (?:the|an) import|import|bring in)\b(?!.*\b(?:from (?:pubmed|openalex|europe pmc))\b)", re.I)


def _order(db: Database, project: Project, text: str) -> tuple[str, list[dict[str, Any]]] | None:
    """A plain order that needs no AI: start the import, or run an analysis."""
    if len(text) < 200 and _BRING_IN.match(text):
        action = Action(type="bring_in")
    elif len(text) < 200 and (m := _RUN.match(text)):
        action = Action(type="run_analysis", outcome=m[1])
    else:
        return None
    try:
        return "Look at this first. Nothing happens before you press the button.", [_card(db, project, [], 0, action.model_dump())]
    except ValueError as exc:
        return str(exc), []


_MEASURE_NAMES = {"RR": "risk ratio", "OR": "odds ratio", "RD": "risk difference", "MD": "mean difference", "SMD": "standardised mean difference", "HEDGES_G": "Hedges' g", "HR": "hazard ratio", "PLOGIT": "proportion", "PFT": "proportion, Freeman-Tukey", "MEAN": "mean", "IR": "rate", "IRR": "rate ratio", "ZCOR": "correlation"}


def _analysis_card(db: Database, project: Project, a: Action) -> dict[str, Any]:
    """The analysis as it would run, with what looks wrong about it. The person starts it."""
    from meta_engine.analysis.appraisal import list_risk_of_bias

    pid, name = project.project_id, " ".join((a.outcome or "").split())
    ready = analysis.extracted_outcomes(db, pid)
    found = next((o for o in ready if o["name"].lower() == name.lower()), ready[0] if len(ready) == 1 else None)
    if not found:
        raise ValueError(f"There is no outcome “{name}” with extracted data." if name else "Say which outcome to calculate.")
    kind = OutcomeType(found["type"])
    if kind == OutcomeType.ACCURACY:
        raise ValueError("Test accuracy is calculated on the Analysis page.")
    names = analysis.MEASURES[kind]
    measure = a.measure if a.measure in names else names[0]
    model = "fixed" if a.model == "fixed" else "random"
    settings = {"outcome": found["name"], "type": kind.value, "measure": measure, "model": model, "fixed_method": "FE", "ci_method": "hksj", "zero_events": "continuity_0.5"}
    look = analysis.check(db, pid, settings)
    if not look["studies"]:
        raise ValueError(f"{found['name']} has no study with all its numbers confirmed.")
    lines = [f"{look['studies']} {'study' if look['studies'] == 1 else 'studies'}, {'fixed effect' if model == 'fixed' else 'random effects'}"]
    if not list_risk_of_bias(db, pid):
        lines.append("Risk of bias is not judged yet, so the result cannot show how it changes without weak studies")
    lines += [f"Check first: {n['text']}" for n in look["numbers"] if n["sure"]] + [f"{t['text']}. {t['why']}" for t in look["settings"]]
    return {
        "type": a.type, "outcome": found["name"], "measure": measure, "model": model, "title": f"Calculate {found['name']}: {_MEASURE_NAMES.get(measure, measure)}",
        "detail": "\n".join(lines), "button": "I checked these numbers. Run it" if any(n["sure"] for n in look["numbers"]) else "Run it",
    }


def _unscreened(db: Database, project_id: str) -> int:
    # Any event, human or AI, takes a record out of the queue used by screen_abstracts
    seen = {e.study_id for e in db.list_screening_events(project_id) if e.stage.value == "abstract"}
    return sum(1 for s in db.list_canonical_studies(project_id) if s.study_id not in seen)


def analysis_type(db: Database, pid: str, outcome: str) -> str:
    return next(o["type"] for o in analysis.extracted_outcomes(db, pid) if o["name"] == outcome)


def provider_name() -> str:
    settings = get_settings()
    return "Google Gemini" if settings.llm_provider == "gemini" else "Ollama"


def explain(exc: Exception) -> str:
    """Turn provider errors, which are long and technical, into what to do next."""
    text = redact_secrets(str(exc))
    low = text.lower()
    if isinstance(exc, httpx.ConnectError):
        return "The local AI is not running. Open Settings to start it." if get_settings().llm_provider == "ollama" else f"The AI service could not be reached. {network.explain(exc, 'generativelanguage.googleapis.com')}"
    if "429" in low or "resource_exhausted" in low:
        return f"The limit of your {provider_name()} plan is reached. Wait a minute and try again. If it stays, the daily limit is used up."
    if "api key not valid" in low or "api_key_invalid" in low or "401" in low or "403" in low:
        return f"{provider_name()} refused the key. Check the key in Settings."
    if isinstance(exc, httpx.TimeoutException):
        return "The AI took too long to answer. Try again, or choose a smaller model in Settings."
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404:
        return "The AI model is not on this computer. Download it in Settings."
    if isinstance(exc, (json.JSONDecodeError, KeyError)):
        return "The AI gave an answer that could not be read. Ask again."
    return text[:400]


def _project_info(db: Database, request: Request) -> dict[str, Any]:
    from meta_engine.web.server import get_project  # the server imports this module

    return get_project(db, request, None)


def build_prompt(elements: tuple[str, ...], facts: str, talk: str) -> str:
    rules = prompts.text("assistant", elements=", ".join(elements), outcome_types=", ".join(o.value for o in OUTCOME_ROLES if offered(o)), screen=SCREEN_AT_ONCE)
    true = abilities.facts(talk.rpartition("REVIEWER: ")[2])
    return f"{rules}\nPROJECT\n{facts}\nEND OF PROJECT\n\nCONVERSATION\n{talk}" + (f"\n\nTRUE ABOUT DALIL: {true}" if true else "")


PLOT = re.compile(r"^\s*(?:please\s+|can you\s+|could you\s+|can i\s+)?(?:show|open|draw|display|view|see|give|make)\b[^?.!]*?\b(forest|funnel)\b", re.IGNORECASE)


def _plot(db: Database, pid: str, question: str) -> tuple[str, list[dict[str, Any]]] | None:
    """"Show me the funnel plot": the plot of a saved analysis, drawn by DALIL. No AI is asked, so nothing is made up."""
    from meta_engine.analysis.engine import list_analysis_history

    found = PLOT.match(question)
    if not found:
        return None
    kind = found.group(1).lower()
    latest = {r.config.outcome_name: r for r in list_analysis_history(db, pid)}
    if not latest:
        card = {"type": "open", "view": "analysis", "title": "Open Analysis", "detail": "", "button": "Open"}
        return f"There is no {kind} plot yet, because no analysis has been run. Run it on the Analysis page, then ask me again.", [card]
    named = [r for name, r in latest.items() if name.lower() in question.lower()]
    result = named[0] if named else list(latest.values())[-1]
    name = result.config.outcome_name
    others = [n for n in latest if n != name]
    reply = f"Here is the {kind} plot of the latest analysis of {name}." + (f" You also have analyses of {', '.join(others)}." if others else "")
    return reply, [{"type": "plot", "analysis": result.analysis_id, "file": f"{kind}.svg", "title": f"{kind.capitalize()} plot: {name}", "detail": "", "button": ""}]


_checked: dict[tuple[str, str], tuple[float, str]] = {}
_refused: dict[str, str] = {}  # what the online AI said the last time, until it answers again


def problem() -> str:
    """Why the chosen AI cannot answer now, or nothing. An address or a key in the settings does not mean that it runs."""
    from meta_engine.web import local_ai

    settings = get_settings()
    if settings.llm_provider != "ollama":
        return _refused.get(str(settings.gemini_api_key), "") if settings.llm_ready else ""
    key, model = (settings.ollama_base_url, settings.ollama_extraction_model), settings.ollama_extraction_model
    if key not in _checked or time.monotonic() - _checked[key][0] > 4:
        ready = local_ai._models()
        said = "The local AI is not running. Open Settings to start it." if ready is None else "" if {model, f"{model}:latest"} & set(ready) else "The AI model is not on this computer. Download it in Settings."
        _checked[key] = (time.monotonic(), said)
    return _checked[key][1]


def check_ai(db: Database, request: Request, body: Any) -> Any:
    return {"ready": get_settings().llm_ready, "problem": problem()}


def _so_far(raw: str) -> str:
    """The reply in an answer that is still being written."""
    found = re.search(r'"reply"\s*:\s*"((?:[^"\\]|\\u[0-9a-fA-F]{4}|\\[^u])*)', raw)
    try:
        return str(json.loads(f'"{found[1]}"', strict=False)) if found else ""
    except json.JSONDecodeError:
        return ""


def live(db: Database, request: Request, body: Any) -> Any:
    """The same as `ask`, but the words arrive while the AI writes them. One line of JSON for each step."""
    said: queue.Queue[dict[str, Any] | None] = queue.Queue()
    path = db.db_path

    def work() -> None:
        try:
            with Database(path) as own:
                said.put({"done": ask(own, request, body, say=lambda text: said.put({"text": text}))})
        except ValueError as exc:
            said.put({"error": str(exc)})
        except Exception as exc:
            said.put({"error": explain(exc)})
        finally:
            said.put(None)

    def steps() -> Iterator[str]:
        while (step := said.get()) is not None:
            yield json.dumps(step) + "\n"

    threading.Thread(target=work, daemon=True).start()
    return StreamingResponse(steps(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


def ask(db: Database, request: Request, body: Any, say: Callable[[str], None] | None = None) -> Any:
    from meta_engine.web import advice

    project = require_project(db, request.path_params["pid"])
    settings = get_settings()
    turns = [
        (str(m.get("role")), str(m.get("text") or "").strip()[:4000])
        for m in (body.get("messages") or [])[-MAX_TURNS:] if isinstance(m, dict)
    ]
    if not turns or turns[-1][0] != "user" or not turns[-1][1]:
        raise ValueError("Type a question first.")
    if known := abilities.answer(turns[-1][1]):  # a fact about DALIL, so no AI is asked
        return {"reply": known, "actions": [], "chat": conversations.keep(db, project.project_id, body.get("chat"), turns[-1][1], known, [], {"provider": "rules"})}
    if shown := _plot(db, project.project_id, turns[-1][1]) or _order(db, project, turns[-1][1]):
        reply, cards = shown
        return {"reply": reply, "actions": cards, "chat": conversations.keep(db, project.project_id, body.get("chat"), turns[-1][1], reply, cards, {"provider": "rules"})}
    agreed = body.get("consent") is True or advice.may_send(db, project.project_id)
    if not settings.llm_stays_local and not agreed:
        raise ValueError(f"Agree to send this to {provider_name()} first.")
    held = screen.undecided(db, project.project_id, body)  # then no sentence may decide for the reviewer
    info = _project_info(db, request)
    names = {"user": "REVIEWER", "assistant": "ASSISTANT", "event": "WHAT HAPPENED"}
    talk = "\n".join(f"{names.get(role, 'WHAT HAPPENED')}: {text}" for role, text in turns)
    prompt = build_prompt(_elements(project), _facts(db, request, project, info, body), talk)
    try:
        backend = build_extraction_backend(settings, cloud_consent_granted=agreed)
        if say:
            before = [""]

            def heard(raw: str) -> None:
                text = _so_far(raw)
                if held:  # only whole sentences, because the end of one can turn it into a verdict
                    text = screen.without_verdict("".join(re.findall(r"[^.!?]*[.!?]+(?=\s)\s*", text)))
                if text and text != before[0]:
                    before[0] = text
                    say(text)

            backend.on_text = heard  # type: ignore[attr-defined]
        try:
            raw = _call_with_retries(backend, prompt, Reply, max_retries=1, backoff_seconds=settings.llm_retry_backoff_seconds)
        finally:
            backend.close()  # type: ignore[attr-defined]
        answer = json.loads(strip_code_fences(raw))
        text = str(answer["reply"]).strip()
        _refused.pop(str(settings.gemini_api_key), None)
    except Exception as exc:  # provider libraries raise many unrelated types
        if "refused the key" in explain(exc):
            _refused[str(settings.gemini_api_key)] = explain(exc)
        raise ValueError(explain(exc) if not isinstance(exc, TypeError) else "The AI gave an answer that could not be read. Ask again.") from exc
    cards, refused = [], []
    suggested = answer.get("actions")
    for item in suggested[:6] if isinstance(suggested, list) else []:
        try:
            card = _card(db, project, info["papers"], info["field_count"], item)
        except ValueError as exc:  # includes pydantic's errors, which are of no use to the reader
            if type(exc) is ValueError:
                refused.append(str(exc))
            continue
        if card not in cards:
            cards.append(card)
    if refused and not cards:
        text = f"{text}\n\nThe suggestion could not be used: {' '.join(dict.fromkeys(refused))}"
    text = (screen.without_verdict(text) if held else text) or "I have no answer to that."
    return {"reply": text, "actions": cards, "chat": conversations.keep(db, project.project_id, body.get("chat"), turns[-1][1], text, cards, prompts.made_by(settings, "assistant"))}


def apply(db: Database, request: Request, body: Any) -> Any:
    """Run one approved suggestion, after checking it again against the project as it is now."""
    project = require_project(db, request.path_params["pid"])
    action = body.get("action")
    if not isinstance(action, dict) or action.get("type") in ("open", "read_paper", "compare", *PREPARE):
        raise ValueError("This suggestion cannot be used.")
    if action.get("type") == "set_terms" and action.get("before") != getattr(project.pico, str(action.get("element")), None):
        raise ValueError("The protocol has changed since this was suggested. Ask again.")
    try:
        card = _card(db, project, [], 0, action)
    except ValueError as exc:
        raise (exc if type(exc) is ValueError else ValueError("This suggestion cannot be used.")) from exc
    kind = card["type"]
    if kind == "search" and action.get("from_protocol") and card["query"] != search_words.suggested(db, project, SourceDB(card["source"])):
        raise ValueError("The protocol has changed since this was suggested. Ask again.")
    if kind in ("set_terms", "set_years", "add_rule"):
        protocol = setup.get_protocol(db, request, None)
        if kind == "set_terms":
            protocol["elements"][card["element"]] = ", ".join(card["terms"])
        elif kind == "set_years":
            protocol |= {"start_year": card["start_year"], "end_year": card["end_year"]}
        else:
            protocol["inclusion" if card["rule"] == "include" else "exclusion"].append({"text": card["text"]})
        what = card["title"].removesuffix(" in the protocol") if kind != "add_rule" else f"Add {card['rule']} rule: {card['text']}"
        saved = setup.save_protocol(db, request, protocol | {"note": f"{what} (suggested by the assistant, approved by the reviewer)"})
        project = require_project(db, project.project_id)
        # Lets search cards that are still waiting show the search as it is now
        searches = {s: search_words.suggested(db, project, SourceDB(s)) for s in SOURCES}
        return {"message": f"Saved as protocol version {saved['versions'][0]['number']}.", "searches": searches}
    if kind == "bring_in":
        from meta_engine.web import bring

        return {"message": "The import is open.", "import": bring.start(db, request, {"pid": project.project_id})["id"]}
    if kind == "run_analysis":
        done = analysis.run_analysis(db, request, {
            "outcome": card["outcome"], "type": analysis_type(db, project.project_id, card["outcome"]), "measure": card["measure"], "model": card["model"], "fixed_method": "FE", "ci_method": "hksj", "zero_events": "continuity_0.5",
        })
        return {"message": f"The analysis of {card['outcome']} is saved.", "analysis": done["id"]}
    if kind == "add_outcome":
        create_outcome_fields(db, project.project_id, card["outcome"], OutcomeType(card["outcome_type"]))
        return {"message": f"{card['outcome']} was added to every paper."}
    if kind == "search":
        run = setup.run_search(db, request, {"source": card["source"], "query": card["query"], "limit": SEARCH_LIMIT})["runs"][0]
        return {"message": f"{SOURCES[card['source']]}: {run['found']:,} found, {run['saved']:,} saved."}
    settings = get_settings()
    if not settings.llm_stays_local and body.get("consent") is not True:
        raise ValueError(f"Agree to send the abstracts to {provider_name()} first.")
    try:
        done = screen_abstracts(db, project.project_id, settings=settings, limit=SCREEN_AT_ONCE, cloud_consent_granted=body.get("consent") is True)
    except Exception as exc:
        raise ValueError(explain(exc)) from exc
    left = f" {len(done.unresolved_ids)} got no usable answer." if done.unresolved_ids else ""
    return {"message": f"{done.newly_screened} suggestions are ready on the screening page.{left}"}
