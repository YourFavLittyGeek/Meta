"""Methods and results of the review as a draft. Fixed sentences hold slots, and only a slot can hold a number or a text from the project.

No AI writes here, and no reference is added. What Murph cannot know is marked for the authors.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from meta_engine import __version__
from meta_engine.analysis.appraisal import TOOLS, TRUST, list_grades, list_risk_of_bias
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import ONE_GROUP, CIMethod, EffectMeasure, Estimator, MetaAnalysisResult
from meta_engine.analysis.plots import format_effect
from meta_engine.core.db import Database
from meta_engine.core.models import SearchMethod
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.web import accuracy, analysis, appraisal, dependencies, design, double, export, planner, search_again, summary
from meta_engine.web import models as other_models
from meta_engine.web.common import require_project
from meta_engine.web.protocol_report import _MEASURE_NAMES, _eligibility
from meta_engine.web.search_report import _BLANK, _NAMES


@dataclass(frozen=True)
class Slot:
    """`key` stays the same when the number changes, so two drafts can be compared. Without a key it is not compared."""

    text: str
    source: str
    key: str | None = None
    analysis: str | None = None


Part = str | Slot
Line = tuple[str, list[Any]]  # (style, parts), or ("Table", rows of cells that each hold parts)
_CONVERTED = "Mean and SD calculated from "


def _p(value: float) -> str:
    return "p < 0.001" if value < 0.001 else f"p = {value:.3f}"


def _s(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def chosen(db: Database, pid: str) -> list[MetaAnalysisResult]:
    """The newest run of each analysis. The same outcome with another measure or model is an analysis of its own."""
    last = {(r.config.outcome_name.strip().lower(), r.config.effect_measure, r.config.estimator, r.config.fixed_method): r for r in list_analysis_history(db, pid)}
    return sorted(last.values(), key=lambda r: (r.config.outcome_name.lower(), r.created_at))


def _model(r: MetaAnalysisResult) -> str:
    c = r.config
    if c.estimator == Estimator.FE:
        return {Estimator.MH: "a fixed-effect model with the Mantel-Haenszel method", Estimator.PETO: "a fixed-effect model with the Peto method"}.get(c.fixed_method, "a fixed-effect model with inverse-variance weights")
    if c.estimator == Estimator.GLMM:
        return "a random-effects logistic model (GLMM)"
    tau = "restricted maximum likelihood (REML)" if c.estimator == Estimator.REML else "the DerSimonian-Laird method"
    return f"a random-effects model, with the variance between studies estimated by {tau} and the confidence interval by the {'Hartung-Knapp' if r.pooled_random.ci_method == CIMethod.HKSJ else 'standard (Wald)'} method"


class _Of:
    """Slots of one analysis."""

    def __init__(self, r: MetaAnalysisResult, others: int) -> None:
        self.r = r
        c = r.config
        self.fixed = c.estimator == Estimator.FE
        self.name = c.outcome_name.strip() + (f" ({_MEASURE_NAMES[c.effect_measure.value]}, {'fixed' if self.fixed else 'random'} effects)" if others else "")
        self._key = f"{c.outcome_name.strip().lower()}|{c.effect_measure.value}|{c.estimator.value}|{c.fixed_method.value}"

    def __call__(self, what: str, text: Any) -> Slot:
        return Slot(f"{text:,}" if isinstance(text, int) else str(text), f"{self.name}: {what}", f"{self._key}|{what}", self.r.analysis_id)


def _synthesis_methods(of: _Of) -> Line:
    r, parts = of.r, []  # type: ignore[var-annotated]
    parts += [of("name", of.name), f": {_MEASURE_NAMES[r.config.effect_measure.value]}, combined with {_model(r)}."]
    if any(s.continuity_correction_applied for s in r.included_studies):
        parts.append(" In studies with no events in one group, 0.5 was added to each count.")
    if left := sum(e.reason.startswith("Zero-event") for e in r.excluded_studies):
        parts += [" ", of("studies left out for zero events", left), f" {_s(left, 'study', 'studies')} with no events in a group could not be used, because no correction was chosen."]
    if r.input_snapshot and all(str(s["study_id"]).startswith("typed-") for s in r.input_snapshot):
        parts += [f" The numbers of this analysis were typed by hand and have no quote in Murph. Say where they come from: {_BLANK}"]
    for w in r.warnings:
        if w.startswith(_CONVERTED):
            parts += [" The mean and SD were calculated from ", of("calculated values", w.removeprefix(_CONVERTED))]
    return "Normal", parts


def _analysis_results(of: _Of, why_old: list[str], grade: str | None) -> list[Line]:
    r, measure = of.r, of.r.config.effect_measure
    pooled = r.pooled_fixed if of.fixed else r.pooled_random
    k, people, show = r.k_included, appraisal.participants(r), lambda v: format_effect(measure, v)
    out: list[Line] = [("Heading2", [of("name", of.name)])]
    if why_old:
        out.append(("Normal", ["OUT OF DATE. ", of("why it is out of date", " ".join(why_old)), " Run this analysis again before you use this paragraph."]))
    who: list[Part] = [" with ", of("people", people), " people"] if people else []
    one = k == 1
    text: list[Part] = [of("studies", k), f" {_s(k, 'study', 'studies')}", *who, " reported this outcome, so nothing was combined. The " if one else " were combined. The pooled ",
                        f"{_MEASURE_NAMES[measure.value]} was ", of("result", analysis._interval(r, "random"))]
    if pooled.p_value is not None:
        text += [" (", of("p value", _p(pooled.p_value)), ")"]
    text.append(".")
    if r.config.outcome_type not in ONE_GROUP:
        none = 1.0 if pooled.on_log_scale else 0.0
        inside = pooled.display_ci_lower <= none <= pooled.display_ci_upper
        text += [f" The interval {'includes' if inside else 'does not include'} {'a correlation of 0' if measure == EffectMeasure.ZCOR else 'the value of no difference'}."]
    out.append(("Normal", text))
    if not one:
        h, spread = pooled.heterogeneity, []  # type: ignore[var-annotated]
        spread += ["Differences between studies: I² ", of("I²", f"{h.i2:.0f}%")]
        if not of.fixed:
            spread += [", tau² ", of("tau²", f"{h.tau2:.3f}")]
        if h.q_pvalue is not None:
            spread += [", test for heterogeneity ", of("test for heterogeneity", _p(h.q_pvalue))]
        spread.append(".")
        if not of.fixed and pooled.display_pi_lower is not None and pooled.display_pi_upper is not None:
            spread += [" The 95% prediction interval, the range for a new study, was ", of("prediction interval", f"{show(pooled.display_pi_lower)} to {show(pooled.display_pi_upper)}"), "."]
        out.append(("Normal", spread))
    if r.subgroups and len(r.subgroups.subgroups) > 1:
        groups: list[Part] = ["Subgroups: "]
        for i, g in enumerate(r.subgroups.subgroups):
            p = g.pooled_fixed if of.fixed else g.pooled_random
            groups += ["; " if i else "", of(f"subgroup {g.subgroup_name}", f"{g.subgroup_name} {analysis._pooled_text(measure, p)}, {g.k_studies} {_s(g.k_studies, 'study', 'studies')}")]
        out.append(("Normal", [*groups, ". Test for a difference between subgroups: ", of("subgroup test", _p(r.subgroups.p_between)), "."]))
    more: list[Part] = []
    if not of.fixed and r.leave_one_out:
        found = [s.display_estimate for s in r.leave_one_out]
        more += ["Leaving out one study at a time gave results from ", of("leave-one-out", f"{show(min(found))} to {show(max(found))}"), ". "]
    if not of.fixed and r.sensitivity_rob:
        s = r.sensitivity_rob[0]
        more += ["Without the studies with a high risk of bias, the result was ", of("without high risk of bias", f"{show(s.display_estimate)} (95% CI {show(s.display_ci_lower)} to {show(s.display_ci_upper)}; {s.k_studies} {_s(s.k_studies, 'study', 'studies')})"), ". "]
    bias = r.publication_bias
    if bias.egger_p is not None:
        more += ["Egger's test for small-study effects gave ", of("Egger's test", _p(bias.egger_p)), ". "]
    if more:
        out.append(("Normal", more))
    if judged := [s.risk_of_bias for s in r.included_studies if s.risk_of_bias]:
        count = ", ".join(f"{j} in {judged.count(j)}" for j in dict.fromkeys(sorted(judged)))
        out.append(("Normal", ["Risk of bias in these studies: ", of("risk of bias", count), " (", of("studies judged", f"{len(judged)} of {k}"), " judged)."]))
    if r.excluded_studies:
        out.append(("Normal", ["Not in this analysis: ", of("studies left out", "; ".join(f"{e.label} ({'its values are not all there and verified' if 'unverified' in e.reason else e.reason.rstrip('.')})" for e in r.excluded_studies)), "."]))
    out.append(("Normal", ["Certainty of the evidence (GRADE): ", of("certainty", grade.lower()), "."] if grade else [f"Certainty of the evidence: {_BLANK} (rate it in the analysis)."]))
    if notes := [w for w in r.warnings if not w.startswith(_CONVERTED)]:
        out.append(("Normal", ["For the authors, delete before you publish. Murph warned: ", of("warnings", " ".join(notes))]))
    return out


def _model_slot(run: dict[str, Any], what: str, text: str) -> Slot:
    return Slot(text, f"{run['outcome']}: {what}", f"{run['kind']}|{run['outcome'].lower()}|{what}", run["id"])


def _model_methods(run: dict[str, Any]) -> Line:
    return "Normal", [_model_slot(run, "name", run["outcome"]), ": ", _model_slot(run, "model", run["methods"]), f". The numbers were typed or filled in by hand and have no quote in Murph. Say where they come from: {_BLANK}"]


def _model_results(run: dict[str, Any]) -> list[Line]:
    out: list[Line] = [("Heading2", [_model_slot(run, "name", run["outcome"])]), ("Normal", [_model_slot(run, "result", run["results"])])]
    out.append(("Normal", [f"Certainty of the evidence: {_BLANK} (Murph has no GRADE rating for this kind of analysis)."]))
    if run["warnings"]:
        out.append(("Normal", ["For the authors, delete before you publish. Murph warned: ", _model_slot(run, "warnings", " ".join(run["warnings"]))]))
    return out


def _accuracy_methods(runs: list[dict[str, Any]]) -> Line:
    names = ", ".join(r["outcome"] for r in runs)
    return "Normal", [Slot(names, "Outcome"), ": sensitivity and specificity were combined with the bivariate random-effects model with exact binomial counts, and are shown in a summary ROC plot."]


def _accuracy_results(run: dict[str, Any], why_old: list[str]) -> list[Line]:
    name, r = run["outcome"].strip(), accuracy.result_of(run)

    def of(what: str, text: Any) -> Slot:
        return Slot(f"{text:,}" if isinstance(text, int) else str(text), f"{name}: {what}", f"accuracy|{name.lower()}|{what}", run["id"])

    out: list[Line] = [("Heading2", [of("name", name)])]
    if why_old:
        out.append(("Normal", ["OUT OF DATE. ", of("why it is out of date", " ".join(why_old)), " Run this analysis again before you use this paragraph."]))
    ill, well = sum(s.tp + s.fn for s in r.studies), sum(s.fp + s.tn for s in r.studies)
    out.append(("Normal", [
        of("studies", len(r.studies)), " studies with ", of("people with the disease", ill), " people who have the disease and ", of("people without the disease", well), " who do not were combined. The pooled sensitivity was ",
        of("sensitivity", accuracy.share(r.sensitivity)), " and the pooled specificity ", of("specificity", accuracy.share(r.specificity)), ". The likelihood ratio of a positive result was ", of("positive likelihood ratio", accuracy.ratio(r.positive_ratio)),
        ", and of a negative result ", of("negative likelihood ratio", accuracy.ratio(r.negative_ratio)), ".",
    ]))
    out.append(("Normal", [f"Certainty of the evidence: {_BLANK} (Murph has no GRADE rating for test accuracy)."]))
    if run["excluded"]:
        out.append(("Normal", ["Not in this analysis: ", of("studies left out", "; ".join(e["label"] for e in run["excluded"])), "."]))
    if run["warnings"]:
        out.append(("Normal", ["For the authors, delete before you publish. Murph warned: ", of("warnings", " ".join(run["warnings"]))]))
    return out


def _selection(db: Database, pid: str) -> list[Line]:
    c = compute_prisma_counts(db, pid)

    def n(what: str, value: int) -> Slot:
        return Slot(f"{value:,}", f"PRISMA counts: {what}", f"prisma|{what}")

    if not c.identified_total and not c.included_final:
        return [("Normal", [f"No search is recorded in this project: {_BLANK}"])]
    out: list[Line] = []
    if c.pending_abstract or c.pending_fulltext or c.reports_pending_retrieval:
        out.append(("Normal", [
            "NOT FINISHED. Still open: ", n("undecided records", c.pending_abstract), " records, ", n("papers without a PDF", c.reports_pending_retrieval), " papers to find and ",
            n("undecided full texts", c.pending_fulltext), " full texts. The counts below will change.",
        ]))
    if not c.reconciles:
        out.append(("Normal", ["The counts below do not add up. Look at the PRISMA page before you use them."]))
    were = lambda v: _s(v, "was", "were")  # noqa: E731
    out.append(("Normal", [
        "The searches found ", n("records found", c.identified_total), f" {_s(c.identified_total, 'record', 'records')}. ", n("duplicates", c.duplicates_removed),
        f" {_s(c.duplicates_removed, 'duplicate was', 'duplicates were')} removed",
        *([", and ", n("removed for other reasons", c.removed_before_screening_other), f" {_s(c.removed_before_screening_other, 'record was', 'records were')} removed for other reasons"] if c.removed_before_screening_other else []),
        ". ", n("screened", c.screened), f" {_s(c.screened, 'record was', 'records were')} screened by title and abstract, and ", n("excluded by title and abstract", c.excluded_abstract), f" {were(c.excluded_abstract)} excluded.",
    ]))
    reasons = "; ".join(f"{c.reason_names.get(k, k)}, {v:,}" for k, v in c.excluded_fulltext_by_reason.items())
    out.append(("Normal", [
        n("reports sought", c.reports_sought), f" {_s(c.reports_sought, 'report was', 'reports were')} sought, and ", n("reports not retrieved", c.reports_not_retrieved), " could not be retrieved. ",
        n("full texts assessed", c.fulltext_assessed), f" {_s(c.fulltext_assessed, 'full text was', 'full texts were')} assessed, and ", n("full texts excluded", c.excluded_fulltext), f" {were(c.excluded_fulltext)} excluded",
        *([" (", Slot(reasons, "PRISMA counts: reasons", "prisma|reasons"), ")"] if reasons else []), ". The review includes ", n("studies included", c.included_final),
        f" {_s(c.included_final, 'study', 'studies')}. The flow diagram is a picture of its own in Murph.",
    ]))
    for s in double.stages(db, pid):
        if s["both"] and s["kappa"] is not None:
            interval = f" (95% CI {s['low']:.2f} to {s['high']:.2f})" if s["low"] is not None else ""
            key = f"agreement|{s['stage']}"
            out.append(("Normal", [
                f"{s['name']}: the two reviewers agreed on ", Slot(f"{s['same']:,} of {s['both']:,}", f"Agreement: {s['name']}", key), ", Cohen's kappa ",
                Slot(f"{s['kappa']:.2f}{interval}", f"Kappa: {s['name']}", f"{key}|kappa"), ".",
            ]))
    return out


def _included(db: Database, pid: str) -> list[Slot]:
    seen: dict[str, Slot] = {}
    for r in export.rows(db, pid)[1]:
        if r["included"]:
            title = str(r["title"] or "Untitled")
            text = f"{r['study']}. {title}{'' if title.endswith(('.', '?')) else '.'}" + (f" doi:{r['doi']}" if r["doi"] else f" PMID {r['pmid']}" if r["pmid"] else "")
            seen.setdefault(text, Slot(text, "Included study in this project"))
    return [seen[k] for k in sorted(seen, key=str.lower)]


def _table(db: Database, pid: str, results: list[MetaAnalysisResult], names: dict[str, _Of]) -> list[Line]:
    """The summary of findings, each cell tied to its analysis."""
    ids = {r.analysis_id for r in results}
    rows = [r["id"] for r in summary.rows(db, pid, ids)]
    if not rows:
        return []
    lines = summary.lines(db, pid, ids)
    at = next(i for i, (style, _) in enumerate(lines) if style == "Table")
    head, *body = lines[at][1]

    def cell(i: str, title: str, text: str) -> list[Part]:
        slot = names[i](f"summary of findings, {title[0].lower()}{title[1:]}", text)
        # The other columns repeat what the paragraphs say, and one change should be listed once
        return [slot if "1,000" in title else Slot(slot.text, slot.source, None, slot.analysis)] if text else [""]

    cells = [[[h] for h in head], *([cell(i, h, c) for h, c in zip(head, row)] for i, row in zip(rows, body))]
    notes: list[Line] = [("Normal", [Slot(text, "Note under the summary of findings") if text.startswith("[") else text]) for _, text in lines[at + 1 :]]
    return [("Heading2", ["Summary of findings"]), ("Table", cells), *notes]


def lines(db: Database, pid: str) -> list[Line]:
    project = require_project(db, pid)
    results = chosen(db, pid)
    count = [r.config.outcome_name.strip().lower() for r in results]
    of = {r.analysis_id: _Of(r, count.count(r.config.outcome_name.strip().lower()) - 1) for r in results}
    tests, modelled = accuracy.latest(db, pid), other_models.latest(db, pid)
    old, grades = dependencies.outdated(db, pid, results), list_grades(db, pid)
    runs, audit = db.list_search_runs(pid), db.list_audit_events(pid)
    protocol = lambda text: Slot(text, "Protocol")  # noqa: E731

    out: list[Line] = [
        ("Title", ["Draft: methods and results"]), ("Normal", [protocol(project.title)]),
        ("Normal", [f"A draft, not a finished text. Murph {__version__} put it together from fixed sentences and the numbers of this project. No AI wrote it. Read every sentence, "
                    f"complete the parts marked {_BLANK}, and add your references: Murph adds none. Introduction and discussion are yours to write."]),
    ]
    if old:
        out.append(("Normal", ["OUT OF DATE: ", Slot("; ".join(of[i].name for i in old), "Analyses that are out of date"), ". Run these analyses again and save a new draft."]))
    if planner.is_draft(db, pid):
        out.append(("Normal", ["The plan of this project is still a draft that nobody has confirmed."]))

    versions = db.list_protocol_versions(pid)
    out += [("Heading1", ["Methods"]), ("Heading2", ["Protocol and registration"]), ("Normal", [f"Register and number: {_BLANK}"])]
    if len(versions) > 1:
        out.append(("Normal", ["The protocol was changed ", Slot(f"{len(versions) - 1:,}", "Versions of the protocol", "protocol|changes"), f" {_s(len(versions) - 1, 'time', 'times')} after its first version. What changed and why: {_BLANK}"]))
    out.append(("Heading2", ["Eligibility criteria"]))
    out += [(style, [text if text == _BLANK else protocol(text)]) for style, text in _eligibility(project)]

    out.append(("Heading2", ["Information sources and search"]))
    searched: dict[str, str] = {}
    again = search_again.known(db, pid)
    for run in runs:
        if run.method == SearchMethod.API:
            searched[_NAMES.get(run.source_db, (run.source_db.value, ""))[0]] = str(run.executed_at)[:10]
    if searched:
        out.append(("Normal", ["Searched, with the date of the last search: ", Slot("; ".join(f"{k} ({v})" for k, v in searched.items()), "Searches", "search|databases"), ". The full text of every search is in the search report, for the appendix."]))
    if any(r.run_id in again for r in runs):
        new = sum(r.run_id in again for r in db.list_raw_records(pid))
        out.append(("Normal", ["The searches were run again before the review was finished, which added ", Slot(f"{new:,}", "New records of the repeated searches", "search|again"), f" {_s(new, 'record', 'records')}."]))
    if files := [r for r in runs if r.method not in (SearchMethod.API, SearchMethod.CITATIONS)]:
        out.append(("Normal", ["Records were also imported from ", Slot(f"{len(files):,}", "Imported files", "search|files"), f" {_s(len(files), 'file', 'files')}. Where they come from, with dates: {_BLANK}"]))
    if any(r.method == SearchMethod.CITATIONS for r in runs):
        out.append(("Normal", ["The reference lists of included papers, and the papers that cite them, were searched through OpenAlex."]))
    out.append(("Normal", [f"{'Other sources' if runs else 'Databases and other sources, with dates'}: {_BLANK}"]))

    out.append(("Heading2", ["Selection and data collection"]))
    two = db.double_screening(pid)
    if two:
        out.append(("Normal", [f"Two reviewers screened titles and abstracts, and then full texts, independently. The software hid each decision until both had decided. Disagreements were settled by {_BLANK}."]))
        for s in double.stages(db, pid):
            if s["stage"] not in ("bias", "values") and s["total"] and s["both"] < s["total"]:
                out.append(("Normal", [f"{s['name']}: only ", Slot(f"{s['both']:,} of {s['total']:,}", f"Decided by both: {s['name']}", f"agreement|{s['stage']}|both"), f" were decided by both reviewers independently. Say how the others were decided: {_BLANK}"]))
    elif not db.list_screening_events(pid):
        out.append(("Normal", [f"How studies were selected, and by how many reviewers: {_BLANK}"]))
    else:
        out.append(("Normal", [f"Titles and abstracts were screened first, and then full texts. How many reviewers decided, and how disagreements were settled: {_BLANK}"]))
    confirmed = sum(v.is_human_verified for v in {**db.map_effective_extraction_values(pid), **db.map_result_values(pid)}.values())
    pairs = next((s for s in double.stages(db, pid) if s["stage"] == "values"), None)
    if confirmed and pairs and pairs["both"]:
        out.append(("Normal", ["Two reviewers collected the data independently in Murph. The software hid each entry, and every suggestion of an AI, until both had entered theirs. Each value was saved with a quote from the paper and its page. Both entered the same for ",
                               Slot(f"{pairs['same']:,} of {pairs['both']:,}", "Values that both entered the same", "agreement|values"), " values. Differences were settled ", f"{_BLANK}. Confirmed values: ",
                               Slot(f"{confirmed:,}", "Confirmed values", "extraction|confirmed"), *([f", of which {confirmed - pairs['both']:,} were entered by one reviewer"] if confirmed > pairs["both"] else []), "."]))
    elif confirmed:
        out.append(("Normal", ["Data were collected in Murph. Each value was saved with a quote from the paper and its page, and used only once a reviewer had confirmed it. Confirmed values: ",
                               Slot(f"{confirmed:,}", "Confirmed values", "extraction|confirmed"), f". Whether a second reviewer extracted independently: {_BLANK}"]))
    else:
        out.append(("Normal", [f"How data were collected: {_BLANK}"]))
    if models := sorted({str(e.payload["model"]) for e in audit if e.entity_type == "ai_run" and e.payload.get("model")}):
        out.append(("Normal", ["An AI made suggestions (", Slot(", ".join(models), "AI models used"), f"). A reviewer made every decision and confirmed every value. For which steps you used it: {_BLANK}"]))

    out.append(("Heading2", ["Risk of bias and certainty"]))
    papers = {appraisal._subject(p) for p in appraisal._papers(db, pid)}
    tools = sorted({TOOLS[v.tool].name for r in [None, *(x.config.outcome_name for x in results)] for k, v in list_risk_of_bias(db, pid, r).items() if k in papers})
    if tools:
        how = "Two reviewers judged independently." if two and two["bias"] else f"How many reviewers judged: {_BLANK}"
        out.append(("Normal", ["Risk of bias was judged with: ", Slot(", ".join(tools), "Risk of bias"), f". {how}"]))
    else:
        out.append(("Normal", [f"How risk of bias was judged: {_BLANK}"]))
    if trust := [v for k, v in list_risk_of_bias(db, pid, kind=TRUST).items() if k in papers]:
        serious = sum(v.overall == "serious concerns" for v in trust)
        out.append(("Normal", ["Whether the trials can be trusted was judged with INSPECT-SR. Trials judged: ", Slot(f"{len(trust):,}", "Trials judged with INSPECT-SR", "extraction|trust"),
                               f", with serious concerns about {serious:,}. What was done with those: {_BLANK}" if serious else ". None raised serious concerns."]))
    if any(r.analysis_id in grades for r in results):
        out.append(("Normal", ["The certainty of the evidence was rated with GRADE."]))

    out.append(("Heading2", ["Synthesis"]))
    if results:
        out.append(("Normal", ["Every estimate is given with its 95% confidence interval (CI)."]))
        out += [_synthesis_methods(of[r.analysis_id]) for r in results]
        out.append(("Normal", ["Differences between studies were described with I² and, for random-effects models, with tau² and a prediction interval. "
                               f"The analyses were calculated with Murph {__version__}. Which analyses were planned in the protocol, and which were added later: {_BLANK}"]))
        if any(count.count(n) > 1 for n in count):
            out.append(("Normal", [f"One outcome was analysed in more than one way. Which analysis is the main one, and why: {_BLANK}"]))
    if tests:
        out.append(_accuracy_methods(tests))
    out += [_model_methods(r) for r in modelled]
    if not results and not tests and not modelled:
        stop = design.cannot(db, project)
        out.append(("Normal", [f"{stop['text'] + ' ' if stop else ''}How the results were combined or described: {_BLANK}"]))

    out += [("Heading1", ["Results"]), ("Heading2", ["Study selection"]), *_selection(db, pid)]
    studies = _included(db, pid)
    out += [("Heading2", ["Study characteristics"]), ("Normal", [f"Describe the included studies: {_BLANK}" + (" Murph has a table of their characteristics as a file of its own." if studies else "")])]
    if results:
        for r in results:
            grade = grades.get(r.analysis_id)
            out += _analysis_results(of[r.analysis_id], old.get(r.analysis_id, []), grade.certainty if grade else None)
        out += _table(db, pid, results, of)
    stale = accuracy.outdated(db, pid, tests)
    for run in tests:
        out += _accuracy_results(run, stale.get(run["id"], []))
    for run in modelled:
        out += _model_results(run)
    if not results and not tests and not modelled:
        out += [("Heading2", ["Results of the syntheses"]), ("Normal", [f"There is no saved analysis in this project: {_BLANK}"])]
    if studies:
        out += [("Heading1", ["Included studies"]), ("Normal", ["Only the studies of this project. Take the full references from your reference program."]), *(("Normal", [s]) for s in studies)]
    if results:
        out += [("Heading1", ["Where the numbers come from"]), ("Normal", ["For the authors, delete before you publish. Each number in the results belongs to one of these saved analyses."])]
        out.append(("Table", [[["Outcome"], ["Analysis"], ["Calculated on"]], *([[of[r.analysis_id]("name", of[r.analysis_id].name)], [Slot(r.analysis_id, "Analysis", None, r.analysis_id)], [Slot(str(r.created_at)[:10], "Analysis", None, r.analysis_id)]] for r in results)]))
    return out


def slots(found: list[Line]) -> list[Slot]:
    parts = [p for style, body in found for p in ([x for row in body for cell in row for x in cell] if style == "Table" else body)]
    return [p for p in parts if isinstance(p, Slot)]


def plain(found: list[Line]) -> list[tuple[str, Any]]:
    """For Word: the same without the sources."""
    join = lambda parts: "".join(p.text if isinstance(p, Slot) else p for p in parts)  # noqa: E731
    return [(style, [[join(cell) for cell in row] for row in body] if style == "Table" else join(body)) for style, body in found]
