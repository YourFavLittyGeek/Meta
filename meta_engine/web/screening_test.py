"""How many of the right papers does an AI find? It reads abstracts of three published reviews, and is compared with what their authors decided.
Then it checks a few invented full texts, each with one trap.

The AI is asked in exactly the way Murph screens (`screen_abstracts`), in a file of its own beside the projects, which is deleted at the end.
After Stop the file stays, so the test goes on where it was. The papers come from PubMed; `ai/screening_test.json` says which.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from functools import cache
from pathlib import Path
from typing import Any

import httpx
from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.core import network
from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import PICO, CanonicalStudy, Criteria, Criterion, Project, ScreeningStage, utc_now_iso
from meta_engine.core.normalize import strip_code_fences
from meta_engine.pipeline.extractor import build_extraction_backend
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.pipeline.screener import _call_with_retries, build_screening_backend, screen_abstracts
from meta_engine.web import assistant, autopilot, criteria_check, local_ai
from meta_engine.web.common import interval

_SAVED = "screening-test.json"
_DATA = Path(__file__).parents[1] / "ai" / "screening_test.json"
_FULL = Path(__file__).parents[1] / "ai" / "fulltext_test.json"
GEMINI = "gemini"
FEWEST = 0.95  # of the papers must come back from PubMed, or the results of two models would not be about the same thing


@cache
def data() -> dict[str, Any]:
    return dict(json.loads(_DATA.read_text(encoding="utf-8")))


@cache
def full() -> dict[str, Any]:
    return dict(json.loads(_FULL.read_text(encoding="utf-8")))


def total() -> int:
    return sum(len(r["right"]) + len(r["wrong"]) for r in data()["reviews"])


class _State:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.job = autopilot.Job("screening_test")
        self.model, self.error, self.waiting, self.seconds = "", "", False, 0.0


_states: dict[str, _State] = {}


# --- What is kept --------------------------------------------------------------------------------


def _folder(db: Database) -> Path:
    return Path() if db.is_memory else Path(db.db_path).parent


_file = threading.RLock()  # Windows refuses to replace a file while the page reads it, and to read it meanwhile


def _saved(folder: Path) -> dict[str, Any]:
    """The last result of each model, and how far a stopped test came."""
    try:
        with _file:
            found = json.loads((folder / _SAVED).read_text("utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(folder: Path, model: str, **changes: Any) -> None:
    with _file:
        kept = _saved(folder)
        kept[model] = {**kept.get(model, {}), **changes}
        new = folder / f"{_SAVED}.new"
        new.write_text(json.dumps(kept, indent=1, ensure_ascii=False), "utf-8")
        new.replace(folder / _SAVED)  # never half a file


def _rules() -> str:
    """Changes with the instructions for screening and with the papers. Results before and after cannot be compared."""
    used = prompts.prompts_used("screening", "criteria_opinion", "criteria_check", "criteria_tables", "criteria_proof", *(["second_reading", "criteria_second"] if get_settings().screen_twice else []))
    return "|".join([str(data()["version"]), str(full()["version"]), *(p["sha256"] for p in used)])


def _work_file(folder: Path, settings: Settings) -> Path:
    made_by = prompts.made_by(settings, screening=True)
    key = "|".join(str(x) for x in (made_by["provider"], made_by["model"], made_by["model_version"], _rules()))
    return folder / f"screening-test-{hashlib.sha256(key.encode()).hexdigest()[:12]}.db"


def _remove(path: Path) -> None:
    for end in ("", "-wal", "-shm", "-journal"):
        path.with_name(path.name + end).unlink(missing_ok=True)


# --- The test ------------------------------------------------------------------------------------


def _fetch(settings: Settings) -> dict[str, Any]:
    wanted = [p for r in data()["reviews"] for p in (*r["right"], *r["wrong"])]
    try:
        with PubMedClient(settings) as pubmed:
            found = {r.pmid: r for r in pubmed.efetch(wanted, run_id="", project_id="") if (r.abstract or "").strip()}
    except httpx.HTTPError as exc:
        raise ValueError(f"The papers of the test could not be fetched from PubMed. {network.explain(exc, 'eutils.ncbi.nlm.nih.gov')}") from exc
    if len([p for p in wanted if p in found]) < FEWEST * len(wanted):
        raise ValueError("PubMed did not return all papers of the test. Try again later.")
    return found


def _fill(work: Database, settings: Settings) -> None:
    """One project for each review, with its papers in mixed order. Nothing in it says what the authors decided."""
    papers = _fetch(settings)
    with work.transaction():
        for review in data()["reviews"]:
            work.create_project(_project(review["key"], review["name"], review["question"], review))
            for pmid in (*review["right"], *review["wrong"]):
                if not (paper := papers.get(pmid)):
                    continue
                # Papers are read in the order of their id, so this also mixes the right and the wrong ones
                work.upsert_canonical_study(CanonicalStudy(
                    study_id=hashlib.sha256(f"{review['key']}:{pmid}".encode()).hexdigest()[:32], project_id=review["key"], pmid=pmid, title=paper.title, abstract=paper.abstract, year=paper.year,
                ))


def score(work: Database) -> dict[str, Any]:
    """Found: Murph would keep the paper, or ask the reviewer to look at it. Only what it would exclude is lost."""
    reviews, lost = [], []
    for review in data()["reviews"]:
        papers = {s.pmid: s for s in work.list_canonical_studies(review["key"])}
        said = {d.study_id: d for d in work.list_screening_decisions(review["key"], stage=ScreeningStage.ABSTRACT)}

        def answers(pmids: list[str], papers: Any = papers, said: Any = said) -> list[str]:
            given = [said.get(papers[p].study_id) for p in pmids if p in papers]
            return [d.ai_decision.value if d and d.ai_decision else "none" for d in given]

        right, wrong = answers(review["right"]), answers(review["wrong"])
        reviews.append({
            "name": review["name"], "right": len(right), "included": right.count("include"), "unsure": right.count("uncertain"), "excluded": right.count("exclude"),
            "wrong": len(wrong), "set_aside": wrong.count("exclude"), "none": right.count("none") + wrong.count("none"),
        })
        for p in review["right"]:
            if p in papers and (d := said.get(papers[p].study_id)) and d.ai_decision and d.ai_decision.value == "exclude":
                lost.append({"pmid": p, "title": papers[p].title, "review": review["name"], "why": (d.ai_rationale or "").splitlines()[-1:]})
    found, right_all = sum(r["included"] + r["unsure"] for r in reviews), sum(r["right"] for r in reviews)
    return {
        "found": found, "right": right_all, "interval": interval(found, right_all), "set_aside": sum(r["set_aside"] for r in reviews), "wrong": sum(r["wrong"] for r in reviews),
        "unsure": sum(r["unsure"] for r in reviews), "none": sum(r["none"] for r in reviews), "reviews": reviews, "lost": lost,
    }


def _project(key: str, title: str, question: str, review: dict[str, Any]) -> Project:
    rules = {kind: [Criterion(code=f"{letter}{n}", kind=kind, description=text) for n, text in enumerate(review[kind], 1)] for kind, letter in (("include", "I"), ("exclude", "E"))}  # type: ignore[arg-type]
    return Project(project_id=key, title=title, research_question=question, pico=PICO(**review["pico"]), criteria=Criteria(inclusion=rules["include"], exclusion=rules["exclude"]))


def _full_texts(work: Database, backend: Any, settings: Settings, job: Any) -> None:
    """Each invented paper once. What is done stays in the file, so that the test can go on after a stop."""
    review, papers, first = full()["review"], full()["papers"], data()["reviews"][0]["key"]
    done = {e.entity_id for e in work.list_audit_events(first, entity_type="fulltext_test")}

    def ask(prompt: str, schema: Any) -> Any:
        raw = _call_with_retries(backend, prompt, schema, max_retries=2, backoff_seconds=settings.llm_retry_backoff_seconds, sleep_fn=job.wait)
        try:
            return schema.model_validate(json.loads(strip_code_fences(raw)))
        except ValueError as exc:
            raise ValueError("The AI gave an answer that could not be read.") from exc

    for n, p in enumerate(papers):
        job.show("Checking the invented full texts", n, len(papers))
        if p["key"] in done:
            continue
        doc = ParsedDocument(source_path=p["key"], parser_name="test", total_pages=len(p["pages"]), pages=[ParsedPage(page_number=i, markdown=t, tables=p.get("tables", {}).get(str(i), []), figures=p.get("figures", {}).get(str(i), [])) for i, t in enumerate(p["pages"], 1)])
        try:
            found = criteria_check.look(doc, _project("full", review["title"], review["question"], review), ask, twice=settings.screen_twice)
            payload = {"said": criteria_check.suggestion(found)[0], "opinion": (found["opinion"] or {}).get("verdict", "none")}
        except ValueError as exc:
            if not isinstance(exc.__cause__, ValueError):
                raise
            payload = {"said": "none", "opinion": "none"}
        work.append_audit_event(project_id=first, entity_type="fulltext_test", entity_id=p["key"], action="checked", payload=payload)


def full_score(work: Database) -> dict[str, Any]:
    said = {e.entity_id: e.payload for e in work.list_audit_events(data()["reviews"][0]["key"], entity_type="fulltext_test")}
    rows = [{"name": p["name"], "right": p["right"], "said": said.get(p["key"], {}).get("said", "none")} for p in full()["papers"]]
    good, bad = [r for r in rows if r["right"] == "include"], [r for r in rows if r["right"] == "exclude"]
    return {
        "good": len(good), "kept": sum(r["said"] in ("include", "uncertain") for r in good), "included": sum(r["said"] == "include" for r in good),
        "bad": len(bad), "set_aside": sum(r["said"] == "exclude" for r in bad), "wrongly_included": sum(r["said"] == "include" for r in bad), "papers": rows,
    }


def _done(work: Database) -> int:
    return sum(len(work.list_screening_decisions(r["key"], stage=ScreeningStage.ABSTRACT)) for r in data()["reviews"])


def _timed(state: _State, work: Database, backend: Any) -> Any:
    """The same AI, but the reviewer's own work goes first, and the time of each answer is kept."""
    ask = backend.generate_json

    def generate_json(prompt: str, schema: Any) -> str:
        while any(j.running for j in list(autopilot._jobs.values())):
            state.waiting = True
            state.job.wait(1)
        state.waiting = False
        began = time.monotonic()
        answer = ask(prompt, schema)
        took = time.monotonic() - began
        state.seconds += took
        work.append_audit_event(project_id=data()["reviews"][0]["key"], entity_type="screening_test", entity_id="answer", action="timed", payload={"seconds": took})
        return str(answer)

    backend.generate_json = generate_json
    return backend


