"""Whether a plan is complete, worked out by rules from the table of designs. No AI decides this.

Every point has one state: given by the person, left open by the person, missing, or suggested by DALIL.
A contradiction, or an essential point that is missing, stops the search until the person settles it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from meta_engine.ai import statements
from meta_engine.core.config import get_settings
from meta_engine.core.frameworks import FRAMEWORKS

DESIGNS: dict[str, dict[str, Any]] = {d["id"]: d for d in json.loads((Path(__file__).parent / "designs.json").read_text(encoding="utf-8"))}
_USUAL = {
    "pico": "intervention", "picot": "intervention", "picos": "intervention", "peco": "association", "cocopop": "prevalence", "pird": "diagnostic",
    "pfo": "prognosis", "pico_qual": "qualitative", "spider": "qualitative", "pcc": "scoping",
}
_SAME_FRAMEWORK = {"network": ("pico", "picot", "picos"), "ipd": ("pico", "picot", "picos", "peco"), "dose_response": ("peco", "pico", "picot", "picos"), "incidence": ("cocopop",), "incidence_rate": ("cocopop",)}
_NEW_CASES = re.compile(r"\bincidence\b|\bnew cases\b", re.I)
_ALL_CASES = re.compile(r"\bprevalence\b|\bhow common\b", re.I)
MEASURE = {
    "about": "measure", "ask": "What should the studies count? A percentage and a rate cannot be pooled together.",
    "options": ["People who got it, out of all", "Cases per person-years"],
}
BOTH = {
    "about": "measure", "ask": "Prevalence counts everyone who has it, incidence only new cases. They cannot be pooled together. Which one is this review about?",
    "options": ["Everyone who has it (prevalence)", "New cases (incidence)"],
}


def find_design(text: str, framework: str) -> str:
    """The kind of review from the person's words. What they exclude, such as "no umbrella reviews", does not count."""
    said = "\n".join(p.text for p in statements.take_apart(text) if p.kind not in ("exclude", "other"))
    if found := next((d["id"] for d in DESIGNS.values() if d.get("words") and d["id"] != "incidence_rate" and re.search(d["words"], said, re.I)), None):
        return found
    if framework == "cocopop" and _NEW_CASES.search(said) and not _ALL_CASES.search(said):
        return "incidence_rate" if re.search(DESIGNS["incidence_rate"]["words"], said, re.I) else "incidence"
    return _USUAL[framework]


def fits(design: str, framework: str) -> str:
    """The design after the framework was changed by hand."""
    if design == "umbrella" or framework in _SAME_FRAMEWORK.get(design, ()):
        return design
    return _USUAL[framework]


def pools(design: str, framework: str) -> bool:
    return bool(DESIGNS[design]["pools"] and FRAMEWORKS[framework]["pools"])


def first_questions(text: str, design: str, population: str = "") -> list[dict[str, Any]]:
    """What must be asked before anything else: contradictions, then a design that DALIL cannot finish, then what is counted."""
    asked = [
        {"about": f"conflict{n or ''}", "ask": c["ask"], "options": [o["label"] for o in c["options"]], "words": c["words"], "edits": {o["label"]: o["edits"] for o in c["options"]}}
        for n, c in enumerate(statements.contradictions(text, population))
    ][:1]  # settling one can settle the next
    about = DESIGNS[design]
    if about.get("instead") and not turned_on(design):
        asked.append({"about": "design", "ask": "How do you want to go on?", "options": ["Plan it without pooling", about["instead"][0]]})
    elif design == "incidence":
        asked.append(MEASURE)
    elif design == "prevalence" and _NEW_CASES.search(text) and _ALL_CASES.search(text):
        asked.append(BOTH)
    return asked


def answered(design: str, answers: dict[str, str]) -> str:
    """The design after "design" and "measure" were answered."""
    about = DESIGNS[design]
    if (choice := answers.get("design")) and about.get("instead") and choice.strip().lower() == about["instead"][0].lower():
        return str(about["instead"][1])
    measure = answers.get("measure", "").lower()
    if re.search(r"person|patient-years|\brate", measure) and design == "incidence":
        return "incidence_rate"
    if "incidence" in measure or "new cases" in measure:
        return "incidence" if design == "prevalence" else design
    return design


