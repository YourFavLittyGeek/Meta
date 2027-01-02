"""The example library: four made-up neurology reviews to look around in, or to show to others.

It is a database of its own in a folder of its own. While it is shown, the user's projects are out of sight and nothing
can change them. Every paper is in the "Example Journal of Neurology", and the end of its PDF says that it is made up. It needs no internet and no AI.
"""

from __future__ import annotations

import gc
import json
import random
import re
import shutil
import textwrap
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

from starlette.requests import Request

from meta_engine.analysis.appraisal import TOOLS, Grade, Rating, RiskOfBias, save_grade, save_risk_of_bias, suggest_overall
from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.connectors.open_access import Link
from meta_engine.core.db import Database
from meta_engine.core.models import (
    PICO, ExtractionRun, RawRecord, RetrievalStatus, Reviewer, ReviewerRole, ScreeningEvent, ScreeningEventSource, ScreeningStage, ScreeningVerdict,
    SearchMethod, SearchRun, SearchRunStatus, SourceDB, new_id, utc_now_iso,
)
from meta_engine.core.services import create_project_with_protocol
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.extractor import record_human_verification
from meta_engine.pipeline.fulltext import add_study_pdf, decide, record_retrieval
from meta_engine.web import analysis, autopilot, conversations, direction, libraries, planner, practice, setup
from meta_engine.web.example_texts import FAMILIES, PLACES, PROJECTS

FOLDER, STATE = "example", "shown.json"
JOURNAL = "Example Journal of Neurology"
DOI = "10.5555/dalil-example-"  # 10.5555 is kept for examples, so no real paper has such a number
INCLUDE, EXCLUDE, UNSURE = ScreeningVerdict.INCLUDE, ScreeningVerdict.EXCLUDE, ScreeningVerdict.UNCERTAIN
WITHOUT_PDF, LEFT_OUT = 2, 4  # of the papers that pass screening: those nobody could get, and those excluded at full text
_building = threading.Lock()


# --- Which library is shown -----------------------------------------------------------------------


def _state(main: str) -> dict[str, Any]:
    try:
        found = json.loads((Path(main).resolve().parent / FOLDER / STATE).read_text("utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _database(main: str, state: dict[str, Any]) -> Path | None:
    path = Path(main).resolve().parent / FOLDER / str(state.get("name")) / "meta_engine.db"
    return path if path.is_file() else None


def shown(main: str) -> str:
    """The database that every page works with: the user's own, or the example while it is switched on."""
    state = _state(main)
    path = _database(main, state) if state.get("on") is True else None
    return str(path) if path else main


def is_example(db: Database) -> bool:
    return not db.is_memory and db.db_path.resolve().parent.parent.name == FOLDER and (db.db_path.resolve().parent.parent / STATE).is_file()


def _drop_old(folder: Path, keep: str) -> None:
    """Windows does not delete a file that is still open for a moment, so this tries again, also for what stayed the last time."""
    for _ in range(20):
        left = [d for d in folder.glob("library-*") if d.is_dir() and d.name != keep and re.fullmatch(r"library-[0-9a-f]{8}", d.name)]
        if not left:
            return
        gc.collect()  # closes databases that nobody uses any more
        for d in left:
            shutil.rmtree(d, ignore_errors=True)
        if any(d.exists() for d in left):
            threading.Event().wait(0.1)


def change(open_now: Database, main: str, body: Any) -> dict[str, Any]:
    """Show the example library, go back to the user's own projects, or start the example again.

    The request has the library open that is shown until now. It has to be closed before Windows lets it be deleted."""
    if type(body.get("on")) is not bool:
        raise ValueError("Request refused.")
    folder = Path(main).resolve().parent / FOLDER
    with _building:
        state = _state(main)
        old = str(state.get("name") or "")
        if body["on"] and (_database(main, state) is None or body.get("again") is True):
            state["name"] = f"library-{uuid.uuid4().hex[:8]}"
            (folder / state["name"]).mkdir(parents=True)
            try:
                with Database(folder / state["name"] / "meta_engine.db") as db:
                    build(db)
            except BaseException:
                shutil.rmtree(folder / state["name"], ignore_errors=True)
                raise
        folder.mkdir(parents=True, exist_ok=True)
        fresh = folder / f"{STATE}.tmp"
        fresh.write_text(json.dumps(state | {"on": body["on"]}), "utf-8")
        fresh.replace(folder / STATE)
        if old.startswith("library-") and old != state["name"] and "/" not in old and "\\" not in old:
            for (path, _), job in list(autopilot._jobs.items()):
                if Path(path).parent == folder / old:
                    job.stop.set()
            open_now.close()
            _drop_old(folder, str(state["name"]))
    return {"on": body["on"]}


class Finder:
    """Stands in for the services that know free PDFs. The made-up papers are on none of them, so they come from the example's own folder."""

    asked = ("the example library",)

    def __init__(self, db: Database) -> None:
        self.folder, self.found = db.db_path.resolve().parent / "free", None

    def pdfs(self, doi: str | None, pmid: str | None) -> Iterator[bytes]:
        time.sleep(0.5)  # slow enough to see it work
        path = self.folder / f"{(doi or '').rpartition('/')[2]}.pdf"
        if doi and doi.startswith(DOI) and path.is_file():
            self.found = Link("", "the example library")
            yield path.read_bytes()

    def close(self) -> None:
        pass


# --- Made-up PDFs ---------------------------------------------------------------------------------


def _pdf(pages: list[list[tuple[str, int, bool]]]) -> bytes:
    """Lines of text with their size, on A4 pages. Two built-in fonts are enough, so no library is needed."""
    objects: list[bytes] = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman /Encoding /WinAnsiEncoding >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for number, lines in enumerate(pages, 1):
        y, ops = 770, ["BT"]
        for text, size, bold in lines:
            y -= round(size * 1.45)
            safe = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
            ops.append(f"/{'B' if bold else 'R'} {size} Tf 1 0 0 1 62 {y} Tm ({safe}) Tj")
        ops += [f"/R 9 Tf 1 0 0 1 295 40 Tm ({number}) Tj", "ET"]
        stream = "\n".join(ops).encode("cp1252", "replace")
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /R 3 0 R /B 4 0 R >> >> /Contents %d 0 R >>" % len(objects))
        kids.append(len(objects))
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), " ".join(f"{k} 0 R" for k in kids).encode())
    out, places = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % p for p in places)
    return bytes(out + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, start))


