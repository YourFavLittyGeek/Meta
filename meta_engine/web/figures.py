"""Values that a person reads from a figure by clicking on it in the PDF. The clicks are kept, so everybody can see where a value comes from."""

from __future__ import annotations

import re
from typing import Any

from starlette.requests import Request

from meta_engine.analysis.convert import to_mean_sd
from meta_engine.analysis.figures import BARS, Axis, hazard_ratio, mean_sd, people_from_curve
from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField
from meta_engine.web.common import require_project

BOX = {"box": ("q1", "median", "q3"), "box_all": ("min", "q1", "median", "q3", "max")}
NAMES = {
    "figure_bars": "a bar or point in a figure and its error bar", "figure_box": "a box plot in a figure", "figure_curves": "the survival curves in a figure",
}
_HR = {"hr": "Hazard ratio", "low": "HR 95% CI lower", "high": "HR 95% CI upper"}
_CAPTION = re.compile(r"^[ \t#*_]*((?:Supplementary\s+)?Fig(?:ure)?s?\.?\s*[A-Z]?\d+\w?\b[^\n]{0,200})", re.IGNORECASE | re.MULTILINE)
MOST_POINTS = 2000


def hazard_group(field: ExtractionField, fields: list[ExtractionField]) -> dict[str, ExtractionField] | None:
    """The hazard ratio and its interval that belong together. None for any other field."""
    outcome, _, label = field.name.rpartition(": ")
    names = {f.name: f for f in fields}
    found = {k: names.get(f"{outcome}: {name}") for k, name in _HR.items()}
    return {k: f for k, f in found.items() if f} if outcome and label in _HR.values() and all(found.values()) else None


def caption(text: str) -> str:
    found = _CAPTION.search(text)
    return " ".join(found[1].split()) if found else ""


def sentence(c: dict[str, Any]) -> str:
    more = {
        "figure_bars": f"The error bar shows the {BARS.get(c.get('bar', ''), '')}. N {c.get('n')}.", "figure_box": f"N {c.get('n')}. {c.get('method', '')}.",
        "figure_curves": f"{c.get('method', '')}.",
    }[c["kind"]]
    return f"Read from {NAMES[c['kind']]} by clicking on it, page {c['page']}. {more}"


def _numbers(items: Any, size: int) -> list[float]:
    try:
        row = [float(str(x).replace(",", ".").replace("\u2212", "-")) for x in items]
    except (TypeError, ValueError):
        row = []
    if len(row) != size:
        raise ValueError("Enter plain numbers.")
    return row


def _whole(value: Any, what: str) -> int:
    text = str(value if value is not None else "").strip()
    if not text.isdigit():
        raise ValueError(f"Enter {what} as a whole number.")
    return int(text)


def _curves(body: Any) -> tuple[dict[str, str], dict[str, Any]]:
    y, x = Axis(*_numbers(body.get("y"), 4)), Axis(*_numbers(body.get("x"), 4))
    percent = max(abs(y.value0), abs(y.value1)) > 1.5
    arms, notes, checks = [], [], []
    given = body.get("arms")
    if not isinstance(given, list) or len(given) != 2 or not all(isinstance(a, dict) for a in given):
        raise ValueError("Click both curves.")
    for name, arm in zip(("treatment", "control"), given, strict=True):
        if len(arm.get("points") or []) > MOST_POINTS:
            raise ValueError(f"{name.capitalize()} group: click at most {MOST_POINTS} points along a curve.")
        points = [_numbers(p, 2) for p in (arm.get("points") or [])]
        shares = [(x.read(px), y.read(py) / (100 if percent else 1)) for px, py in points]
        risk = []
        for k, (t, n) in enumerate(arm.get("risk") or []):
            if not str(t).strip():
                raise ValueError(f"{name.capitalize()} group: give a time under the figure for number at risk {k + 1} ({n}).")
            risk.append((_numbers([t], 1)[0], _whole(n, "each number at risk")))
        events = _whole(arm["events"], "the events") if str(arm.get("events") or "").strip() else None
        try:
            found_arm = people_from_curve([(t, 1 - s if body.get("rises") is True else s) for t, s in shares], risk, events)
        except ValueError as exc:
            raise ValueError(f"{name.capitalize()} group: {exc}") from exc
        arms.append(found_arm)
        if found_arm.risk_used < 2:
            notes.append(name)
        if 0 < found_arm.risk_used < len(risk):
            left = len(risk) - found_arm.risk_used
            checks.append(f"{name.capitalize()} group: {left} number{'s' if left > 1 else ''} at risk {'were' if left > 1 else 'was'} not used, because {'they lie' if left > 1 else 'it lies'} past the last click or between the same two clicks as another. Click the curve further, or more often.")
        if found_arm.check:
            checks.append(f"{name.capitalize()} group: {found_arm.check}.")
        first = min(shares, default=(1.0, 1.0))
        if first[0] <= 0.01 * max(t for t, _ in shares) and (1 - first[1] if body.get("rises") is True else first[1]) < 0.98:
            checks.append(f"{name.capitalize()} group: the curve starts {'above 0%' if body.get('rises') is True else 'below 100%'}, so the first step counts as events at time 0. Check the y axis.")
    found = hazard_ratio(*arms)
    out: dict[str, Any] = {
        "values": [["Hazard ratio", f"{found.hr:.3g}"], ["95% CI lower", f"{found.low:.3g}"], ["95% CI upper", f"{found.high:.3g}"]],
        "events": list(found.events), "method": "Guyot 2012, with a point added at each time with a number at risk, then a Cox model with one variable",
        "warning": " ".join([
            *(["Without the numbers at risk under the figure, Murph assumes that nobody left the study early. The interval is then too narrow. Type them in if the figure shows them."] if notes else []),
            *(["A curve that rises is read as 1 minus survival. With competing risks it is not, and the hazard ratio is then not the cause-specific one."] if body.get("rises") is True else []),
            *checks,
        ]),
    }
    return {"hr": out["values"][0][1], "low": out["values"][1][1], "high": out["values"][2][1]}, out


