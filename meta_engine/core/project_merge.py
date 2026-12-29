"""Two files of the same project, from two people who worked on their own computers, put together into one.

Nothing of either side is lost: what exists only in the other file is added, with its own date, so the history reads as if
both had worked in one place. Where both changed the same thing, the later change counts, and `both` says what that was.
"""

from __future__ import annotations

import json
import re
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from meta_engine.core import project_file
from meta_engine.core.normalize import normalize_doi, normalize_pmid

Rows = dict[str, list[dict[str, Any]]]
_ID = re.compile(r"[0-9a-f]{32}")
# What belongs to one computer: its name for the project, whether it is in the trash there, and the backups made there
_OWN = ("project_name", "project_state", "project_backup", "ai_mode", "advice")
_JUDGED = ("risk_of_bias", "trust", "grade")
_KEYS = {
    "projects": ("project_id",), "search_runs": ("run_id",), "raw_records": ("raw_id",), "canonical_studies": ("study_id",), "dedup_log": ("raw_id",), "screening_decisions": ("study_id", "stage"),
    "extraction_fields": ("field_id",), "extracted_values": ("study_id", "field_id"), "reviewers": ("reviewer_id",), "protocol_versions": ("protocol_version_id",), "studies": ("study_id",), "reports": ("report_id",),
    "record_report_links": ("raw_id", "report_id"), "report_study_links": ("report_id", "study_id"), "screening_events": ("event_id",), "extraction_runs": ("extraction_run_id",), "extraction_value_versions": ("version_id",),
}
_FOUND = {"retrieved": 3, "not_retrieved": 2, "sought": 1, "not_sought": 0}


def _load(path: Path) -> tuple[dict[str, Any], dict[str, list[str]], Rows]:
    about = project_file.look(path)
    columns, rows = {}, {}
    with zipfile.ZipFile(path) as z:
        for t in about["tables"]:
            columns[t], found = project_file.lines(z, t)
            rows[t] = [dict(zip(columns[t], r)) for r in found]
    return about, columns, rows


def _swap(rows: Rows, ids: dict[str, str]) -> Rows:
    """The same rows with other ids, wherever they stand, also inside the history."""
    if not ids:
        return rows
    new: Callable[[Any], Any] = lambda v: _ID.sub(lambda m: ids.get(m[0], m[0]), v) if isinstance(v, str) else v  # noqa: E731
    return {t: [{c: new(v) for c, v in r.items()} for r in found] for t, found in rows.items()}


def _same_things(mine: Rows, other: Rows) -> dict[str, str]:
    """What both made on their own but means the same: a person, a variable, or a paper that both found."""
    ids: dict[str, str] = {}

    def match(table: str, key: str, names: Callable[[dict[str, Any]], list[Any]]) -> None:
        here = {r[key] for r in mine[table]}
        there = {r[key] for r in other[table]}
        known: dict[Any, str] = {}
        for r in mine[table]:
            for name in names(r):
                known.setdefault(name, r[key])
        taken: set[str] = set()
        for r in other[table]:
            if r[key] in here:
                continue
            same = next((known[n] for n in names(r) if n in known), None)
            # Two rows of one file never become one, so nothing that this person kept apart is put together
            if same and same not in there and same not in taken:
                taken.add(same)
                ids[r[key]] = same

    def paper(r: dict[str, Any]) -> list[Any]:
        return [n for n in (("doi", normalize_doi(r["doi"])), ("pmid", normalize_pmid(r["pmid"]))) if n[1]]

    match("reviewers", "reviewer_id", lambda r: [(" ".join(str(r["display_name"]).lower().split()), r["is_ai"])])
    match("extraction_fields", "field_id", lambda r: [(" ".join(str(r["name"]).lower().split()), r["data_type"], r["unit"])])
    match("canonical_studies", "study_id", paper)
    match("reports", "report_id", paper)
    of = {r["report_id"]: r["study_id"] for r in mine["report_study_links"] if r["is_active"]}
    here = {r["study_id"] for r in mine["studies"]}
    for r in other["report_study_links"]:
        if r["report_id"] in ids and r["is_active"] and r["study_id"] not in here and ids[r["report_id"]] in of:
            ids[r["study_id"]] = of[ids[r["report_id"]]]
    return ids


