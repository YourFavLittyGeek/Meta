"""Two checklists that a journal or a strict reader asks for: PRISMA 2020, and AMSTAR 2 about the review itself.

DALIL fills in what it knows from the project. For PRISMA it says in which part of the draft an item stands and what is missing there.
For AMSTAR 2 it proposes an answer with the reason, and the reviewer can change every one of them.

PRISMA 2020: Page 2021, BMJ 372:n71, free to use under CC BY 4.0. AMSTAR 2: Shea 2017, BMJ 358:j4008, in our own short words.
"""

from __future__ import annotations

from datetime import date
from typing import Any, NamedTuple

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis.appraisal import list_grades, list_risk_of_bias
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.core.db import Database
from meta_engine.core.models import SearchMethod
from meta_engine.web import accuracy, appraisal, double, excluded_table, models
from meta_engine.web.common import file_name, require_project
from meta_engine.web.protocol_report import Line
from meta_engine.web.search_report import DOCX, _docx

LOG = "amstar2"
YES, PARTIAL, NO, NOT_NEEDED = "yes", "partial", "no", "na"
ANSWERS = {YES: "Yes", PARTIAL: "Partial yes", NO: "No", NOT_NEEDED: "No meta-analysis"}


class Question(NamedTuple):
    id: str
    text: str
    critical: bool
    answers: tuple[str, ...] = (YES, NO)


QUESTIONS = (
    Question("1", "Do the question and the rules for including studies name the people, the intervention, the comparison and the outcome?", False),
    Question("2", "Were the methods fixed before the review began, in a registered or published protocol, and is every change explained?", True, (YES, PARTIAL, NO)),
    Question("3", "Does the review explain why it includes these designs of study?", False),
    Question("4", "Was the search thorough: two databases or more, the full search words, reference lists, registries, and not older than 24 months?", True, (YES, PARTIAL, NO)),
    Question("5", "Did two people select the studies independently?", False),
    Question("6", "Did two people collect the data independently?", False),
    Question("7", "Does the review list the excluded full texts, each with its reason?", True, (YES, PARTIAL, NO)),
    Question("8", "Are the included studies described in enough detail?", False, (YES, PARTIAL, NO)),
    Question("9", "Was the risk of bias of each study judged with a suitable tool?", True, (YES, PARTIAL, NO)),
    Question("10", "Does the review report who paid for the included studies?", False),
    Question("11", "If results were pooled, were the methods right for it?", True, (YES, NO, NOT_NEEDED)),
    Question("12", "If results were pooled, was it checked how the risk of bias changes the result?", False, (YES, NO, NOT_NEEDED)),
    Question("13", "Does the discussion take the risk of bias of the studies into account?", True),
    Question("14", "Does the review explain and discuss the differences between the results?", False),
    Question("15", "If results were pooled, was publication bias looked at, and its effect discussed?", True, (YES, NO, NOT_NEEDED)),
    Question("16", "Do the authors report their own conflicts of interest and who paid for the review?", False),
)


