"""The library as a map: every paper once, linked by similar ideas, citations and shared authors.

Ideas come from the words of titles and abstracts, on this computer and without an AI. Citations come from OpenAlex,
which gets the DOIs and PubMed numbers of the papers and nothing else. They are public, so they are kept in one file
beside the database and used for every project.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
from starlette.requests import Request

from meta_engine.analysis.dataset import list_standalone_reports
from meta_engine.connectors.openalex import OpenAlexClient, parse_openalex_work, reconstruct_abstract
from meta_engine.core.db import Database
from meta_engine.core.models import CanonicalStudy, Report, ScreeningVerdict, SearchMethod, SearchRun, SourceDB, utc_now_iso
from meta_engine.core.normalize import normalize_doi, normalize_pmid, normalize_title
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.fulltext import keep_pdf, list_fulltext_items, resolve_pdf_path
from meta_engine.pipeline.screener import derive_screening_state
from meta_engine.web import keywords
from meta_engine.web.common import require_project, surname

_AT_ONCE = 50
MOST_LOOKED_UP = 3000
MOST_MISSED = 15
_NEIGHBOURS = 4
_TAG = re.compile(r"</?[A-Za-z][^<>]{0,80}>|\bUNLABELLED:")
_STOP = set("""a about after all also among an and any are as at be been before being between both but by can compared could did do does during each
either for from group groups had has have having he her here high higher his how however if in into is it its less low lower may mean median methods
method more most no non not of on one only or other our out over patient patients per results result conclusion conclusions background objective
objectives aim aims same she significant significantly since so some study studies such than that the their them then there these they this those three
through to total trial trials two under up use used using versus very via vs was we were what when where which while who with within without would
years year months month weeks week day days data analysis effect effects associated association risk ratio confidence interval included including
participants women men people treatment control clinical outcomes outcome randomized randomised controlled increased decreased showed found based
respectively received assigned primary secondary baseline however early late first second new well further evaluated assessed performed review
systematic undergoing undergo achieve achieved followed performed therapy therapies therapeutic throughout emerging current role potential use compare comparison comparing impact efficacy safety
placebo dose administration line one-line novel recent different similar available including known whether common important need needed several
systematic research evidence improve improved improves increase reduce reduced p n ci or rr vs mg kg ml time rate rates level levels number""".split())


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


def _keys(s: CanonicalStudy | Report) -> list[str]:
    """What tells that two records are the same paper."""
    doi, pmid, title = normalize_doi(s.doi), normalize_pmid(s.pmid), normalize_title(s.title)
    return [k for k in (doi and f"doi:{doi.lower()}", pmid and f"pmid:{pmid}", len(title) > 25 and f"title:{title}|{s.year}") if k]


# ---- ideas ----------------------------------------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _ideas(texts: tuple[tuple[str, str], ...]) -> tuple[list[tuple[int, int, float]], list[list[tuple[str, float]]]]:
    """Which papers use the same telling words (pairs with a strength), and the words that stand out in each."""
    import numpy as np

    shown: dict[str, Counter[str]] = {}
    papers: list[Counter[str]] = []
    for title, abstract in texts:
        count: Counter[str] = Counter()
        for text, weight in ((title, 3), (abstract, 1)):
            before = ""
            for written in re.findall(r"[A-Za-z][A-Za-z0-9-]*[A-Za-z0-9]", _TAG.sub(" ", text)):
                word = written.lower()
                if word in _STOP or len(word) < 3:
                    before = ""
                    continue
                stem = word[:-1] if len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "is", "us")) else word
                seen_as = written if sum(ch.isupper() for ch in written) > 1 else word  # GLP-1 keeps its capitals
                for term, seen in ((stem, seen_as), (f"{before} {stem}", "")) if before else ((stem, seen_as),):
                    count[term] += weight
                    if seen:
                        shown.setdefault(term, Counter())[seen] += 1
                before = stem
        papers.append(count)
    n = len(papers)
    spread = Counter(t for p in papers for t in p)
    terms = [t for t, d in spread.most_common() if d >= 2 and (n < 12 or d <= 0.5 * n)][:4000]
    at = {t: i for i, t in enumerate(terms)}
    matrix = np.zeros((n, len(terms)), dtype=np.float32)
    for i, p in enumerate(papers):
        for t, c in p.items():
            if t in at:
                matrix[i, at[t]] = (1 + math.log(c)) * math.log(1 + n / spread[t])
    size = np.linalg.norm(matrix, axis=1, keepdims=True)
    matrix /= np.where(size == 0, 1, size)
    pairs: dict[tuple[int, int], float] = {}
    for start in range(0, n, 500):
        close = matrix[start : start + 500] @ matrix.T
        for row in range(close.shape[0]):
            i = start + row
            close[row, i] = 0
            for j in np.argsort(-close[row])[:_NEIGHBOURS]:
                if close[row, j] > 0.12:
                    pairs[(min(i, int(j)), max(i, int(j)))] = round(float(close[row, j]), 3)

    def name(term: str) -> str:
        return " ".join(shown[w].most_common(1)[0][0] if w in shown else w for w in term.split())

    best = [[(name(terms[j]), round(float(matrix[i, j]), 3)) for j in np.argsort(-matrix[i])[:16] if matrix[i, j] > 0] for i in range(n)]
    return [(i, j, w) for (i, j), w in sorted(pairs.items())], best


# ---- citations ------------------------------------------------------------------------------------------------------


def _file(db: Database) -> Path | None:
    return None if db.is_memory else db.db_path.with_name(db.db_path.name + ".citations.json")


def _saved(db: Database) -> dict[str, Any]:
    empty: dict[str, Any] = {"date": None, "works": {}, "about": {}}
    try:
        return {**empty, **json.loads(_file(db).read_text("utf-8"))}  # type: ignore[union-attr]
    except (OSError, ValueError, AttributeError):
        return empty


def _lookup_key(s: CanonicalStudy) -> str | None:
    return next((k for k in _keys(s) if not k.startswith("title:") and not re.search(r"[|,\s]", k)), None)


def _missed(papers: list[dict[str, Any]], works: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Works that several papers cite which passed screening, but that are not in the library part shown."""
    here = {works[p["key"]]["id"] for p in papers if p["key"] in works and works[p["key"]]}
    base = [p for p in papers if works.get(p["key"]) and any(v["verdict"] in ("include", "screened") for v in p["in"])]
    by: dict[str, list[str]] = {}
    for p in base:
        for w in set(works[p["key"]]["refs"]) - here:
            by.setdefault(w, []).append(p["id"])
    least = 3 if len(base) >= 6 else 2
    return sorted(((w, ids) for w, ids in by.items() if len(ids) >= least), key=lambda x: (-len(x[1]), x[0]))[:MOST_MISSED]