def _test(state: _State, folder: Path, settings: Settings, consent: bool) -> None:
    path, job, everything = _work_file(folder, settings), state.job, total()
    if (earlier := _saved(folder).get(state.model, {}).get("file")) and earlier != path.name:
        _remove(folder / Path(earlier).name)  # stopped with other instructions or another version of the model
    with Database(path) as work:
        if len(work.list_projects()) < len(data()["reviews"]):
            job.show("Getting the papers from PubMed")
            _fill(work, settings)
        state.seconds = sum(e.payload["seconds"] for e in work.list_audit_events(data()["reviews"][0]["key"], entity_type="screening_test"))
        job.show("Reading the abstracts", _done(work), everything)
        backend = build_screening_backend(settings, cloud_consent_granted=consent)
        try:
            asked = _timed(state, work, job.watch(backend))
            for review in data()["reviews"]:
                before = _done(work)
                screen_abstracts(
                    work, review["key"], backend=asked, settings=settings, cloud_consent_granted=consent, max_retries=4, backoff_seconds=6.0, sleep_fn=job.wait, twice=settings.screen_twice,
                    progress_callback=lambda _b, _t, done, before=before: job.show("Reading the abstracts", before + done, everything),
                )
        finally:
            backend.close()  # type: ignore[attr-defined]
            _save(folder, state.model, so_far=_done(work), file=path.name, rules=_rules())
        backend = build_extraction_backend(settings, cloud_consent_granted=consent)
        try:
            _full_texts(work, _timed(state, work, job.watch(backend)), settings, job)
        finally:
            backend.close()  # type: ignore[attr-defined]
        result = {
            **score(work), "fulltext": full_score(work), "date": utc_now_iso(), "seconds": round(state.seconds), "app": prompts.app_version(), "rules": _rules(),
            "model": prompts.made_by(settings, screening=True)["model"], "model_version": prompts.made_by(settings, screening=True)["model_version"],
        }
    _save(folder, state.model, result=result, so_far=0, file="")
    _remove(path)


