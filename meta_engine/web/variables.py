"""The variables of a project in plain words: "mean age in each group, dose, country".

What the person typed becomes rows with a type, a unit, a group and a time point, which they see and can change before
anything is added. No AI is needed for this. Variables can also be renamed, and removed with the way back open.
"""

from __future__ import annotations

import re
from typing import Any

from starlette.requests import Request

from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField
from meta_engine.pipeline.quote_checks import unit_of
from meta_engine.web.common import require_project

MOST = 60
WHO = ("each group", "treatment group", "control group")

_ARM = r"(?:groups?|arms?)"
_GROUPS = (
    ("each group", rf"(?:in|for|of|from|by|per)\s+(?:the\s+)?(?:each|every|both|all|per|two|study|(?:treatment|intervention)\s+and\s+(?:the\s+)?(?:control|placebo))\s*(?:study\s+|treatment\s+)?{_ARM}|(?:by|per)\s+{_ARM}|in\s+(?:the\s+)?{_ARM}"),
    ("control group", rf"(?:in|for|of|from)\s+(?:the\s+)?(?:controls?|placebo|comparison|comparator)(?:\s+{_ARM})?"),
    ("treatment group", rf"(?:in|for|of|from)\s+(?:the\s+)?(?:treatment|intervention|treated|experimental|active)\s+{_ARM}"),
)
_COUNT = r"(?:\d+|one|two|three|four|six|twelve)"
_WHEN = re.compile(
    rf"\b(?:measured\s+)?(?:(at)\s+(?:the\s+)?(baseline|discharge|admission|enrol?lment|(?:the\s+)?end\s+of\s+(?:the\s+)?(?:study|treatment|follow-?up)|(?:last|final|longest)\s+follow-?up|follow-?up)|(at|after|within)\s+({_COUNT}[\s-]*(?:hours?|days?|weeks?|months?|years?)))(?:\s+(?:of\s+)?follow-?up)?\b", re.I,
)
# Words, type, unit, what to look for, and whether it is measured in people (so that "in each group" can belong to it)
_KNOWN: tuple[tuple[str, str, str, str, bool], ...] = (
    (r"\bp[- ]?values?\b|\bconfidence interval|\b95\s*% ?ci\b", "text", "", "", True),
    (r"\bregistration\b|\btrial (?:number|id)\b", "text", "", "The registration number of the trial, such as NCT and eight digits.", False),
    (r"\bcountr(?:y|ies)\b", "text", "", "The country or countries where the people were recruited.", False),
    (r"\b(?:study |trial )?design\b|\btype of study\b|\bstudy type\b", "text", "", "How the study was done, such as randomised trial or cohort.", False),
    (r"\bdos(?:e|es|age)\b", "text", "", "The dose with its unit and how often it is given.", False),
    (r"\bfund(?:ing|er|ers)\b|\bsponsors?\b", "text", "", "Who paid for the study.", False),
    (r"\b(?:year of (?:publication|study)|publication year)\b|^years?$", "whole number", "", "The year of publication." , False),
    (r"\b(?:blind(?:ed|ing)|randomi[sz]ed|intention[- ]to[- ]treat|ethics approval|whether)\b", "yes or no", "", "", False),
    (r"\bauthors?\b|\bjournal\b|\bsetting\b|\bhospital\b|\bcriteria\b|\bdefinition\b|\bconclusions?\b|\bdrugs?\b|\bcomparator\b|\bintervention\b|\bmethods?\b|\bside effects\b|\badverse (?:events|effects)\b(?!.*\bnumber)|\blimitations?\b|\boutcomes?\b", "text", "", "", False),
    (r"\bsample size\b|\bnumber of (?:patients|participants|people|subjects)\b|^n$", "whole number", "", "The number of people.", True),
    (r"\bnumber of\b|\bno\. of\b|\bhow many\b|\bcount\b|\bevents\b|\bdeaths\b", "whole number", "", "", True),
    (r"\bmortality\b|\bsurvival\b(?!.*\btime)", "number", "%", "", True),
    (r"\bage\b", "number", "years", "", True),
    (r"\b(?:female|women|girls)\b", "number", "%", "The percentage of women.", True),
    (r"\b(?:males?|men|boys)\b", "number", "%", "The percentage of men.", True),
    (r"^(?:sex|gender)\b", "number", "%", "The percentage of women.", True),
    (r"\bbmi\b|\bbody mass index\b", "number", "kg/m2", "", True),
    (r"\bweight\b", "number", "kg", "", True),
    (r"\bheight\b", "number", "cm", "", True),
    (r"\bblood pressure\b|\b[sd]bp\b", "number", "mmHg", "", True),
    (r"\bheart rate\b", "number", "beats per minute", "", True),
    (r"\b(?:length of (?:hospital )?stay|hospital stay)\b", "number", "days", "", True),
    (r"%|\bpercent(?:age)?\b|\bproportion\b|\bprevalence\b|\b(?:mortality|response|dropout|event|success|infection|complication) rate\b", "number", "%", "", True),
    (r"\b(?:mean|average|median|sd|standard deviation|score|level|ratio|index|difference|duration|time to|length|hba1c|ldl|hdl|cholesterol|glucose|creatinine|ha?emoglobin|crp|egfr|volume|concentration|change in)\b", "number", "", "", True),
)
_KINDS = ("text", "number", "whole number", "yes or no", "choice")
_KEEP_TOGETHER = re.compile(r"\b(means?|medians?|treatment|intervention|sensitivity|inclusion|before|benefits|type|name)\s+and\s+(sds?|standard deviations?|iqrs?|ranges?|control|placebo|specificity|exclusion|after|harms|dose|year)\b", re.I)