def look_up(db: Database, projects: list[str]) -> None:
    """Ask OpenAlex for the reference lists that are not known yet, and what is needed to show the missed papers."""
    saved = _saved(db)
    works, about = saved["works"], saved["about"]
    papers = _papers(db, projects)[0]
    new = list(dict.fromkeys(p["key"] for p in papers if p["key"] and p["key"] not in works))[:MOST_LOOKED_UP]
    client = OpenAlexClient()

    def ask(condition: str, select: str) -> list[dict[str, Any]]:
        return client._get_with_retry(client._params(**{"filter": condition, "per-page": _AT_ONCE, "select": select})).get("results") or []

    try:
        for kind in ("doi", "pmid"):
            mine = [k.partition(":")[2] for k in new if k.startswith(kind + ":")]
            for at in range(0, len(mine), _AT_ONCE):
                part = mine[at : at + _AT_ONCE]
                works.update({f"{kind}:{k}": None for k in part})  # OpenAlex may not know it: do not ask again each time
                for w in ask(f"{kind}:{'|'.join(part)}", "id,doi,ids,referenced_works"):
                    key = normalize_doi(w.get("doi")) if kind == "doi" else normalize_pmid((w.get("ids") or {}).get("pmid"))
                    if key and key.lower() in part:
                        works[f"{kind}:{key.lower()}"] = {"id": w["id"].rsplit("/", 1)[-1], "refs": [r.rsplit("/", 1)[-1] for r in w.get("referenced_works") or []]}
        scopes = [papers, *([p for p in papers if any(v["project"] == pid for v in p["in"])] for pid in projects)]
        wanted = list(dict.fromkeys(w for scope in scopes for w, _ in _missed(scope, works) if w not in about))
        for at in range(0, len(wanted), _AT_ONCE):
            for w in ask("ids.openalex:" + "|".join(wanted[at : at + _AT_ONCE]), "id,title,doi,publication_year,type,authorships,abstract_inverted_index"):
                names = [(a.get("author") or {}).get("display_name") or "" for a in w.get("authorships") or []]
                about[w["id"].rsplit("/", 1)[-1]] = {
                    "title": w.get("title"), "year": w.get("publication_year"), "doi": normalize_doi(w.get("doi")), "review": w.get("type") == "review",
                    "author": surname(names[0]) if names else "", "abstract": reconstruct_abstract(w.get("abstract_inverted_index")),
                }
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError("OpenAlex could not be reached, so the citations are not there yet. Check the internet connection and try again.") from exc
    finally:
        client.close()
    if (path := _file(db)) is not None:
        fresh = path.with_suffix(".tmp")
        fresh.write_text(json.dumps({"date": utc_now_iso(), "works": works, "about": about}), "utf-8")
        fresh.replace(path)


