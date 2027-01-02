"""A strict reader before the review is published. Fixed rules only, no AI, so the same project always gets the same list."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from starlette.requests import Request

from meta_engine.analysis.appraisal import list_grades, list_risk_of_bias
from meta_engine.analysis.engine import is_high_risk
from meta_engine.analysis.models import ONE_GROUP, Estimator
from meta_engine.core.db import Database
from meta_engine.core.models import FieldDataType, SearchMethod, SourceDB
from meta_engine.pipeline.deduplicator import find_open_duplicate_studies
from meta_engine.pipeline.extractor import ValueState, classify_value_state, numbers_in
from meta_engine.web import accuracy, appraisal, dependencies, known, models, own_check, paper_check, screen_review
from meta_engine.web.methods import METHODS
from meta_engine.web.common import require_project

_NUMBERS = (FieldDataType.INTEGER, FieldDataType.FLOAT)
FEW_PEOPLE = 400
OLD_DAYS = 365


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count:,} {one if count == 1 else many or one + 's'}"


class _Group:
    def __init__(self, name: str) -> None:
        self.name, self.items, self.passed = name, [], []

    def add(self, must: bool, text: str, why: str, view: str | None = None, papers: list[str] | None = None) -> None:
        """`must` is something wrong. The rest is for the reviewer to think about and to report."""
        self.items.append({"must": must, "text": text, "why": why, "view": view, "papers": papers or []})

    def view(self) -> dict[str, Any]:
        return {"name": self.name, "items": sorted(self.items, key=lambda i: not i["must"]), "passed": self.passed}


def _search(db: Database, pid: str) -> _Group:
    g = _Group("Search and screening")
    runs = [r for r in db.list_search_runs(pid) if r.method not in (SearchMethod.CITATIONS,)]
    if runs:
        used = {r.source_db for r in runs if r.source_db != SourceDB.LIBRARY}
        if len(used) == 1:
            g.add(False, "Only one database was searched", "One database misses studies that others have. Guidelines ask for at least two.", "search")
        elif used:
            g.passed.append(f"{len(used)} databases were searched")
        last = max(str(r.executed_at) for r in runs)
        try:
            when = datetime.fromisoformat(last.replace("Z", "+00:00"))
            when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        except ValueError:
            when = None
        if when and datetime.now(timezone.utc) - when > timedelta(days=OLD_DAYS):
            g.add(False, f"The last search is from {when:%B %Y}", "Newer studies may exist. Journals often ask for a search from the last 12 months.", "search")
    open_pairs = find_open_duplicate_studies(db, pid)[1]
    if open_pairs:
        g.add(True, f"{_n(open_pairs, 'pair')} of papers may be the same study", "A study that counts twice makes the result wrong.", "search")
    missing = known.saved(db, pid)["missing"]
    if missing:
        g.add(False, f"{_n(len(missing), 'paper')} you named {'is' if len(missing) == 1 else 'are'} not among your records", "The search may be too narrow.", "search", missing)
    left = [p for p in paper_check.papers(db, pid) if p["verdict"] == "open"]
    if left:
        g.add(True, f"{_n(len(left), 'paper')} {'has' if len(left) == 1 else 'have'} no decision yet", "The PRISMA numbers are not final until every paper is decided on.", "screen")
    elif db.list_canonical_studies(pid):
        g.passed.append("Every paper has a decision")
    for stage, n in own_check.unfinished(db, pid).items():
        g.add(False, f"The second look at your exclusions is not finished: {_n(n, 'paper')} left", "You started to judge some of them again. Until you settle these, a paper that you would now keep stays excluded.", "fulltext" if stage == "fulltext" else "screen")
    if odd := screen_review.doubts(db, pid):
        full = [d for d in odd if d["stage"] == "fulltext"]
        g.add(False, f"{_n(len(odd), 'decision')} to look at again", "Murph found strong evidence against them in the abstract or the full text. You may be right, and then you can say so there.", "fulltext" if full else "screen", [d["title"] for d in odd])
    return g


_PAGES = {"Search": "search", "Screening": "screen", "Full text": "fulltext", "Extraction": "extract"}


def _protocol(db: Database, pid: str) -> _Group:
    g = _Group("Protocol")
    for stage, why in dependencies.stages_to_check(db, pid).items():
        g.add(True, f"{stage}: look at it again", f"{why} Change what no longer fits, or confirm above that it all still does.", _PAGES[stage])
    return g


def _papers(db: Database, pid: str, used: dict[str, list[str]]) -> tuple[_Group, dict[str, Any]]:
    """`used` names the results each study is part of."""
    g = _Group("Papers")
    rows = paper_check.papers(db, pid)
    kept = [r for r in rows if r["verdict"] != "open"]
    looked = paper_check.saved(db, pid)
    for key, who in paper_check.retracted(db, pid, {r["id"]: r["title"] for r in rows}).items():
        row = next(r for r in rows if r["id"] == key)
        inside = f" It is part of the result for {', '.join(used[key])}." if key in used else ""
        g.add(True, f"Retracted: {row['title']}", f"According to {' and '.join(who)}.{inside} Look at the notice, then decide whether to exclude it.", "fulltext" if row["verdict"] != "open" else "screen")
    for row in rows:
        for_doi = looked["papers"].get(row["id"], {}).get("differs") or []
        if for_doi:
            wrong = any(d["what"] == "Title" for d in for_doi)
            g.add(wrong, f"Its details do not fit its {'DOI' if row['doi'] else 'PubMed number'}: {row['title']}",
                  " ".join(f"{d['what']} here: {d['here']}. There: {d['there']}." for d in for_doi) + (" The number may belong to another paper." if wrong else ""), None)
    for page, split in dependencies.disagreements(db, pid).items():
        g.add(True, f"The reviewers disagree on {_n(len(split), 'paper')} in {'screening' if page == 'screen' else 'full-text review'}", "Settle it there, so that every paper has one decision.", page, split)
    early = paper_check.preprints(db, pid)
    unreviewed = [r["title"] for r in kept if r["id"] in early]
    if unreviewed:
        g.add(False, f"{_n(len(unreviewed), 'paper')} {'is a preprint' if len(unreviewed) == 1 else 'are preprints'}", "No journal has checked it yet. See if it was published since, and say in your review that you used preprints.", "fulltext", unreviewed)
    numbered = [r for r in rows if r["doi"] or r["pmid"]]
    waiting = [r for r in numbered if r["id"] not in looked["papers"]]
    unknown = [r["title"] for r in kept if r["id"] in looked["papers"] and not looked["papers"][r["id"]]["known"]]
    unnumbered = [r["title"] for r in kept if not r["doi"] and not r["pmid"]]
    if unknown:
        g.add(False, f"{_n(len(unknown), 'paper')} could not be found by {'its' if len(unknown) == 1 else 'their'} number", "So Murph cannot say whether they were retracted. Check the DOI or PubMed number, and look them up yourself.", None, unknown)
    if unnumbered:
        g.add(False, f"{_n(len(unnumbered), 'paper')} {'has' if len(unnumbered) == 1 else 'have'} no DOI or PubMed number", "Murph cannot check whether they were retracted. Look them up yourself.", None, unnumbered)
    if looked["date"] and not any(i["text"].startswith("Retracted") for i in g.items) and not waiting:
        found = sum(1 for r in numbered if looked["papers"][r["id"]]["known"])
        if found:
            g.passed.append(f"{' and '.join(looked['asked'])} mark none of the {_n(found, 'paper')} found there as retracted")
    return g, {"date": looked["date"], "asked": looked["asked"], "failed": looked["failed"], "waiting": len(waiting), "numbered": len(numbered)}


def _values(db: Database, pid: str) -> _Group:
    from meta_engine.web import bring
    from meta_engine.web.server import _papers as open_papers

    g = _Group("Extracted values")
    fields = {f.field_id: f for f in db.list_extraction_fields(pid)}
    papers = {p["key"]: p["title"] for p in open_papers(db, pid)}
    unsure: dict[str, int] = {}
    bare: list[str] = []
    brought: list[str] = []
    stood = bring.cells(db, pid)
    odd: list[str] = []
    confirmed = 0
    for (key, fid), v in db.map_effective_extraction_values(pid).items():
        if key not in papers or fid not in fields or classify_value_state(v.raw_value) != ValueState.PRESENT:
            continue
        if not v.is_human_verified:
            unsure[key] = unsure.get(key, 0) + 1
            continue
        confirmed += 1
        if fields[fid].data_type not in _NUMBERS:
            continue
        where = f"{fields[fid].name} = {v.raw_value} in {papers[key]}"
        if not (v.source_quote or "").strip():
            (brought if v.version_id in stood else bare).append(where)
        elif not numbers_in(v.raw_value or "") & numbers_in(v.source_quote or ""):
            odd.append(where)
    if unsure:
        g.add(True, f"{_n(sum(unsure.values()), 'value')} from Murph {'is' if sum(unsure.values()) == 1 else 'are'} not confirmed", "Only values you confirmed are used.", "extract", [papers[k] for k in unsure])
    if odd:
        g.add(False, f"{_n(len(odd), 'number')} {'is' if len(odd) == 1 else 'are'} not in {'its' if len(odd) == 1 else 'their'} quote", "Right if you calculated it or the paper writes it in words. Otherwise it may be a mistake.", "extract", odd)
    if bare:
        g.add(False, f"{_n(len(bare), 'number')} {'has' if len(bare) == 1 else 'have'} no quote", "Nobody can trace it back to the paper.", "extract", bare)
    if brought:
        g.add(False, f"{_n(len(brought), 'number')} {'comes' if len(brought) == 1 else 'come'} from your own file and {'has' if len(brought) == 1 else 'have'} no quote", "Murph can look for them in the PDFs, so that they can be traced back to the paper.", "compare", brought)
    if confirmed and not odd and not bare and not brought:
        g.passed.append(f"Every confirmed number has a quote that contains it ({_n(confirmed, 'value')} confirmed)")
    return g


def _results(db: Database, pid: str, results: list[Any], excluded: set[str], old: dict[str, list[str]]) -> _Group:
    g = _Group("Results")
    grades = list_grades(db, pid)
    for r in results:
        name, view = r.config.outcome_name, f"analysis/{r.analysis_id}"
        before = len(g.items)
        fixed = r.config.estimator == Estimator.FE
        pooled = r.pooled_fixed if fixed else r.pooled_random
        weight = {s.study_id: s.weight_fixed if fixed else s.weight_random for s in r.included_studies}
        labels = {s.study_id: s.label for s in r.included_studies}
        gone = [labels[s] for s in weight if s in excluded]
        if gone:
            g.add(True, f"{name}: uses {_n(len(gone), 'study', 'studies')} you excluded since", "Run this analysis again.", view, gone)
        if r.analysis_id in old and not (gone and len(old[r.analysis_id]) == 1):
            g.add(True, f"{name}: out of date", f"{' '.join(old[r.analysis_id])} Run this analysis again.", view)
        for pair in dependencies.same_people(db, pid, r):
            g.add(pair["sure"], f"{name}: {pair['a']['label']} and {pair['b']['label']} may be about the same people", f"{pair['why']} If they are, they count twice. Answer the question on the page of a new analysis.", "analysis/new")
        if r.k_included == 1:
            g.add(False, f"{name}: rests on one study", "That is no pooled result. Say so clearly.", view)
        elif r.k_included < 5:
            g.add(False, f"{name}: only {r.k_included} studies", "With so few studies, the spread between them cannot be judged well.", view)
        top = max(weight, key=lambda s: weight[s])
        if r.k_included > 2 and weight[top] > 50:
            g.add(False, f"{name}: one study carries {weight[top]:.0f}% of the weight", f"The result mostly repeats {labels[top]}.", view)
        if pooled.p_value is not None:
            flips = [e.label for e in r.leave_one_out if e.p_value is not None and (e.p_value < 0.05) != (pooled.p_value < 0.05)]
            if flips:
                g.add(False, f"{name}: the conclusion changes when one study is left out", "Significant with it and not without it, or the other way round. Report this.", view, flips)
        if r.k_included > 1 and pooled.heterogeneity.i2 >= 75:
            g.add(False, f"{name}: the studies differ a lot (I² {pooled.heterogeneity.i2:.0f}%)", "Explain why, for example with subgroups, or say that you cannot.", view)
        risky = sum(s.weight_fixed if fixed else s.weight_random for s in r.included_studies if is_high_risk(s.risk_of_bias))
        if risky >= 50:
            g.add(False, f"{name}: studies with a high risk of bias carry {risky:.0f}% of the weight", "Show the result without them too.", view)
        people = appraisal.participants(r)
        if people is not None and people < FEW_PEOPLE and r.config.outcome_type not in ONE_GROUP:
            g.add(False, f"{name}: only {people:,} people in total", f"GRADE often lowers the certainty below about {FEW_PEOPLE} people.", view)
        if r.analysis_id not in grades:
            g.add(False, f"{name}: the certainty was not rated", "Readers expect a GRADE rating for each main result.", view)
        if len(g.items) == before:
            g.passed.append(f"{name}: nothing stands out")
    return g


def _accuracy(db: Database, pid: str, g: _Group) -> None:
    runs = accuracy.latest(db, pid)
    old = accuracy.outdated(db, pid, runs)
    for r in runs:
        name, view, made = r["outcome"], f"analysis/{r['id']}", accuracy.result_of(r)
        if r["id"] in old:
            g.add(True, f"{name}: out of date", f"{' '.join(old[r['id']])} Run this analysis again.", view)
        if len(made.studies) < 10:
            g.add(False, f"{name}: only {len(made.studies)} studies for the bivariate model", "It has five unknowns, so the spread between the studies is estimated poorly.", view)
        g.add(False, f"{name}: a biostatistician should look at it", "The bivariate model in Murph equals R in tests, but no biostatistician has reviewed it. Murph also has no GRADE rating for test accuracy.", view)


def _bias(db: Database, pid: str) -> _Group:
    g = _Group("Risk of bias")
    judged = list_risk_of_bias(db, pid)
    papers = appraisal.to_judge(db, pid)
    unjudged = [p["title"] for p in papers if appraisal._subject(p) not in judged]
    if unjudged:
        g.add(True, f"{_n(len(unjudged), 'paper')} {'was' if len(unjudged) == 1 else 'were'} not judged", "Every included study needs a judgement.", "rob", unjudged)
    elif papers:
        g.passed.append("Every paper was judged")
    return g


def get(db: Database, request: Request, body: Any) -> Any:
    from meta_engine.web.starmap import _verdicts

    pid = request.path_params["pid"]
    require_project(db, pid)
    results, old = dependencies.outdated_now(db, pid)
    used: dict[str, list[str]] = {}
    for r in results:
        for s in r.included_studies:
            used.setdefault(s.study_id, []).append(r.config.outcome_name)
            if s.report_id:
                used.setdefault(s.report_id, []).append(r.config.outcome_name)
    for run in accuracy.latest(db, pid):
        for row in run["snapshot"]:
            for key in filter(None, (row["study_id"], row.get("report_id"))):
                used.setdefault(key, []).append(run["outcome"])
    papers, online = _papers(db, pid, used)
    excluded = {k for k, v in _verdicts(db, pid).items() if v == "exclude"}
    found = _results(db, pid, results, excluded, old)
    _accuracy(db, pid, found)
    for run in models.latest(db, pid):
        found.add(False, f"{run['outcome']}: a biostatistician should look at it", f"{METHODS[run['kind']][0]} in Murph equals R in tests, but no biostatistician has reviewed it. Murph has no GRADE rating for it, and does not notice when a value that you typed into its table changes in a paper.", f"analysis/{run['id']}")
    groups = [_protocol(db, pid), _search(db, pid), papers, _bias(db, pid), _values(db, pid), found]
    latest = db.get_latest_protocol_version(pid)
    fits = {"version": latest.version_number} if latest and dependencies.stages_to_check(db, pid) else None
    return {"online": online, "fits": fits, "groups": [g.view() for g in groups if g.items or g.passed]}
