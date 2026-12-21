"""Risk-of-bias judgements per study and GRADE certainty per result.

Both are the reviewer's judgements. They are appended to the audit log and never overwritten;
the latest one counts. Nothing here is filled in automatically: the app only suggests an overall
judgement from the parts the reviewer rated.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from meta_engine.core.db import Database

LOW, SOME, HIGH = "low", "some concerns", "high"


@dataclass(frozen=True)
class Tool:
    id: str
    name: str
    use: str
    answers: tuple[str, ...]
    overall: tuple[str, ...]
    items: tuple[str, ...]


# Item texts are short descriptions. The published guidance of each tool explains how to judge them.
TOOLS = {
    t.id: t
    for t in (
        Tool(
            "jbi_prevalence", "JBI prevalence checklist", "Studies of how common something is",
            ("yes", "no", "unclear", "not applicable"), ("low", "moderate", "high"),
            (
                "The sampling frame fits the target population", "Participants were sampled in a suitable way", "The sample was large enough",
                "Participants and setting are described in detail", "The analysis covers enough of each part of the sample",
                "Valid methods were used to identify the condition", "The condition was measured the same way for everyone",
                "The statistical analysis was suitable", "The response rate was adequate, or low response was handled well",
            ),
        ),
        Tool(
            "rob2", "RoB 2", "Randomised trials", (LOW, SOME, HIGH), (LOW, SOME, HIGH),
            (
                "Randomisation process", "Deviations from the intended interventions", "Missing outcome data",
                "Measurement of the outcome", "Selection of the reported result",
            ),
        ),
        Tool(
            "robins_i", "ROBINS-I", "Non-randomised studies comparing groups",
            ("low", "moderate", "serious", "critical", "no information"), ("low", "moderate", "serious", "critical", "no information"),
            (
                "Confounding", "Selection of participants", "Classification of interventions", "Deviations from the intended interventions",
                "Missing data", "Measurement of the outcome", "Selection of the reported result",
            ),
        ),
    )
}


class RiskOfBias(BaseModel):
    tool: str
    answers: list[str]
    overall: str
    note: str = ""
    reviewer_id: str | None = None


def suggest_overall(tool_id: str, answers: list[str]) -> str | None:
    """The overall judgement the tool's own rule leads to. JBI has no such rule."""
    if tool_id == "rob2":
        if HIGH in answers:
            return HIGH
        return SOME if SOME in answers else LOW
    if tool_id == "robins_i":
        for worst in ("critical", "serious", "no information", "moderate"):
            if worst in answers:
                return worst
        return "low"
    return None


def save_risk_of_bias(db: Database, project_id: str, subject_id: str, value: RiskOfBias) -> None:
    tool = TOOLS.get(value.tool)
    if tool is None:
        raise ValueError("Choose a tool.")
    if len(value.answers) != len(tool.items) or any(a not in tool.answers for a in value.answers):
        raise ValueError("Answer every question first.")
    if value.overall not in tool.overall:
        raise ValueError("Give an overall judgement.")
    suggested = suggest_overall(value.tool, value.answers)
    if suggested and suggested != value.overall and not value.note.strip():
        raise ValueError(f"The rule of {tool.name} gives “{suggested}”. Explain in the note why you judge it differently.")
    _require_reviewer(db, project_id, value.reviewer_id)
    db.append_audit_event(
        project_id=project_id, actor_reviewer_id=value.reviewer_id, entity_type="risk_of_bias", entity_id=subject_id,
        action="judged", payload=value.model_dump(),
    )


def list_risk_of_bias(db: Database, project_id: str) -> dict[str, RiskOfBias]:
    """The latest judgement for each study or directly added paper."""
    return {e.entity_id: RiskOfBias.model_validate(e.payload) for e in db.list_audit_events(project_id) if e.entity_type == "risk_of_bias"}


def _require_reviewer(db: Database, project_id: str, reviewer_id: str | None) -> None:
    if reviewer_id not in {r.reviewer_id for r in db.list_reviewers(project_id) if not r.is_ai}:
        raise ValueError("Enter your name in the panel first, so the judgement is recorded under it.")


# --- GRADE -------------------------------------------------------------------

CERTAINTY = ("Very low", "Low", "Moderate", "High")
DOWN = {
    "risk_of_bias": "Risk of bias", "inconsistency": "Inconsistency", "indirectness": "Indirectness",
    "imprecision": "Imprecision", "publication_bias": "Publication bias",
}
UP = {"large_effect": "Large effect", "dose_response": "Dose-response gradient", "confounding": "Confounding would reduce the effect"}


class Rating(BaseModel):
    levels: int = Field(ge=-2, le=2)
    reason: str = ""


class Grade(BaseModel):
    start: str  # "high" or "low"
    ratings: dict[str, Rating]
    certainty: str = ""
    reviewer_id: str | None = None


