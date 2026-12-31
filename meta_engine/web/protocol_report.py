"""The protocol of the review as a Word file. Its order follows PRISMA-P 2015, with texts for the PROSPERO form at the end.

It says only what is in the project. Every item that Murph cannot know is there too, marked for the reviewer. The plan for the analysis
describes how Murph calculates when nobody chooses otherwise, so that the plan and the later analysis can be compared.
"""

from __future__ import annotations

from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from meta_engine import __version__
from meta_engine.ai import completeness
from meta_engine.analysis.appraisal import TOOLS
from meta_engine.analysis.dataset import OUTCOME_ROLES, optional_roles
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import OutcomeType
from meta_engine.core.db import Database
from meta_engine.core.frameworks import FRAMEWORKS
from meta_engine.core.models import DATABASES, ExtractionField, Project, SearchMethod
from meta_engine.web import analysis, appraisal, design, planner, search_words
from meta_engine.web.common import file_name, require_project
from meta_engine.web.export import _KINDS
from meta_engine.web.search_report import _BLANK, _NAMES, DOCX, _docx

_KIND_NAMES = {
    OutcomeType.BINARY: "events in two groups", OutcomeType.CONTINUOUS: "a mean in two groups", OutcomeType.TIME_TO_EVENT: "time until an event",
    OutcomeType.PROPORTION: "a proportion in one group", OutcomeType.SINGLE_MEAN: "a mean in one group",
    OutcomeType.CORRELATION: "a correlation", OutcomeType.RATE: "events for the person-years of one group", OutcomeType.RATE_RATIO: "events for the person-years of two groups",
    OutcomeType.ACCURACY: "true and false results of a test", OutcomeType.ADJUSTED: "a ratio or difference with its confidence interval, as each paper gives it",
}
_MEASURE_NAMES = {
    "RR": "risk ratio", "OR": "odds ratio", "RD": "risk difference", "MD": "mean difference", "SMD": "standardised mean difference", "HEDGES_G": "Hedges' g",
    "HR": "hazard ratio", "PLOGIT": "proportion, on the logit scale", "PFT": "proportion, with the Freeman-Tukey transformation", "MEAN": "mean", "IR": "incidence rate for 1,000 person-years", "IRR": "incidence rate ratio", "ZCOR": "correlation, pooled with Fisher's z transformation", "ROM": "ratio of means, pooled on the log scale",
}
Line = tuple[str, Any]


def split_fields(fields: list[ExtractionField]) -> tuple[list[tuple[str, OutcomeType]], list[ExtractionField]]:
    """(the outcomes that can be analysed, the variables that describe a study)."""
    names, outcomes, parts = {f.name for f in fields}, [], set()
    for outcome in dict.fromkeys(f.name.rpartition(": ")[0] for f in fields if ": " in f.name):
        for kind, roles in OUTCOME_ROLES.items():
            wanted = {f"{outcome}: {label}" for label, _ in roles.values()}
            if wanted <= names:
                outcomes.append((outcome, kind))
                parts |= wanted | {f"{outcome}: {label}" for label, _ in optional_roles(kind).values()}
    return outcomes, [f for f in fields if f.name not in parts]


def _analysis_plan(kind: OutcomeType) -> str:
    if kind == OutcomeType.ACCURACY:
        return "Measures: sensitivity, specificity, likelihood ratios and the diagnostic odds ratio, with their 95% confidence intervals. Results are combined with the bivariate random-effects model with exact binomial counts, and shown in a summary ROC plot."
    first = analysis.MEASURES[kind][0]
    if first == "PLOGIT":
        model = "a random-effects logistic model (GLMM), which needs no correction for studies with no events"
    else:
        model = "a random-effects model, with the variance between studies estimated by restricted maximum likelihood (REML) and the 95% confidence interval by the Hartung-Knapp method"
    zero = " In a study with no events in one group, 0.5 is added to each count." if kind in (OutcomeType.BINARY, OutcomeType.RATE_RATIO) else " In a study with no events, 0.5 is used in place of 0." if kind == OutcomeType.RATE else ""
    return f"Measure: {_MEASURE_NAMES[first]}, with its 95% confidence interval. Results are combined with {model}.{zero}"