def proposed(db: Database, pid: str) -> dict[str, tuple[str | None, str]]:
    """For each question an answer, or None when only the reviewer can know, and what DALIL saw."""
    project = require_project(db, pid)
    pico, found = project.pico, {}
    parts = {"population or condition": pico.population or pico.condition, "intervention or exposure": pico.intervention, "comparison": pico.comparison, "outcome": pico.outcome}
    open_ = [k for k, v in parts.items() if not v.strip()]
    if pico.one_group:
        found["1"] = (None, "Your question is about one group, so it has no comparison. AMSTAR 2 was made for reviews of interventions.")
    else:
        found["1"] = (NO, f"The question does not name: {', '.join(open_)}.") if open_ else (YES, "The question names all four parts.")
    versions = db.list_protocol_versions(pid)
    found["2"] = (None, f"DALIL keeps {f'all {len(versions)} versions of your protocol' if len(versions) > 1 else 'your protocol'}, but cannot see whether it was registered before you began, for example in PROSPERO.")
    found["3"] = (None, "Say in the methods why you include only trials, or also other studies.")

    runs = db.list_search_runs(pid)
    searched = {r.source_db for r in runs if r.method == SearchMethod.API}
    files = [r for r in runs if r.method not in (SearchMethod.API, SearchMethod.CITATIONS)]
    cited = any(r.method == SearchMethod.CITATIONS for r in runs)
    last = max((str(r.executed_at)[:10] for r in runs), default="")
    old = bool(last) and (date.today() - date.fromisoformat(last)).days > 730
    seen = f"{len(searched)} {'database' if len(searched) == 1 else 'databases'} searched in DALIL" + (f", {len(files)} {'file' if len(files) == 1 else 'files'} imported" if files else "") + (f", last on {last}" if last else "") + "."
    if old:
        found["4"] = (NO, f"{seen} That is more than 24 months ago. Search again.")
    elif len(searched) + len(files) < 2:
        found["4"] = (NO, f"{seen} At least two are needed.")
    else:
        found["4"] = (PARTIAL, f"{seen} " + ("Reference lists were searched. " if cited else "Search the reference lists of the included papers. ") + "For a full yes also search registries of trials and ask experts, and say so.")

    stages = {s["stage"]: s for s in double.stages(db, pid)}

    def by_two(names: tuple[str, ...], what: str) -> tuple[str | None, str]:
        rows = [stages[n] for n in names if n in stages and stages[n]["total"]]
        if len(rows) < len(names):
            return None, f"DALIL has no record that two people {what} independently. If they did it outside DALIL, answer yes."
        if all(s["both"] >= s["total"] for s in rows):
            return YES, "Both decided on everything, and DALIL hid each answer until both were in."
        return None, "Not everything was done by two people: " + "; ".join(f"{s['name'].lower()} {s['both']} of {s['total']}" for s in rows) + ". A sample is enough if both agreed on at least 80% of it."

    found["5"], found["6"] = by_two(("abstract", "fulltext"), "selected the studies"), by_two(("values",), "collected the data")
    out, unclear = excluded_table.excluded(db, pid)
    if unclear:
        found["7"] = (PARTIAL, f"{unclear} of {len(out)} excluded full texts have no reason. Add it on the Full text page.")
    elif out:
        found["7"] = (YES, f"DALIL has a Word table of all {len(out)} with their reasons under Files. Publish it with the review.")
    else:
        found["7"] = (None, "No full text has been excluded yet.")
    fields = db.list_extraction_fields(pid)
    found["8"] = (None, "DALIL has a table of the included studies under Files. It has what you extracted." if fields else "Nothing has been extracted that describes the studies.")
    papers, judged = [appraisal._subject(p) for p in appraisal.to_judge(db, pid)], list_risk_of_bias(db, pid)
    missing = sum(p not in judged for p in papers)
    found["9"] = (None, "There are no included studies yet.") if not papers else (NO, f"{missing} of {len(papers)} studies have no judgement yet.") if missing else (YES, "Every included study was judged.")
    money = [f.name for f in fields if any(w in f.name.lower() for w in ("fund", "sponsor", "paid"))]
    found["10"] = (YES, f"You extracted it: {money[0]}. Report it, also where a study says nothing.") if money else (NO, "No variable asks for it. Add one, such as “Funding”, on the Extraction page.")

    results = [r for r in list_analysis_history(db, pid)]
    pooled = bool(results) or bool(accuracy.runs(db, pid)) or bool(models.runs(db, pid))
    if not pooled:
        none = (NOT_NEEDED, "There is no saved analysis.")
        found["11"] = found["12"] = found["15"] = none
    else:
        found["11"] = (None, "DALIL weighs the studies and measures how much they differ. Whether these studies should be pooled at all is for you to say.")
        found["12"] = (YES, "There is an analysis without the studies at high risk of bias. Report it.") if any(r.sensitivity_rob for r in results) else (None, "Repeat the analysis without the studies at high risk of bias, or say that all are at low risk.")
        tested = [r for r in results if r.publication_bias.egger_p is not None]
        most = max((r.k_included for r in results), default=0)
        found["15"] = (None, f"DALIL made a funnel plot and Egger's test for {len(tested)} {'result' if len(tested) == 1 else 'results'}. Discuss what they mean for yours.") if tested else (None, f"Your largest analysis has {most} studies. With fewer than 10 a test says little: write that.")
    found["13"] = (None, "The discussion is yours to write." + (" Your GRADE ratings help here." if list_grades(db, pid) else ""))
    found["14"] = (None, "I², tau² and the prediction interval are in the draft. Say what could explain the differences.")
    found["16"] = (None, "Only you know this. Write it even when there is nothing to declare.")
    return found