def _paragraph(text: str) -> list[tuple[str, int, bool]]:
    return [(line, 11, False) for line in textwrap.wrap(text, 88)] + [("", 7, False)]


def _heading(text: str) -> list[tuple[str, int, bool]]:
    return [(text, 13, True), ("", 4, False)]


def _paper(p: dict[str, Any]) -> bytes:
    title = [(line, 18, True) for line in textwrap.wrap(p["title"], 50)]
    first = [*title, ("", 6, False), (", ".join(p["authors"]), 11, False), (f"{JOURNAL}, {p['year']}", 10, False), ("", 12, False), *_heading("Abstract"), *_paragraph(p["abstract"]),
             *_heading("Introduction"), *_paragraph(f"{p['known']}. Few studies have looked at this over a longer time, and their results differ. We wanted to know whether the first results hold in everyday care.")]
    second = [*_heading("Methods"), *_paragraph(f"{p['place']} We measured {p['measured']}. The people who measured did not know who was in which group."),
              *_paragraph(p["followed"]), *_heading("Results"), *_paragraph(p["result"]), *_paragraph("The groups were alike at the start in age, sex and how long they had been ill.")]
    third = [*_heading("Discussion"), *_paragraph(f"In this study, {p['found']}. The study was small, and people came from a few hospitals only."),
             *_paragraph("Larger studies with a longer follow-up are needed before care is changed."), *_heading("Funding"), *_paragraph("There was no funding, because this paper was made up for the example library of Murph.")]
    return _pdf([first, second, third])


# --- Made-up projects -----------------------------------------------------------------------------


def _ask(pid: str = "") -> Request:
    return SimpleNamespace(path_params={"pid": pid}, query_params={})  # type: ignore[return-value]


def _event(db: Database, pid: str, kind: str, entity: str, action: str, payload: dict[str, Any], when: datetime) -> None:
    """An event with a date of its own, so that the conversations are not all from today."""
    db.conn.execute(
        "INSERT INTO audit_events (project_id, entity_type, entity_id, action, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (pid, kind, entity, action, json.dumps(payload, ensure_ascii=False), when.isoformat()),
    )


