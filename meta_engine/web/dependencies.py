"""What no longer fits after a change: work done under earlier rules, and results made from earlier numbers.

Everything is worked out by comparing content, not dates of saving, so confirming the same number again raises nothing.
Nothing is stored except that a person looked and says the earlier work still fits.
"""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from starlette.requests import Request

from meta_engine.analysis.dataset import (
    ARMS,
    COMBINED,
    LEFT_OUT,
    OUTCOME_ROLES,
    build_study_inputs,
    guess_field_map,
    list_standalone_reports,
    people,
)
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import MetaAnalysisResult, StudyInput
from meta_engine.core.db import Database
from meta_engine.core.models import (
    ProtocolVersion,
    ScreeningEvent,
    ScreeningStage,
    SearchMethod,
)
from meta_engine.pipeline import trials
from meta_engine.pipeline.results import list_results
from meta_engine.pipeline.screener import derive_screening_state
from meta_engine.web.common import require_project

LOG = "still_fits"
RULES, QUESTION, OUTCOME = "the reasons to include or exclude", "the question", "the outcome"


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count:,} {one if count == 1 else many or one + 's'}"


def _tidy(value: Any) -> str:
    return " ".join(str(value or "").split())


def _differences(old: ProtocolVersion, new: ProtocolVersion) -> set[str]:
    def rules(v: ProtocolVersion) -> list[tuple[str, str]]:
        return sorted((c.kind, _tidy(c.description)) for c in (*v.criteria.inclusion, *v.criteria.exclusion))

    def parts(v: ProtocolVersion) -> dict[str, str]:
        return {k: _tidy(x) for k, x in v.pico.model_dump().items() if k != "outcome"}

    found = set()
    if rules(old) != rules(new):
        found.add(RULES)
    if parts(old) != parts(new):
        found.add(QUESTION)
    if _tidy(old.pico.outcome) != _tidy(new.pico.outcome):
        found.add(OUTCOME)
    return found


class _Protocol:
    """What changed in the protocol since some work was done."""

    def __init__(self, db: Database, pid: str) -> None:
        self.versions = db.list_protocol_versions(pid)
        said = {e.entity_id for e in db.list_audit_events(pid, entity_type=LOG)}
        self.accepted = max((v.version_number for v in self.versions if v.protocol_version_id in said), default=0)
        self._known: dict[int, set[str]] = {}

    def _changed(self, version: ProtocolVersion | None) -> set[str]:
        if version is None:
            return set()
        number = max(version.version_number, self.accepted)
        if number not in self._known:
            base = next(v for v in self.versions if v.version_number == number)
            self._known[number] = _differences(base, self.versions[-1])
        return self._known[number]

    def since(self, when: str) -> set[str]:
        before = [v for v in self.versions if v.created_at <= when]
        return self._changed(before[-1] if before else None)

    def since_version(self, version_id: str | None, when: str) -> set[str]:
        known = next((v for v in self.versions if v.protocol_version_id == version_id), None)
        return self._changed(known) if known else self.since(when)


def _list(changed: set[str]) -> str:
    names = [x for x in (QUESTION, OUTCOME, RULES) if x in changed]
    text = f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else names[0]
    return f"{text[0].upper()}{text[1:]}"


def disagreements(db: Database, pid: str) -> dict[str, list[str]]:
    """Titles of the papers on which the reviewers still disagree, by the page that settles them."""
    titles = {s.study_id: s.title for s in db.list_canonical_studies(pid)}
    events: dict[tuple[ScreeningStage, str], list[ScreeningEvent]] = defaultdict(list)
    for event in db.list_screening_events(pid):
        if event.study_id in titles:
            events[event.stage, str(event.study_id)].append(event)
    found: dict[str, list[str]] = defaultdict(list)
    for (stage, study_id), history in events.items():
        if derive_screening_state(history).has_disagreement:
            found["screen" if stage == ScreeningStage.ABSTRACT else "fulltext"].append(titles[study_id])
    return found