def split(text: str) -> list[str]:
    """The items of a list, at commas, lines and "and", but not inside brackets."""
    held: list[str] = []
    text = re.sub(r"\([^()]*\)", lambda m: held.append(m[0]) or f"\x00{len(held) - 1}\x00", text)
    text = _KEEP_TOGETHER.sub("\\1 \x01 \\2", text)
    parts = re.split(r"[,;\n\u2022]|\s+(?:and|as well as|plus|&)\s+", text, flags=re.I)
    parts = [re.sub(r"\x00(\d+)\x00", lambda m: held[int(m[1])], p).replace("\x01", "and") for p in parts]
    parts = [re.sub(r"^(?:(?:and|also|the|their|its|a|an)\s+|[-*]\s+|\d+[.)]\s+)+", "", p.strip(), flags=re.I).strip(" .:!?") for p in parts]
    return [p for p in parts if p]


def _row(item: str) -> list[dict[str, str]]:
    who = when = unit = options = ""
    kind = ""
    for name, pattern in _GROUPS:
        if m := re.search(rf"[\s(]*\b(?:{pattern})\b\)?", item, re.I):
            who, item = name, f"{item[:m.start()]} {item[m.end():]}"
            break
    if m := _WHEN.search(item):
        when = " ".join((m[2] or (f"within {m[4]}" if m[3].lower() == "within" else m[4])).lower().split())
        item = f"{item[:m.start()]} {item[m.end():]}"
    spread = False
    if m := re.search(r"\(([^()]*)\)", item):
        inside = [p.strip() for p in re.split(r"[,/;]|\s+or\s+|\s+and\s+", m[1]) if p.strip()]
        low = [p.lower() for p in inside]
        rest = f"{item[:m.start()]} {item[m.end():]}"
        if set(low) <= {"mean", "sd", "standard deviation"} and low:
            spread, item = "sd" in low or "standard deviation" in low, rest
            if not re.search(r"\bmean\b", item, re.I):
                item = f"mean {item.strip()}"
        elif low in (["yes", "no"], ["y", "n"]):
            kind, item = "yes or no", rest
        elif m[1].strip() == "%" or unit_of(m[1]) and len(inside) <= 2:
            unit, item = m[1].strip(), rest
        elif len(inside) >= 2:
            kind, options, item = "choice", ", ".join(inside), rest
    if m := re.search(r"\s+in\s+(\S+)\s*$", item):
        if m[1] == "%" or unit_of(m[1]):
            unit, item = m[1], item[: m.start()]
    if m := re.match(r"\s*means?\s+(?:and|with|\u00b1|\+/-)\s+(?:sds?|standard deviations?)\s+(?:of\s+)?(?:the\s+)?(.+)", item, re.I) or re.match(r"\s*(.+?)\s+means?\s+(?:and|with|\u00b1|\+/-)\s+(?:sds?|standard deviations?)\s*$", item, re.I):
        spread, item = True, f"mean {m[1]}"
    name = " ".join(item.split()).strip(" ,-")
    if not name:
        return []
    known = next((k for k in _KNOWN if re.search(k[0], name, re.I)), None)
    kind = kind or (known[1] if known else "number" if unit or who else "text")
    if unit and kind == "text":
        kind = "number"
    name = name[:1].upper() + name[1:]
    row = {"name": name[:200], "type": kind, "description": known[3] if known else "", "unit": unit or (known[2] if known and kind in ("number", "whole number") else ""), "options": options, "when": when, "who": who}
    more = [row | {"name": f"SD of {re.sub(r'^mean ', '', name, flags=re.I)}", "description": "The standard deviation, not the standard error."}] if spread else []
    return [row, *more]


