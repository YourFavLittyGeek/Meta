"""Risk-of-bias judgements per study and GRADE certainty per result.

Both are the reviewer's judgements. They are appended to the audit log and never overwritten;
the latest one counts. Nothing here is filled in automatically: the app only suggests an overall
judgement from the parts the reviewer rated.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from meta_engine.analysis import rob2
from meta_engine.core.db import Database

LOW, SOME, HIGH = "low", "some concerns", "high"
BIAS, TRUST = "risk_of_bias", "trust"


@dataclass(frozen=True)
class Tool:
    id: str
    name: str
    use: str
    answers: tuple[str, ...]
    overall: tuple[str, ...]
    items: tuple[str, ...]
    own: dict[int, tuple[str, ...]] = field(default_factory=dict)  # parts with answers of their own
    checks: tuple[tuple[str, ...], ...] = ()  # questions to look at for each part. The part itself stays a judgement
    rule: str = ""  # who made the rule for the overall judgement, where it is not the tool itself
    kind: str = BIAS

    def options(self, item: int) -> tuple[str, ...]:
        return self.own.get(item, self.answers)


CHECK_ANSWERS = {"yes": "Yes, a possible problem", "no": "No", "unclear": "Unclear", "na": "Not applicable"}
_NOS_SELECTION, _STAR, _NOT_STAR, _TWO = "Selection: ", "one star", "no star", "two stars"
_CONFOUNDED = "low, except for uncontrolled confounding"
_AMSTAR_CRITICAL = (1, 3, 6, 8, 10, 12, 14)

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
        Tool(
            "robins_e", "ROBINS-E", "Studies of an exposure, such as cohorts", (LOW, SOME, HIGH, "very high"), (_CONFOUNDED, SOME, HIGH, "very high"),
            (
                "Confounding", "Measurement of the exposure", "Selection of participants", "Interventions after the exposure",
                "Missing data", "Measurement of the outcome", "Selection of the reported result",
            ),
            own={0: (_CONFOUNDED, SOME, HIGH, "very high")},  # nobody can rule out confounding without randomisation
        ),
        *(
            Tool(
                f"nos_{kind}", f"Newcastle-Ottawa, {kind}", use, (_STAR, _NOT_STAR), (LOW, "moderate", HIGH), items, own={4: (_TWO, _STAR, _NOT_STAR)},
                rule="the thresholds that AHRQ reviews use for the stars",
            )
            for kind, use, items in (
                ("cohort", "Cohort studies, judged with stars", (
                    f"{_NOS_SELECTION}exposed group is typical", f"{_NOS_SELECTION}unexposed group comes from the same people", f"{_NOS_SELECTION}exposure is recorded reliably",
                    f"{_NOS_SELECTION}nobody had the outcome at the start", "Comparability: groups were made alike, one star for the main factor and one for others",
                    "Outcome: assessed reliably", "Outcome: follow-up was long enough", "Outcome: few people were lost",
                )),
                ("case-control", "Case-control studies, judged with stars", (
                    f"{_NOS_SELECTION}cases are defined and confirmed", f"{_NOS_SELECTION}cases are typical", f"{_NOS_SELECTION}controls come from the same community",
                    f"{_NOS_SELECTION}controls never had the disease", "Comparability: groups were made alike, one star for the main factor and one for others",
                    "Exposure: recorded reliably", "Exposure: found the same way in both groups", "Exposure: non-response is alike in both groups",
                )),
            )
        ),
        Tool(
            "amstar2", "AMSTAR 2", "Systematic reviews, for an umbrella review", ("yes", "no"), ("high confidence", "moderate confidence", "low confidence", "critically low confidence"),
            (
                "Question names people, intervention, comparison and outcome", "Protocol fixed before the review (critical)", "Choice of study designs explained",
                "Thorough search (critical)", "Two people selected the studies", "Two people collected the data", "Excluded studies listed with reasons (critical)",
                "Included studies described in detail", "Risk of bias judged with a suitable tool (critical)", "Funding of the studies reported",
                "Right methods for pooling (critical)", "Effect of risk of bias on the pooled result checked", "Risk of bias considered in the discussion (critical)",
                "Differences between results explained", "Publication bias examined (critical)", "Conflicts of interest of the review reported",
            ),
            own={i: ("yes", "partial yes", "no") for i in (1, 3, 6, 7, 8)} | {i: ("yes", "no", "no meta-analysis") for i in (10, 11, 14)},
        ),
        Tool(
            "inspect_sr", "INSPECT-SR", "Whether a randomised trial can be trusted", ("no concerns", SOME, "serious concerns"), ("no concerns", SOME, "serious concerns"),
            ("Notices after publication", "Conduct, governance and transparency", "Text and figures", "Results"),
            checks=(
                ("Was the study retracted?", "Is there an expression of concern or another notice about it?", "Were other studies of this team retracted or questioned?"),
                ("Are there concerns about the ethical approval?", "Was it registered late, or not at all?", "Do the paper and the registration differ in something important?",
                 "Is it implausible how fast people were recruited?", "Are the methods implausible for the resources the team describes?"),
                ("Is text copied, or does it not fit this study?", "Were figures manipulated or used twice?"),
                ("Do the data contradict the rules for who could take part?", "Are the group sizes implausible for the way of allocation?", "Are any baseline data implausible?",
                 "Do figures, tables and text differ?", "Is the number of people lost implausible?", "Do the numbers of participants not add up?",
                 "Are any results implausible, for example far too large an effect?", "Are any means or SDs of whole-number data impossible?", "Are there errors in the statistics?",
                 "Do the data contradict each other in another way?", "Do several papers about the study describe it differently?"),
            ),
            kind=TRUST,
        ),
        Tool(
            "rob2_cluster", "RoB 2 for cluster trials", "Cluster-randomised trials", (LOW, SOME, HIGH), (LOW, SOME, HIGH),
            (
                "Randomisation process", "Timing of identification or recruitment of participants", "Deviations from the intended interventions",
                "Missing outcome data", "Measurement of the outcome", "Selection of the reported result",
            ),
            rule="the overall rule of RoB 2",
        ),
        Tool(
            "rob2_crossover", "RoB 2 for crossover trials", "Randomised crossover trials", (LOW, SOME, HIGH), (LOW, SOME, HIGH),
            (
                "Randomisation process", "Period and carryover effects", "Deviations from the intended interventions",
                "Missing outcome data", "Measurement of the outcome", "Selection of the reported result",
            ),
            rule="the overall rule of RoB 2",
        ),
        Tool(
            "quips", "QUIPS", "Studies of a prognostic factor", ("low", "moderate", "high"), ("low", "moderate", "high"),
            ("Study participation", "Study attrition", "Prognostic factor measurement", "Outcome measurement", "Study confounding", "Statistical analysis and reporting"),
            rule="a common rule for QUIPS: high with any high part or 3 moderate ones, low with all parts low or one moderate",
        ),
        Tool(
            "probast", "PROBAST", "Studies that make or test a prediction model", ("low", "high", "unclear"), ("low", "high", "unclear"),
            (
                "Risk of bias: participants", "Risk of bias: predictors", "Risk of bias: outcome", "Risk of bias: analysis",
                "Applicability: participants", "Applicability: predictors", "Applicability: outcome",
            ),
        ),
        Tool(
            "jbi_case_series", "JBI checklist for case series", "Case series", ("yes", "no", "unclear", "not applicable"), ("low", "moderate", "high"),
            (
                "Clear criteria for inclusion", "The condition was measured in a standard, reliable way", "Valid methods were used to identify the condition",
                "Participants were included one after another", "All eligible participants were included", "Demographics are clearly reported",
                "Clinical information is clearly reported", "Outcomes or follow-up results are clearly reported", "The site or clinic and its demographics are reported",
                "The statistical analysis was suitable",
            ),
        ),
        Tool(
            "jbi_cross_sectional", "JBI checklist for analytical cross-sectional studies", "Cross-sectional studies of an exposure", ("yes", "no", "unclear", "not applicable"), ("low", "moderate", "high"),
            (
                "Clear criteria for inclusion", "Subjects and setting are described in detail", "The exposure was measured in a valid, reliable way",
                "Objective, standard criteria were used for the condition", "Confounding factors were identified", "Strategies to deal with confounding were stated",
                "Outcomes were measured in a valid, reliable way", "The statistical analysis was suitable",
            ),
        ),
        Tool(
            "quadas2", "QUADAS-2", "Studies of how accurate a test is", ("low", "high", "unclear"), ("low", "at risk"),
            (
                "Risk of bias: patient selection", "Risk of bias: index test", "Risk of bias: reference standard", "Risk of bias: flow and timing",
                "Applicability: patient selection", "Applicability: index test", "Applicability: reference standard",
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
    outcome: str = ""  # empty: it counts for every outcome without a judgement of its own
    effect: str = "assignment"  # RoB 2 only
    signals: dict[str, str] = Field(default_factory=dict)  # RoB 2 only: the answers behind the parts, where they were given


def suggest_overall(tool_id: str, answers: list[str]) -> str | None:
    """The overall judgement the tool's own rule leads to. JBI has no such rule."""
    if tool_id in ("rob2", "rob2_cluster", "rob2_crossover"):
        if HIGH in answers:
            return HIGH
        return SOME if SOME in answers else LOW
    if tool_id == "robins_i":
        for worst in ("critical", "serious", "no information", "moderate"):
            if worst in answers:
                return worst
        return "low"
    if tool_id == "robins_e":  # the worst part decides
        return max(answers, key=(LOW, _CONFOUNDED, SOME, HIGH, "very high").index)
    if tool_id == "inspect_sr":
        return max(answers, key=("no concerns", SOME, "serious concerns").index)
    if tool_id.startswith("nos_"):
        stars = [(_NOT_STAR, _STAR, _TWO).index(a) for a in answers]
        selection, alike, outcome = sum(stars[:4]), stars[4], sum(stars[5:])
        return HIGH if selection < 2 or not alike or outcome < 2 else "moderate" if selection == 2 else LOW
    if tool_id == "amstar2":
        critical = sum(answers[i] == "no" for i in _AMSTAR_CRITICAL)
        other = answers.count("no") - critical
        return TOOLS[tool_id].overall[3 if critical > 1 else 2 if critical else 1 if other > 1 else 0]
    if tool_id == "quips":  # Grooten 2019, as most reviews apply it
        high, moderate = answers.count("high"), answers.count("moderate")
        return "high" if high or moderate >= 3 else "low" if moderate <= 1 else "moderate"
    if tool_id == "probast":  # Wolff 2019: low only if every part is low, high if any is high. The parts on applicability do not count as bias
        bias = answers[:4]
        return "high" if "high" in bias else "low" if set(bias) == {"low"} else "unclear"
    if tool_id == "quadas2":  # the parts on applicability do not count as bias
        return "low" if set(answers[:4]) == {"low"} else "at risk"
    return None