def stages_to_check(db: Database, pid: str) -> dict[str, str]:
    """Stages whose work was done before the protocol changed, with the reason."""
    protocol = _Protocol(db, pid)
    if len(protocol.versions) < 2 or protocol.accepted == protocol.versions[-1].version_number:
        return {}
    found: dict[str, str] = {}
    runs = [r for r in db.list_search_runs(pid) if r.query_string and r.method != SearchMethod.CITATIONS]
    if runs:
        last = max(runs, key=lambda r: r.executed_at)
        changed = protocol.since_version(last.protocol_version_id, last.executed_at) - {RULES}
        if changed:
            found["Search"] = f"{_list(changed)} changed after the last search."
    events: dict[tuple[ScreeningStage, str], list[ScreeningEvent]] = defaultdict(list)
    for event in db.list_screening_events(pid):
        if event.study_id:
            events[event.stage, event.study_id].append(event)
    for stage, name in ((ScreeningStage.ABSTRACT, "Screening"), (ScreeningStage.FULLTEXT, "Full text")):
        count, all_changed = 0, set()
        for (at, _), history in events.items():
            if at != stage:
                continue
            state = derive_screening_state(history)
            counts = [state.adjudication_event] if state.adjudication_event else list(state.human_events_by_reviewer.values())
            changed = set().union(*(protocol.since_version(e.protocol_version_id, e.created_at) for e in counts)) if counts else set()
            if changed:
                count += 1
                all_changed |= changed
        if count:
            found[name] = f"{_list(all_changed)} changed after {_n(count, 'paper was', 'papers were')} decided on."
    checked = [str(v.verified_at or v.created_at) for v in db.map_effective_extraction_values(pid).values() if v.is_human_verified]
    if checked and OUTCOME in protocol.since(min(checked)):
        found["Extraction"] = "The outcome changed after values were checked."
    return found


def _same(old: Any, new: Any) -> bool:
    if isinstance(old, str) or isinstance(new, str):
        return _tidy(old) == _tidy(new)
    return old == new


def outdated(db: Database, pid: str, results: list[MetaAnalysisResult]) -> dict[str, list[str]]:
    """Why each of these results is out of date, by analysis id. Results that still fit are left out."""
    if not results:
        return {}
    protocol = _Protocol(db, pid)
    fields = db.list_extraction_fields(pid)
    parents: dict[str, str] = {}  # a further result of a paper -> the study it belongs to
    alone = {r.report_id for r in list_standalone_reports(db, pid)}
    study_of = {r.report_id: study_id for study_id, r in db.map_study_reports(pid).items()}
    separate: dict[str, bool] = {}
    for report_id, further in list_results(db, pid).items():
        for x in further:
            parents[x.id] = study_of.get(report_id, report_id)
            separate[x.id] = x.separate
    groups = trials.linked(db, pid)
    built: dict[str, list[dict[str, Any]] | None] = {}
    found: dict[str, list[str]] = {}
    for r in results:
        why: list[str] = []
        old = {str(s["study_id"]): s for s in r.input_snapshot}
        typed = all(key.startswith("typed-") for key in old)
        if old and not typed:
            kind, choices = r.config.outcome_type, defaultdict(list)
            for key in old:
                if key.endswith(COMBINED):  # arms of a trial combined into one row
                    ids = key.removesuffix(COMBINED).split("+")
                    if ids[0] in parents:
                        choices[parents[ids[0]]] += [*ids, ARMS + "combine"]
                elif key in parents:
                    choices[parents[key]].append(key)
            for study, chosen in choices.items():  # several results that share people were split
                if len(chosen) > 1 and not any(c.startswith(ARMS) for c in chosen) and not all(separate.get(c) for c in chosen):
                    chosen.append(ARMS + "split")
            owners = {parents.get(key.removesuffix(COMBINED).split("+")[0], key) for key in old}
            for group in groups:
                if len(group & owners) == 1:  # a person chose which paper of a trial gives the numbers
                    choices |= {i: [LEFT_OUT] for i in group - owners}
            settings = json.dumps([r.config.outcome_name, kind.value, bool(alone & (old.keys() | choices.keys())), choices], sort_keys=True)
            if settings not in built:
                mapping = guess_field_map(fields, r.config.outcome_name, kind)
                try:
                    built[settings] = [s.model_dump() for s in build_study_inputs(
                        db, pid, r.config.outcome_name, kind, mapping, include_standalone=json.loads(settings)[2], choices=dict(choices),
                    ).studies]
                except ValueError:
                    built[settings] = None  # its fields have other names now
            rows = built[settings]
            if rows is None:
                why.append("Murph cannot find its numbers any more, because its extraction fields were renamed or removed.")
            else:
                new = {s["study_id"]: s for s in rows}
                numbers = [*OUTCOME_ROLES[kind], "subgroup", "human_verified"]
                gone, added = [k for k in old if k not in new], [k for k in new if k not in old]
                changed = [k for k in old if k in new and any(f in old[k] and not _same(old[k][f], new[k][f]) for f in numbers)]
                judged = [k for k in old if k in new and k not in changed and "risk_of_bias" in old[k] and not _same(old[k]["risk_of_bias"], new[k]["risk_of_bias"])]
                if changed:
                    names = ", ".join(str(old[k]["label"]) for k in changed[:3])
                    why.append(f"The numbers of {_n(len(changed), 'study', 'studies')} changed ({names}{' and others' if len(changed) > 3 else ''}).")
                if gone:
                    why.append(f"{_n(len(gone), 'study is', 'studies are')} no longer included, or cannot be used any more.")
                if added:
                    why.append(f"{_n(len(added), 'study was', 'studies were')} added.")
                if judged:
                    why.append(f"The risk of bias of {_n(len(judged), 'study', 'studies')} was judged or changed.")
        if OUTCOME in protocol.since(str(r.created_at)):
            why.append("The outcome in the protocol changed.")
        if why:
            found[r.analysis_id] = why
    return found