# ---- the map --------------------------------------------------------------------------------------------------------


def _papers(db: Database, projects: list[str]) -> tuple[list[dict[str, Any]], list[CanonicalStudy]]:
    """Every paper once, with its place and decision in each project, and one record of it for its texts."""
    papers: list[dict[str, Any]] = []
    records: list[CanonicalStudy] = []
    known: dict[str, int] = {}
    for pid in projects:
        verdicts = _verdicts(db, pid)
        pdfs = {sid: r.report_id for sid, r in db.map_study_reports(pid).items() if resolve_pdf_path(db, r)}
        for s in db.list_canonical_studies(pid):
            keys = _keys(s)
            i = next((known[k] for k in keys if k in known), None)
            if i is None:
                i = len(papers)
                papers.append({
                    "id": s.study_id, "title": s.title or "Untitled", "author": surname(s.authors[0]) if s.authors else "", "year": s.year,
                    "key": _lookup_key(s), "in": [], "pdf": None,
                })
                records.append(s)
            elif len(s.abstract or "") > len(records[i].abstract or ""):
                records[i] = s
            known.update(dict.fromkeys(keys, i))
            p = papers[i]
            p["key"] = p["key"] or _lookup_key(s)
            p["author"] = p["author"] or (surname(s.authors[0]) if s.authors else "")
            p["year"] = p["year"] or s.year
            p["in"].append({"project": pid, "id": s.study_id, "verdict": verdicts.get(s.study_id, "open")})
            if s.study_id in pdfs and not p["pdf"]:
                p["pdf"] = {"project": pid, "key": pdfs[s.study_id]}
    return papers, records


def _scope(db: Database, request: Request) -> list[str]:
    pid = request.query_params.get("project")
    if pid:
        require_project(db, pid)
        return [pid]
    return [p.project_id for p in db.list_projects()]


def get_library(db: Database, request: Request, body: Any) -> Any:
    projects = _scope(db, request)
    papers, records = _papers(db, projects)
    ideas, terms = _ideas(tuple((s.title or "", s.abstract or "") for s in records)) if papers else ([], [])
    saved = _saved(db)
    works = saved["works"]
    star = {works[p["key"]]["id"]: i for i, p in enumerate(papers) if works.get(p["key"])}
    cites = sorted({(i, star[r]) for i, p in enumerate(papers) if works.get(p["key"]) for r in works[p["key"]]["refs"] if r in star and star[r] != i})
    people: dict[str, list[int]] = {}
    for i, s in enumerate(records):
        for name in {_person(a) for a in s.authors if a.strip()}:
            people.setdefault(name, []).append(i)
    shared = Counter((a, b) for group in people.values() if len(group) <= 40 for n, a in enumerate(group) for b in group[n + 1 :])
    place = {p["id"]: i for i, p in enumerate(papers)}
    missed = [
        {"id": w, "by": [place[x] for x in by], **{k: v for k, v in saved["about"][w].items() if k != "abstract"}}
        for w, by in _missed(papers, works) if saved["about"].get(w, {}).get("title")
    ]
    names = {p.project_id: p.title for p in db.list_projects()}
    return {
        "projects": [{"id": pid, "title": names[pid]} for pid in projects],
        "papers": [{**{k: v for k, v in p.items() if k != "key"}, "terms": terms[i]} for i, p in enumerate(papers)],
        "ideas": ideas, "cites": cites, "authors": [(a, b, n) for (a, b), n in sorted(shared.items()) if n >= 2],
        "missed": missed, "date": saved["date"],
        "new": sum(1 for p in papers if p["key"] and p["key"] not in works),
        "unknown": sum(1 for p in papers if not p["key"] or (p["key"] in works and not works[p["key"]])),
    }


def find_citations(db: Database, request: Request, body: Any) -> Any:
    look_up(db, _scope(db, request))
    return get_library(db, request, None)


def _plain(text: str | None) -> str | None:
    return " ".join(_TAG.sub(" ", text).split()) or None if text else None