def _one_group(body: Any) -> tuple[dict[str, str], dict[str, Any]]:
    n, y = _whole(body.get("n"), "how many people are in this group"), Axis(*_numbers(body.get("y"), 4), log=body.get("log") is True)
    marks = body.get("marks") if isinstance(body.get("marks"), list) else []
    if body.get("kind") == "bars":
        if y.log:
            raise ValueError("On a logarithmic axis the two ends of an error bar are not the same distance from the mean, so one end can't give the SD. Use a linear axis, or the numbers in the text.")
        spots = _numbers(marks, 2)
        mean, sd = mean_sd(y.read(spots[0]), y.read(spots[1]), str(body.get("bar")), n)
        skewed = False
        method = {"sd": "SD from the error bar", "se": "SD = SE × √n", "ci": "SD = √n × (upper − lower) / (2 × t(0.975, n − 1))"}[str(body.get("bar"))]
    else:
        kind = "five" if body.get("whiskers") is True else "iqr"
        names = BOX["box_all" if kind == "five" else "box"]
        spots = _numbers(marks, len(names))
        made = to_mean_sd(kind, dict(zip(names, sorted(y.read(s) for s in spots), strict=True)), n)
        mean, sd, skewed, method = made.mean, made.sd, made.skewed, "Mean and SD from the median and quartiles, as for medians in the text"
    unit = max(y.step(s) for s in spots)
    return {"Mean": f"{mean:.4g}", "SD": f"{sd:.4g}"}, {
        "values": [["Mean", f"{mean:.4g}"], ["SD", f"{sd:.4g}"]], "method": method, "step": f"{unit:.2g}",
        "warning": "These numbers look skewed, so the calculated mean and SD can be wrong. Consider leaving this study out." if skewed else "",
    }


def read(db: Database, request: Request, body: Any) -> Any:
    """Shows what the clicks give, and saves the values when `save` is sent."""
    from meta_engine.web import conversions, double_values
    from meta_engine.web.server import _parse, _report_pdf, _result, get_paper, grounded

    pid, rid = request.path_params["pid"], request.path_params["rid"]
    require_project(db, pid)
    fields = db.list_extraction_fields(pid)
    field = next((f for f in fields if f.field_id == body.get("field_id")), None)
    kind = str(body.get("kind"))
    if kind not in ("bars", "box", "curves"):
        raise ValueError("Choose what the figure shows.")
    group = (hazard_group(field, fields) if kind == "curves" else conversions.group_of(field, fields)) if field else None
    if group is None:
        raise ValueError("These values cannot be read from such a figure.")
    values, out = _curves(body) if kind == "curves" else _one_group(body)
    doc, page = _parse(str(_report_pdf(db, pid, rid))), body.get("page")
    if not isinstance(page, int) or not 1 <= page <= doc.total_pages:
        raise ValueError("Click in the figure first.")
    quote = str(body.get("quote") or "").strip() or caption(doc.page_text(page) or "")
    out |= {"quote": quote, "scan": page in doc.ocr_needed_pages}
    if body.get("save") is not True:
        return out
    result = _result(db, request)
    if kind != "curves":
        known = (db.map_result_values(pid) if result else db.map_effective_extraction_values(pid)).get((result.id if result else rid, group["N"].field_id))
        if known and known.is_human_verified and known.normalized_value is not None and float(known.normalized_value) != int(body["n"]):
            raise ValueError(f"The confirmed N of this group is {known.raw_value}, not {body['n']}. Correct one of them first.")
    quote, page, checked = grounded(doc, body | {"quote": quote})
    kept = {k: body[k] for k in ("y", "x", "log", "bar", "marks", "whiskers", "arms", "rises") if k in body}
    made = {"kind": f"figure_{kind}", "page": page, "method": out["method"], **kept} | ({} if kind == "curves" else {"n": int(body["n"])})
    with db.transaction():
        for name, value in values.items():
            double_values.save(
                db, pid, group[name].field_id, str(body.get("reviewer_id")), report_id=rid, research_study_id=result.id if result else None,
                raw_value=value, source_quote=quote, page_number=page, parsed_doc=checked, made=made | {"part": name},
            )
    return get_paper(db, request, None)