def same_people(db: Database, pid: str, result: MetaAnalysisResult) -> list[dict[str, Any]]:
    """Papers in this result that may be about the same people, which nobody has judged."""
    parents = {x.id: rid for rid, further in list_results(db, pid).items() for x in further}
    study_of = {r.report_id: study_id for study_id, r in db.map_study_reports(pid).items()}
    papers: dict[str, dict[str, Any]] = {}
    for row in result.input_snapshot:
        key = str(row["study_id"])
        if key.startswith("typed-"):
            continue
        rid = parents.get(key)
        entry = papers.setdefault(study_of.get(rid, rid) if rid else key, {"label": str(row["label"]).partition(": ")[0], "sizes": []})
        entry["sizes"] += people(StudyInput.model_validate(row))
    return trials.open_pairs(db, pid, papers)


def outdated_now(db: Database, pid: str) -> tuple[list[MetaAnalysisResult], dict[str, list[str]]]:
    """The last analysis of each outcome, and why some of them are out of date."""
    latest = list({r.config.outcome_name.strip().lower(): r for r in list_analysis_history(db, pid)}.values())
    return latest, outdated(db, pid, latest)


def still_fits(db: Database, request: Request, body: Any) -> Any:
    """A person looked at the earlier work and says that it fits the protocol as it is now."""
    pid = request.path_params["pid"]
    require_project(db, pid)
    latest = db.get_latest_protocol_version(pid)
    reviewer = str(body.get("reviewer_id") or "")
    if latest is None or body.get("version") != latest.version_number:
        raise ValueError("The protocol changed again. Reload the page and look once more.")
    if reviewer not in {r.reviewer_id for r in db.list_reviewers(pid) if not r.is_ai}:
        raise ValueError("Enter your name first, so this is recorded under it.")
    db.append_audit_event(
        project_id=pid, actor_reviewer_id=reviewer, entity_type=LOG, entity_id=latest.protocol_version_id, action="confirmed",
        payload={"version": latest.version_number, "stages": stages_to_check(db, pid)},
    )
    return {}