def rating(answers: dict[str, str | None]) -> str:
    """The overall confidence by the rule of AMSTAR 2, from the weak points."""
    critical = sum(answers[q.id] == NO for q in QUESTIONS if q.critical)
    other = sum(answers[q.id] == NO for q in QUESTIONS if not q.critical)
    return "Critically low" if critical > 1 else "Low" if critical else "Moderate" if other > 1 else "High"


def amstar(db: Database, pid: str) -> dict[str, Any]:
    from meta_engine.web import drafts

    said = drafts.sentences(db, pid)
    given: dict[str, str] = {}
    for e in db.list_audit_events(pid, entity_type=LOG):
        given[e.entity_id] = e.payload["answer"]
    rows, answers, guesses = [], {}, proposed(db, pid)
    for q in QUESTIONS:
        guess, why = guesses[q.id]
        own = given.get(q.id) or None
        answers[q.id] = own or guess
        rows.append({"id": q.id, "text": q.text, "critical": q.critical, "why": why, "proposed": guess, "own": own, "draft": {"text": s["draft"], "facts": s["facts"]} if (s := said.get(f"A{q.id}")) else None, "answer": own or guess, "answers": [{"id": a, "name": ANSWERS[a]} for a in q.answers]})
    return {"rows": rows, "open": sum(a is None for a in answers.values()), "rating": rating(answers)}


def get_amstar(db: Database, request: Request, body: Any) -> Any:
    return amstar(db, request.path_params["pid"])


def save_amstar(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    question = next((q for q in QUESTIONS if q.id == body.get("id")), None)
    answer = str(body.get("answer") or "")
    if question is None or (answer and answer not in question.answers):
        raise ValueError("Request refused.")
    # An empty answer goes back to what DALIL proposes
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=question.id, action="answered", payload={"answer": answer})
    return amstar(db, pid)


def amstar_lines(db: Database, pid: str) -> list[Line]:
    project, found = require_project(db, pid), amstar(db, pid)
    verdict = found["rating"] if not found["open"] else "nothing wrong so far" if found["rating"] == "High" else f"{found['rating']} so far"
    return [
        ("Title", "AMSTAR 2 self-check"), ("Normal", project.title),
        ("Normal", f"Confidence in the results of this review by the rule of AMSTAR 2: {verdict}." + (f" {found['open']} questions are still open." if found["open"] else "")),
        ("Normal", "A no to one critical question gives Low, and to two or more Critically low. More than one no to the other questions gives Moderate. AMSTAR 2 was made for reviews of interventions. It is about how the review was made, not about its topic."),
        ("Table", [["No.", "Question", "Critical", "Answer", "Note"], *([r["id"], r["text"], "Yes" if r["critical"] else "", ANSWERS[r["answer"]] if r["answer"] else "Open", r["why"] if r["answer"] == r["proposed"] or not r["answer"] else "Answered by the reviewer."] for r in found["rows"])]),
        ("Normal", "AMSTAR 2: Shea BJ and others, BMJ 2017;358:j4008. The questions are shortened here."),
    ]


# --- PRISMA 2020 --------------------------------------------------------------