def _fill(mine: dict[str, Any], other: dict[str, Any]) -> None:
    """What only the other one knows, such as the PDF or the DOI."""
    for c, v in other.items():
        if mine[c] in (None, "", "[]") and v not in (None, "", "[]"):
            mine[c] = v


def _pick(table: str, mine: dict[str, Any], other: dict[str, Any]) -> None:
    """The same row on both sides."""
    if table in ("canonical_studies", "reports", "studies"):
        if table == "reports" and _FOUND.get(other["retrieval_status"], 0) > _FOUND.get(mine["retrieval_status"], 0):
            mine["retrieval_status"], mine["retrieval_reason"] = other["retrieval_status"], other["retrieval_reason"]
        if table != "reports" and (other["status"] == "merged_duplicate" or mine["status"] == "pending_screen"):
            mine["status"] = other["status"]
        _fill(mine, other)
    elif table == "dedup_log" and other["match_method"] == "human_confirmed_merge" and mine["match_method"] != "human_confirmed_merge":
        mine.update(other)
    elif table in ("record_report_links", "report_study_links"):
        mine["is_active"] = min(mine["is_active"], other["is_active"])  # somebody took it apart
    elif table == "screening_decisions" and other["human_decision"] and (not mine["human_decision"] or other["decided_at"] > mine["decided_at"]) or table == "extracted_values" and other["verified_by_human"] and not mine["verified_by_human"]:
        mine.update({c: v for c, v in other.items() if c not in ("decision_id", "value_id")})