def _measured(row: dict[str, str]) -> bool:
    known = next((k for k in _KNOWN if re.search(k[0], row["name"], re.I)), None)
    return bool(known and known[4])


def understand(text: str) -> list[dict[str, str]]:
    """Rows from a list in plain words. A group or time at the very end belongs to every measure before it: "age, BMI and weight in each group"."""
    groups = [_row(item) for item in split(text)[:MOST]]
    rows = [r for g in groups for r in g]
    if len(groups) > 1 and groups[-1] and re.search(r"\s(?:and|&)\s[^,;\n]*$", text, re.I):
        last = groups[-1][0]
        before = [r for g in groups[:-1] for r in g if _measured(r)]
        for key in ("who", "when"):
            if last[key] and not any(r[key] for r in before):
                for r in before:
                    if key == "who" or not re.search(r"\bage\b|\bsample size\b|\bsex\b|\bgender\b|\bwomen\b|\bmen\b", r["name"], re.I):
                        r[key] = last[key]
    seen: set[str] = set()
    return [r for r in rows if not (r["name"].lower() in seen or seen.add(r["name"].lower()))]


def told(row: dict[str, Any]) -> str:
    """A row as one line."""
    extra = [f"{row['type']}{' in ' + row['unit'] if row.get('unit') else ''}", f"one of: {row['options']}" if row.get("options") else "", {"each group": "treatment and control separately"}.get(str(row.get("who")), str(row.get("who") or "")), f"time point: {row['when']}" if row.get("when") else ""]
    return f"{row['name']} ({'; '.join(e for e in extra if e)})"


def clean(rows: Any) -> list[dict[str, str]]:
    """Rows from an AI or a browser, with only what can be added."""
    found = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        row = {k: " ".join(str(r.get(k) or "").split())[:n] for k, n in (("name", 200), ("type", 20), ("description", 500), ("unit", 40), ("options", 1000), ("when", 100), ("who", 100))}
        if not row["name"]:
            continue
        guess = (_row(row["name"]) or [{}])[0]
        if row["type"] not in _KINDS:
            row["type"] = guess.get("type", "text")
        if row["type"] == "choice" and len([o for o in row["options"].split(",") if o.strip()]) < 2:
            row["type"] = "text"
        if row["type"] not in ("number", "whole number"):
            row["unit"] = ""
        if row["who"] not in WHO:
            row["who"] = next((name for name, pattern in _GROUPS if re.search(rf"\b(?:{pattern})\b", f"in {row['who']}", re.I)), "") if row["who"] else ""
        found.append(row)
    return found[:MOST]


# --- What the person orders in the chat ----------------------------------------------------------

_POLITE = r"^\s*(?:(?:please|now|ok|okay|murph|also|can you|could you|i want(?: you)? to|i need(?: you)? to|i would like to|let'?s)[\s,]+)*"
_PAPERS = r"(?:papers?|studies|study|articles?|pdfs?|trials?|reports?|publications?)"
_FROM = re.compile(rf"\s+(?:from|of|in|for)\s+(?:(?:each|every|all|the|these|those|my|included|of)\s+)*{_PAPERS}\b[^,;\n]*$", re.I)
_ADD = re.compile(
    _POLITE + rf"(?:(?:add|create|include|new)\s+(?:the\s+|these\s+|this\s+|a\s+|an\s+|my\s+)?(?:following\s+|new\s+|own\s+|more\s+|extraction\s+|{_COUNT}\s+)*(?:variables?|fields?|columns?)|(?:collect|extract|record|take|pull|get)\s+(?:also\s+)?(?:(?:the|these|this)\s+)?(?:following\s+)?(?:(?:data|information|variables?|fields?)(?=\s*:|\s+(?:on|about|for)\s)(?:\s+(?:on|about|for)\s)?)?|(?:i (?:need|want)|variables?|fields?)(?=\s*:|\s+the following|\s))\s*(?:called|named|for|the following)?\s*[:\-\u2013]?\s*(.+)$", re.I | re.S,
)
_NOT = re.compile(r"\b(?:(?:more|full[- ]text|free|new)\s+(?:\w+\s+)?papers|papers? \d+|outcomes?|rules?|pdfs?|values|numbers from|references|synonyms?|search|terms?|abstracts?|figures?|plots?)\b|\?\s*\S", re.I)
_REMOVE = re.compile(_POLITE + r"(?:remove|delete|drop|take out|stop collecting)\s+(?:the\s+)?(variables?|fields?|columns?)?\s*[:\-]?\s*[\"\u201c']?(.+?)[\"\u201d']?\s*(?:(?:from|of) (?:the )?(?:variables|fields|extraction|table|list))?\s*[.!]*\s*$", re.I)
_RENAME = re.compile(_POLITE + r"(?:rename|change the name of)\s+(?:the\s+)?(?:variable|field|column)?\s*[\"\u201c']?(.+?)[\"\u201d']?\s+(?:to|into|as)\s+[\"\u201c']?(.+?)[\"\u201d']?\s*[.!]*\s*$", re.I)