def turned_on(design: str) -> bool:
    """Whether this kind of review needs an advanced method, and somebody turned it on."""
    method = DESIGNS[design].get("method")
    return bool(method and getattr(get_settings(), f"method_{method}_enabled"))


def stop_text(design: str) -> str:
    """What to know before a review of this kind starts. For an advanced method that is on, how to use it."""
    about = DESIGNS[design]
    if turned_on(design):
        return str(about["how"])
    return f"{about['stop']} {about['can']}" if about.get("stop") else ""


def _plan_conflicts(plan: dict[str, Any]) -> list[str]:
    """Contradictions in the plan as it stands, also after changes by hand."""
    text = "\n".join([
        *(["Population: " + p] if (p := (plan["said"].get("population") or {}).get("text") or plan["elements"].get("population")) else []),
        *(["Study design: " + p] if (p := plan["elements"].get("study_design")) else []),
        *(f"Include: {r['text']}" for r in plan["inclusion"]), *(f"Exclude: {r['text']}" for r in plan["exclusion"]),
    ])
    found = [re.sub(r"\s*(?:Which is right|Which studies count|Who should the studies be about)\?$", "", c["ask"]) for c in statements.contradictions(text)]
    if plan["start_year"] and plan["end_year"] and plan["start_year"] > plan["end_year"]:
        found.append(f"The first year, {plan['start_year']}, is after the last year, {plan['end_year']}.")
    return found


def check(plan: dict[str, Any]) -> dict[str, Any]:
    """The list behind "Ready to search"."""
    design, about = DESIGNS[plan["design"]], FRAMEWORKS[plan["framework"]]
    names = {e["field"]: e["label"] for e in about["elements"]} | {"start_year": "Years"}
    points: list[dict[str, Any]] = [{"field": "", "label": "Contradiction", "state": "conflict", "text": c, "required": True} for c in _plan_conflicts(plan)]
    open_ = set(plan.get("open") or [])
    for field in dict.fromkeys([*design["essential"], *names, *design["optional"]]):
        if field not in names or field == "end_year":
            continue
        required = field in design["essential"]
        if field == "start_year":
            years = plan["start_year"] or plan["end_year"]
            state, text = ("given", f"{plan['start_year'] or 'any'} to {plan['end_year'] or 'now'}") if years else ("open", "any year")
        elif value := plan["elements"].get(field):
            said = plan["said"].get(field)
            state, text = "given", said["text"] if said else value
        else:
            state, text = ("open", f"any {names[field].lower()}") if field in open_ or not required else ("missing", "")
        points.append({"field": field, "label": names[field], "state": state, "text": text, "required": required})
    points += [{"field": "", "label": "Counted", "state": "suggested", "text": "people who got it, out of all. Studies that only give person-years are left out", "required": False}] if plan["design"] == "incidence" else []
    added = sum(1 for r in (*plan["inclusion"], *plan["exclusion"]) if r.get("added"))
    stops = [p for p in points if p["state"] == "conflict" or p["state"] == "missing" and p["required"]]
    return {
        "design": design["id"], "name": design["name"], "pools": pools(design["id"], plan["framework"]), "stop": stop_text(design["id"]),
        "points": points, "added": added, "ready": not stops, "essential": sum(1 for p in points if p["required"] and p["state"] != "conflict"), "missing": sum(1 for p in points if p["state"] == "missing"),
    }


def refuse(plan: dict[str, Any]) -> None:
    """Raises with what is still open. Only a contradiction matters when nothing is searched."""
    found = check(plan)
    if conflict := next((p for p in found["points"] if p["state"] == "conflict"), None):
        raise ValueError(f"{conflict['text']} Change one of them first.")
    if plan["goal"] == "review" and (missing := [p["label"].lower() for p in found["points"] if p["state"] == "missing" and p["required"]]):
        raise ValueError(f"Still open: {', '.join(missing)}. Fill it in, or choose “Any” to leave it open on purpose.")