def _results(about: dict[str, Any], row: tuple[Any, ...]) -> tuple[str, dict[str, str]]:
    """What the paper says about the outcome, and the values in it."""
    if about["outcome"][1] == "binary":
        a, n, b, m = row
        return (f"{about['event']} in {a} of {n} people with {about['treatment']} and in {b} of {m} people with {about['control']}.",
                {"Events, treatment": str(a), "Total, treatment": str(n), "Events, control": str(b), "Total, control": str(m)})
    a, sd, n, b, se, m = row
    return (f"The mean {about['outcome'][0].lower()} was {a} (SD {sd}) in {n} people with {about['treatment']} and {b} (SD {se}) in {m} people with {about['control']}.",
            {"Mean, treatment": a, "SD, treatment": sd, "N, treatment": str(n), "Mean, control": b, "SD, control": se, "N, control": str(m)})


def _papers(about: dict[str, Any], number: int, dice: random.Random) -> list[dict[str, Any]]:
    papers = []
    ways = ("a randomised trial", "a cohort study", "a survey", "a pilot study", "a registry study", "a case series")
    trials = len(about["numbers"])
    for k, (name, known, measured, found, titles) in enumerate(about["topics"]):
        # The first topic is the question of the review. Its first papers are the trials that end up in it.
        for n in range(len(titles) * 3 + (2 if k == 0 else dice.randint(-5, 2))):
            main = k == 0 and n < trials
            place, people = PLACES[(n * 5 + k * 3 + number * 7) % len(PLACES)], dice.randint(38, 640)
            # A few abstracts do not say how the study was done, so these papers are read in full
            vague = k == 0 and trials <= n < trials + WITHOUT_PDF + LEFT_OUT
            way = ways[0] if main else "a study" if vague else ways[1 + (n + k) % 5]
            title = titles[n % len(titles)]
            end = "?" if title.endswith("?") else ""
            title = f"{title}{'' if end else ':'} {way[0].upper() + way[1:] if end else way} from {place}" if n < len(titles) else f"What {people} people in {place} taught us about {name if name.isupper() or name.startswith('CAA') else name.lower()} after {(6, 12, 18, 24, 36)[(n + k) % 5]} months" if n >= 2 * len(titles) else f"{name} in {place}, {dice.choice(('ten hospitals', 'one region', 'two clinics', 'older adults', 'rural care', 'daily practice'))}: {titles[(n * 3) % len(titles)].rstrip('?').lower()}"
            result, values = _results(about, about["numbers"][n]) if main else (f"In {people} people, {found}.", {})
            months = (6, 12, 18, 24, 36)[(n + k) % 5]
            papers.append({
                "title": title, "topic": k, "main": main, "take": main or vague, "year": min(2026, 2009 + int(17 * dice.random() ** 0.6)), "known": known, "measured": measured, "found": found, "values": values, "result": result, "country": place, "months": months,
                "place": f"The study took place in {place}.", "followed": f"People were followed for {months} months.",
                "authors": [f"{dice.choice(FAMILIES)} {dice.choice('ABCDEFGHJKLMNPRST')}" for _ in range(dice.randint(3, 6))],
                "abstract": f"{known}. This is {way} from {place}. We measured {measured}. {result} We conclude that {found}.",
            })
    if len({p["title"] for p in papers}) != len(papers):
        papers = list({p["title"]: p for p in papers}.values())
    for n, p in enumerate(papers):
        p["doi"] = f"{DOI}{number}{n:03d}"
    return papers


def _plan(about: dict[str, Any]) -> dict[str, Any]:
    return planner._clean({
        "goal": "review", "framework": "pico", "design": None, "elements": about["elements"], "start_year": 2009, "end_year": 2026,
        "inclusion": [{"text": t} for t in about["include"]], "exclusion": [{"text": t} for t in about["exclude"]],
        "outcomes": [{"name": about["outcome"][0], "type": about["outcome"][1]}],
        "variables": [
            {"name": "Country", "type": "text", "description": "Where the study took place"},
            {"name": "Follow-up", "type": "whole number", "description": "How long people were followed", "unit": "months"},
        ],
    })