def _stage(db: Database, pid: str) -> str:
    """How far the review is, because registers ask whether a protocol was written before the work."""
    done = [
        (bool(db.list_search_runs(pid)), "searches"), (bool(db.list_screening_events(pid)), "screening"),
        (any(v.is_human_verified for v in db.map_effective_extraction_values(pid).values()), "data extraction"),
        (bool(db.list_audit_events(pid, entity_type="risk_of_bias")), "risk of bias assessment"), (bool(list_analysis_history(db, pid) or db.list_audit_events(pid, entity_type="accuracy_run") or db.list_audit_events(pid, entity_type="model_run")), "data analysis"),
    ]
    started = [name for yes, name in done if yes]
    return f"Already started when this file was made: {', '.join(started)}." if started else "When this file was made, neither the search nor any later step had started."


def _eligibility(project: Project) -> list[Line]:
    pico = project.pico
    out: list[Line] = [("Normal", f"{e['label']}: {getattr(pico, e['field']).strip() or _BLANK}") for e in FRAMEWORKS[pico.framework]["elements"]]
    if "study_design" not in {e["field"] for e in FRAMEWORKS[pico.framework]["elements"]}:
        out.append(("Normal", f"Study designs: {pico.study_design.strip() or _BLANK}"))
    out.append(("Normal", f"Years: {pico.start_year or 'any'} to {pico.end_year or 'any'}" if pico.start_year or pico.end_year else "Years: no limit"))
    out.append(("Normal", f"Languages and publication status: {_BLANK}"))
    for name, rules in (("A study is included if:", project.criteria.inclusion), ("A study is excluded if:", project.criteria.exclusion)):
        out.append(("Normal", name if rules else f"{name} {_BLANK}"))
        out += [("Normal", f"{c.code}. {c.description}") for c in rules]
    return out


def _selection(db: Database, pid: str) -> str:
    if db.double_screening(pid):
        return ("Two reviewers screen titles and abstracts, and then full texts, independently. The software hides each decision until both have decided. "
                f"Disagreements are settled by {_BLANK}. Agreement is reported as Cohen's kappa.")
    return f"In the software, one reviewer decides on titles and abstracts, and then on full texts. Whether a second reviewer checks this, and how: {_BLANK}"