def _run(state: _State, folder: Path, settings: Settings, consent: bool) -> None:
    try:
        _test(state, folder, settings, consent)
    except autopilot.Stopped:
        pass
    except ValueError as exc:
        state.error = str(exc)
    except Exception as exc:  # the AI fails in many ways
        state.error = assistant.explain(exc)
    finally:
        state.waiting = False


# --- For the page --------------------------------------------------------------------------------


def results(folder: Path) -> list[dict[str, Any]]:
    """Fewest right papers lost first, then the most work saved."""
    rows = [{"id": k, **v["result"], "old": v["result"]["rules"] != _rules()} for k, v in _saved(folder).items() if v.get("result")]
    return sorted(rows, key=lambda r: (r["old"], -r["found"] / max(r["right"], 1), -r["set_aside"] / max(r["wrong"], 1), r["seconds"]))


def _choose(model: str, consent: bool) -> Settings:
    settings = get_settings()
    if model == GEMINI:
        settings = settings.model_copy(update={"llm_provider": "gemini"})
        if not settings.llm_ready:
            raise ValueError("Add a key for Google Gemini first.")
    else:
        settings = settings.model_copy(update={"llm_provider": "ollama", "ollama_screening_model": model, "ollama_extraction_model": model})
        ready = local_ai._models()
        if ready is None:
            raise ValueError("The local AI is not running. Start it above.")
        if not model or model not in ready:
            raise ValueError("This model is not on this computer. Download it first.")
    if not settings.llm_stays_local and not consent:
        raise ValueError("Agree to send the abstracts of the test to this AI first.")
    return settings