def _start(db: Database, about: dict[str, Any], when: datetime) -> tuple[str, str]:
    """The conversation that planned the review, and the protocol it ended in."""
    plan = _plan(about)
    pico = setup._question({"framework": plan["framework"], "elements": plan["elements"], "start_year": plan["start_year"], "end_year": plan["end_year"]}, PICO())
    project, _ = create_project_with_protocol(
        db, title=about["title"], research_question="".join(p["text"] for p in planner.sentence(plan)), pico=pico, criteria=setup._criteria(plan, set()), amendment_note="Plan confirmed",
    )
    pid = project.project_id
    (first, one), (second, two) = about["question"], about["against"]
    for n, (action, payload) in enumerate((
        ("said", {"text": about["ask"]}),
        ("replied", {"text": f"A clear question. {first}"}), ("said", {"text": one}),
        ("replied", {"text": second}), ("said", {"text": two}),
        ("replied", {"text": "Here is the plan. Click anything to change it, or just tell me.", "plan": plan}), ("confirmed", {}),
    )):
        _event(db, pid, planner.LOG, pid, action, payload, when + timedelta(minutes=n))
    create_outcome_fields(db, pid, about["outcome"][0], OutcomeType(about["outcome"][1]))
    autopilot.add_variables(db, pid, plan["variables"])
    reviewer = db.create_reviewer(Reviewer(project_id=pid, display_name="Example reviewer", role=ReviewerRole.REVIEWER_A))
    return pid, reviewer.reviewer_id


def _find(db: Database, pid: str, about: dict[str, Any], papers: list[dict[str, Any]], when: datetime) -> dict[str, str]:
    """Three searches that partly find the same papers. Returns the study of each DOI."""
    words = " AND ".join(f'"{about["elements"][k]}"' for k in ("population", "intervention"))
    raws = []
    for source, chosen in ((SourceDB.PUBMED, papers[::2] + papers[1::4]), (SourceDB.EUROPEPMC, papers[3::4]), (SourceDB.OPENALEX, papers[::9])):
        run = db.create_search_run(SearchRun(
            project_id=pid, source_db=source, method=SearchMethod.API, query_string=words, raw_hit_count=len(chosen), retrieved_count=len(chosen), imported_count=len(chosen),
            status=SearchRunStatus.COMPLETE, executed_at=when.isoformat(), started_at=when.isoformat(), completed_at=when.isoformat(),
        ))
        raws += [RawRecord(
            run_id=run.run_id, project_id=pid, source_db=source, doi=p["doi"], title=p["title"], abstract=p["abstract"], authors=p["authors"], year=p["year"], journal=JOURNAL,
        ) for p in chosen]
    db.insert_raw_records(raws)
    deduplicate_project(db, pid, auto_merge_fuzzy=False)
    return {s.doi: s.study_id for s in db.list_canonical_studies(pid) if s.doi}


def _screen(db: Database, pid: str, reviewer: str, about: dict[str, Any], papers: list[dict[str, Any]], studies: dict[str, str], decided: int) -> None:
    """The AI has suggested something for every paper. The reviewer has decided about the first `decided` ones."""
    codes = {c.description: c.code for c in db.get_project(pid).criteria.exclusion}  # type: ignore[union-attr]
    for n, p in enumerate(papers):
        code = None if p["take"] else codes[about["exclude"][1 if p["topic"] else 2]]
        verdict = INCLUDE if p["take"] else EXCLUDE
        suggested, why = (
            (INCLUDE, "It fits the question and the type of study.") if p["main"]
            else (UNSURE, "The topic fits, but the abstract does not say whether people were randomised.") if p["take"]
            else (EXCLUDE, "It studies something else." if p["topic"] else "The topic fits, but this is not a randomised trial.")
        )
        db.append_screening_event(ScreeningEvent(
            project_id=pid, study_id=studies[p["doi"]], stage=ScreeningStage.ABSTRACT, source_type=ScreeningEventSource.AI_PROPOSAL, decision=suggested, rule_code=code,
            evidence_quote=f"We measured {p['measured']}." if p["topic"] else p["result"] if p["main"] else f"This is {p['abstract'].partition('This is ')[2].partition('. ')[0]}.",
            rationale=why,
        ))
        if n < decided:
            decide(db, pid, reviewer, ScreeningStage.ABSTRACT, verdict, studies[p["doi"]], rule_code=code, rationale="Confirmed Murph's suggestion")


