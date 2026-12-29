"""Two people who read the values out of the papers independently. Neither sees a value of the other before both have entered theirs.

A value counts, as everywhere, once it is saved as a confirmed version. That happens by itself when both say the same, and by a joint
decision when they do not. The database hides the content of an entry until the second one is in, so no page can show it by mistake.
"""

from __future__ import annotations

from typing import Any

from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionValueVersion
from meta_engine.pipeline.extractor import check_human_value, record_human_verification
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.web.common import require_project

LOG = "own_value"


def active(db: Database, pid: str) -> dict[str, Any] | None:
    setting = db.double_screening(pid)
    return setting if setting and setting["values"] else None


def _tidy(entry: dict[str, Any]) -> str:
    """What is compared: numbers as numbers, words without capitals and extra spaces, and every way of saying "not reported" as one."""
    if not entry["present"]:
        return ""
    text = " ".join(str(entry["normalized"] if entry["normalized"] is not None else entry["value"]).lower().split())
    try:
        return repr(float(text))
    except ValueError:
        return text


def alike(pair: dict[str, dict[str, Any]]) -> bool:
    return len({_tidy(e) for e in pair.values()}) == 1


def _setting(db: Database, pid: str) -> tuple[list[str], str] | None:
    """The present two people and since when, or the last two when it was turned off."""
    for e in reversed(db.list_audit_events(pid, entity_type="double_screening")):
        if e.payload.get("reviewers"):
            return (list(e.payload["reviewers"]), e.payload.get("since") or e.created_at) if e.payload.get("values") else None
    return None


def entries(db: Database, pid: str) -> dict[tuple[str, str], dict[str, dict[str, Any]]]:
    """By owner (a paper or a further result of it) and field: the entry of each person as it was when the second one came in."""
    setting = _setting(db, pid)
    found: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    if not setting:
        return found
    who, since = setting
    for e in db.list_audit_events(pid, entity_type=LOG):
        owner, _, field = e.entity_id.partition("|")
        pair = found.setdefault((owner, field), {})
        if e.created_at >= since and e.actor_reviewer_id in who and len(pair) < 2:
            pair[str(e.actor_reviewer_id)] = e.payload
    return {k: v for k, v in found.items() if v}


def save(
    db: Database, pid: str, field_id: str, reviewer_id: str, *, report_id: str, research_study_id: str | None, raw_value: str,
    source_quote: str | None, page_number: int | None, parsed_doc: ParsedDocument | None, made: dict[str, Any] | None = None,
) -> ExtractionValueVersion | None:
    """Saves a value of one person. It counts at once, or waits for the second person when two read independently: then the answer is None.

    `made` says how the value was calculated, if it was.
    """
    given: dict[str, Any] = {
        "report_id": report_id, "research_study_id": research_study_id, "raw_value": raw_value, "source_quote": source_quote, "page_number": page_number,
    }

    def confirm() -> ExtractionValueVersion:
        version, _ = record_human_verification(db, pid, field_id, reviewer_id, **given, parsed_doc=parsed_doc)
        if made:
            db.append_audit_event(project_id=pid, actor_reviewer_id=reviewer_id, entity_type="conversion", entity_id=version.version_id, action="calculated", payload=made)
        return version

    double, owner = active(db, pid), research_study_id or report_id
    if not double:
        return confirm()
    with db.transaction():
        known = (db.map_result_values(pid) if research_study_id else db.map_effective_extraction_values(pid)).get((owner, field_id))
        pair = entries(db, pid).get((owner, field_id), {})
        # Confirmed before, or both have entered theirs and can see them: from here on it is a joint decision
        if (known and known.is_human_verified) or len(pair) == 2:
            return confirm()
        if reviewer_id not in double["reviewers"]:
            names = " and ".join(r.display_name for i in double["reviewers"] if (r := db.get_reviewer(i)))
            raise ValueError(f"In this project {names} read the values independently. Choose one of these names first.")
        checked = check_human_value(db, pid, field_id, reviewer_id, raw_value=raw_value, source_quote=source_quote, page_number=page_number, parsed_doc=parsed_doc)
        entry = given | {"value": raw_value, "normalized": checked.normalized_value, "present": checked.value_state.value == "present", "scan": parsed_doc is None and bool(source_quote), "made": made}
        db.append_audit_event(project_id=pid, actor_reviewer_id=reviewer_id, entity_type=LOG, entity_id=f"{owner}|{field_id}", action="entered", payload=entry)
        if set(pair) == {i for i in double["reviewers"] if i != reviewer_id} and alike(entries(db, pid)[owner, field_id]):
            return confirm()
    return None


