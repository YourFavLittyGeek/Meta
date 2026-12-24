"""A mean and SD that were calculated from what the paper gives, each saved with the numbers it came from."""

from __future__ import annotations

import math
from typing import Any

from starlette.requests import Request

from meta_engine.analysis.convert import KINDS, METHODS, NAMES, to_mean_sd
from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField
from meta_engine.pipeline.extractor import numbers_in, record_human_verification
from meta_engine.web.common import require_project

LOG = "conversion"


def saved(db: Database, pid: str) -> dict[str, dict[str, Any]]:
    """By the id of the saved value. A value that was corrected later has another id, so it is not calculated any more."""
    return {e.entity_id: e.payload for e in db.list_audit_events(pid, entity_type=LOG)}


def group_of(field: ExtractionField, fields: list[ExtractionField]) -> dict[str, ExtractionField] | None:
    """The mean, SD and N that belong together. None for any other field."""
    outcome, _, label = field.name.rpartition(": ")
    kind, comma, arm = label.partition(", ")
    names = {f.name: f for f in fields}
    found = {k: names.get(f"{outcome}: {k}{comma}{arm}") for k in ("Mean", "SD", "N")}
    if not outcome or kind not in ("Mean", "SD") or not all(found.values()):
        return None
    return {k: f for k, f in found.items() if f}


def sentence(c: dict[str, Any]) -> str:
    numbers = ", ".join(f"{NAMES[k]} {c['numbers'][k]:g}" for k in KINDS[c["kind"]][1])
    return f"Calculated from: {numbers}, N {c['n']}. {METHODS[c['kind']]}."


def convert(db: Database, request: Request, body: Any) -> Any:
    """Shows what the numbers give, and saves both values when `save` is sent."""
    from meta_engine.web.server import _parse, _report_pdf, _result, get_paper, grounded

    pid, rid = request.path_params["pid"], request.path_params["rid"]
    require_project(db, pid)
    fields = db.list_extraction_fields(pid)
    field = next((f for f in fields if f.field_id == body.get("field_id")), None)
    group = group_of(field, fields) if field else None
    if group is None:
        raise ValueError("Only the mean and SD of an outcome can be calculated.")
    kind = str(body.get("kind"))
    if kind not in KINDS:
        raise ValueError("Choose what the paper gives.")
    given = body.get("numbers") if isinstance(body.get("numbers"), dict) else {}
    try:
        numbers = {k: float(str(given.get(k)).replace(",", ".").replace("\u2212", "-")) for k in KINDS[kind][1] if str(given.get(k) or "").strip()}
        n = float(str(body.get("n") or "").strip() or "nan")
    except ValueError as exc:
        raise ValueError("Enter plain numbers.") from exc
    if not math.isfinite(n) or not n.is_integer() or n < 1:
        raise ValueError("Enter how many people are in this group.")
    made = to_mean_sd(kind, numbers, int(n))
    result = _result(db, request)
    values = db.map_result_values(pid) if result else db.map_effective_extraction_values(pid)
    known = values.get((result.id if result else rid, group["N"].field_id))
    if known and known.is_human_verified and known.normalized_value is not None and float(known.normalized_value) != n:
        raise ValueError(f"The confirmed N of this group is {known.raw_value}, not {int(n)}. Correct one of them first.")
    out: dict[str, Any] = {"mean": f"{made.mean:.6g}", "sd": f"{made.sd:.6g}", "skewed": made.skewed, "method": METHODS[kind]}
    if body.get("save") is not True:
        return out
    if made.skewed and body.get("despite_skew") is not True:
        raise ValueError("These numbers look skewed. Confirm that you want to use the calculated values all the same.")
    doc = _parse(str(_report_pdf(db, pid, rid)))
    quote, page, checked = grounded(doc, body)
    if absent := [NAMES[k] for k, v in numbers.items() if v not in numbers_in(quote)]:
        raise ValueError(f"The quote does not have the number for: {', '.join(absent)}. Select a sentence that shows all of them.")
    with db.transaction():
        for name, value in (("Mean", out["mean"]), ("SD", out["sd"])):
            version, _ = record_human_verification(
                db, pid, group[name].field_id, str(body.get("reviewer_id")), report_id=rid, research_study_id=result.id if result else None,
                raw_value=value, source_quote=quote, page_number=page, parsed_doc=checked,
            )
            db.append_audit_event(
                project_id=pid, actor_reviewer_id=str(body.get("reviewer_id")), entity_type=LOG, entity_id=version.version_id, action="calculated",
                payload={"kind": kind, "numbers": numbers, "n": int(n), "part": name, "method": METHODS[kind], "skewed": made.skewed},
            )
    return get_paper(db, request, None)