def _read(db: Database, pid: str, reviewer: str, about: dict[str, Any], paper: dict[str, Any], report: str, checked: bool) -> None:
    """The values of one paper, each with the sentence it comes from."""
    fields = {f.name: f.field_id for f in db.list_extraction_fields(pid)}
    values = {f"{about['outcome'][0]}: {k}": (v, paper["result"]) for k, v in paper["values"].items()} | {"Country": (paper["country"], paper["place"]), "Follow-up": (str(paper["months"]), paper["followed"])}
    run = db.create_extraction_run(ExtractionRun(project_id=pid, report_id=report, provider="example", model_name="made up", parser_name="example", completed_at=utc_now_iso()))
    for name, (value, quote) in values.items():
        db.append_extraction_value_version(
            project_id=pid, field_id=fields[name], report_id=report, extraction_run_id=run.extraction_run_id, raw_value=value, normalized_value=value, source_quote=quote, page_number=2, confidence=0.9,
        )
        if checked:
            record_human_verification(db, pid, fields[name], reviewer, report_id=report, raw_value=value, source_quote=quote, page_number=2)


def _full_text(db: Database, pid: str, reviewer: str, about: dict[str, Any], papers: list[dict[str, Any]], studies: dict[str, str], checked: int) -> list[str]:
    """PDFs, decisions and values. Only the first `checked` trials are finished. Returns the studies that are included."""
    code = {c.description: c.code for c in db.get_project(pid).criteria.exclusion}  # type: ignore[union-attr]
    included = []
    chosen = [p for p in papers if p["take"]]
    trials = [p for p in chosen if p["main"]]
    others = [p for p in chosen if not p["main"]]
    for p in others[:WITHOUT_PDF]:
        record_retrieval(db, pid, studies[p["doi"]], RetrievalStatus.NOT_RETRIEVED, reason="No library access")
    for n, p in enumerate(others[WITHOUT_PDF:]):
        add_study_pdf(db, pid, studies[p["doi"]], _paper(p))
        decide(db, pid, reviewer, ScreeningStage.FULLTEXT, EXCLUDE, studies[p["doi"]], rule_code=code[about["exclude"][2 if n % 2 == 0 else 0]])
    for n, p in enumerate(trials):
        study = studies[p["doi"]]
        report = add_study_pdf(db, pid, study, _paper(p)).report_id
        _read(db, pid, reviewer, about, p, report, n < checked)
        if n < checked:
            decide(db, pid, reviewer, ScreeningStage.FULLTEXT, INCLUDE, study)
            included.append(study)
    return included


def _judge(db: Database, pid: str, reviewer: str, about: dict[str, Any], included: list[str]) -> None:
    """Risk of bias, the pooled result and how certain it is."""
    low, some, high = TOOLS["rob2"].answers
    for n, study in enumerate(included):
        answers = [low, some if n % 3 == 1 else low, high if n == 4 else low, some if n % 4 == 2 else low, low]
        save_risk_of_bias(db, pid, study, RiskOfBias(tool="rob2", answers=answers, overall=suggest_overall("rob2", answers) or some, reviewer_id=reviewer, note="Judgement for the example."))
    found = analysis.run_analysis(db, _ask(pid), {"outcome": about["outcome"][0], "type": about["outcome"][1], "measure": "RR"})
    direction.save(db, pid, about["outcome"][0], about["outcome"][2], reviewer)
    save_grade(db, pid, found["id"], Grade(start="high", reviewer_id=reviewer, ratings={
        "risk_of_bias": Rating(levels=-1, reason="People knew which group they were in"), "inconsistency": Rating(levels=0), "indirectness": Rating(levels=0),
        "imprecision": Rating(levels=-1, reason="Few people had the outcome"), "publication_bias": Rating(levels=0),
    }))


def _talk(db: Database, pid: str, about: dict[str, Any], when: datetime) -> None:
    for n, (question, answer) in enumerate(about["chats"]):
        _event(db, pid, conversations.LOG, new_id(), "answered", {"text": question, "reply": answer, "actions": [], "made_by": None}, when + timedelta(hours=7 * n, minutes=11 * n))