def get_paper(db: Database, request: Request, body: Any) -> Any:
    """The texts of one star. A missed paper has only what OpenAlex tells about it."""
    if work := request.query_params.get("work"):
        about = _saved(db)["about"].get(work)
        if not about:
            raise ValueError("This paper is not known.")
        return {"abstract": _plain(about["abstract"]), "authors": about["author"], "journal": None, "doi": about["doi"], "pmid": None, "keywords": {"include": [], "exclude": []}}
    pid = request.query_params.get("project", "")
    project = require_project(db, pid)
    study = db.get_canonical_study(request.query_params.get("id", ""))
    if study is None or study.project_id != pid:
        raise ValueError("This paper is not known.")
    return {
        "abstract": _plain(study.abstract), "authors": ", ".join(study.authors), "journal": study.journal, "doi": normalize_doi(study.doi), "pmid": study.pmid,
        "keywords": keywords.get(db, project),
    }


def add_missed(db: Database, request: Request, body: Any) -> Any:
    """Put a missed paper into a project, where it waits for screening like any other."""
    pid, work = str(body.get("project")), str(body.get("work"))
    require_project(db, pid)
    if not re.fullmatch(r"W\d+", work):
        raise ValueError("This paper is not known.")
    client = OpenAlexClient()
    try:
        found = client._get_with_retry(client._params(**{"filter": f"ids.openalex:{work}", "per-page": 1})).get("results") or []
    except httpx.HTTPError as exc:
        raise ValueError("OpenAlex could not be reached. Check the internet connection and try again.") from exc
    finally:
        client.close()
    if not found:
        raise ValueError("OpenAlex does not have this paper any more.")
    with db.transaction():
        run = db.create_search_run(SearchRun(
            project_id=pid, source_db=SourceDB.OPENALEX, method=SearchMethod.CITATIONS, query_string=f"Found through citations: {found[0].get('title')}", raw_hit_count=1,
        ))
        db.insert_raw_records([parse_openalex_work(found[0], run_id=run.run_id, project_id=pid)])
    deduplicate_project(db, pid, auto_merge_fuzzy=False)
    raw = {r.raw_id for r in db.list_raw_records(pid) if r.run_id == run.run_id}
    return {"id": next((e.canonical_study_id for e in db.list_dedup_log(pid) if e.raw_id in raw), None)}


def get_references(db: Database, request: Request, body: Any) -> Any:
    """Every paper of every project once, for the table of references, with the papers that were added as a PDF only."""
    projects = db.list_projects()
    ids = [p.project_id for p in projects]
    papers, records = _papers(db, ids)
    known = {k: i for i, s in reversed(list(enumerate(records))) for k in _keys(s)}
    rows = [{k: p[k] for k in ("id", "title", "year", "in", "pdf")} for p in papers]
    about: list[CanonicalStudy | Report] = list(records)
    for pid in ids:
        for r in list_standalone_reports(db, pid):
            keys = _keys(r)
            i = next((known[k] for k in keys if k in known), None)
            if i is None:
                i = len(rows)
                rows.append({"id": r.report_id, "title": r.title or "Untitled", "year": r.year, "in": [], "pdf": None})
                about.append(r)
                known.update(dict.fromkeys(keys, i))
            stored = resolve_pdf_path(db, r) is not None
            rows[i]["in"].append({"project": pid, "id": None, "key": r.report_id, "verdict": "added"})
            if stored and not rows[i]["pdf"]:
                rows[i]["pdf"] = {"project": pid, "key": r.report_id}
    return {
        "projects": [{"id": p.project_id, "title": p.title} for p in projects],
        "papers": [
            {**row, "authors": s.authors, "journal": s.journal, "doi": normalize_doi(s.doi), "pmid": normalize_pmid(s.pmid)}
            for row, s in zip(rows, about, strict=True)
        ],
    }


def add_pdf(db: Database, request: Request, body: bytes) -> Any:
    """The PDF of any paper of the library, whatever was decided about it."""
    pid = request.query_params.get("project", "")
    require_project(db, pid)
    return {"key": keep_pdf(db, pid, request.query_params.get("id", ""), body).report_id}


def get_missed(db: Database, request: Request, body: Any) -> Any:
    """How many papers the search of a project may have missed, for the reminder after screening."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    saved = _saved(db)
    return {"count": sum(1 for w, _ in _missed(_papers(db, [pid])[0], saved["works"]) if saved["about"].get(w, {}).get("title"))}