# Section, topic, number, the item in short, where DALIL's draft has it (empty: nowhere), and what stays with the authors
PRISMA = (
    ("Title", "Title", "1", "Identify the report as a systematic review.", "", "Write “systematic review” in the title."),
    ("Abstract", "Abstract", "2", "See the PRISMA 2020 for Abstracts checklist.", "", "Write the abstract last."),
    ("Introduction", "Rationale", "3", "Describe the rationale for the review in the context of existing knowledge.", "", "Write the introduction."),
    ("Introduction", "Objectives", "4", "Provide an explicit statement of the objective(s) or question(s) the review addresses.", "", "Your question stands in the protocol file."),
    ("Methods", "Eligibility criteria", "5", "Specify the inclusion and exclusion criteria for the review and how studies were grouped for the syntheses.", "Eligibility criteria", "How the studies were grouped."),
    ("Methods", "Information sources", "6", "Specify all databases, registers, websites, organisations, reference lists and other sources searched or consulted to identify studies. Specify the date when each source was last searched or consulted.", "Information sources and search", "Sources that you searched outside DALIL."),
    ("Methods", "Search strategy", "7", "Present the full search strategies for all databases, registers and websites, including any filters and limits used.", "The search report, a file of its own", "Attach it as an appendix."),
    ("Methods", "Selection process", "8", "Specify the methods used to decide whether a study met the inclusion criteria, including how many reviewers screened each record and each report retrieved, whether they worked independently, and if applicable, details of automation tools used in the process.", "Selection and data collection", "How disagreements were settled."),
    ("Methods", "Data collection process", "9", "Specify the methods used to collect data from reports, including how many reviewers collected data from each report, whether they worked independently, any processes for obtaining or confirming data from study investigators, and if applicable, details of automation tools used in the process.", "Selection and data collection", "Whether you wrote to authors of studies."),
    ("Methods", "Data items", "10a", "List and define all outcomes for which data were sought. Specify whether all results that were compatible with each outcome domain in each study were sought, and if not, the methods used to decide which results to collect.", "", "The outcomes stand in the protocol file. Say which result you took when a study gave several."),
    ("Methods", "Data items", "10b", "List and define all other variables for which data were sought. Describe any assumptions made about any missing or unclear information.", "", "The variables stand in the protocol file."),
    ("Methods", "Study risk of bias assessment", "11", "Specify the methods used to assess risk of bias in the included studies, including details of the tool(s) used, how many reviewers assessed each study and whether they worked independently, and if applicable, details of automation tools used in the process.", "Risk of bias and certainty", ""),
    ("Methods", "Effect measures", "12", "Specify for each outcome the effect measure(s) used in the synthesis or presentation of results.", "Synthesis", ""),
    ("Methods", "Synthesis methods", "13a", "Describe the processes used to decide which studies were eligible for each synthesis.", "", "Say which studies were pooled together, and why."),
    ("Methods", "Synthesis methods", "13b", "Describe any methods required to prepare the data for presentation or synthesis, such as handling of missing summary statistics, or data conversions.", "", "The notes of an analysis name the studies whose mean and SD were calculated."),
    ("Methods", "Synthesis methods", "13c", "Describe any methods used to tabulate or visually display results of individual studies and syntheses.", "", "One sentence about the forest plots and tables."),
    ("Methods", "Synthesis methods", "13d", "Describe any methods used to synthesize results and provide a rationale for the choice(s). If meta-analysis was performed, describe the model(s), method(s) to identify the presence and extent of statistical heterogeneity, and software package(s) used.", "Synthesis", "Why you chose this model."),
    ("Methods", "Synthesis methods", "13e", "Describe any methods used to explore possible causes of heterogeneity among study results.", "", "Name subgroups or a meta-regression, if you did any."),
    ("Methods", "Synthesis methods", "13f", "Describe any sensitivity analyses conducted to assess robustness of the synthesized results.", "", "Name them, for example without studies at high risk of bias."),
    ("Methods", "Reporting bias assessment", "14", "Describe any methods used to assess risk of bias due to missing results in a synthesis (arising from reporting biases).", "", "Funnel plot and Egger's test, if there were at least 10 studies."),
    ("Methods", "Certainty assessment", "15", "Describe any methods used to assess certainty (or confidence) in the body of evidence for an outcome.", "Risk of bias and certainty", ""),
    ("Results", "Study selection", "16a", "Describe the results of the search and selection process, from the number of records identified in the search to the number of studies included in the review, ideally using a flow diagram.", "Study selection, and the flow diagram", ""),
    ("Results", "Study selection", "16b", "Cite studies that might appear to meet the inclusion criteria, but which were excluded, and explain why they were excluded.", "The table of excluded full texts, a file of its own", "Cite them."),
    ("Results", "Study characteristics", "17", "Cite each included study and present its characteristics.", "The table of included studies, a file of its own", "Cite them."),
    ("Results", "Risk of bias in studies", "18", "Present assessments of risk of bias for each included study.", "The risk of bias figure, a file of its own", ""),
    ("Results", "Results of individual studies", "19", "For all outcomes, present, for each study: summary statistics for each group (where appropriate) and an effect estimate and its precision, ideally using structured tables or plots.", "The forest plots", ""),
    ("Results", "Results of syntheses", "20a", "For each synthesis, briefly summarise the characteristics and risk of bias among contributing studies.", "", "One or two sentences for each outcome."),
    ("Results", "Results of syntheses", "20b", "Present results of all statistical syntheses conducted. If meta-analysis was done, present for each the summary estimate and its precision and measures of statistical heterogeneity. If comparing groups, describe the direction of the effect.", "The results of each outcome", "Say which side is better."),
    ("Results", "Results of syntheses", "20c", "Present results of all investigations of possible causes of heterogeneity among study results.", "", "Report them, or say that there were none."),
    ("Results", "Results of syntheses", "20d", "Present results of all sensitivity analyses conducted to assess the robustness of the synthesized results.", "", "Report them, or say that there were none."),
    ("Results", "Reporting biases", "21", "Present assessments of risk of bias due to missing results (arising from reporting biases) for each synthesis assessed.", "", "Report the test, or that there were too few studies."),
    ("Results", "Certainty of evidence", "22", "Present assessments of certainty (or confidence) in the body of evidence for each outcome assessed.", "The summary of findings table", ""),
    ("Discussion", "Discussion", "23a", "Provide a general interpretation of the results in the context of other evidence.", "", "Write the discussion."),
    ("Discussion", "Discussion", "23b", "Discuss any limitations of the evidence included in the review.", "", "Risk of bias and GRADE help here."),
    ("Discussion", "Discussion", "23c", "Discuss any limitations of the review processes used.", "", "The AMSTAR 2 self-check shows them."),
    ("Discussion", "Discussion", "23d", "Discuss implications of the results for practice, policy, and future research.", "", "Write the discussion."),
    ("Other information", "Registration and protocol", "24a", "Provide registration information for the review, including register name and registration number, or state that the review was not registered.", "", "Register and number."),
    ("Other information", "Registration and protocol", "24b", "Indicate where the review protocol can be accessed, or state that a protocol was not prepared.", "", "A link to the protocol."),
    ("Other information", "Registration and protocol", "24c", "Describe and explain any amendments to information provided at registration or in the protocol.", "", "DALIL keeps every version of the protocol. Say why it changed."),
    ("Other information", "Support", "25", "Describe sources of financial or non-financial support for the review, and the role of the funders or sponsors in the review.", "", "Who paid, or that nobody did."),
    ("Other information", "Competing interests", "26", "Declare any competing interests of review authors.", "", "Write it even when there are none."),
    ("Other information", "Availability of data, code and other materials", "27", "Report which of the following are publicly available and where they can be found: template data collection forms; data extracted from included studies; data used for all analyses; analytic code; any other materials used in the review.", "", "DALIL saves the data as Excel and CSV, and the analyses as R scripts. Say where you put them."),
)