def get(db: Database, request: Request, body: Any) -> Any:
    state, folder, settings = _states.setdefault(str(db.db_path), _State()), _folder(db), get_settings()
    job = state.job
    left = None
    if job.running and job.done and state.seconds:
        left = round(state.seconds / job.done * (job.total - job.done))
    return {
        "running": job.running, "model": state.model, "step": job.step, "done": job.done, "total": job.total, "left": left, "waiting": state.waiting,
        "stopping": job.running and job.stop.is_set(), "error": state.error, "results": results(folder), "started": {k: v["so_far"] for k, v in _saved(folder).items() if v.get("so_far") and v.get("rules") == _rules()},
        "models": [m for m in local_ai._models() or [] if "embed" not in m], "gemini": settings.model_copy(update={"llm_provider": "gemini"}).llm_ready,
        "local": settings.model_copy(update={"llm_provider": "ollama"}).llm_stays_local, "source": data()["source"], "papers": total(), "fulltexts": len(full()["papers"]),
        "reviews": [{"name": r["name"], "cite": r["cite"], "doi": r["doi"], "right": len(r["right"]), "wrong": len(r["wrong"])} for r in data()["reviews"]],
    }


def change(db: Database, request: Request, body: Any) -> Any:
    state = _states.setdefault(str(db.db_path), _State())
    if body.get("action") == "stop":
        state.job.stop.set()
        if state.job.thread:
            state.job.thread.join(3)
    elif body.get("action") == "start":
        model, consent = str(body.get("model") or ""), body.get("consent") is True
        settings = _choose(model, consent)
        with state.lock:
            if state.job.running:
                raise ValueError("A test is already running.")
            state.model, state.error, state.waiting, state.seconds = model, "", False, 0.0
            state.job = autopilot.Job("screening_test", step="Starting")
            state.job.thread = threading.Thread(target=_run, args=(state, _folder(db), settings, consent), daemon=True)
            state.job.thread.start()
    else:
        raise ValueError("Request refused.")
    return get(db, request, None)