def bring_out(db: Database, pid: str) -> None:
    """One person decides from now on, so what waited for the second person counts. Two values that differ stay open."""
    for (owner, field), pair in entries(db, pid).items():
        if len(pair) != 1:
            continue
        reviewer, e = next(iter(pair.items()))
        values = db.map_result_values(pid) if e["research_study_id"] else db.map_effective_extraction_values(pid)
        if (known := values.get((owner, field))) and known.is_human_verified:
            continue
        version, _ = record_human_verification(db, pid, field, reviewer, **{k: e[k] for k in ("report_id", "research_study_id", "raw_value", "source_quote", "page_number")})
        if e["made"]:
            db.append_audit_event(project_id=pid, actor_reviewer_id=reviewer, entity_type="conversion", entity_id=version.version_id, action="calculated", payload=e["made"])


def confirm_alike(db: Database, pid: str) -> int:
    """After the entries of both came together from two computers: the same value counts, as if it had been entered here. Returns the pairs that differ."""
    if not active(db, pid):
        return 0
    differ = 0
    for (owner, field), pair in entries(db, pid).items():
        if len(pair) != 2:
            continue
        reviewer, e = list(pair.items())[-1]
        if "report_id" not in e:
            continue
        values = db.map_result_values(pid) if e["research_study_id"] else db.map_effective_extraction_values(pid)
        if (known := values.get((owner, field))) and known.is_human_verified:
            continue
        if not alike(pair):
            differ += 1
            continue
        version, _ = record_human_verification(db, pid, field, reviewer, **{k: e[k] for k in ("report_id", "research_study_id", "raw_value", "source_quote", "page_number")})
        if e["made"]:
            db.append_audit_event(project_id=pid, actor_reviewer_id=reviewer, entity_type="conversion", entity_id=version.version_id, action="calculated", payload=e["made"])
    return differ


def shown(view: dict[str, Any], pair: dict[str, dict[str, Any]], names: dict[str, str], reviewer: str) -> dict[str, Any]:
    """A field that is not confirmed yet, as this person may see it: nothing of the other person, and no suggestion of an AI that both would follow."""
    view |= {"value": None, "quote": None, "page": None, "note": "", "checks": [], "read_twice": False, "read_once": False, "status": "empty", "opinions": []}
    if len(pair) == 2:
        view |= {"status": "differ", "note": "You two entered different values. Look at both quotes and settle it together.", "opinions": [
            {"reviewer": names.get(r, "A reviewer"), "value": e["value"] if e["present"] else "not reported", "quote": e["source_quote"], "page": e["page_number"]} for r, e in pair.items()
        ]}
    elif reviewer in pair:
        view |= {"status": "waiting", "note": "You entered your value. It stays hidden until the other person has entered theirs. Entering it again replaces it."}
    return view


def stage(db: Database, pid: str, who: list[str]) -> dict[str, Any]:
    """How many values each person entered, and how many were the same where both did."""
    from meta_engine.web import export

    fields, rows = export.rows(db, pid)
    total = sum(r["included"] for r in rows) * len(fields)
    known = {f.field_id for f in fields}
    setting = active(db, pid)
    done = dict.fromkeys(who, 0)
    if setting:
        for (_, field), people in db.who_entered_values(pid, setting["since"]).items():
            for r in people & set(who):
                done[r] += field in known
    pairs = [p for (_, field), p in entries(db, pid).items() if len(p) == 2 and field in known]
    return {"stage": "values", "name": "Values from the papers", "total": total, "done": [done[r] for r in who], "both": len(pairs), "same": sum(map(alike, pairs)), "kappa": None, "low": None, "high": None}


def table(db: Database, pid: str, names: dict[str, str], who: list[str]) -> list[list[Any]]:
    """For the Excel file: both entries of every value, and what counts now."""
    from meta_engine.pipeline.fulltext import list_fulltext_items
    from meta_engine.pipeline.results import WHOLE, list_results

    require_project(db, pid)
    fields = {f.field_id: f.name for f in db.list_extraction_fields(pid)}
    titles = {i.report.report_id: i.study.title or "Untitled" for i in list_fulltext_items(db, pid) if i.report}
    results = {r.id: r.name for found in list_results(db, pid).values() for r in found}
    values = {**db.map_effective_extraction_values(pid), **db.map_result_values(pid)}
    rows = []
    for (owner, field), pair in entries(db, pid).items():
        if len(pair) < 2 or field not in fields:
            continue
        a, b = (pair[r] for r in who)
        final = values.get((owner, field))
        said = [e["value"] if e["present"] else "not reported" for e in (a, b)]
        rows.append([titles.get(a["report_id"], "A paper"), results.get(owner, WHOLE), fields[field], said[0], a["page_number"], said[1], b["page_number"], "Yes" if alike(pair) else "No",
                     final.raw_value if final and final.is_human_verified else "Not settled yet", names.get(final.verified_by_reviewer_id or "", "") if final and final.is_human_verified and not alike(pair) else None])
    return sorted(rows, key=lambda r: (str(r[0]).lower(), r[1], r[2]))