def _there(db: Database, pid: str) -> set[str]:
    """The items whose part of the draft or file has something in it now."""
    results, tests = list_analysis_history(db, pid), [*accuracy.runs(db, pid), *models.runs(db, pid)]
    papers = [appraisal._subject(p) for p in appraisal.to_judge(db, pid)]
    judged = bool(papers) and all(p in list_risk_of_bias(db, pid) for p in papers)
    graded = any(r.analysis_id in list_grades(db, pid) for r in results)
    have = {
        "5": bool(require_project(db, pid).criteria.inclusion or require_project(db, pid).criteria.exclusion), "6": bool(db.list_search_runs(pid)), "7": bool(db.list_search_runs(pid)),
        "8": bool(db.list_screening_events(pid)), "9": any(v.is_human_verified for v in db.map_effective_extraction_values(pid).values()), "11": judged, "12": bool(results or tests),
        "13d": bool(results or tests), "15": graded, "16a": bool(db.list_canonical_studies(pid)), "16b": bool(excluded_table.excluded(db, pid)[0]),
        "17": bool(papers and db.list_extraction_fields(pid)), "18": judged, "19": bool(results or tests), "20b": bool(results or tests), "22": graded,
    }
    return {k for k, v in have.items() if v}


def get_prisma(db: Database, request: Request, body: Any) -> Any:
    """The checklist on screen: where each item stands, what is left, and sentences for the ones the project can answer."""
    from meta_engine.web import drafts

    pid = request.path_params["pid"]
    require_project(db, pid)
    have, said = _there(db, pid), drafts.sentences(db, pid)
    empty: dict[str, Any] = {"draft": "", "facts": [], "own": ""}
    return {"rows": [
        {"item": number, "topic": topic if topic == section else f"{section}: {topic}", "text": text, "where": where, "ready": bool(where) and number in have, "left": left, "can_draft": number in drafts.FROM_FACTS, **(said.get(number) or empty)}
        for section, topic, number, text, where, left in PRISMA
    ]}