def check_ids(tool: Tool) -> dict[str, tuple[str, str]]:
    """The questions of a tool with their number and text, by an id that never changes."""
    return {f"{tool.id}.{i + 1}.{n + 1}": (f"{i + 1}.{n + 1}", text) for i, group in enumerate(tool.checks) for n, text in enumerate(group)}


def save_risk_of_bias(db: Database, project_id: str, subject_id: str, value: RiskOfBias) -> None:
    tool = TOOLS.get(value.tool)
    if tool is None:
        raise ValueError("Choose a tool.")
    if len(value.answers) != len(tool.items) or any(a not in tool.options(i) for i, a in enumerate(value.answers)):
        raise ValueError("Answer every question first.")
    if value.overall not in tool.overall:
        raise ValueError("Give an overall judgement.")
    explained = bool(value.note.strip())
    if tool.id == "rob2":
        if value.effect not in rob2.EFFECTS:
            raise ValueError("Choose which effect is judged.")
        value.signals = rob2.clean(value.signals, value.effect)
        for n, item in enumerate(tool.items):
            leads_to = rob2.judge(n, value.effect, value.signals)
            if leads_to and leads_to != value.answers[n] and not explained:
                raise ValueError(f"{item}: your answers lead to “{leads_to}” by the rules of RoB 2. Explain in the note why you judge it differently.")
    else:
        known = check_ids(tool)
        value.signals, value.effect = {k: v for k, v in value.signals.items() if k in known and v in CHECK_ANSWERS}, "assignment"
        if tool.kind == TRUST:
            value.outcome = ""  # a trial can be trusted or not, whatever it measured
    suggested = suggest_overall(value.tool, value.answers)
    if suggested and suggested != value.overall and not explained:
        raise ValueError(f"The rule of {tool.rule or tool.name} gives “{suggested}”. Explain in the note why you judge it differently.")
    _require_reviewer(db, project_id, value.reviewer_id)
    double, action = db.double_screening(project_id), "judged"
    if double and double["bias"]:
        now = bias_states(db, project_id, tool.kind).get((subject_id, value.outcome))
        if now is None or now.waiting:
            if value.reviewer_id not in double["reviewers"]:
                names = " and ".join(r.display_name for i in double["reviewers"] if (r := db.get_reviewer(i)))
                raise ValueError(f"In this project {names} judge independently. Choose one of these names first.")
        else:
            action = "settled"  # both can see each other's judgement by now, so from here on it is a joint one
    db.append_audit_event(
        project_id=project_id, actor_reviewer_id=value.reviewer_id, entity_type=tool.kind, entity_id=subject_id,
        action=action, payload=value.model_dump(),
    )