def order(db: Database, pid: str, text: str) -> dict[str, Any] | None:
    """An order about variables that needs no AI, as a suggestion for a card. None when the message is about something else."""
    if len(text) > 3000:
        return None
    if m := _RENAME.match(text):
        return {"type": "rename_variable", "name": m[1], "to": m[2]} if _find(db, pid, m[1]) else None
    if (m := _REMOVE.match(text)) and (m[1] or any(_find(db, pid, n) for n in split(m[2]))):
        return {"type": "remove_variables", "names": [m[2]] if _find(db, pid, m[2]) else split(m[2])}
    asked = text.strip()
    if m := _ADD.match(asked):
        wanted = _FROM.sub("", re.sub(r"^following\s*:?\s*", "", m[1].strip(" .!?"), flags=re.I))
        if not wanted or _NOT.search(wanted) or re.match(r"(?:to|you|help|it|data|that|what|how)\b", wanted, re.I):
            return None
    else:  # only the list itself: every part short, and at least half of them things that papers report
        wanted = asked.strip(" .!")
        parts = split(wanted)
        if len(parts) < 2 or "?" in wanted or not re.search(r"[,;\n]", wanted) or _NOT.search(wanted) or any(len(p.split()) > 8 for p in parts):
            return None
        if 2 * sum(any(re.search(k[0], p, re.I) for k in _KNOWN) for p in parts) < len(parts) or re.match(r"(?:i|we|is|are|do|does|why|what|how|show|explain|compare|add|run|write|tell|the)\b", wanted, re.I):
            return None
    rows = [r for r in understand(wanted) if len(r["name"].split()) <= 12]
    return {"type": "add_variables", "rows": rows} if rows else None


# --- Cards ---------------------------------------------------------------------------------------


def _base(name: str) -> str:
    return re.sub(r", (?:treatment|control)$", "", name)


def _find(db: Database, pid: str, name: Any, removed: bool = False) -> list[ExtractionField]:
    """The variables a name stands for: one, both of its groups, or all numbers of an outcome."""
    low = " ".join(str(name or "").split()).strip(" .\"'").lower()
    fields = db.list_extraction_fields(pid, removed=removed)
    for same in (lambda f: f.name, lambda f: _base(f.name), lambda f: f.name.rpartition(": ")[0]):
        if low and (found := [f for f in fields if same(f).lower() == low]):
            return found
    return []


def _filled(db: Database, pid: str, fields: list[ExtractionField]) -> tuple[int, int]:
    ids = {f.field_id for f in fields}
    values = [v for (_, fid), v in {**db.map_effective_extraction_values(pid), **db.map_result_values(pid)}.items() if fid in ids]
    return len(values), sum(v.is_human_verified for v in values)