def save_grade(db: Database, project_id: str, analysis_id: str, value: Grade) -> Grade:
    if value.start not in ("high", "low"):
        raise ValueError("Choose where the certainty starts.")
    if not set(DOWN) <= set(value.ratings) or set(value.ratings) - set(DOWN) - set(UP):
        raise ValueError("Rate every part first.")
    total = 0
    for key, rating in value.ratings.items():
        name = DOWN.get(key) or UP[key]
        highest = 0 if key in DOWN else 2 if key == "large_effect" else 1
        lowest = -2 if key in DOWN else 0
        if not lowest <= rating.levels <= highest:
            raise ValueError(f"{name}: this rating is not allowed.")
        if rating.levels and not rating.reason.strip():
            raise ValueError(f"{name}: give the reason. It goes in the footnotes of the table.")
        if rating.levels > 0 and value.start == "high":
            raise ValueError("Certainty can only be raised when it starts low.")
        total += rating.levels
    if any(value.ratings[k].levels < 0 for k in DOWN) and any(r.levels > 0 for r in value.ratings.values()):
        raise ValueError("GRADE raises certainty only for evidence that was not lowered for any reason.")
    _require_reviewer(db, project_id, value.reviewer_id)
    value.certainty = CERTAINTY[max(0, min(3, (3 if value.start == "high" else 1) + total))]
    db.append_audit_event(
        project_id=project_id, actor_reviewer_id=value.reviewer_id, entity_type="grade", entity_id=analysis_id,
        action="judged", payload=value.model_dump(),
    )
    return value


def list_grades(db: Database, project_id: str) -> dict[str, Grade]:
    return {e.entity_id: Grade.model_validate(e.payload) for e in db.list_audit_events(project_id) if e.entity_type == "grade"}


# --- Figure ------------------------------------------------------------------

# Symbols as well as colours, so that the figure also works in print and for colour-blind readers
_MARKS = {
    "low": ("#1b7f4b", "+"), "yes": ("#1b7f4b", "+"), "some concerns": ("#d9a400", "–"), "moderate": ("#d9a400", "–"),
    "high": ("#c0392b", "×"), "no": ("#c0392b", "×"), "serious": ("#c0392b", "×"), "critical": ("#7b1e14", "!"),
    "unclear": ("#7f8c8d", "?"), "no information": ("#7f8c8d", "?"), "not applicable": ("#c8cdcf", ""),
}


def render_risk_of_bias_svg(rows: list[tuple[str, RiskOfBias]], tool_id: str) -> str:
    """Traffic-light table: one row per study, one column per item, then the overall judgement."""
    tool = TOOLS[tool_id]
    esc, left, step, top = html.escape, 270, 44, 64
    n = len(tool.items)
    width = max(left + step * (n + 2) + 20, 700)
    legend_y = top + 34 * len(rows) + 24
    height = legend_y + 20 * n + 54
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Arial, sans-serif" font-size="13" fill="#1a1a1a">',
        f'<rect width="{width}" height="{height}" fill="#fff"/>',
        f'<text x="20" y="28" font-size="16" font-weight="bold">Risk of bias ({esc(tool.name)})</text>',
    ]
    for c in range(n + 1):
        x = left + step * c + (step if c == n else 0)
        out.append(f'<text x="{x}" y="{top - 8}" text-anchor="middle" font-weight="bold">{c + 1 if c < n else "Overall"}</text>')
    for r, (label, value) in enumerate(rows):
        y = top + 34 * r + 17
        name = label if len(label) <= 34 else label[:33] + "…"
        out.append(f'<text x="20" y="{y + 4}">{esc(name)}</text>')
        for c, answer in enumerate([*value.answers, value.overall]):
            x = left + step * c + (step if c == n else 0)
            colour, mark = _MARKS[answer]
            out.append(f'<g><title>{esc(answer)}</title><circle cx="{x}" cy="{y}" r="12" fill="{colour}"/><text x="{x}" y="{y + 5}" text-anchor="middle" font-weight="bold" fill="#fff">{mark}</text></g>')
    for i, item in enumerate(tool.items):
        out.append(f'<text x="20" y="{legend_y + 20 * i + 8}">{i + 1}. {esc(item)}</text>')
    x, y = 26, legend_y + 20 * n + 22
    for answer in dict.fromkeys((*tool.answers, *tool.overall)):
        colour, mark = _MARKS[answer]
        out.append(f'<circle cx="{x}" cy="{y}" r="9" fill="{colour}"/><text x="{x}" y="{y + 4}" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">{mark}</text><text x="{x + 15}" y="{y + 4}">{esc(answer.capitalize())}</text>')
        x += 38 + 7 * len(answer)
    return "\n".join([*out, "</svg>"])