@dataclass
class BiasState:
    """What is known about one study and one outcome. `final` is empty while it waits for the second assessor, or they disagree."""

    final: RiskOfBias | None = None
    waiting: bool = False
    judged_by: set[str] = field(default_factory=set)
    pair: dict[str, RiskOfBias] = field(default_factory=dict)  # both, as they were when the second one came in

    @property
    def disagreement(self) -> bool:
        return self.final is None and len(self.pair) == 2


def _alike(a: RiskOfBias, b: RiskOfBias) -> bool:
    return (a.tool, a.answers, a.overall) == (b.tool, b.answers, b.overall)


def bias_states(db: Database, project_id: str, kind: str = BIAS) -> dict[tuple[str, str], BiasState]:
    """By study, or directly added paper, and outcome."""
    double = db.double_screening(project_id)
    since = double["since"] if double and double["bias"] else None
    states: dict[tuple[str, str], BiasState] = {}
    for e in db.list_audit_events(project_id, entity_type=kind):
        state = states.setdefault((e.entity_id, e.payload.get("outcome", "")), BiasState())
        who = e.actor_reviewer_id or ""
        state.judged_by.add(who)
        if e.payload.get("waiting"):
            state.waiting = True
            continue
        value = RiskOfBias.model_validate(e.payload)
        if not since or e.created_at < since or e.action == "settled":
            state.final = value
        elif len(state.pair) < 2:
            state.pair[who] = value
            if len(state.pair) == 2 and _alike(*state.pair.values()):
                state.final = value
    return states