def _shelve(db: Database, everything: list[tuple[dict[str, Any], str]]) -> None:
    """Libraries, tags and notes of the user's own, as they would be after some weeks."""
    ids = {p["doi"]: r["id"] for r in libraries.get_references(db, _ask(), None)["papers"] for p, _ in everything if p["doi"] == r["doi"]}

    def those(topics: tuple[str, ...], most: int) -> list[str]:
        return [ids[p["doi"]] for p, name in everything if name in topics][:most]

    for name, chosen in (
        ("For the talk", [ids[p["doi"]] for p, _ in everything if p["main"]][::3]),
        ("Thesis / Brain vessels", those(("Superficial siderosis", "Microbleeds"), 14)),
        ("Thesis / Memory", those(("Blood test", "Deep sleep"), 12)),
        ("Devices", those(("Vagus nerve stimulation", "Deep brain stimulation", "Tremor sensors", "Seizure detection"), 22)),
    ):
        library = libraries.change_library(db, _ask(), {"action": "create", "name": name})["id"]
        libraries.change_papers(db, _ask(), {"to": library, "ids": chosen, "action": "copy"})
    libraries.save_paper(db, _ask(), {"ids": those(("Microbleeds",), 5), "tag": "MRI", "on": True})
    libraries.save_paper(db, _ask(), {"ids": those(("Blood test",), 6), "tag": "Read again", "on": True})
    libraries.save_paper(db, _ask(), {"ids": those(("Focused ultrasound",), 4), "tag": "Good figure", "on": True})
    libraries.save_paper(db, _ask(), {"ids": those(("Strict blood pressure control",), 1), "note": "Use the first figure on slide 4."})


def _cite(db: Database, projects: list[list[dict[str, Any]]], dice: random.Random) -> None:
    """Who cites whom, so that the map has these lines without asking OpenAlex."""
    works = {}
    for papers in projects:
        for p in papers:
            older = [q for q in papers if q["year"] < p["year"]]
            near = [q for q in older if q["topic"] == p["topic"]] + [q for q in older if q["main"]]
            refs = {q["doi"] for q in dice.sample(near, min(len(near), 3))} | {q["doi"] for q in dice.sample(older, min(len(older), 1))}
            works[f"doi:{p['doi']}"] = {"id": f"example-{p['doi'][-4:]}", "refs": sorted(f"example-{d[-4:]}" for d in refs)}
    db.db_path.with_name(db.db_path.name + ".citations.json").write_text(json.dumps({"date": utc_now_iso(), "works": works, "about": {}}), "utf-8")


def build(db: Database) -> None:
    """Fill an empty database: two finished reviews, one with values to check, and one in the middle of screening."""
    dice, now = random.Random(7), datetime.now(timezone.utc)
    everything: list[tuple[dict[str, Any], str]] = []
    projects = []
    with db.transaction():
        for number, about in enumerate(PROJECTS):
            when = now - timedelta(days=(34, 23, 12, 3)[number], hours=number)
            papers = _papers(about, number, dice)
            pid, reviewer = _start(db, about, when)
            studies = _find(db, pid, about, papers, when + timedelta(hours=1))
            finished, last = number < 2, number == 3
            for pair in setup._pending_pairs(db, setup.require_project(db, pid))["pairs"][1 if last else 0:]:  # one is left, to show how it is asked
                setup.settle_pair(db, _ask(pid), {"a": pair["a"]["id"], "b": pair["b"]["id"], "same": False})
            _screen(db, pid, reviewer, about, papers, studies, 0 if last else len(papers))
            if last:
                free = db.db_path.resolve().parent / "free"
                free.mkdir(exist_ok=True)
                for p in [p for p in papers if p["take"]][:-3]:
                    (free / f"{p['doi'].rpartition('/')[2]}.pdf").write_bytes(_paper(p))
            else:
                included = _full_text(db, pid, reviewer, about, papers, studies, len(about["numbers"]) if finished else 2)
                if finished:
                    _judge(db, pid, reviewer, about, included)
            if not finished:
                db.append_audit_event(project_id=pid, entity_type="autopilot", entity_id=pid, action="plan_confirmed")
                practice._log(db, pid, practice.ABSTRACTS, "skipped")
                practice._log(db, pid, practice.PAPERS, "skipped")
            _talk(db, pid, about, when + timedelta(days=1 if not last else 0, hours=2))
            projects.append(papers)
            everything += [(p, about["topics"][p["topic"]][0]) for p in papers]
        _shelve(db, everything)
    _cite(db, projects, dice)