def card(db: Database, pid: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Check one suggestion about variables and describe what approving it does."""
    kind = raw.get("type")
    if kind == "add_variables":
        taken = {f.name.lower() for f in db.list_extraction_fields(pid)}
        rows, there = [], []
        for r in clean(raw.get("rows")):
            full = [f"{r['name']}, treatment", f"{r['name']}, control"] if r["who"] == "each group" else [r["name"]]
            (there if all(n.lower() in taken for n in full) else rows).append(r)
        if not rows:
            raise ValueError(f"Already in the project: {', '.join(r['name'] for r in there)}." if there else "Say which variables to collect.")
        note = f"Already there: {', '.join(r['name'] for r in there)}." if there else ""
        return {"type": kind, "rows": rows, "title": f"Collect {'this' if len(rows) == 1 else f'these {len(rows)}'} from every paper", "detail": note, "lines": [told(r) for r in rows], "button": "Add to every paper"}
    if kind == "rename_variable":
        fields, to = _find(db, pid, raw.get("name")), " ".join(str(raw.get("to") or "").split())[:200]
        if not fields:
            raise ValueError(f"There is no variable \u201c{raw.get('name')}\u201d.")
        if any(": " in f.name for f in fields) or ": " in to:
            raise ValueError("The numbers of an outcome cannot be renamed, because the analysis finds them by name.")
        whole = len(fields) > 1 or _base(fields[0].name).lower() == str(raw.get("name")).strip().lower()
        names = [f"{to}{f.name[len(_base(f.name)):]}" if whole else to for f in fields]
        others = {f.name.lower() for f in db.list_extraction_fields(pid)} - {f.name.lower() for f in fields}
        if not to or names == [f.name for f in fields] or others & {n.lower() for n in names}:
            raise ValueError("This name is empty or already there.")
        return {"type": kind, "name": raw.get("name"), "to": to, "ids": [f.field_id for f in fields], "names": names, "title": f"Rename {_base(fields[0].name) if whole else fields[0].name} to {to}",
                "detail": "Values that are filled in stay as they are. If the new name means something else, add a new variable instead.", "button": "Rename"}
    fields = list({f.field_id: f for n in raw.get("names") or [] for f in _find(db, pid, n)}.values())
    if not fields:
        raise ValueError(f"There is no variable \u201c{', '.join(str(n) for n in raw.get('names') or [])}\u201d.")
    filled, sure = _filled(db, pid, fields)
    kept = f"{filled} {'value is' if filled == 1 else 'values are'} filled in, {sure} of them confirmed by a person. They are kept and come back if you put the variable back." if filled else "No values are filled in yet."
    return {"type": "remove_variables", "names": [f.name for f in fields], "ids": [f.field_id for f in fields], "title": f"Stop collecting {len(fields)} {'variable' if len(fields) == 1 else 'variables'}",
            "detail": f"{', '.join(f.name for f in fields)}\n{kept}", "button": "Remove"}


def apply(db: Database, pid: str, made: dict[str, Any]) -> dict[str, Any]:
    from meta_engine.web import autopilot  # it imports the assistant, which imports this

    if made["type"] == "add_variables":
        created = autopilot.add_variables(db, pid, made["rows"])
        answer: dict[str, Any] = {"message": f"{created} {'variable was' if created == 1 else 'variables were'} added to every paper."}
        waiting = autopilot.read_without_new(db, pid)
        if waiting and not db.double_screening(pid):
            from meta_engine.core.config import get_settings
            from meta_engine.web.assistant import provider_name

            sends = "" if get_settings().llm_stays_local else f" Sends the text of these papers to {provider_name()}."
            answer["next"] = {"type": "read_new", "what": "read_new", "title": f"Look for {'it' if created == 1 else 'them'} in the {waiting} {'paper' if waiting == 1 else 'papers'} already read", "detail": f"You still check every value.{sends}", "button": "Start"}
        return answer
    if made["type"] == "rename_variable":
        with db.transaction():
            for fid, name in zip(made["ids"], made["names"]):
                db.rename_extraction_field(pid, fid, name)
        return {"message": f"Renamed to {made['to']}."}
    db.show_extraction_fields(pid, made["ids"], False)
    return {"message": f"Removed: {', '.join(made['names'])}. You can put {'it' if len(made['names']) == 1 else 'them'} back on the extraction page."}


# --- The list on the extraction page -------------------------------------------------------------


def get_list(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    view = lambda f: {"id": f.field_id, "name": f.name, "type": f.data_type.value, "unit": f.unit or "", "own": ": " not in f.name}  # noqa: E731
    return {"fields": [view(f) for f in db.list_extraction_fields(pid)], "removed": [view(f) for f in db.list_extraction_fields(pid, removed=True)]}


def change(db: Database, request: Request, body: Any) -> Any:
    """Rename, remove or put back one variable."""
    pid, fid = request.path_params["pid"], request.path_params["fid"]
    require_project(db, pid)
    here, gone = ({f.field_id: f for f in db.list_extraction_fields(pid, removed=r)} for r in (False, True))
    if body.get("back") is True and fid in gone:
        if gone[fid].name.lower() in {f.name.lower() for f in here.values()}:
            raise ValueError("A variable with this name is there again. Rename or remove that one first.")
        db.show_extraction_fields(pid, [fid], True)
    elif body.get("remove") is True and fid in here:
        db.show_extraction_fields(pid, [fid], False)
    elif isinstance(body.get("name"), str) and fid in here:
        name = " ".join(body["name"].split())[:200]
        if ": " in here[fid].name or ": " in name:
            raise ValueError("The numbers of an outcome cannot be renamed, because the analysis finds them by name.")
        if not name or name.lower() in {f.name.lower() for i, f in here.items() if i != fid}:
            raise ValueError("This name is empty or already there.")
        db.rename_extraction_field(pid, fid, name)
    else:
        raise ValueError("This variable is not in the project.")
    return get_list(db, request, None)