def list_risk_of_bias(db: Database, project_id: str, outcome: str | None = None, kind: str = BIAS) -> dict[str, RiskOfBias]:
    """The judgement that counts for each study or directly added paper.

    For an outcome, its own judgement goes before the one for all outcomes. Without one, any judgement shows that the study was judged.
    """
    general: dict[str, RiskOfBias] = {}
    own: dict[str, RiskOfBias] = {}
    unsettled: set[str] = set()
    for (subject, about), state in bias_states(db, project_id, kind).items():
        if state.final and not about:
            general[subject] = state.final
        elif state.final and (outcome is None or about == outcome):
            own[subject] = state.final
        elif about and about == outcome:
            unsettled.add(subject)  # it waits for the second assessor, or they disagree: the one for all outcomes is no way around that
    general = {k: v for k, v in general.items() if k not in unsettled}
    return own | general if outcome is None else general | own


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
    "high": ("#c0392b", "×"), "no": ("#c0392b", "×"), "serious": ("#c0392b", "×"), "critical": ("#7b1e14", "!"), "at risk": ("#c0392b", "×"),
    "very high": ("#7b1e14", "!"), _CONFOUNDED: ("#1b7f4b", "+"), _TWO: ("#1b7f4b", "★★"), _STAR: ("#1b7f4b", "★"), _NOT_STAR: ("#c0392b", "–"),
    "no concerns": ("#1b7f4b", "+"), "serious concerns": ("#c0392b", "×"), "partial yes": ("#d9a400", "–"), "no meta-analysis": ("#c8cdcf", ""),
    "high confidence": ("#1b7f4b", "+"), "moderate confidence": ("#d9a400", "–"), "low confidence": ("#c0392b", "×"), "critically low confidence": ("#7b1e14", "!"),
    "unclear": ("#7f8c8d", "?"), "no information": ("#7f8c8d", "?"), "not applicable": ("#c8cdcf", ""),
}


