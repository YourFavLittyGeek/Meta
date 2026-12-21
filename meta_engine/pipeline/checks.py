"""A second look at extracted numbers: an independent second reading by the AI, and plain arithmetic.

Both only raise questions for the reviewer. No value is ever changed or confirmed here.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField, ExtractionValueVersion, FieldDataType
from meta_engine.core.normalize import strip_code_fences
from meta_engine.pipeline.extractor import (
    GroundedFieldValue,
    ValueState,
    build_extraction_prompt,
    classify_value_state,
    compile_extraction_model,
)
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.pipeline.results import Result
from meta_engine.pipeline.screener import ScreeningBackend

NUMERIC = (FieldDataType.INTEGER, FieldDataType.FLOAT)
_ONE_GROUP = re.compile(r"\b(sub)?group\b|\barm\b|\bcases\b|\bcontrols\b", re.IGNORECASE)
_PERCENT = re.compile(r"(\d+(?:[.\u00b7]\d+)?)\s*%(?!\s*(?:CI|confidence))", re.IGNORECASE)


# --- Second reading --------------------------------------------------------------------------------


def _entity(report_id: str, result: Result | None) -> str:
    return result.id if result else report_id


def read_again(db: Database, project_id: str, report_id: str, doc: ParsedDocument, backend: ScreeningBackend, result: Result | None = None) -> None:
    """Ask for the numbers once more, in another order and without showing the first answers."""
    project = db.get_project(project_id)
    fields = [f for f in reversed(db.list_extraction_fields(project_id)) if f.data_type in NUMERIC]
    if not fields or project is None:
        return
    model, keys = compile_extraction_model(fields)
    prompt = build_extraction_prompt(project, doc, fields, keys, focus=result.name if result else None)
    answer = json.loads(strip_code_fences(backend.generate_json(prompt, model)))
    if not isinstance(answer, dict):
        raise ValueError("Extraction response must be a JSON object.")
    values = {}
    for key, field in keys.items():
        cell = GroundedFieldValue.model_validate(answer.get(key) or {})
        found = classify_value_state(cell.raw_value) == ValueState.PRESENT
        values[field.field_id] = {"value": cell.raw_value if found else None, "page": cell.page_number}
    db.append_audit_event(project_id=project_id, entity_type="second_reading", entity_id=_entity(report_id, result), action="read", payload={"values": values})


def second_readings(db: Database, project_id: str) -> dict[str, dict[str, Any]]:
    """The latest second reading, by report or result id, then by field."""
    return {e.entity_id: e.payload["values"] for e in db.list_audit_events(project_id, entity_type="second_reading")}


def _float(text: str | None) -> float | None:
    try:
        number = float((text or "").replace(",", "").replace("\u00b7", ".").replace("\u2212", "-").strip().rstrip("%"))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def compare_readings(value: ExtractionValueVersion | None, second: dict[str, Any] | None) -> tuple[str, str]:
    """('same' | 'different' | 'once' | '', what to tell the reviewer).

    A second reading that finds nothing is weak evidence: small models often miss a number that is
    there. It is reported as read once, not as a contradiction.
    """
    if second is None or value is None or value.is_human_verified:
        return "", ""
    first = value.raw_value if classify_value_state(value.raw_value) == ValueState.PRESENT else None
    again = second.get("value")
    if first is None and again is None:
        return "same", ""
    if first is not None and again is not None and (first.strip() == str(again).strip() or (_float(first) is not None and _float(first) == _float(str(again)))):
        return "same", ""
    if again is None:
        return "once", ""
    page = f" (page {second['page']})" if second.get("page") else ""
    return "different", f"The second reading gave {again}{page}."


# --- Arithmetic ------------------------------------------------------------------------------------


def check_numbers(
    fields: list[ExtractionField],
    values: dict[str, ExtractionValueVersion],
    *,
    result: Result | None = None,
    parts: list[dict[str, ExtractionValueVersion]] | None = None,
) -> dict[str, list[str]]:
    """What does not add up, by field id. `parts` are the values of the paper's separate groups."""
    found: dict[str, list[str]] = {}

    def number(f: ExtractionField | None, source: dict[str, ExtractionValueVersion] = values) -> float | None:
        v = source.get(f.field_id) if f else None
        return _float(v.normalized_value) if v and v.normalized_value is not None and f and f.data_type in NUMERIC else None

    def tell(f: ExtractionField | None, text: str) -> None:
        if f:
            found.setdefault(f.field_id, []).append(text)

    outcomes: dict[str, dict[str, ExtractionField]] = {}
    for f in fields:
        outcome, _, label = f.name.rpartition(": ")
        if outcome:
            outcomes.setdefault(outcome, {})[label] = f
        n, value = number(f), values.get(f.field_id)
        if value is None or f.data_type not in NUMERIC or classify_value_state(value.raw_value) != ValueState.PRESENT:
            continue
        if f.unit == "%" and n is not None and not 0 <= n <= 100:
            tell(f, "A percentage must be from 0 to 100.")
        about = f"{f.name} {f.description}"
        if not outcome and result is None and _ONE_GROUP.search(value.source_quote or "") and not _ONE_GROUP.search(about):
            tell(f, "The quote talks about one group. Check that the value is for the whole study.")

    for labels in outcomes.values():
        for events_label, total_label in (("Events", "Total"), ("Events, treatment", "Total, treatment"), ("Events, control", "Total, control")):
            events_field, total_field = labels.get(events_label), labels.get(total_label)
            events, total = number(events_field), number(total_field)
            if events is None or total is None:
                continue
            if events > total or total <= 0:
                tell(events_field, f"There cannot be {events:g} events among {total:g} people.")
                continue
            quote = values[events_field.field_id].source_quote or ""  # type: ignore[union-attr]
            shares = {float(p.replace("\u00b7", ".")) for p in _PERCENT.findall(quote)}
            actual = 100 * events / total
            if len(shares) == 1 and abs(actual - (share := shares.pop())) > 0.6:
                tell(events_field, f"{events:g} of {total:g} is {actual:.1f}%, but the quote says {share:g}%.")
        for label in ("Events", "Total"):
            whole = number(labels.get(label))
            each = [n for p in parts or [] if (n := number(labels.get(label), p)) is not None]
            if whole is not None and len(each) > 1 and sum(each) > whole:
                tell(labels[label], f"The separate groups add up to {sum(each):g}, more than the whole study.")
        hr, low, high = (number(labels.get(k)) for k in ("Hazard ratio", "HR 95% CI lower", "HR 95% CI upper"))
        if hr and low and high and min(hr, low, high) > 0:
            if not low < hr < high:
                tell(labels["Hazard ratio"], "The hazard ratio is not inside its interval.")
            elif abs(math.log(hr) - (math.log(low) + math.log(high)) / 2) > 0.12 * math.log(high / low) + 0.02:
                tell(labels["Hazard ratio"], "The interval is not centred on the hazard ratio. Check all three numbers.")
    return found