def _lines(db: Database, pid: str) -> list[Line]:
    project = require_project(db, pid)
    pico, blank = project.pico, _BLANK
    versions = db.list_protocol_versions(pid)
    about = completeness.DESIGNS[design.of_project(db, project)]
    fields = db.list_extraction_fields(pid)
    outcomes, describing = split_fields(fields)
    stop = design.cannot(db, project)
    question = project.research_question.strip() or blank
    runs = [r for r in db.list_search_runs(pid) if r.method == SearchMethod.API]
    tool = TOOLS[appraisal.default_tool(db, project)]
    ai = bool([e for e in db.list_audit_events(pid) if e.entity_type == "ai_run"])

    out: list[Line] = [
        ("Title", "Review protocol"), ("Normal", project.title),
        ("Normal", f"Made with Murph {__version__} from version {versions[-1].version_number if versions else 'not saved'} of the protocol in the project. The numbers are the items of PRISMA-P 2015. "
                   f"Complete every part marked {blank}, and read the plan for the analysis: it describes how Murph calculates unless you choose otherwise."),
    ]
    if planner.is_draft(db, pid):
        out.append(("Normal", "Warning: the plan of this project is still a draft that nobody has confirmed."))
    out += [
        ("Heading1", "Administrative information"),
        ("Heading2", "1. Title"), ("Normal", f"{project.title}: a protocol. Type of review: {str(about['name']).lower()}."), ("Normal", f"If this updates an earlier review, name it: {blank}"),
        ("Heading2", "2. Registration"), ("Normal", f"Register and number: {blank}"),
        ("Heading2", "3. Authors"), ("Normal", f"Names, institutions, email addresses, and the corresponding author: {blank}"), ("Normal", f"What each author does, and who is responsible for the review: {blank}"),
        ("Heading2", "4. Amendments"),
    ]
    if len(versions) > 1:
        out.append(("Table", [["Version", "Date", "Why it changed"], *([str(v.version_number), str(v.created_at)[:10], v.amendment_note or ("First version" if v.version_number == 1 else "")] for v in versions)]))
    else:
        out.append(("Normal", "None so far. Every change of the protocol is saved as a new version with its date and reason."))
    out += [
        ("Heading2", "5. Support"), ("Normal", f"Funders or sponsors, and their role in the protocol: {blank}"),
        ("Heading1", "Introduction"),
        ("Heading2", "6. Rationale"), ("Normal", f"What is already known, and why this review is needed: {blank}"),
        ("Heading2", "7. Objectives"), ("Normal", question),
        ("Heading1", "Methods"),
        ("Heading2", "8. Eligibility criteria"), *_eligibility(project),
        ("Heading2", "9. Information sources"),
    ]
    if runs:
        out.append(("Normal", "Searched so far: " + "; ".join(dict.fromkeys(f"{_NAMES.get(r.source_db, (r.source_db.value, ''))[0]} ({str(r.executed_at)[:10]})" for r in runs)) + "."))
    out += [
        ("Normal", f"{'Further databases' if runs else 'Databases'}, with the planned dates: {blank}"), ("Normal", f"Study registries, reference lists, and contact with authors: {blank}"),
        ("Heading2", "10. Search strategy"),
    ]
    written = [r for r in runs if (r.query_string or "").strip()]
    source = written[-1].source_db if written else DATABASES[0]
    query = written[-1].query_string if written else search_words.suggested(db, project, source)
    if query:
        out += [("Normal", f"{'The search as it was run' if written else 'Draft of the search'} in {_NAMES[source][0]}:"), ("Code", query)]
    else:
        out.append(("Normal", f"Draft of the search for at least one database: {blank}"))
    out += [
        ("Heading2", "11. Study records"),
        ("Normal", "Data management: records, decisions, PDFs and extracted values are kept in Murph on the computer of the review team. Records with the same DOI or database number are joined automatically, and records with similar titles only when a reviewer confirms it."),
        ("Normal", f"Selection: {_selection(db, pid)}"),
        ("Normal", "Data collection: each value is saved with a quote from the paper and its page, and counts only once a reviewer has confirmed it. " + (f"Two reviewers collect the values independently. The software hides each entry until both are in. Differences are settled by {blank}." if (db.double_screening(pid) or {}).get("values") else f"Whether a second reviewer extracts independently: {blank}")),
        ("Normal", "Use of AI: " + ("an AI makes suggestions for " if ai else "if an AI makes suggestions for ") + ("screening or data collection. " if ai else "screening or data collection, ") + "a reviewer makes every decision, and the model and its instructions are recorded."),
        ("Heading2", "12. Data items"),
    ]
    if describing:
        out.append(("Table", [["Variable", "Type", "Meaning"], *([f"{f.name} ({f.unit})" if f.unit else f.name, _KINDS[f.data_type], "; ".join(x for x in (f.description, ", ".join(f.allowed_values or [])) if x)] for f in describing)]))
    else:
        out.append(("Normal", f"Variables to be collected from each study: {blank}"))
    out.append(("Heading2", "13. Outcomes and priorities"))
    if outcomes:
        out.append(("Table", [["Outcome", "Data", "Main or additional", "Time points"], *([name, _KIND_NAMES[kind], blank, pico.time.strip() or blank] for name, kind in outcomes)]))
    else:
        out.append(("Normal", f"Main and additional outcomes, with their time points: {pico.outcome.strip() + '. ' if pico.outcome.strip() else ''}{blank}"))
    out.append(("Heading2", "14. Risk of bias in individual studies"))
    out.append(("Normal", f"Tool: {tool.name} ({tool.use.lower()}). Parts: {'; '.join(tool.items).lower()}."))
    if (double := db.double_screening(pid)) and double["bias"]:
        out.append(("Normal", f"Two reviewers judge independently. The software hides each judgement until both are in. Disagreements are settled by {blank}. How the result is used: {blank}"))
    else:
        out.append(("Normal", f"Whether two reviewers assess independently, and how the result is used: {blank}"))
    out.append(("Heading2", "15. Data synthesis"))
    pooled = not stop and (about["pools"] or completeness.turned_on(about["id"]))
    if stop:
        out.append(("Normal", f"{stop['text']} The method, and the program for it: {blank}"))
    elif not pooled:
        out.append(("Normal", f"The results of this type of review are described and not pooled. How they are grouped and presented: {blank}"))
    else:
        out.append(("Normal", f"When the studies are similar enough to combine, and what is done if they are not: {blank}"))
        for name, kind in outcomes:
            out += [("Normal", f"{name}. {_analysis_plan(kind)}")]
        if not outcomes:
            out.append(("Normal", f"Measure and model for each outcome: {blank}"))
        subgroups = [f.name for f in fields if f.name.endswith(": Subgroup") or f.name == "Subgroup"]
        out += [
            ("Normal", "Differences between studies are described with the variance between studies (tau²), I² and, with a random-effects model, the prediction interval."),
            ("Normal", f"Subgroup analyses, with the reason for each: {', '.join(subgroups) + '. ' if subgroups else ''}{blank}"),
            ("Normal", "Sensitivity analyses: leaving out one study at a time, and leaving out studies with a high risk of bias."),
        ]
    out += [
        ("Heading2", "16. Meta-bias"),
        ("Normal", ("Small-study effects are looked at with a funnel plot. For comparisons of two groups with at least 10 studies, Egger's test is added. " if pooled else "") + f"How selective reporting within studies is judged: {blank}"),
        ("Heading2", "17. Confidence in the evidence"),
        ("Normal", "The certainty of each pooled result is rated with GRADE." if pooled else f"How the certainty of the evidence is judged: {blank}"),
    ]
    out += [
        ("Heading1", "Texts for PROSPERO"),
        ("Normal", "Copy these into the form. PROSPERO changes its form from time to time, so its headings may differ. It does not accept every type of review, for example scoping reviews. Check its rules first."),
        ("Heading2", "Review title"), ("Normal", project.title), ("Heading2", "Review question"), ("Normal", question),
        ("Heading2", "Condition or domain being studied"), ("Normal", pico.condition.strip() or blank),
        ("Heading2", "Participants or population"), ("Normal", pico.population.strip() or blank), ("Heading2", "Interventions or exposures"), ("Normal", pico.intervention.strip() or blank),
        ("Heading2", "Comparators or control"), ("Normal", pico.comparison.strip() or blank), ("Heading2", "Types of study to be included"), ("Normal", pico.study_design.strip() or blank),
        ("Heading2", "Context"), ("Normal", pico.context.strip() or blank),
        ("Heading2", "Main outcomes"), ("Normal", ("; ".join(n for n, _ in outcomes) or pico.outcome.strip() or blank) + (f". Choose which are main and which are additional: {blank}" if len(outcomes) > 1 else "")),
        ("Heading2", "Strategy for data synthesis"), ("Normal", "See item 15." if pooled else blank),
        ("Heading2", "Stage of the review"), ("Normal", _stage(db, pid)), ("Heading2", "Start date, planned end date, funding, conflicts of interest"), ("Normal", blank),
    ]
    return out


def get_report(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    name = f"protocol-{file_name(require_project(db, pid).title, 'project')}.docx"
    return Response(_docx(_lines(db, pid)), media_type=DOCX, headers={"Content-Disposition": f'attachment; filename="{name}"'})