def _event(r: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(r[c] for c in ("entity_type", "entity_id", "action", "actor_reviewer_id", "payload_json", "created_at"))


def _by_time(shared: list[dict[str, Any]], rest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [*shared, *sorted(rest, key=lambda r: r["created_at"])]


def combine_rows(mine: Rows, other: Rows, pdfs: tuple[dict[str, str], dict[str, str]]) -> dict[str, Any]:
    """Changes `mine` into both together. Returns what came in and what both had changed."""
    other = _swap(other, _same_things(mine, other))
    pid = mine["projects"][0]["project_id"]
    new: dict[str, int] = {}
    both: list[str] = []
    before = {t: {tuple(r[k] for k in keys) for r in mine[t]} for t, keys in _KEYS.items()}
    there = {t: {tuple(r[k] for k in keys) for r in other[t]} for t, keys in _KEYS.items()}
    names = {r["study_id"]: r["title"] for r in [*other["canonical_studies"], *mine["canonical_studies"]]} | {r["report_id"]: r["title"] for r in [*other["reports"], *mine["reports"]]}
    people = {r["reviewer_id"]: r["display_name"] for r in [*other["reviewers"], *mine["reviewers"]]}
    fields = {r["field_id"]: r["name"] for r in [*other["extraction_fields"], *mine["extraction_fields"]]}
    title = lambda i: (names.get(i) or "A paper")[:120]  # noqa: E731

    # ---- What both changed since the files were the same ----
    def fresh(rows: list[dict[str, Any]], table: str, key: str, known: dict[str, set[tuple[Any, ...]]]) -> list[dict[str, Any]]:
        return [r for r in rows if (r[key],) not in known[table]]

    def last(rows: list[dict[str, Any]], key: Callable[[dict[str, Any]], Any]) -> dict[Any, dict[str, Any]]:
        return {key(r): r for r in sorted(rows, key=lambda r: r["created_at"])}

    pairs = [r for r in mine["audit_events"] if r["entity_type"] == "double_screening"]
    apart = bool(pairs and json.loads(pairs[-1]["payload_json"]).get("reviewers"))
    decided = lambda r: (r["study_id"] or r["report_id"], r["stage"], r["reviewer_id"])  # noqa: E731
    human = lambda rows: [r for r in rows if r["source_type"] != "ai_proposal"]  # noqa: E731
    a, b = (last(human(fresh(rows, "screening_events", "event_id", known)), decided) for rows, known in ((mine["screening_events"], there), (other["screening_events"], before)))
    for k in a.keys() & b.keys():
        if a[k]["decision"] != b[k]["decision"]:
            later = max(a[k], b[k], key=lambda r: r["created_at"])
            if apart:  # the other reviewer may not have decided yet, and must not read it here
                both.append(f"{title(k[0])}: {people.get(k[2] or '', 'one person')} decided differently here and in the file. The later one counts.")
                continue
            both.append(f"{title(k[0])}: {people.get(k[2] or '', 'one person')} decided “{a[k]['decision']}” here and “{b[k]['decision']}” in the file. The later one counts: “{later['decision']}”.")
    read = lambda r: (r["research_study_id"] or r["report_id"], r["field_id"])  # noqa: E731
    sure = lambda rows: [r for r in rows if r["is_human_verified"]]  # noqa: E731
    a, b = (last(sure(fresh(rows, "extraction_value_versions", "version_id", known)), read) for rows, known in ((mine["extraction_value_versions"], there), (other["extraction_value_versions"], before)))
    of = {r["study_id"]: r["report_id"] for r in [*other["report_study_links"], *mine["report_study_links"]]}
    for k in a.keys() & b.keys():
        if (x := a[k]["normalized_value"] or a[k]["raw_value"]) != (y := b[k]["normalized_value"] or b[k]["raw_value"]):
            later = max(a[k], b[k], key=lambda r: r["created_at"])
            both.append(f"{title(a[k]['report_id'] or of.get(k[0], k[0]))}, {fields.get(k[1], 'a value')}: “{x or 'not reported'}” here and “{y or 'not reported'}” in the file. The later one counts: “{later['normalized_value'] or later['raw_value'] or 'not reported'}”.")
    files = {r["report_id"]: pdfs[1].get(r["pdf_path"] or "") for r in other["reports"]}
    both += [f"{title(r['report_id'])}: the file has another PDF. The one that is here stays." for r in mine["reports"] if (own := pdfs[0].get(r["pdf_path"] or "")) and files.get(r["report_id"]) not in (None, own)]

    # ---- The plan: the latest version counts, whoever wrote it ----
    a_plans, b_plans = fresh(mine["protocol_versions"], "protocol_versions", "protocol_version_id", there), fresh(other["protocol_versions"], "protocol_versions", "protocol_version_id", before)
    if a_plans and b_plans:
        both.append("Both changed the protocol. The later version counts. Compare the versions on the Protocol page.")
    newest = max([*mine["protocol_versions"], *b_plans], key=lambda r: r["created_at"], default=None)
    if newest is not None and any(newest is r for r in b_plans):
        mine["projects"][0].update({c: newest[c] for c in ("research_question", "pico_json", "criteria_json")})

    # ---- Rows with a key of their own ----
    for t, keys in _KEYS.items():
        here = {tuple(r[k] for k in keys): r for r in mine[t]}
        for r in other[t]:
            k = tuple(r[c] for c in keys)
            if k in here:
                _pick(t, here[k], r)
            else:
                mine[t].append(r)
                here[k] = r
                new[t] = new.get(t, 0) + 1
    # A paper that both found has one first record. The other person's is a duplicate of it
    firsts: set[str] = set()
    for r in mine["dedup_log"]:
        if r["match_method"] == "primary":
            if r["canonical_study_id"] in firsts:
                r["match_method"] = "doi"
            firsts.add(r["canonical_study_id"])

    # ---- Numbered versions get their places by date ----
    for t, group in (("protocol_versions", lambda r: ()), ("extraction_value_versions", lambda r: (r["field_id"], r["report_id"], r["research_study_id"]))):
        if new.get(t):
            old = before[t]
            key = _KEYS[t][0]
            mine[t] = _by_time([r for r in mine[t] if (r[key],) in old and (r[key],) in there[t]], [r for r in mine[t] if (r[key],) not in old or (r[key],) not in there[t]])
            count: Counter[Any] = Counter()
            for r in mine[t]:
                count[group(r)] += 1
                r["version_number"] = count[group(r)]

    # ---- The history ----
    left = Counter(_event(r) for r in other["audit_events"])
    shared, rest = [], []
    for r in mine["audit_events"]:
        k = _event(r)
        if left[k] > 0:
            left[k] -= 1
            shared.append(r)
        else:
            rest.append(r)
    come = []
    for r in other["audit_events"]:
        k = _event(r)
        if left[k] > 0:
            left[k] -= 1
            if r["entity_type"] not in _OWN:
                come.append(r)
    judged = lambda rows: last([r for r in rows if r["entity_type"] in _JUDGED], lambda r: (r["entity_type"], r["entity_id"], json.loads(r["payload_json"]).get("outcome", ""), r["actor_reviewer_id"]))  # noqa: E731
    a, b = judged(rest), judged(come)
    both += [f"{title(k[1]) if k[0] != 'grade' else k[1] if not _ID.fullmatch(k[1]) else 'Certainty of an outcome'}: both judged it, in different ways. The later one counts." for k in a.keys() & b.keys() if a[k]["payload_json"] != b[k]["payload_json"]]
    if come:
        mine["audit_events"] = _by_time(shared, [*rest, *come])
    new["audit_events"] = len(come)
    assert all(r.get("project_id", pid) == pid for t in mine for r in mine[t] if t != "extracted_values")
    return {
        "papers": new.get("canonical_studies", 0), "decisions": sum(1 for r in human(mine["screening_events"]) if (r["event_id"],) not in before["screening_events"]),
        "values": sum(1 for r in sure(mine["extraction_value_versions"]) if (r["version_id"],) not in before["extraction_value_versions"]) + sum(r["entity_type"] == "own_value" for r in come),
        "judgements": sum(r["entity_type"] in _JUDGED for r in come), "history": len(come), "rows": sum(new.values()), "both": sorted(both),
        "studies": sorted({str(r["study_id"]) for r in mine["screening_events"] if r["study_id"] and (r["event_id"],) not in before["screening_events"]}),
    }


def combine(mine: Path, other: Path, target: Path | None) -> dict[str, Any]:
    """Two project files into a third one. Without a target, only what would happen."""
    here, columns, rows = _load(mine)
    there, other_columns, other_rows = _load(other)
    if here["project_id"] != there["project_id"]:
        raise ValueError("This file is another project. Both people have to start from the same project file.")
    if here["schema"] != there["schema"] or {t: set(c) for t, c in columns.items()} != {t: set(c) for t, c in other_columns.items()}:
        raise ValueError("The two computers have different versions of Murph. Update both, and save the file again.")
    if missing := set(_KEYS) - set(rows):
        raise project_file.BadBackup(f"This file has no {sorted(missing)[0].replace('_', ' ')}. Nothing was changed.")
    try:
        found = combine_rows(rows, other_rows, (here["files"], there["files"]))
    except (KeyError, TypeError, ValueError, AttributeError, AssertionError) as exc:
        raise project_file.BadBackup("This file cannot be put together with your project. Nothing was changed.") from exc
    if target is None:
        return found
    with zipfile.ZipFile(mine) as a, zipfile.ZipFile(other) as b:
        files: dict[str, Any] = {name: (b, name) for name in there["files"]} | {name: (a, name) for name in here["files"]}
        project_file.write(target, here["project_id"], here["schema"], {t: (columns[t], [[r[c] for c in columns[t]] for r in found_rows]) for t, found_rows in rows.items()}, files, [])
    return found