def render_risk_of_bias_svg(rows: list[tuple[str, RiskOfBias]], tool_id: str, outcome: str = "") -> str:
    """Traffic-light table: one row per study, one column per item, then the overall judgement."""
    tool = TOOLS[tool_id]
    esc, left, step, top = html.escape, 270, 44, 64
    n = len(tool.items)
    width = max(left + step * (n + 2) + 20, 700)
    room = sum(38 + 7 * len(a) for a in dict.fromkeys((*(a for i in range(n) for a in tool.options(i)), *tool.overall)))
    about = esc(f': {outcome}' if outcome else '')
    legend_y = top + 34 * len(rows) + 24
    height = legend_y + 20 * n + 54 + 26 * (room // (width - 200))
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Arial, sans-serif" font-size="13" fill="#1a1a1a">',
        f'<rect width="{width}" height="{height}" fill="#fff"/>',
        f'<text x="20" y="28" font-size="16" font-weight="bold">{"Trustworthiness" if tool.kind == TRUST else "Risk of bias"} ({esc(tool.name)}){about}</text>',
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
    for answer in dict.fromkeys((*(a for i in range(n) for a in tool.options(i)), *tool.overall)):
        colour, mark = _MARKS[answer]
        if x + 38 + 7 * len(answer) > width:
            x, y = 26, y + 26
        out.append(f'<circle cx="{x}" cy="{y}" r="9" fill="{colour}"/><text x="{x}" y="{y + 4}" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">{mark}</text><text x="{x + 15}" y="{y + 4}">{esc(answer.capitalize())}</text>')
        x += 38 + 7 * len(answer)
    return "\n".join([*out, "</svg>"])


def render_risk_of_bias_summary_svg(rows: list[tuple[str, RiskOfBias]], tool_id: str, outcome: str = "") -> str:
    """Summary bars, as Cochrane shows them: for each item and overall, the share of studies with each judgement."""
    tool = TOOLS[tool_id]
    esc, left, bar, top, step = html.escape, 300, 420, 64, 30
    n, total = len(tool.items), max(len(rows), 1)
    names = [*(f"{i + 1}. {item}" for i, item in enumerate(tool.items)), "Overall"]
    answers = list(dict.fromkeys((*(a for i in range(n) for a in tool.options(i)), *tool.overall, *(a for _, v in rows for a in (*v.answers, v.overall)))))
    legend_y = top + step * (n + 1) + 26
    width = left + bar + 40
    room = sum(38 + 7 * len(a) for a in answers)
    height = legend_y + 30 + 26 * (room // (width - 60))
    about = esc(f": {outcome}" if outcome else "")
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Arial, sans-serif" font-size="13" fill="#1a1a1a">',
        f'<rect width="{width}" height="{height}" fill="#fff"/>',
        f'<text x="20" y="28" font-size="16" font-weight="bold">{"Trustworthiness" if tool.kind == TRUST else "Risk of bias"} summary ({esc(tool.name)}){about}</text>',
        f'<text x="20" y="48" font-size="12" fill="#4b5563">{len(rows)} {"study" if len(rows) == 1 else "studies"}. Each bar shows the share of studies with each judgement.</text>',
    ]
    for c, name in enumerate(names):
        y = top + step * c
        label = name if len(name) <= 42 else name[:41] + "…"
        bold = ' font-weight="bold"' if c == n else ""
        out.append(f'<text x="20" y="{y + 15}"{bold}>{esc(label)}<title>{esc(name)}</title></text>')
        counts: dict[str, int] = {}
        for _, value in rows:
            answer = value.overall if c == n else (value.answers[c] if c < len(value.answers) else "no information")
            counts[answer] = counts.get(answer, 0) + 1
        x = float(left)
        for answer in answers:
            if not counts.get(answer):
                continue
            w = counts[answer] / total * bar
            colour = _MARKS.get(answer, ("#7f8c8d", ""))[0]
            out.append(f'<g><title>{esc(answer)}: {counts[answer]}</title><rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="20" fill="{colour}"/></g>')
            x += w
    for p in (0, 50, 100):
        x = left + bar * p / 100
        out.append(f'<text x="{x:.0f}" y="{top + step * (n + 1) + 4}" text-anchor="middle" font-size="11" fill="#4b5563">{p}%</text>')
    x, y = 26, legend_y + 8
    for answer in answers:
        colour = _MARKS.get(answer, ("#7f8c8d", ""))[0]
        if x + 38 + 7 * len(answer) > width:
            x, y = 26, y + 26
        out.append(f'<rect x="{x - 8}" y="{y - 8}" width="16" height="16" fill="{colour}"/><text x="{x + 15}" y="{y + 4}">{esc(answer.capitalize())}</text>')
        x += 38 + 7 * len(answer)
    return "\n".join([*out, "</svg>"])