def prisma_lines(db: Database, pid: str) -> list[Line]:
    from meta_engine.web import drafts

    said = drafts.sentences(db, pid)
    project, have = require_project(db, pid), _there(db, pid)
    rows = [["Item", "Topic", "Checklist item", "In the files of DALIL", "Left for you", "Page"]]
    for section, topic, number, text, where, left in PRISMA:
        ready = bool(where) and number in have
        rows.append([number, topic if topic == section else f"{section}: {topic}", text, where if ready else "Not yet" if where else "", (said.get(number, {}).get("own") or (left if ready or not where else f"{where}: nothing in the project yet. {left}")).strip(), ""])
    done = sum(r[3] not in ("", "Not yet") for r in rows[1:])
    return [
        ("Title", "PRISMA 2020 checklist"), ("Normal", project.title),
        ("Normal", f"DALIL has text, a table or a picture for {done} of the {len(PRISMA)} items. Fill in the page numbers of your own manuscript once it is finished, and delete the two columns before the last."),
        ("Table", rows),
        ("Normal", "From: Page MJ, McKenzie JE, Bossuyt PM, and others. The PRISMA 2020 statement: an updated guideline for reporting systematic reviews. BMJ 2021;372:n71. Licence CC BY 4.0."),
    ]


def _word(db: Database, pid: str, name: str, lines: list[Line]) -> Response:
    return Response(_docx(lines, wide=True), media_type=DOCX, headers={"Content-Disposition": f'attachment; filename="{name}-{file_name(require_project(db, pid).title, "project")}.docx"'})


def get_prisma_file(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    return _word(db, pid, "prisma-checklist", prisma_lines(db, pid))


def get_amstar_file(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    return _word(db, pid, "amstar-2", amstar_lines(db, pid))
