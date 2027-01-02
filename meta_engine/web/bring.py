"""Goes on with a review that was started outside Murph.

The files, the design and what a person says about them are collected in a folder beside the library. Murph shows what it
understood, and nothing reaches a project before that is confirmed. What is brought in is always marked as done elsewhere,
with the file and the cell it came from.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
import threading
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from rapidfuzz import fuzz
from starlette.requests import Request

from meta_engine.ai import loader as prompts
from meta_engine.analysis import sense
from meta_engine.analysis.appraisal import BIAS, TOOLS, RiskOfBias, bias_states, save_risk_of_bias, suggest_overall
from meta_engine.analysis.dataset import GIVEN_ROLES, OUTCOME_ROLES, create_outcome_fields, field_name
from meta_engine.analysis.engine import compute_study_effect, contradiction
from meta_engine.analysis.models import EffectMeasure, OutcomeType, StudyInput
from meta_engine.core.db import Database
from meta_engine.core.frameworks import FRAMEWORKS, fields_of
from meta_engine.core.models import (
    SOURCE_NAMES, PICO, ExtractionField, FieldDataType, RawRecord, Report, RetrievalStatus, Reviewer, ReviewerRole, ScreeningStage, ScreeningVerdict, SearchMethod, SearchRun, SearchRunStatus, SourceDB, new_id, utc_now_iso,
)
from meta_engine.core.normalize import extract_first_author_surname, normalize_doi, normalize_pmid, normalize_title
from meta_engine.connectors.file_importer import _split_authors, text_kind
from meta_engine.core.services import create_project_with_protocol, update_project_protocol
from meta_engine.pipeline.deduplicator import _ensure_report_for_record, deduplicate_project
from meta_engine.pipeline.extractor import validate_extracted_cell
from meta_engine.pipeline.fulltext import _keep_fulltext
from meta_engine.pipeline.screener import derive_screening_state, submit_human_screening_decision
from meta_engine.web import assistant, autopilot, planner, setup
from meta_engine.web import bring_read as read
from meta_engine.web.common import NotFound, require_project

LOG = "brought"
STAGES = ("papers", "decisions", "final")
DECISIONS = ("include", "exclude", "not_retrieved", "open")
COUNTS = ("duplicates", "excluded_abstract", "not_retrieved", "excluded_fulltext")
NO_REASON = "Reason not given in the imported file"
MOST_BYTES = 200 * 1024 * 1024
ROW = "row "  # begins the name of a row that has no title
_lock = threading.RLock()

# “I already started”, said in the box on the first page
_WANTS = re.compile(
    r"\b(?:import|bring in|upload|add)\b.{0,60}\b(?:project|review|excel|spreadsheet|zotero|endnote|ris|decisions|my (?:papers|data))\b"
    r"|\b(?:already|manually|by hand)\b.{0,60}\b(?:started|screened|searched|extracted|included|began|begun|did|finished)\b.{0,160}\b(?:continue|complete|finish|go on|import|excel|zotero|endnote|ris|spreadsheet|file|murph|dalil)\b"
    r"|\b(?:continue|complete|finish|go on with)\b.{0,40}\b(?:my|a|the|our)\b.{0,30}\b(?:review|project|meta.?analysis)\b.{0,80}\b(?:started|excel|manual\w*|zotero|endnote|elsewhere|outside)\b", re.I | re.S)


def wants(text: str) -> bool:
    return bool(_WANTS.search(text)) and not re.match(r"^\s*(?:how|what|can|does|is|why)\b[^.]*\?\s*$", text, re.I)


# --- What is collected ---------------------------------------------------------------------------


def _folder(db: Database) -> Path:
    if db.is_memory:
        raise ValueError("This library cannot take files.")
    return db.db_path.resolve().parent / "imports"


def _path(db: Database, bid: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", bid):
        raise NotFound("This import no longer exists.")
    return _folder(db) / bid


def _load(db: Database, bid: str) -> dict[str, Any]:
    try:
        state = dict(json.loads((_path(db, bid) / "import.json").read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise NotFound("This import no longer exists.") from exc
    if state.get("unread") and not state["made"]:
        _take_plan(db, state)
    return state


def _save(db: Database, bid: str, state: dict[str, Any]) -> None:
    folder = _path(db, bid)
    folder.mkdir(parents=True, exist_ok=True)
    fresh = folder / "import.new"
    fresh.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    fresh.replace(folder / "import.json")


def start(db: Database, request: Request, body: Any) -> Any:
    """Begins an import: for a new project, or into the one named in `pid`. With `files`, the answer waits for them."""
    pid, draft = str(body.get("pid") or "") or None, None
    if pid and planner.is_draft(db, pid):  # still being planned: what was said there becomes the design of the import
        pid, draft = None, pid
    if pid:
        require_project(db, pid)
        if db.double_screening(pid):
            raise ValueError("Two people decide independently in this project, so decisions cannot be brought in from a file.")
    bid = new_id().replace("-", "")
    state = {"pid": pid, "files": [], "stage": None, "design": {}, "words": {}, "arms": {}, "picks": {}, "decisions": {}, "searches": [], "counts": {}, "rest": "open", "checked": [], "name": "", "messages": [], "made": None, "draft": draft}
    if draft:
        _take_plan(db, state)
    text = str(body.get("text") or "").strip()[:planner.MAX_TEXT]
    if text:
        state["design"]["text"] = text
        answer, changes = _first_answer(state, text)
        state["messages"] = [{"role": "user", "text": text}]
        if body.get("files") is True:
            state["noted"] = changes
        else:
            state["messages"].append({"role": "assistant", "text": answer, "changes": changes})
    _save(db, bid, state)
    return {"id": bid}


def _take_plan(db: Database, state: dict[str, Any], last: bool = False) -> None:
    """Puts what a plan in the making already holds into the design of an import.

    An AI may still be reading the question when the files come: then this is done again at the next look, and what the
    person or a file has said in the meantime stays. When no answer comes, or at the `last` look, plain rules read it."""
    pid, d = state["draft"], state["design"]
    thinking = planner.thinking(db, pid)  # before the data, or an answer that comes in between is missed
    if not (project := db.get_project(pid)):
        state["unread"] = False
        return
    chat = planner._Chat(db, pid)
    state["unread"] = chat.waiting and thinking and not last
    # Their own words are never lost, whoever reads them
    out: dict[str, Any] = {"question": " ".join(chat.words.split())[:2000]}
    if not state["unread"]:
        info = planner.read_plainly(chat) if chat.waiting and not chat.info.get("topic") else chat.info
        out |= {"text": chat.words, "title": project.title, "framework": info.get("framework"), **(info.get("parts") or {})}
    for k, v in out.items():
        if v:
            d.setdefault(k, v)


def _first_answer(state: dict[str, Any], text: str) -> tuple[str, list[str]]:
    changes = _by_rules(state, text) or []
    _take_design(state, text)
    return "Good, we go on from where you are. Attach your files here, or paste your table. Tell me anything about them in your own words.", changes


def _heard(db: Database, bid: str, state: dict[str, Any], name: str) -> dict[str, Any]:
    """The file stands in the conversation like a message, and is answered. Files that come together get one answer."""
    talk = state["messages"]
    if talk and talk[-1].get("about_files"):
        talk.pop()
    if not talk or talk[-1]["role"] != "user":
        talk.append({"role": "user", "text": ""})
    talk[-1].setdefault("files", []).append(name)
    view = _view(db, bid, state)
    s, read_ = view["summary"], []
    if view["files"]:
        read_ += [about_file(f) for f in view["files"]]
        parts = [f"{s[k]:,} {label}" for k, label in (("included", "included"), ("excluded_fulltext", "excluded by full text"), ("excluded_abstract", "excluded by title and abstract"), ("not_retrieved", "not found"), ("to_read", "to read"), ("open", "to screen"), ("values", "values"), ("judged", "risk of bias judgements")) if s[k]]
        read_.append(f"That makes {s['papers']:,} {'paper' if s['papers'] == 1 else 'papers'}{': ' + ', '.join(parts) if parts and view['stage'] != 'papers' else ' to screen'}.")
        if s["duplicates"]:
            read_.append(f"{s['duplicates']:,} {'row was' if s['duplicates'] == 1 else 'rows were'} the same paper again, so I kept {'it' if s['duplicates'] == 1 else 'them'} once.")
        if s["known"]:
            read_.append(f"{s['known']:,} {'is' if s['known'] == 1 else 'are'} already in this project.")
        read_.append(go_on(view))
    if view["design"]["file"]:
        found = [e["label"].lower() for e in view["design"]["elements"] if e["value"]]
        read_.append(f"Your design is from {view['design']['file']}{': I found the ' + ', '.join(found) if found else ', but I found no headings in it. Tell me the question in your own words'}.")
    vague = [c["name"] for f in view["files"] for t in f["sheets"] if t["used"] for c in t["columns"] if c.get("unsure")]
    if vague:
        read_.append(f"I am not sure what {', '.join(f'“{v}”' for v in vague[:4])}{' and others' if len(vague) > 4 else ''} {'means' if len(vague) == 1 else 'mean'}.")
    talk.append({"role": "assistant", "text": " ".join([*read_, _next(view)]), "changes": state.get("noted") or [], "about_files": True})
    return _view(db, bid, state)


# What a matched column is called in a sentence, in the order a person reads a table
_MATCHED = {"study": "the study names", "title": "titles", "authors": "authors", "year": "years", "journal": "journals", "doi": "DOIs", "pmid": "PubMed numbers", "abstract": "abstracts",
         "decision_abstract": "title and abstract decisions", "decision_fulltext": "full-text decisions", "reason": "reasons for exclusion", "arm": "groups",
         "bias_domain": "the parts of risk of bias", "bias_overall": "the overall judgements"}


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def about_file(f: dict[str, Any]) -> str:
    """What one file is, how many rows it has, and which columns Murph matched."""
    used = [t for t in f["sheets"] if t["used"]]
    rows, roles = sum(t["rows"] for t in used), {c["role"] for t in used for c in t["columns"]}
    if f.get("tool"):
        kind = {"Rayyan": "a Rayyan export", "RevMan": "a RevMan review file"}.get(f["tool"], f"an export from {f['tool']}")
        if f["tool"] == "Covidence" and f["every"]:
            kind += {("include", "fulltext"): " of included studies", ("exclude", "fulltext"): " of studies excluded by full text", ("exclude", "abstract"): " of studies excluded by title and abstract", ("include", "abstract"): " of studies waiting for full-text review"}.get((f["every"], f.get("level") or ""), "")
    elif any(c["name"] == "Screening decision" for t in used for c in t["columns"]):
        kind = "a Rayyan export"
    elif f.get("bias"):
        kind = "a table of risk of bias"
    elif f["search"] and f["source"] != SourceDB.LIBRARY.value:
        kind = f"an export from {SOURCE_NAMES[SourceDB(f['source'])]}"
    elif f["references"]:
        kind = "a file from a reference manager"
    else:
        kind = "a spreadsheet"
    matched = [w for r, w in _MATCHED.items() if r in roles] + (["numbers for the analysis"] if "result" in roles else [])
    tool = TOOLS.get(f["bias"]["tool"]) if f.get("bias") else None
    said = (f" I read them as {tool.name}." if tool else " They were judged with Cochrane's first tool (RoB 1), which Murph does not have, so they are left out." if f["bias"].get("old")
            else f" Say which tool its {f['bias']['parts']} parts come from.") if f.get("bias") else ""
    left = next((t["left"] for t in f["sheets"] if t.get("left")), [])
    said += f" Not read from it: {_and(left)}." if left else ""
    return f"{f['name']} is {kind} with {rows:,} {'row' if rows == 1 else 'rows'}." + (f" I matched {_and(matched)}." if matched else " I could not match its columns yet.") + said


def go_on(view: dict[str, Any]) -> str:
    """Where the project goes on once it is brought in."""
    s = view["summary"]
    if view["stage"] == "papers":
        return "You go on with screening titles and abstracts."
    if view["stage"] == "final":
        return "You go on with the analysis." if s.get("judged") else "You go on with the risk of bias and the analysis."
    if s["to_read"]:
        return "You go on with the full texts of the papers that passed titles and abstracts."
    return "You go on with the data of the included papers." if s["included"] else "You go on with screening."


def _take_design(state: dict[str, Any], text: str) -> list[str]:
    found = read.design(text)
    outcomes = found.pop("outcome", None)
    for k, v in found.items():
        state["design"].setdefault(k, v)
    if outcomes:
        state["design"].setdefault("outcome", outcomes)
    return [*found, *(["outcome"] if outcomes else [])]


def add_file(db: Database, request: Request, body: bytes) -> Any:
    bid, name = request.path_params["bid"], Path(request.query_params.get("name", "").replace("\\", "/")).name[:200]
    if not body:
        raise ValueError(f"{name or 'This file'} is empty.")
    if name.lower().endswith((".docx", ".md")) or (name.lower().endswith(".txt") and not text_kind(read._decode(body[:400_000]))):
        text = read.document(body) if name.lower().endswith(".docx") else read._decode(body)[:60_000]
        with _lock:
            state = _open(db, bid)
            found = _take_design(state, text)
            state["design"] |= {"text": text, "file": name}
            state["design_parts"] = found
            view = _heard(db, bid, state, name)
            _save(db, bid, state)
        return view
    if name.lower().endswith(".doc"):
        raise ValueError("This is an old Word file. Open it in Word and save it as .docx.")
    tables = read.sheets(name, body)
    with _lock:
        state = _open(db, bid)
        _add_tables(state, name, tables, name.lower().endswith(read.REFERENCES))
        view = _heard(db, bid, state, name)
        _save(db, bid, state)
    return view


# The lists of Covidence: what every paper in each was decided, and at which stage. "Irrelevant" is its word for excluded by title and abstract
_COVIDENCE = {"included": ("include", "fulltext"), "excluded": ("exclude", "fulltext"), "irrelevant": ("exclude", "abstract"), "select": ("include", "abstract"), "screen": ("", "")}


def _add_tables(state: dict[str, Any], name: str, tables: list[dict[str, Any]], references: bool) -> dict[str, Any]:
    taken = {f["name"] for f in state["files"]}
    base, n = name, 2
    while name in taken:
        name, n = f"{base} ({n})", n + 1
    for t in tables:
        t["guess"] = read.guess(t)
        t["roles"] = copy.deepcopy(t["guess"])
        t["used"] = True
    low = read.plain(name)
    every = "exclude" if re.search(r"\bexclu", low) else "include" if re.search(r"\binclu", low) else ""
    has = {r["role"] for t in tables for r in t["roles"]}
    names = {read.plain(c) for t in tables for c in t["columns"]}
    tool = next((t["tool"] for t in tables if t.get("tool")), "") or ("ASReview" if any(n.startswith("asreview") for n in names) else "")
    level = ""
    # Covidence exports one list for each stage, and names the file after it
    if (stage := re.search(r"\breview \d+ (included|excluded|irrelevant|select|screen)\b", low)) or "covidence" in names:
        tool = "Covidence"
        every, level = _COVIDENCE.get(stage[1] if stage else "", (every, ""))
    file = {
        "id": new_id().replace("-", "")[:8], "name": name, "references": references, "every": "" if has & {"decision_abstract", "decision_fulltext"} else every, "level": level, "tool": tool, "sheets": tables,
        # The results of a search are counted by PRISMA. A table of data only describes papers that were found before
        "search": tool != "Covidence" and (references and not every or not has & {"decision_abstract", "decision_fulltext", "result", "study"} and "title" in has) or tool == "Covidence" and not every,
        "source": _source(low), "date": "", "query": "", "found": None,
    }
    state["files"].append(file)
    if not state.get("stage_set"):
        state["stage"] = _stage(state)
    return file


def add_zotero(db: Database, request: Request, body: Any) -> Any:
    """A collection of the Zotero on this computer, with its tags. Its PDFs are added later, on the page for PDFs."""
    from meta_engine.connectors import zotero

    bid, lib = request.path_params["bid"], zotero.library(body.get("library"))
    collection = zotero.key(body["key"]) if body.get("key") else ""
    with zotero.Zotero() as z:
        path = next((c["path"] for c in z.collections() if (c["library"], c["key"]) == (lib, collection)), None)
        if path is None:
            raise ValueError("This collection is no longer in Zotero. Choose it again.")
        papers, _, _ = z.papers(lib, collection)
    if not papers:
        raise ValueError("There are no papers in this collection.")
    with _lock:
        state = _open(db, bid)
        _add_tables(state, f"Zotero: {path}", [read.references([zotero.record(p, lib, "", "") for p in papers])], True)
        view = _heard(db, bid, state, f"Zotero: {path}")
        _save(db, bid, state)
        return view


def _source(name: str) -> str:
    for s, words in ((SourceDB.EUROPEPMC, "europe pmc|europepmc"), (SourceDB.PUBMED, "pubmed|medline"), (SourceDB.EMBASE, "embase"), (SourceDB.SCOPUS, "scopus"), (SourceDB.WOS, "web of science|wos|savedrecs"), (SourceDB.OPENALEX, "openalex"), (SourceDB.CTGOV, "clinicaltrials|clinical trials gov|ctgov"), (SourceDB.ICTRP, "ictrp"),
                     (SourceDB.CENTRAL, r"central(?!\s+nervous)|cochrane library|cochrane"), (SourceDB.CINAHL, "cinahl"), (SourceDB.PSYCINFO, "psycinfo|psych info"), (SourceDB.LILACS, "lilacs"),
                     (SourceDB.SEMANTIC, "semantic scholar"), (SourceDB.ARXIV, "arxiv"), (SourceDB.DATACITE, "datacite"), (SourceDB.CROSSREF, "crossref"), (SourceDB.SCHOLAR, "google scholar|scholar|publish or perish")):
        if re.search(rf"\b(?:{words})\b", re.sub(r"[_.\-]+", " ", name), re.I):  # “CINAHL_export” has no word break before the line
            return s.value
    return SourceDB.LIBRARY.value


def _stage(state: dict[str, Any]) -> str:
    roles = {r["role"] for f in state["files"] for t in f["sheets"] if t["used"] for r in t["roles"]}
    if roles & {"result", "bias_domain"}:  # studies with data or a risk of bias were included
        return "final"
    return "decisions" if roles & {"decision_abstract", "decision_fulltext"} or any(f["every"] for f in state["files"]) else "papers"


def _open(db: Database, bid: str) -> dict[str, Any]:
    state = _load(db, bid)
    if state["made"]:
        raise ValueError("This import is finished. Start a new one to bring in more.")
    return state


# --- What it amounts to --------------------------------------------------------------------------


class _Paper:
    def __init__(self, key: str) -> None:
        self.key = key
        self.about: dict[str, str] = {}
        self.rows: list[tuple[str, Any, Any, int]] = []  # its key, the file, the sheet, and the row
        self.said: dict[str, dict[str, tuple[str, str]]] = {}  # stage -> decision -> the row, and the reason
        self.values: dict[str, list[tuple[str, str, str]]] = {}  # field -> value, row, and cell
        self.decision: dict[str, tuple[str, str]] = {}  # stage -> decision and reason
        self.study: str | None = None  # when the project has it already
        self.bias: tuple[str, list[str], str, str] | None = None  # the tool, the judgement of each part, the overall one, and the file

    @property
    def label(self) -> str:
        if self.about.get("study"):
            return self.about["study"]
        surname = extract_first_author_surname(_split_authors(self.about.get("authors")))
        return f"{surname.capitalize()} {self.about.get('year', '')}".strip() if surname else self.about.get("title", "")[:80] or "A paper without a name"

    @property
    def title(self) -> str:
        return self.about.get("title") or self.about.get("study") or self.label


class _Whole:
    def __init__(self) -> None:
        self.papers: list[_Paper] = []
        self.outcomes: dict[str, OutcomeType] = {}
        self.loose: list[str] = []  # outcomes with too few columns
        self.variables: dict[str, FieldDataType] = {}
        self.words: dict[str, dict[str, Any]] = {}
        self.arms: dict[str, int] = {}
        self.issues: list[dict[str, Any]] = []
        self.bias_before = 0  # papers whose risk of bias the file judges again
        self.bias_double = False


def _outcomes(state: dict[str, Any]) -> tuple[dict[str, OutcomeType], list[str], str]:
    """Each outcome with its type, those that miss a column, and the name for numbers that stand alone."""
    whats: dict[str, set[tuple[str, str]]] = {}
    for _, t in _tables(state):
        arm = any(r["role"] == "arm" for r in t["roles"])
        for r in t["roles"]:
            if r["role"] == "result":
                for w in {"events_total": ("events", "total"), "mean_sd": ("mean", "sd"), "hr_ci": ("hr", "low", "high")}.get(r["what"], (r["what"],)):
                    sides = ("treat", "control") if arm and not r["side"] and w not in ("hr", "low", "high") else (r["side"],)
                    whats.setdefault(r["outcome"], set()).update((w, s) for s in sides)
    shared = whats.pop("", set())
    planned = re.split(r"[,;\n]", str(state["design"].get("outcome") or ""))[0].strip()
    rest = planned[:1].upper() + planned[1:80] if planned else "Main outcome"
    if shared - {(w, s) for w, s in shared if w == "total"}:
        if len(whats) == 1:
            rest = next(iter(whats))
        whats.setdefault(rest, set()).update(shared)
    kinds, loose = {}, []
    for name, have in whats.items():
        kind = read.kind_of(have | (shared if any(w != "total" for w, _ in have) else set()))
        if kind is None:
            loose.append(name)
            continue
        kinds[name] = kind
        labels = {read.role_name(kind, w, s) for w, s in have | shared}
        if any(label not in labels for label, _ in OUTCOME_ROLES[kind].values()):
            loose.append(name)
    return kinds, loose, rest


def _tables(state: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return [(f, t) for f in state["files"] for t in f["sheets"] if t["used"]]


def _where(f: dict[str, Any], t: dict[str, Any], i: int, column: int) -> str:
    sheet = f", sheet {t['name']}" if t["name"] else ""
    return f"{f['name']}{sheet}, cell {t['letters'][column]}{t['at'][i]}" if t["letters"] else f"{f['name']}, row {t['at'][i]}"


def _side_of(state: dict[str, Any], word: str) -> str:
    return state["arms"].get(word.lower()) or ("control" if read._CONTROL.search(read.plain(word)) else "treat")


def _whole(db: Database, state: dict[str, Any]) -> _Whole:
    w = _Whole()
    w.outcomes, w.loose, rest = _outcomes(state)
    stage = state["stage"] or "papers"
    index: dict[Any, _Paper] = {}
    by_label: dict[Any, list[_Paper]] = {}
    if state["pid"]:
        for s in db.list_canonical_studies(state["pid"]):
            p = _Paper(f"study-{s.study_id}")
            p.study = s.study_id
            p.about = {k: str(v) for k, v in (("title", s.title), ("authors", "; ".join(s.authors)), ("year", s.year), ("doi", s.doi), ("pmid", s.pmid)) if v}
            _keep(p, index, by_label)
    rows = []
    for f, t in _tables(state):
        roles = t["roles"]
        where = {r["role"]: i for i, r in enumerate(roles) if r["role"] in read.ROLES}
        for i, cells in enumerate(t["rows"]):
            about = {k: cells[c] for k, c in where.items() if k in ("study", "title", "authors", "year", "journal", "doi", "pmid", "abstract") and cells[c]}
            if doi := read.doi_of(about.get("doi", "")):
                about["doi"] = doi
            else:
                about.pop("doi", None)
            if about.get("year"):
                year = re.search(r"\b(?:1[5-9]|20)\d\d\b", about["year"])
                about["year"] = year[0] if year else ""
            if about.get("study") and not about.get("title") and len(about["study"].split()) > 7:
                about["title"] = about["study"]
            rows.append((f, t, i, cells, about, where))
    # Rows that say which paper they mean come first, so that “Smith 2019” finds its paper wherever it stands
    nameless: Counter[str] = Counter()
    unknown: list[_Paper] = []
    vague: list[tuple[str, list[_Paper]]] = []
    for f, t, i, cells, about, where in sorted(rows, key=lambda r: not (r[4].get("title") or r[4].get("doi") or normalize_pmid(r[4].get("pmid")))):
        key = f"{f['id']}/{f['sheets'].index(t)}/{t['at'][i]}"
        if not any(about.get(k) for k in ("study", "title", "authors", "doi", "pmid")):
            nameless[f["name"]] += 1
            continue
        paper = next((index[k] for k in _ids(about) if k in index), None)
        if paper is None and not about.get("title"):
            found = [p for k in _labels(about) for p in by_label.get(k, [])]
            found = list({id(p): p for p in found}.values())
            if len(found) == 1:
                paper = found[0]
            elif found:
                vague.append((about.get("study") or key, found))
        if paper is None:
            paper = _Paper(key)
            w.papers.append(paper)
            if not about.get("title"):
                unknown.append(paper)
        elif paper.study and paper not in w.papers:
            w.papers.append(paper)
        for k, v in about.items():
            if v and not paper.about.get(k):
                paper.about[k] = v
        _keep(paper, index, by_label)
        paper.rows.append((key, f, t, i))
        parts = [cells[c] for c, r in enumerate(t["roles"]) if r["role"] == "bias_domain"]
        if any(parts) and paper.bias is None:
            overall = next((cells[c] for c, r in enumerate(t["roles"]) if r["role"] == "bias_overall"), "")
            paper.bias = (_bias_tool(f, t), parts, overall, f["name"])
        if stage == "papers":
            continue
        reason = cells[where["reason"]] if "reason" in where else ""
        for level in ("abstract", "fulltext"):
            c = where.get(f"decision_{level}")
            if c is None:
                continue
            word = cells[c]
            known = w.words.setdefault(word.lower(), {"word": word, "papers": 0, "means": state["words"].get(word.lower()) or read.meaning_of(word)}) if word else None
            if known:
                known["papers"] += 1
                if known["means"] in ("include", "exclude", "not_retrieved"):
                    paper.said.setdefault(level, {}).setdefault(known["means"], (key, reason if known["means"] != "include" else ""))
        if f["every"] and not any(f"decision_{lv}" in where for lv in ("abstract", "fulltext")):
            paper.said.setdefault(f.get("level") or ("fulltext" if stage == "final" or f["every"] == "exclude" and reason else "abstract"), {}).setdefault(f["every"], (key, reason))
        elif stage == "final" and not f["search"] and not any(f"decision_{lv}" in where for lv in ("abstract", "fulltext")):
            paper.said.setdefault("fulltext", {}).setdefault("include", (key, ""))
        arm = cells[where["arm"]] if "arm" in where else ""
        if arm:
            w.arms[arm] = w.arms.get(arm, 0) + 1
        for c, r in enumerate(t["roles"]):
            text = cells[c]
            if not text or r["role"] not in ("result", "variable"):
                continue
            cell = _where(f, t, i, c)
            if r["role"] == "variable":
                if text.lower() not in read.MISSING:
                    name = str(r.get("name") or t["columns"][c]).strip()[:200]
                    if arm and len({cells2[where["arm"]] for _, t2, _, cells2, a2, _ in rows if t2 is t and a2 == about}) > 1:
                        name = f"{name}, {_side_of(state, arm).replace('treat', 'treatment')}"
                    paper.values.setdefault(name, []).append((text, key, cell))
                continue
            if text.lower() in read.MISSING:
                continue
            parts = read.split(r["what"], text) if r["what"] in ("events_total", "mean_sd", "hr_ci") else {r["what"]: read.number(text)}
            if not parts or None in parts.values():
                w.issues.append({"kind": "number", "text": f"{paper.label}: “{text[:40]}” is not a number", "why": f"{cell}. It is left out until you correct it.", "sure": False})
                continue
            side = r["side"] or (_side_of(state, arm) if arm else "")
            for outcome, kind in w.outcomes.items():
                if (r["outcome"] or rest) == outcome or (not r["outcome"] and r["what"] == "total"):
                    for what, value in parts.items():
                        if label := read.role_name(kind, what, side):
                            paper.values.setdefault(field_name(outcome, label), []).append((str(value), key, cell))
    if state["pid"] and any(p.bias for p in w.papers):
        judged = {s for s, _ in bias_states(db, state["pid"])}
        w.bias_before = sum(1 for p in w.papers if p.bias and p.study in judged)
        double = db.double_screening(state["pid"])
        w.bias_double = bool(double and double["bias"])
    if stage != "papers":
        _settle(state, w)
    _look(state, w, nameless, unknown, vague)
    return w


def _bias_tool(f: dict[str, Any], t: dict[str, Any]) -> str:
    """The tool of a table of judgements: the one the person chose, or the one its parts fit."""
    at = [c for c, r in enumerate(t["roles"]) if r["role"] in ("bias_domain", "bias_overall")]
    return f.get("bias") or read.bias_tool(
        sum(t["roles"][c]["role"] == "bias_domain" for c in at), {w for row in t["rows"] for c in at if (w := read.bias_word(row[c]))},
        [read.plain(t["columns"][c]) for c in at if t["roles"][c]["role"] == "bias_domain"],
    )


def _bias_choices(parts: int) -> dict[str, str]:
    return {t.id: t.name for t in TOOLS.values() if t.kind == BIAS and len(t.items) == parts}


def judgement(bias: tuple[str, list[str], str, str]) -> tuple[RiskOfBias | None, str]:
    """The judgement to save, or why it cannot be saved."""
    tool_id, parts, overall, name = bias
    tool = TOOLS.get(tool_id)
    if tool_id == read.ROB1:
        return None, "the file was made with Cochrane's first tool (RoB 1), which Murph does not have. Judge it again with RoB 2"
    if tool is None:
        return None, f"Say which tool its {len(parts)} parts of risk of bias come from"
    if len(parts) != len(tool.items):
        return None, f"{tool.name} has {len(tool.items)} parts, and the file has {len(parts)}"
    answers = [read.bias_answer(w, tool.options(i)) for i, w in enumerate(parts)]
    if (n := next((i for i, a in enumerate(answers) if a is None), None)) is not None:
        if parts[n].strip() == "-":
            return None, f"“-” means high risk in RevMan and some concerns in robvis ({tool.items[n]}). Write the word in the file instead"
        return None, f"“{parts[n][:40] or 'an empty cell'}” is not an answer of {tool.name} ({tool.items[n]})"
    done = [str(a) for a in answers]
    rule = suggest_overall(tool.id, done)
    final = read.bias_answer(overall, tool.overall) if overall else rule
    if final is None:
        return None, f"“{overall[:40] or 'nothing'}” is not an overall judgement of {tool.name}"
    note = f"Brought in from {name}."
    if not overall:
        note += f" The file gave no overall judgement, so Murph worked it out by the rule of {tool.rule or tool.name}."
    elif rule and rule != final:
        note += f" The rule of {tool.rule or tool.name} gives “{rule}”; the file says “{final}”."
    return RiskOfBias(tool=tool.id, answers=done, overall=final, note=note[:1000]), ""


def _ids(about: dict[str, str]) -> list[Any]:
    title = normalize_title(about.get("title", ""))
    found = {"doi": normalize_doi(about.get("doi")), "pmid": normalize_pmid(about.get("pmid")), "title": title if len(title) > 12 else None}
    return [(k, v) for k, v in found.items() if v]


def _labels(about: dict[str, str]) -> list[Any]:
    found: list[Any] = []
    if about.get("study"):
        found.append(("label", read.plain(about["study"])))
        if who := read.person_year(about["study"]):
            found.append(("who", *who))
    if about.get("authors") and about.get("year") and (surname := extract_first_author_surname(_split_authors(about["authors"]))):
        found.append(("who", surname, about["year"]))
    return found


def _keep(paper: _Paper, index: dict[Any, _Paper], by_label: dict[Any, list[_Paper]]) -> None:
    for k in _ids(paper.about):
        index.setdefault(k, paper)
    for k in _labels(paper.about):
        if paper not in by_label.setdefault(k, []):
            by_label[k].append(paper)


def _settle(state: dict[str, Any], w: _Whole) -> None:
    """One decision and one value for each paper. Where its rows disagree, a person chooses the row."""
    for p in w.papers:
        pick = state["picks"].get(p.key)
        clash = []
        for level, said in p.said.items():
            if len(said) > 1 and not pick:
                clash.append(" and ".join({"include": "included", "exclude": "excluded", "not_retrieved": "not retrieved"}[d] for d in said).capitalize())
            chosen = next((d for d, (row, _) in said.items() if row == pick), next(iter(said)))
            if len(said) == 1 or pick:
                p.decision[level] = (chosen, said[chosen][1])
        for name, given in p.values.items():
            if len({v for v, _, _ in given}) > 1:
                if not pick:
                    clash.append(f"{name}: {' and '.join(dict.fromkeys(v for v, _, _ in given))}")
                else:
                    p.values[name] = [g for g in given if g[1] == pick] or given[:1]
        if clash:
            options = [{"row": key, "text": f"{f['name']}, row {t['at'][i]}"} for key, f, t, i in p.rows]
            w.issues.append({"kind": "conflict", "paper": p.key, "text": f"{p.label} is there more than once, and the rows disagree", "why": "; ".join(clash[:3]) + ". Choose which row is right.", "options": options[:6], "sure": True})
        if (own := state["decisions"].get(p.key)) is not None:
            p.decision = {} if own["decision"] == "open" else {own["level"]: (own["decision"], own.get("reason") or "")}
        full = p.decision.get("fulltext")
        if p.decision.get("abstract", ("", ""))[0] == "exclude" and full and full[0] == "include":
            w.issues.append({"kind": "odd", "text": f"{p.label} was excluded by its abstract, but included by its full text", "why": "The full-text decision counts.", "sure": False})
        if full or p.decision.get("abstract", ("", ""))[0] == "not_retrieved":
            if not full:
                p.decision["fulltext"] = p.decision["abstract"]
            p.decision["abstract"] = ("include", "")
    if state["rest"] == "exclude":
        for p in w.papers:
            if not p.decision and not p.study and not p.said and state["decisions"].get(p.key) is None:
                p.decision["abstract"] = ("exclude", "")


def _numbers(w: _Whole) -> dict[str, list[StudyInput]]:
    found: dict[str, list[StudyInput]] = {}
    for outcome, kind in w.outcomes.items():
        for p in w.papers:
            if p.decision.get("fulltext", ("",))[0] != "include":
                continue
            given = {role: v[0][0] for role, (label, _) in OUTCOME_ROLES[kind].items() if (v := p.values.get(field_name(outcome, label)))}
            if len(given) == len(OUTCOME_ROLES[kind]) and kind == OutcomeType.ADJUSTED:  # with its CI or SE, as the paper gives it
                given |= {role: v[0][0] for role, (label, _) in GIVEN_ROLES[kind].items() if (v := p.values.get(field_name(outcome, label)))}
            if len(given) == len(OUTCOME_ROLES[kind]):
                try:
                    found.setdefault(outcome, []).append(StudyInput(study_id=p.key, label=p.label, human_verified=True, outcome_name=outcome, **given))  # type: ignore[arg-type]
                except ValidationError as exc:
                    w.issues.append({"kind": "wrong", "id": f"{p.key}|{outcome}", "text": f"{p.label}, {outcome}: these numbers cannot be right", "why": _plainly(exc.errors()[0]["msg"], kind), "sure": True})
    return found


def _plainly(message: str, kind: OutcomeType) -> str:
    text = re.sub(r"^Study '.*?': ", "", message.removeprefix("Value error, ")).rstrip(".")
    for role, (label, _) in sorted(OUTCOME_ROLES[kind].items(), key=lambda x: -len(x[0])):
        text = re.sub(rf"\b{role}\b", f"“{label}”", text)
    return text.replace(" exceeds ", " is more than ") + "."


_MEASURE = {OutcomeType.BINARY: EffectMeasure.RR, OutcomeType.CONTINUOUS: EffectMeasure.MD, OutcomeType.TIME_TO_EVENT: EffectMeasure.HR}


def _look(state: dict[str, Any], w: _Whole, nameless: Counter[str], unknown: list[_Paper], vague: list[tuple[str, list[_Paper]]]) -> None:
    """What a person should see before anything is brought in, the most important first."""
    issues = w.issues
    for name, n in nameless.items():
        issues.append({"kind": "nameless", "text": f"{n:,} {'row has' if n == 1 else 'rows have'} no paper in {name}", "why": "They are left out. Say which column holds the study or the title.", "sure": False})
    for said, found in vague[:10]:
        issues.append({"kind": "vague", "text": f"“{said}” fits {len(found)} papers", "why": f"It is kept as a paper of its own. Put the title or DOI in its row to tell them apart: {'; '.join(p.title[:60] for p in found[:3])}.", "sure": False})
    if state["stage"] == "papers":
        w.issues = issues
        return
    differs, worked = [], 0
    for p in w.papers:
        if not p.bias:
            continue
        value, why = judgement(p.bias)
        if why:
            issues.append({"kind": "bias", "text": f"{p.label}: {why}", "why": "Its risk of bias is left out. Correct the file, or judge it in Murph.", "sure": False})
        elif value and "worked it out" in value.note:
            worked += 1
        elif value and "the file says" in value.note:
            differs.append(p.label)
    if differs:
        issues.append({"kind": "bias", "text": f"{_and(differs[:3])}{' and others' if len(differs) > 3 else ''}: the overall risk of bias differs from the rule of the tool", "why": "It is brought in as the file says, with a note. Check it on the page for risk of bias.", "sure": False})
    if worked:
        issues.append({"kind": "note", "text": f"{worked:,} {'row has' if worked == 1 else 'rows have'} no overall risk of bias", "why": "Murph works it out by the rule of the tool and says so in the note.", "sure": False})
    if w.bias_before:
        issues.append({"kind": "note", "text": f"{w.bias_before:,} {'paper has' if w.bias_before == 1 else 'papers have'} a risk of bias judgement in Murph already", "why": "The one in the file becomes the newest. The earlier one stays in the history.", "sure": False})
    if w.bias_double:
        issues.append({"kind": "note", "text": "Two people judge risk of bias on their own in this project", "why": "The judgements in the file are recorded under the name you give, which must be one of the two.", "sure": False})
    for word in w.words.values():
        if word["means"] is None:
            issues.append({"kind": "word", "text": f"What does “{word['word'][:60]}” mean?", "why": f"It is the decision of {word['papers']:,} {'paper' if word['papers'] == 1 else 'papers'}. Until you say, they count as not decided.", "sure": False})
    for name in w.loose:
        issues.append({"kind": "loose", "text": f"{name or 'A result'} misses a column", "why": "Without all its numbers it cannot be calculated. What is there is brought in." if name in w.outcomes else "Murph does not know what these numbers are. Say what the columns mean.", "sure": False})
    for outcome, studies in _numbers(w).items():
        kind = w.outcomes[outcome]
        effects = {}
        for s in studies:
            if wrong := contradiction(s):
                issues.append({"kind": "wrong", "id": f"{s.study_id}|{outcome}", "text": f"{s.label}, {outcome}: {wrong}", "why": "Check it in the paper.", "sure": True})
            if kind in _MEASURE and (effect := compute_study_effect(s, _MEASURE[kind])[0]):
                effects[s.study_id] = (effect.estimate, effect.se)
        for f in sense.check(studies, effects):
            issues.append({"kind": "wrong" if f.sure else "note", "id": f"{outcome}|{f.line}", "text": f.line, "why": f"In {outcome}." + (" Check it in the paper." if f.sure else ""), "sure": f.sure})
    for i in issues:
        if i["kind"] == "wrong" and i["id"] in state["checked"]:
            i["sure"], i["done"] = False, True
    without = [p for p in w.papers if p.decision.get("fulltext", ("",))[0] == "exclude" and not p.decision["fulltext"][1]]
    if without:
        issues.append({"kind": "reason", "text": f"{len(without):,} excluded {'paper has' if len(without) == 1 else 'papers have'} no reason", "why": "PRISMA asks for the reason of every paper excluded by its full text. You can go on and add them later.", "sure": False})
    if unknown:
        n = len(unknown)
        issues.append({"kind": "unknown", "text": f"{n:,} {'row has' if n == 1 else 'rows have'} no title", "why": "The name of the study stands in for it, for example " + f"“{unknown[0].label}”. " + ("Murph can look up those with a DOI or PubMed number." if any(p.about.get("doi") or p.about.get("pmid") for p in unknown) else "Add the title or DOI, so that Murph can find the PDF."), "sure": False, "lookup": any(p.about.get("doi") or p.about.get("pmid") for p in unknown)})
    open_ = [p for p in w.papers if not p.decision and not p.said and not p.study]
    if open_:
        issues.append({"kind": "rest", "text": f"{len(open_):,} {'paper has' if len(open_) == 1 else 'papers have'} no decision", "why": "Screen here, or say that the rest was excluded by title and abstract.", "sure": False})
    order = ("conflict", "wrong", "word", "loose", "number", "bias", "rest", "unknown", "vague", "nameless", "reason", "odd", "note")
    issues.sort(key=lambda i: (not i["sure"], order.index(i["kind"])))
    w.issues = issues


def _summary(w: _Whole) -> dict[str, int]:
    last = [(p.decision.get("abstract", ("",))[0], p.decision.get("fulltext", ("",))[0]) for p in w.papers]
    return {
        "papers": len(w.papers), "included": sum(f == "include" for _, f in last), "excluded_abstract": sum(a == "exclude" for a, _ in last), "excluded_fulltext": sum(f == "exclude" for _, f in last),
        "not_retrieved": sum(f == "not_retrieved" for _, f in last), "to_read": sum(a == "include" and not f for a, f in last), "open": sum(not a and not f for a, f in last),
        "values": sum(len(p.values) for p, (a, f) in zip(w.papers, last) if a != "exclude" and f not in ("exclude", "not_retrieved")), "known": sum(p.study is not None and bool(p.rows) for p in w.papers),
        "rows": sum(len(p.rows) for p in w.papers), "judged": sum(bool(p.bias and judgement(p.bias)[0]) for p in w.papers),
        # A paper that more than one search found, or one search twice. Rows of a table of data can describe a paper twice on purpose, one for each group
        "duplicates": sum(max(0, sum(bool(r[1]["search"]) for r in p.rows) - 1) for p in w.papers),
    }


def _bias_of(f: dict[str, Any]) -> dict[str, Any] | None:
    """The tool a file of judgements is read with, and the tools that fit it."""
    t = next((t for t in f["sheets"] if t["used"] and any(r["role"] == "bias_domain" for r in t["roles"])), None)
    if t is None:
        return None
    parts = sum(r["role"] == "bias_domain" for r in t["roles"])
    tool = _bias_tool(f, t)
    return {"tool": tool if tool in TOOLS else "", "old": tool == read.ROB1, "parts": parts, "choices": _bias_choices(parts)}


def get(db: Database, request: Request, body: Any) -> Any:
    bid = request.path_params["bid"]
    with _lock:
        return _view(db, bid, _load(db, bid))


def _view(db: Database, bid: str, state: dict[str, Any]) -> dict[str, Any]:
    if state["made"]:
        return {"id": bid, "made": state["made"]}
    w = _whole(db, state)
    project = db.get_project(state["pid"]) if state["pid"] else None
    d = state["design"]
    framework = d.get("framework") if d.get("framework") in FRAMEWORKS else project.pico.framework if project else "pico"
    fine = bool(state["files"]) and bool(w.papers) and not any(i["sure"] for i in w.issues)
    return {
        "id": bid, "made": None, "project": project and {"id": project.project_id, "title": project.title}, "stage": state["stage"],
        "files": [{
            **{k: f[k] for k in ("id", "name", "references", "every", "search", "source", "date", "query", "found")}, "tool": f.get("tool", ""), "level": f.get("level", ""), "bias": _bias_of(f),
            "sheets": [{
                "name": t["name"], "used": t["used"], "rows": len(t["rows"]), "left": t.get("left") or [],
                "columns": [{"name": c, "example": next((r[i][:80] for r in t["rows"] if r[i]), ""), **t["roles"][i]} for i, c in enumerate(t["columns"])],
            } for t in f["sheets"]],
        } for f in state["files"]],
        "design": {
            "title": d.get("title") or "", "question": d.get("question") or "", "framework": framework, "file": d.get("file") or "", "text": bool(d.get("text")),
            "elements": [{"field": e["field"], "label": e["label"], "value": d.get(e["field"]) or ""} for e in FRAMEWORKS[framework]["elements"]],
            "inclusion": d.get("inclusion") or [], "exclusion": d.get("exclusion") or [], "start_year": d.get("start_year"), "end_year": d.get("end_year"),
        },
        "outcomes": [{"name": n, "type": k.value, "whole": n not in w.loose} for n, k in w.outcomes.items()],
        "words": sorted(w.words.values(), key=lambda x: -x["papers"]), "arms": [{"word": a, "side": _side_of(state, a)} for a in w.arms],
        "issues": w.issues[:60], "more": max(0, len(w.issues) - 60), "summary": _summary(w), "rest": state["rest"],
        "searches": state["searches"], "counts": state["counts"], "messages": state["messages"], "ready": fine,
        "name": state["name"], "need_name": not (project and [r for r in db.list_reviewers(project.project_id) if not r.is_ai]),
        "roles": read.ROLES, "whats": read.WHAT, "sources": {s.value: SOURCE_NAMES[s] for s in SourceDB},
    }


# --- Changes, made by hand or in the chat --------------------------------------------------------


def _text(value: Any, most: int = 300) -> str:
    return " ".join(str(value or "").split())[:most]


def _date(value: Any) -> str:
    text = _text(value, 20)
    if text:
        try:
            day = date.fromisoformat(text)
            if day > date.today() or not re.fullmatch(r"\d{4}-\d\d-\d\d", text):
                raise ValueError
        except ValueError as exc:
            raise ValueError("Give the date as year, month and day, for example 2024-05-03. It cannot be in the future.") from exc
        return day.isoformat()
    return text


def _whole_number(value: Any) -> int:
    text = str(value).replace(",", "").strip()
    if not text.isdigit() or int(text) > 10_000_000:
        raise ValueError("Give a whole number.")
    return int(text)


def _role(change: dict[str, Any], name: str) -> dict[str, Any]:
    role = change.get("role")
    if role in read.ROLES or role == "skip":
        return {"role": role}
    if role == "variable":
        return {"role": "variable", "name": _text(change.get("name")) or name}
    if role == "result" and change.get("what") in read.WHAT and (change.get("side") or "") in ("", "treat", "control"):
        return {"role": "result", "what": change["what"], "side": change.get("side") or "", "outcome": _text(change.get("outcome"), 120).replace(":", " ")}
    raise ValueError("Choose what this column is.")


def apply(state: dict[str, Any], change: dict[str, Any]) -> str:
    """Makes one change and says what it did."""
    kind, value = change.get("do"), change.get("value")
    if kind == "stage":
        if value not in STAGES:
            raise ValueError("Say how far you got.")
        state["stage"], state["stage_set"] = value, True
        return {"papers": "You have papers from your own searches", "decisions": "You have papers with decisions", "final": "You have the final papers and their data"}[str(value)]
    if kind == "column":
        for f in state["files"]:
            if f["id"] == change.get("file"):
                t = f["sheets"][int(change["sheet"])]
                at = int(change["column"])
                new = _role(change, t["columns"][at])
                if new["role"] in read.ROLES and new["role"] not in read.MANY:
                    for i, r in enumerate(t["roles"]):  # each of these can be one column only
                        if r["role"] == new["role"] and i != at:
                            t["roles"][i] = {"role": "variable", "unsure": True}
                t["roles"][at] = new
                if not state.get("stage_set"):
                    state["stage"] = _stage(state)
                said = {"variable": "a variable of your own", "skip": "left out", "result": f"{new.get('outcome') or 'the main outcome'}, {read.WHAT.get(new.get('what', ''), '')}{', treatment' if new.get('side') == 'treat' else ', control' if new.get('side') else ''}"}
                return f"Column “{t['columns'][at]}” is {said.get(new['role']) or read.ROLES[new['role']].lower()}"
        raise ValueError("This column is not in the import.")
    if kind == "sheet":
        f = _file(state, change.get("file"))
        f["sheets"][int(change["sheet"])]["used"] = value is True
        if not state.get("stage_set"):
            state["stage"] = _stage(state)
        return f"The sheet is {'used' if value is True else 'left out'}"
    if kind == "file":
        f = _file(state, change.get("file"))
        if "search" in change:
            f["search"] = change["search"] is True
        if "every" in change:
            if change["every"] not in ("", "include", "exclude"):
                raise ValueError("Request refused.")
            f["every"], f["level"] = change["every"], ""
        if "bias" in change:
            if change["bias"] not in TOOLS or TOOLS[change["bias"]].kind != BIAS:
                raise ValueError("Choose a tool for risk of bias.")
            f["bias"] = change["bias"]
        if "source" in change:
            f["source"] = SourceDB(change["source"]).value
        if "date" in change:
            f["date"] = _date(change["date"])
        if "query" in change:
            f["query"] = _text(change["query"], 5000)
        if "found" in change:
            f["found"] = None if change["found"] in (None, "") else _whole_number(change["found"])
        said = "holds the results of a search" if f["search"] else "holds data about papers"
        return f"{f['name']} {said}" + ({"include": ", all included", "exclude": ", all excluded"}.get(f["every"], ""))
    if kind == "remove":
        f = _file(state, change.get("file"))
        state["files"].remove(f)
        if not state.get("stage_set"):
            state["stage"] = _stage(state) if state["files"] else None
        return f"{f['name']} is left out"
    if kind in ("word", "arm"):
        word = _text(change.get("name")).lower()
        if not word or value not in (DECISIONS if kind == "word" else ("treat", "control")):
            raise ValueError("Say what this word means.")
        state["words" if kind == "word" else "arms"][word] = value
        return f"“{word}” means {_SAID.get(str(value), value)}"
    if kind == "pick":
        state["picks"][str(change.get("paper"))] = str(value)
        return "The row is chosen"
    if kind == "checked":
        known = set(state["checked"])
        state["checked"] = sorted(known | {str(change.get("name"))} if value is True else known - {str(change.get("name"))})
        return "Checked in the paper"
    if kind == "rest":
        if value not in ("open", "exclude"):
            raise ValueError("Request refused.")
        state["rest"] = value
        return "Papers without a decision were excluded by title and abstract" if value == "exclude" else "Papers without a decision are screened here"
    if kind == "decision":
        if value not in DECISIONS or change.get("level") not in ("abstract", "fulltext"):
            raise ValueError("Say whether the paper was included or excluded.")
        state["decisions"][str(change["paper"])] = {"decision": value, "level": change["level"], "reason": _text(change.get("text"))}
        return f"{change.get('label') or 'The paper'} is {_SAID[str(value)]}" + (f": {_text(change.get('text'))}" if change.get("text") else "")
    if kind == "search":
        name = _text(change.get("name"), 80)
        if not name:
            raise ValueError("Name the database.")
        row = {"source": name, "date": _date(change.get("date")), "query": _text(change.get("text"), 5000), "found": None if change.get("count") in (None, "") else _whole_number(change["count"])}
        state["searches"] = [s for s in state["searches"] if s["source"].lower() != name.lower()] + ([] if value == "remove" else [row])
        return f"You searched {name}" + (f" on {row['date']}" if row["date"] else "") + (f" and found {row['found']:,}" if row["found"] is not None else "") if value != "remove" else f"{name} is taken off"
    if kind == "count":
        if change.get("name") not in COUNTS:
            raise ValueError("Request refused.")
        if change.get("count") in (None, ""):
            state["counts"].pop(change["name"], None)
            return "The number is taken off"
        state["counts"][change["name"]] = _whole_number(change["count"])
        return f"{_COUNT_NAMES[change['name']]}: {state['counts'][change['name']]:,}"
    if kind == "design":
        d, name = state["design"], str(change.get("name"))
        if name == "framework":
            if value not in FRAMEWORKS:
                raise ValueError("Choose the type of question.")
            d["framework"] = value
        elif name in ("inclusion", "exclusion"):
            d[name] = [t for r in (value if isinstance(value, list) else str(value or "").splitlines()) if (t := _text(r, 500))][:60]
        elif name in ("start_year", "end_year"):
            d[name] = setup._year(value, "The year")
        elif name in ("title", "question", "outcome") or any(name in fields_of(f) for f in FRAMEWORKS):
            d[name] = _text(value, 200 if name == "title" else 2000)
        else:
            raise ValueError("This is not a part of the design.")
        return f"{name.replace('_', ' ').capitalize()} is noted"
    if kind == "rule":
        name, rule = change.get("name"), _text(value, 500)
        if name not in ("inclusion", "exclusion") or not rule:
            raise ValueError("Request refused.")
        if rule.lower() not in [r.lower() for r in state["design"].get(name) or []]:
            state["design"][name] = [*(state["design"].get(name) or []), rule]
        return f"{'Include' if name == 'inclusion' else 'Exclude'} if: {rule}"
    if kind == "reviewer":
        state["name"] = _text(value, 200)
        return f"Your name is {state['name']}"
    raise ValueError("Request refused.")


_SAID = {"include": "included", "exclude": "excluded", "not_retrieved": "not retrieved", "open": "not decided yet", "treat": "the treatment group", "control": "the control group"}
_COUNT_NAMES = {"duplicates": "Duplicates removed", "excluded_abstract": "Excluded by title and abstract", "not_retrieved": "Full texts not retrieved", "excluded_fulltext": "Excluded by full text"}


def _file(state: dict[str, Any], fid: Any) -> dict[str, Any]:
    for f in state["files"]:
        if f["id"] == fid:
            found: dict[str, Any] = f
            return found
    raise ValueError("This file is not in the import.")


def change(db: Database, request: Request, body: Any) -> Any:
    bid = request.path_params["bid"]
    if body.get("remove") is True:
        with _lock:
            _load(db, bid)
            shutil.rmtree(_path(db, bid), ignore_errors=True)
        return {}
    changes = body.get("changes")
    if not isinstance(changes, list) or not all(isinstance(c, dict) for c in changes):
        raise ValueError("Request refused.")
    with _lock:
        state = _open(db, bid)
        for c in changes:
            try:
                apply(state, c)
            except (KeyError, IndexError, TypeError) as exc:
                raise ValueError("Request refused.") from exc
        _save(db, bid, state)
        return _view(db, bid, state)


def look_up(db: Database, request: Request, body: Any) -> Any:
    """Title, authors and abstract of the rows that have only a DOI or a PubMed number. Only these numbers are sent."""
    from meta_engine.web import references

    bid = request.path_params["bid"]
    with _lock:
        wanted = [p.about for p in _whole(db, _open(db, bid)).papers if not p.about.get("title")]
    dois = list(dict.fromkeys(a["doi"] for a in wanted if a.get("doi")))[:200]
    pmids = list(dict.fromkeys(a["pmid"] for a in wanted if a.get("pmid") and not a.get("doi")))[:200]
    if not dois and not pmids:
        raise ValueError("These rows have no DOI and no PubMed number to look up.")
    records, _ = references._look_up(dois, pmids)
    if not records:
        raise ValueError("None of these numbers was found.")
    with _lock:
        state = _open(db, bid)
        file = _add_tables(state, "Looked up", [read.references(records)], True)
        file["search"] = False
        file["every"] = ""
        file["looked_up"] = True
        _save(db, bid, state)
        return _view(db, bid, state)


# --- The chat ------------------------------------------------------------------------------------


class Change(BaseModel):
    """Flat on purpose: small local models and the Gemini schema format handle it best."""

    do: Literal["stage", "column", "word", "arm", "decision", "search", "count", "design", "rule", "outcome", "rows", "rest", "file", "reviewer", "finish"]
    name: str | None = None
    value: str | None = None
    outcome: str | None = None
    what: str | None = None
    side: str | None = None
    level: str | None = None
    text: str | None = None
    date: str | None = None
    count: int | None = None
    columns: list[str] | None = None
    rows: list[list[str]] | None = None


class Answer(BaseModel):
    reply: str
    changes: list[Change] = Field(default_factory=list)


_FINISH = re.compile(r"^\s*(?:ok(?:ay)?,?\s*|yes,?\s*|please\s*|now\s*)*(?:bring (?:it|them|everything|all)(?: all)? in|import (?:it|them|everything|all)|start the import|run the import|finish(?: the import)?|do it|go ahead|go)(?: now| please)*[.!]*\s*$", re.I)
_DECIDED = re.compile(r"^\s*[-•*]?\s*(.{3,200}?)\s*(?:[:=,–]|\bis\b|\bwas\b|\s-\s)\s*(included?|excluded?|not retrieved|undecided|unsure)\b\s*(?:[:,(–-]|\bbecause\b|\bfor\b|\bdue to\b)?\s*(.*?)\)?\s*$", re.I)
_MEANS = re.compile(r"^\s*[“\"']?(.{1,40}?)[”\"']?\s+(?:means?|stands for|=)\s+(included?|excluded?|not retrieved|undecided|not decided(?: yet)?|unclear)\s*\.?\s*$", re.I)
_SEARCHED = re.compile(r"\bsearch(?:ed)?\s+(pubmed|medline|embase|scopus|web of science|cochrane(?: library| central)?|central|openalex|europe pmc|clinicaltrials\.gov|cinahl|psycinfo|google scholar|lilacs)\b(?:[^.\n]*?\b(\d{4}-\d\d-\d\d)\b)?(?:[^.\n]*?\b(\d[\d,]*)\s*(?:results|records|papers|hits|articles|studies|citations|references)\b)?", re.I)
_NAME = re.compile(r"^\s*(?i:my name is|i am|i'm)\s+([A-Z][\w.'’\-]+(?:\s+[A-Z][\w.'’\-]+){0,3})\s*\.?\s*$")


# What Murph asks about papers without a decision, answered in words
_REST_OUT = re.compile(r"^\W*(?:the )?(?:rest|others|other papers|papers without a decision|undecided ones|remaining(?: papers)?)\b.{0,20}\b(?:was|were|are|got)?\s*excluded\b", re.I)
_REST_HERE = re.compile(r"^\W*(?:i will |i'll |let me )?screen (?:them|the rest|those|the others) here\b", re.I)


def _by_rules(state: dict[str, Any], text: str, papers: list[_Paper] | None = None) -> list[str] | None:
    """What can be understood without an AI. None: some of it was not understood."""
    if table := read.from_text(text, loose=True):
        if len(table["rows"]) and len(table["columns"]) > 1:
            file = _add_tables(state, "Pasted in the chat", [table], False)
            return [f"{file['name']}: {len(table['rows']):,} {'row' if len(table['rows']) == 1 else 'rows'}"]
    said: list[str] = []
    left = False
    for line in [x for x in text.splitlines() if x.strip()]:
        if found := list(_SEARCHED.finditer(line)):
            said += [apply(state, {"do": "search", "name": SOURCE_NAMES.get(_source(m[1]), m[1]) if _source(m[1]) != "library" else m[1].title() if m[1].islower() else m[1], "date": m[2], "count": m[3]}) for m in found]
        elif m := _MEANS.match(line):
            said.append(apply(state, {"do": "word", "name": m[1], "value": read.meaning_of(m[2]) or "open"}))
        elif papers is not None and (m := _DECIDED.match(line)) and (paper := _named(papers, m[1])):
            reason = m[3].strip(" .)")
            meaning = read.meaning_of(m[2]) or "open"
            level = "fulltext" if state["stage"] == "final" or reason or meaning == "not_retrieved" else "abstract"
            said.append(apply(state, {"do": "decision", "paper": paper.key, "label": paper.label, "value": meaning, "level": level, "text": reason}))
        elif _REST_OUT.search(line):
            said.append(apply(state, {"do": "rest", "value": "exclude"}))
        elif _REST_HERE.search(line):
            said.append(apply(state, {"do": "rest", "value": "open"}))
        elif m := _NAME.match(line):
            said.append(apply(state, {"do": "reviewer", "value": m[1]}))
        else:
            left = True
    return None if left and papers is not None else said


def _named(papers: list[_Paper], name: str) -> _Paper | None:
    """The one paper a person means by this name, or None when none or several fit."""
    wanted = read.plain(name)
    exact = [p for p in papers if wanted in (read.plain(p.label), read.plain(p.title), read.plain(p.about.get("doi", "")))]
    if not exact and (who := read.person_year(name)):
        exact = [p for p in papers if ("who", *who) in _labels(p.about)]
    if not exact and len(wanted) > 15:
        scored = [p for p in papers if fuzz.token_set_ratio(wanted, read.plain(p.title)) >= 93]
        exact = scored
    return exact[0] if len(exact) == 1 else None


def _facts(view: dict[str, Any]) -> str:
    lines = [f"How far: {view['stage'] or 'no files yet'}"]
    for f in view["files"]:
        lines.append(f"FILE {f['name']}: {'results of a search' if f['search'] else 'data'}{', every paper ' + f['every'] + 'd' if f['every'] else ''}")
        for s in f["sheets"]:
            lines.append(f" Sheet {s['name'] or '1'}, {s['rows']} rows{'' if s['used'] else ', not used'}")
            lines += [f"  Column “{c['name']}”, first “{c['example'][:40]}”: {c['role']} {c.get('outcome', '')} {c.get('what', '')} {c.get('side', '')}".rstrip() + (" UNSURE" if c.get("unsure") else "") for c in s["columns"][:60]]
    lines += [f"Word “{x['word']}” in {x['papers']} papers: {x['means'] or 'not known'}" for x in view["words"][:20]]
    lines += [f"Group “{a['word']}”: {a['side']}" for a in view["arms"][:10]]
    lines += [f"TO LOOK AT{' FIRST' if i['sure'] else ''}: {i['text']}. {i['why']}" for i in view["issues"][:12]]
    lines += [f"{e['label']}: {e['value'] or 'not given'}" for e in view["design"]["elements"]]
    lines += [f"Include if: {r}" for r in view["design"]["inclusion"]] + [f"Exclude if: {r}" for r in view["design"]["exclusion"]]
    lines += [f"Search: {s['source']}, {s['date'] or 'no date'}, {s['found'] if s['found'] is not None else 'number not given'}" for s in view["searches"]]
    lines += [f"{_COUNT_NAMES[k]}: {v}" for k, v in view["counts"].items()]
    lines.append("Result: " + ", ".join(f"{k} {v}" for k, v in view["summary"].items()))
    return "\n".join(lines)


def _from_ai(state: dict[str, Any], c: Change, said_by_person: str, papers: list[_Paper]) -> str | None:
    """One change the AI understood, held against what is there and what the person wrote."""
    name, value = _text(c.name), _text(c.value, 2000)
    if c.do == "column":
        for f, t in _tables(state):
            for i, column in enumerate(t["columns"]):
                if read.plain(column) == read.plain(name):
                    return apply(state, {"do": "column", "file": f["id"], "sheet": f["sheets"].index(t), "column": i, "role": value, "outcome": c.outcome, "what": c.what, "side": c.side or "", "name": column})
        raise ValueError(f"There is no column “{name}”.")
    if c.do == "decision":
        paper = _named(papers, name)
        if paper is None:
            raise ValueError(f"I cannot tell which paper “{name}” is.")
        level = c.level if c.level in ("abstract", "fulltext") else "fulltext" if state["stage"] == "final" or c.text else "abstract"
        return apply(state, {"do": "decision", "paper": paper.key, "label": paper.label, "value": value, "level": level, "text": c.text})
    if c.do == "file":
        file = next((f for f in state["files"] if read.plain(f["name"]) == read.plain(name) or read.plain(name) in read.plain(f["name"])), None)
        if not file:
            raise ValueError(f"There is no file “{name}”.")
        return apply(state, {"do": "file", "file": file["id"], **({"every": value} if value in ("include", "exclude") else {"search": value == "search"})})
    if c.do in ("search", "count"):
        if c.count is not None and str(c.count) not in re.sub(r"(?<=\d),(?=\d)", "", said_by_person):
            raise ValueError(f"I did not find the number {c.count} in what you wrote.")
        return apply(state, {"do": c.do, "name": name, "text": c.text, "date": c.date, "count": c.count})
    if c.do == "outcome":
        return apply(state, {"do": "design", "name": "outcome", "value": name})
    if c.do == "rows":
        columns = [_text(x, 100) for x in c.columns or []]
        rows = [[_text(x) for x in r][:len(columns)] + [""] * (len(columns) - len(r)) for r in c.rows or [] if isinstance(r, list)]
        plain = read.plain(said_by_person)
        if invented := next((x for r in rows for x in r if x and read.plain(x) not in plain), None):
            raise ValueError(f"I did not find “{invented[:40]}” in what you wrote, so I added nothing. Paste the table itself.")
        if len(columns) < 1 or not rows:
            raise ValueError("I found no rows in what you wrote.")
        table = {"name": "", "columns": columns, "rows": rows, "at": list(range(1, len(rows) + 1)), "letters": []}
        file = _add_tables(state, "Written in the chat", [table], False)
        return f"{file['name']}: {len(rows)} {'row' if len(rows) == 1 else 'rows'}"
    if c.do == "design" and name in ("inclusion", "exclusion"):
        return apply(state, {"do": "rule", "name": name, "value": value})
    return apply(state, {"do": c.do, "name": name, "value": value})


def say(db: Database, request: Request, body: Any) -> Any:
    """One message. Clear ones are understood by fixed rules; the rest goes to the AI. With `look`, the AI looks at new files by itself."""
    bid, text, look = request.path_params["bid"], str(body.get("text") or "").strip(), body.get("look") is True
    if look:
        text = ""
    elif not text:
        raise ValueError("Type a message first.")
    if len(text) > 400_000:
        raise ValueError("This is too long for a message. Save it as a file and add that.")
    with _lock:
        state = _open(db, bid)
        whole = _whole(db, state)
        shown = {"role": "user", "text": text if len(text) < 1500 else text[:1500] + "…"}
        finish = bool(_FINISH.match(text))
        changes = [] if finish or look else _by_rules(tried := copy.deepcopy(state), text, whole.papers)
        if finish or changes:
            state = state if finish else tried
            view = _view(db, bid, state)
            reply = _finish_reply(view) if finish else _next(view)
            state["messages"] += [shown, {"role": "assistant", "text": reply, "changes": changes, **({"finish": True} if finish and view["ready"] else {})}]
            _save(db, bid, state)
            return _view(db, bid, state)
        view = _view(db, bid, state)
    settings = assistant.get_settings()
    if look and (not settings.llm_ready or not view["files"] and not view["design"]["file"]):
        return view
    if not settings.llm_ready:
        with _lock:
            state = _open(db, bid)
            found = _take_design(state, text) if len(text) > 60 or ":" in text else []
            reply = (f"I noted the {', '.join(found)}. {_next(_view(db, bid, state))}" if found else
                     "Without an AI I understand tables you paste, and lines such as “Smith 2019: excluded, wrong population”, “Inc means included”, “I searched PubMed on 2024-05-03 and found 320 results”, or “bring it in”. Everything else can be set on this page.")
            state["messages"] += [shown, {"role": "assistant", "text": reply}]
            _save(db, bid, state)
            return _view(db, bid, state)
    consent = body.get("consent") is True
    autopilot._require_ai(consent)
    talk = "\n".join(f"{'REVIEWER' if m['role'] == 'user' else 'Murph'}: {m['text']}{' (adds ' + ', '.join(m['files']) + ')' if m.get('files') else ''}" for m in state["messages"][-8:])
    rules = prompts.text("import_chat", roles=", ".join(read.ROLES), what=", ".join(read.WHAT), elements=", ".join(e["field"] for e in view["design"]["elements"]), outcome_types=", ".join(o.value for o in OUTCOME_ROLES))
    answer = autopilot._ai_call(settings, consent, f"{rules}\nIMPORT\n{_facts(view)}\nEND OF IMPORT\n\n{talk}\n{_LOOK if look else f'REVIEWER: {text[:20_000]}'}", Answer)
    with _lock:
        state = _open(db, bid)
        papers = _whole(db, state).papers
        done, refused, finish = [], [], False
        for c in answer.changes[:200]:
            if c.do == "finish":
                finish = True
                continue
            try:
                if line := _from_ai(state, c, "\n".join([*(m["text"] for m in state["messages"] if m["role"] == "user"), text]), papers):
                    done.append(line)
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                refused.append(str(exc) if type(exc) is ValueError else "One change could not be made.")
        view = _view(db, bid, state)
        reply = _text(answer.reply, 1500) or _next(view)
        finish = finish and not look  # only the person says when
        if finish:
            reply = _finish_reply(view)
        if refused:
            reply = " ".join([reply, *dict.fromkeys(refused[:4])])
        state["messages"] += [*([] if look else [shown]), {"role": "assistant", "text": reply, "changes": list(dict.fromkeys(done)), **({"finish": True} if finish and view["ready"] else {})}]
        _save(db, bid, state)
        return _view(db, bid, state)


_LOOK = "The reviewer just added the files above. Correct only columns marked UNSURE and words that are not known, and only when their meaning is clear. Take the design from what the reviewer wrote. Then say in \"reply\" what you see and ask the one question that matters most."


def _next(view: dict[str, Any]) -> str:
    if not view["files"]:
        return "Now attach your files, or paste your table here."
    if first := next((i for i in view["issues"] if i["sure"]), None):
        return f"Next: {first['text']}. {first['why']}"
    if first := next((i for i in view["issues"] if i["kind"] in ("word", "loose", "bias", "rest")), None):
        return f"Look at this: {first['text']}. {first['why']}"
    return "I see nothing that stops you. Say “bring it in” when it looks right."


def _finish_reply(view: dict[str, Any]) -> str:
    if not view["ready"]:
        return _next(view)
    s = view["summary"]
    if view["stage"] == "papers":
        return f"This brings in {s['papers']:,} papers to screen. Confirm it with the button."
    parts = [f"{s['papers']:,} papers", f"{s['included']:,} of them included", f"{s['values']:,} values"] + ([f"{s['judged']:,} risk of bias {'judgement' if s['judged'] == 1 else 'judgements'}"] if s.get("judged") else [])
    return f"This brings in {_and(parts)}. Confirm it with the button."


# --- Bringing it in ------------------------------------------------------------------------------

_METHODS = {".ris": SearchMethod.RIS, ".txt": SearchMethod.RIS, ".nbib": SearchMethod.NBIB, ".bib": SearchMethod.BIB, ".xml": SearchMethod.ENDNOTE, ".enw": SearchMethod.ENDNOTE, ".csv": SearchMethod.CSV}


def _same_rule(reason: str, rules: list[str]) -> str:
    """The rule of the protocol that a reason in a file stands for, or the reason itself."""
    best = max(rules, key=lambda r: fuzz.token_set_ratio(r.lower(), reason.lower()), default="")
    return best if best and fuzz.token_sort_ratio(best.lower(), reason.lower()) >= 88 else reason


def confirm(db: Database, request: Request, body: Any) -> Any:
    """All or nothing."""
    bid = request.path_params["bid"]
    with _lock:
        state = _open(db, bid)
        if state.get("unread"):
            _take_plan(db, state, last=True)
        if body.get("name"):
            state["name"] = _text(body["name"], 200)
        w = _whole(db, state)
        if not w.papers:
            raise ValueError("There are no papers to bring in yet.")
        if first := next((i for i in w.issues if i["sure"]), None):
            raise ValueError(f"{first['text']}. {first['why']}")
        with db.transaction():
            pid = _bring(db, state, w)
            if state.get("draft") and planner.is_draft(db, state["draft"]):  # the plan went into this project
                from meta_engine.web.shelf import STATE

                db.append_audit_event(project_id=state["draft"], entity_type=STATE, entity_id=state["draft"], action="trashed")
        state["made"] = {"pid": pid, "new": not state["pid"]}
        _save(db, bid, state)
    return {"pid": pid}


def _bring(db: Database, state: dict[str, Any], w: _Whole) -> str:
    d, stage = state["design"], state["stage"] or "papers"
    reasons = sorted({r for p in w.papers for lv, (what, r) in p.decision.items() if what == "exclude" and (r or lv == "fulltext")})
    project = require_project(db, state["pid"]) if state["pid"] else None
    rules = [c.description for c in project.criteria.exclusion] if project else list(d.get("exclusion") or [])
    named = {r: _same_rule(r or NO_REASON, rules) for r in reasons}
    more = [r for r in dict.fromkeys(named.values()) if r.lower() not in [x.lower() for x in rules]]
    if project is None:
        framework = d.get("framework") if d.get("framework") in FRAMEWORKS else "pico"
        title = d.get("title") or _text(d.get("question"), 90) or re.sub(r"[_\-]+", " ", Path(state["files"][0]["name"]).stem).strip().capitalize() or "My review"
        plan = {"framework": framework, "elements": {f: d.get(f) or "" for f in fields_of(framework)}, "start_year": d.get("start_year"), "end_year": d.get("end_year"),
                "inclusion": [{"text": r} for r in [*(d.get("inclusion") or []), *([f"Study design: {d['study_design']}"] if d.get("study_design") and "study_design" not in fields_of(framework) else [])]], "exclusion": [{"text": r} for r in [*rules, *more]]}
        project, _ = create_project_with_protocol(
            db, title=title, research_question=d.get("question") or "", pico=setup._question(plan, PICO()), criteria=setup._criteria(plan, set()), amendment_note=f"From {d['file']}" if d.get("file") else "Brought in from outside Murph",
        )
    elif more:
        used = {c.code for v in db.list_protocol_versions(project.project_id) for c in (*v.criteria.inclusion, *v.criteria.exclusion)}
        listed = {k: [{"code": c.code, "text": c.description} for c in getattr(project.criteria, k)] for k in ("inclusion", "exclusion")}
        listed["exclusion"] += [{"code": "", "text": r} for r in more]
        update_project_protocol(db, project.project_id, research_question=project.research_question, pico=project.pico, criteria=setup._criteria(listed, used), amendment_note="Reasons for exclusion from an imported file")
    pid = project.project_id
    project = require_project(db, pid)
    codes = {c.description.lower(): c.code for c in project.criteria.exclusion}

    people = [r for r in db.list_reviewers(pid) if not r.is_ai]
    if state["name"] and not any(r.display_name.lower() == state["name"].lower() for r in people):
        people.insert(0, db.create_reviewer(Reviewer(project_id=pid, display_name=state["name"], role=ReviewerRole.REVIEWER_A)))
    if not people:
        raise ValueError("Enter your name. It is recorded with the decisions you bring in.")
    me = next((r for r in people if r.display_name.lower() == state["name"].lower()), people[0]).reviewer_id

    raw_of, runs = _records(db, pid, state, w)
    before = {s.study_id for s in db.list_canonical_studies(pid)}
    deduplicate_project(db, pid, auto_merge_fuzzy=False)
    study_of = {e.raw_id: e.canonical_study_id for e in db.list_dedup_log(pid)}
    fresh = {s.study_id for s in db.list_canonical_studies(pid)} - before
    for p in w.papers:
        p.study = p.study or next((study_of[r] for r in raw_of.get(p.key, []) if r in study_of), None)

    # Looked up once for all papers, because a review can hold thousands
    reports, records = db.map_study_reports(pid), {r.raw_id: r for r in db.list_raw_records(pid)}
    first_of: dict[str, str] = {}
    for e in sorted(db.list_dedup_log(pid), key=lambda e: e.match_method != "primary"):
        first_of.setdefault(e.canonical_study_id, e.raw_id)

    def report_of(study: str) -> Report:
        if study not in reports:
            reports[study] = _ensure_report_for_record(db, pid, records[first_of[study]])
        return reports[study]

    decided: Counter[str] = Counter()
    kept = set()
    events = {(e.study_id, e.stage) for e in db.list_screening_events(pid) if e.source_type.value != "ai_proposal"}
    for p in w.papers if stage != "papers" else []:
        if not p.study or (p.study, ScreeningStage.ABSTRACT) in events:
            kept.update({p.study} if p.study and p.decision else ())
            continue
        first, full = p.decision.get("abstract"), p.decision.get("fulltext")
        for level, given in ((ScreeningStage.ABSTRACT, first), (ScreeningStage.FULLTEXT, full)):
            if not given:
                continue
            what, reason = given
            if level == ScreeningStage.FULLTEXT:
                report = report_of(p.study)
                if what == "not_retrieved":
                    db.update_report_retrieval_status(report.report_id, RetrievalStatus.NOT_RETRIEVED, reason=reason or "Not given in the imported file", actor_reviewer_id=me)
                    decided["not_retrieved"] += 1
                    continue
                if report.retrieval_status != RetrievalStatus.RETRIEVED:
                    db.update_report_retrieval_status(report.report_id, RetrievalStatus.RETRIEVED, reason="", actor_reviewer_id=me)
            verdict = ScreeningVerdict.INCLUDE if what == "include" else ScreeningVerdict.EXCLUDE
            code = codes.get(named[reason].lower()) if what == "exclude" and reason in named else None
            submit_human_screening_decision(db, pid, me, level, verdict, study_id=p.study, rule_code=code, rationale=f"Decided outside Murph{': ' + reason if reason else ''}"[:1000])
            _keep_fulltext(db, pid, p.study, level, derive_screening_state(db.list_screening_events(pid, stage=level, study_id=p.study)))
            events.add((p.study, level))
            decided[("excluded_" if what == "exclude" else "included_") + level.value] += 1

    cells, left = _values(db, pid, me, w, report_of) if stage != "papers" else ({}, 0)
    judged = 0
    for p in w.papers:
        if p.bias and p.study and (value := judgement(p.bias)[0]):
            value.reviewer_id = me
            save_risk_of_bias(db, pid, p.study, value)
            judged += 1
    db.append_audit_event(project_id=pid, actor_reviewer_id=me, entity_type=LOG, entity_id=pid, action="brought", payload={
        "stage": stage, "new": not state["pid"], "files": [f["name"] for f in state["files"]], "design": d.get("file") or ("written" if d.get("text") else ""), "runs": runs, "papers": len(fresh),
        "decided": {"excluded_abstract": decided["excluded_abstract"], "not_retrieved": decided["not_retrieved"], "excluded_fulltext": decided["excluded_fulltext"], "included": decided["included_fulltext"]},
        "duplicates": sum(1 for r, m in ((e.raw_id, e.match_method) for e in db.list_dedup_log(pid)) if m != "primary" and r in {x for v in raw_of.values() for x in v}),
        "values": cells, "kept": len(kept), "left": left, "judged": judged,
    })
    if state["searches"] or state["counts"]:
        keep_numbers(db, pid, {"searches": state["searches"], "counts": state["counts"]})
    return pid


def _records(db: Database, pid: str, state: dict[str, Any], w: _Whole) -> tuple[dict[str, list[str]], dict[str, str]]:
    """The papers of a search are all recorded, so that PRISMA counts them. From a table of data only those that no search holds."""
    raw_of: dict[str, list[str]] = {}
    runs: dict[str, str] = {}
    raws: dict[str, list[RawRecord]] = {f["id"]: [] for f in state["files"]}
    made = {f["id"]: SearchRun(
        project_id=pid, source_db=SourceDB(f["source"]) if f["search"] else SourceDB.LIBRARY, method=_METHODS.get(Path(re.sub(r" \(\d+\)$", "", f["name"])).suffix.lower(), SearchMethod.XLSX), query_string=f["query"] or None,
        source_filename=f["name"], raw_hit_count=0, status=SearchRunStatus.COMPLETE, **({"executed_at": f"{f['date']}T00:00:00+00:00", "started_at": f"{f['date']}T00:00:00+00:00"} if f["date"] else {}),
    ) for f in state["files"]}
    for p in w.papers:
        rows = [r for r in p.rows if r[1]["search"]] or ([] if p.study else [next((r for r in p.rows if not r[1].get("looked_up")), p.rows[0])])
        for n, (_, f, t, i) in enumerate(rows):
            about = p.about if n == 0 else {r["role"]: t["rows"][i][c] for c, r in enumerate(t["roles"]) if r["role"] in read.ROLES}
            year = re.search(r"\d{4}", about.get("year") or "")
            run = made[f["id"]]
            raws[f["id"]].append(RawRecord(
                run_id=run.run_id, project_id=pid, source_db=run.source_db, external_id=about.get("pmid") or read.doi_of(about.get("doi") or "") or None, doi=read.doi_of(about.get("doi") or ""), pmid=normalize_pmid(about.get("pmid")),
                title=about.get("title") or p.title, abstract=about.get("abstract") or None, authors=_split_authors(about.get("authors")) or ([w0[0].capitalize()] if (w0 := read.person_year(p.label)) else []),
                year=int(year[0]) if year else int(w1[1]) if (w1 := read.person_year(p.label)) else None, journal=about.get("journal") or None, raw_payload={"from": f["name"], "row": t["at"][i], **({"study": p.about["study"]} if p.about.get("study") else {})},
            ))
            raw_of.setdefault(p.key, []).append(raws[f["id"]][-1].raw_id)
    for f in state["files"]:
        if raws[f["id"]]:
            n = len(raws[f["id"]])
            run = made[f["id"]].model_copy(update={"raw_hit_count": n, "retrieved_count": n, "imported_count": n})
            db.create_search_run(run)
            db.insert_raw_records(raws[f["id"]])
            # A reference library mixes databases, so it does not tell PRISMA what was searched
            runs[run.run_id] = "search" if f["search"] and (f["source"] != SourceDB.LIBRARY.value or state["stage"] == "papers") else "data"
    return raw_of, runs


def _type_of(values: list[str]) -> FieldDataType:
    numbers = [read.number(v) for v in values]
    if all(numbers):
        return FieldDataType.INTEGER if all(re.fullmatch(r"-?\d+", str(n)) for n in numbers) else FieldDataType.FLOAT
    return FieldDataType.STRING


def _values(db: Database, pid: str, me: str, w: _Whole, report_of: Callable[[str], Report]) -> tuple[dict[str, str], int]:
    """Values with the cell they came from. One that was confirmed in Murph before stays as it is."""
    for outcome, kind in w.outcomes.items():
        create_outcome_fields(db, pid, outcome, kind)
    fields = {f.name.lower(): f for f in db.list_extraction_fields(pid)}
    own: dict[str, list[str]] = {}
    for p in w.papers:
        for name, given in p.values.items():
            own.setdefault(name, []).append(given[0][0])
    for name, values in own.items():
        if name.lower() not in fields:
            fields[name.lower()] = db.create_extraction_field(ExtractionField(project_id=pid, name=name, data_type=_type_of(values)))
    known = {k for k, v in db.map_effective_extraction_values(pid).items() if v.is_human_verified}
    cells, left = {}, 0
    for p in w.papers:
        if not p.study or not p.values or p.decision.get("fulltext", ("",))[0] in ("exclude", "not_retrieved") or p.decision.get("abstract", ("",))[0] == "exclude":
            continue
        report = report_of(p.study).report_id
        for name, given in p.values.items():
            field, (text, _, cell) = fields[name.lower()], given[0]
            value = read.number(text) or text if field.data_type in (FieldDataType.INTEGER, FieldDataType.FLOAT) else text
            normal = validate_extracted_cell(field, raw_value=value, source_quote=None, page_number=None).normalized_value
            if (report, field.field_id) in known or normal is None:
                left += 1
                continue
            version = db.append_extraction_value_version(project_id=pid, field_id=field.field_id, report_id=report, raw_value=value, normalized_value=normal, is_human_verified=True, verified_by_reviewer_id=me, verified_at=utc_now_iso())
            cells[version.version_id] = cell
    return cells, left


# --- Afterwards ----------------------------------------------------------------------------------


def brought(db: Database, pid: str) -> list[dict[str, Any]]:
    return [e.payload | {"at": e.created_at} for e in db.list_audit_events(pid, entity_type=LOG) if e.action == "brought"]


def cells(db: Database, pid: str) -> dict[str, str]:
    """Where each imported value stood, by its version."""
    return {k: v for b in brought(db, pid) for k, v in b["values"].items()}


def keep_numbers(db: Database, pid: str, given: dict[str, Any]) -> None:
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=pid, action="numbers", payload=given)


def result(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.export.prisma import outside_numbers

    pid = request.path_params["pid"]
    require_project(db, pid)
    done = brought(db, pid)
    if not done:
        raise NotFound("Nothing was brought into this project.")
    last = done[-1]
    values = cells(db, pid)
    quoted = {v.version_id for v in db.map_effective_extraction_values(pid).values() if v.version_id in values}
    given = outside_numbers(db, pid) or {"searches": [], "counts": {}}
    return {
        "files": list(dict.fromkeys(f for b in done for f in b["files"])), "design": last["design"], "stage": last["stage"], "at": last["at"], "undo": last["new"] and len(done) == 1,
        "papers": sum(b["papers"] for b in done), "decided": {k: sum(b["decided"][k] for b in done) for k in last["decided"]}, "values": len(values), "unquoted": len(quoted), "kept": last["kept"], "left": last["left"],
        "searches": given["searches"], "counts": given["counts"], "searched": any(kind == "search" for b in done for kind in b["runs"].values()),
    }


def save_numbers(db: Database, request: Request, body: Any) -> Any:
    """The numbers of the review from before the import, for PRISMA."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    if not brought(db, pid):
        raise ValueError("Nothing was brought into this project.")
    state: dict[str, Any] = {"searches": [], "counts": {}}
    for s in body.get("searches") or []:
        apply(state, {"do": "search", "name": s.get("source"), "date": s.get("date"), "text": s.get("query"), "count": s.get("found")})
    for k, v in (body.get("counts") or {}).items():
        apply(state, {"do": "count", "name": k, "count": v})
    keep_numbers(db, pid, state)
    return result(db, request, None)


def undo(db: Database, request: Request, body: Any) -> Any:
    """Takes the new project off the list and opens the import again. The project waits in the trash."""
    from meta_engine.web.shelf import STATE, states

    pid = request.path_params["pid"]
    require_project(db, pid)
    done = brought(db, pid)
    if len(done) != 1 or not done[0]["new"]:
        raise ValueError("Only an import that made a new project can be undone.")
    with _lock:
        found = ""
        folder = _folder(db)
        for path in folder.iterdir() if folder.is_dir() else []:
            try:
                state = _load(db, path.name)
            except NotFound:
                continue
            if state["made"] and state["made"]["pid"] == pid:
                state["made"], found = None, path.name
                _save(db, path.name, state)
        if states(db).get(pid, ("active", ""))[0] != "trashed":
            db.append_audit_event(project_id=pid, entity_type=STATE, entity_id=pid, action="trashed")
    return {"id": found}


def compare(db: Database, request: Request, body: Any) -> Any:
    """Looks for each imported number in the PDF of its paper. It shows the places, and a person confirms them."""
    from meta_engine.web.server import _papers, _parse, _report_pdf

    pid = request.path_params["pid"]
    require_project(db, pid)
    where = cells(db, pid)
    fields = {f.field_id: f for f in db.list_extraction_fields(pid)}
    papers = {p["key"]: p for p in _papers(db, pid)}
    mine: dict[str, list[Any]] = {}
    checked = 0
    for (report, fid), v in db.map_effective_extraction_values(pid).items():
        if v.version_id in where and report in papers and fid in fields:
            mine.setdefault(report, []).append((fields[fid], v))
        elif v.is_human_verified and v.source_quote:
            checked += 1
    rid = request.query_params.get("paper")
    if not rid:
        return {"papers": [{"key": k, "title": papers[k]["title"], "has_pdf": papers[k]["has_pdf"], "values": len(v)} for k, v in mine.items()], "checked": checked}
    if rid not in mine:
        return {"key": rid, "values": []}
    doc = _parse(str(_report_pdf(db, pid, rid)))
    pages = [(n, _passages(doc.page_text(n) or "")) for n in range(1, doc.total_pages + 1)]
    group: dict[str, set[str]] = {}
    for f, v in mine[rid]:
        group.setdefault(f.name.rpartition(": ")[0], set()).add(str(v.raw_value))
    found = []
    for f, v in sorted(mine[rid], key=lambda x: x[0].name):
        value = str(v.raw_value)
        others = group[f.name.rpartition(": ")[0]] - {value}
        words = {w for w in re.findall(r"[a-z]{4,}", f.name.lower())} - {"treatment", "control", "events", "total"}
        best: tuple[float, int, str] | None = None
        for page, passages in pages:
            for passage in passages:
                if not _holds(passage, value):
                    continue
                low = passage.lower()
                points = 1.0 + 2 * sum(_holds(passage, o) for o in others) + sum(w in low for w in words) - len(passage) / 2000
                if best is None or points > best[0]:
                    best = (points, page, passage)
        found.append({"field": f.field_id, "name": f.name, "value": value, "cell": where[v.version_id], "page": best[1] if best else None, "quote": best[2] if best else None, "sure": bool(best and best[0] >= 2.5)})
    return {"key": rid, "title": papers[rid]["title"], "values": found, "scan": bool(doc.ocr_needed_pages)}


def _holds(passage: str, value: str) -> bool:
    if re.fullmatch(r"-?[\d.]+", value):
        plain = re.sub(r"(?<=\d),(?=\d{3}\b)", "", passage).replace("−", "-").replace("·", ".")
        same = value[:-2] if value.endswith(".0") else value
        return re.search(rf"(?<![\d.]){re.escape(same.lstrip('-'))}(?:\.?0+)?(?![\d]|\.\d)" if "." in same else rf"(?<![\d.]){re.escape(same.lstrip('-'))}(?![\d]|\.\d)", plain) is not None
    return read.plain(value) in read.plain(passage) if value else False


def _passages(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[a-z\d)%][.;])\s+(?=[A-Z(])|\n{2,}", text)]
    return [x for p in parts for x in ([p] if len(p) <= 400 else [line.strip() for line in p.split("\n")]) if len(x) > 8]
