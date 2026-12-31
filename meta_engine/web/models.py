"""Networks of treatments, several results from one study, and dose-response: entering the numbers, running the model and showing the saved run.

Everything a run shows is saved with it, pictures and R script included, so a later version of Murph cannot change an old result.
"""

from __future__ import annotations

import io
import math
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis import r_models
from meta_engine.analysis.dataset import OUTCOME_ROLES
from meta_engine.analysis.engine import compute_study_effect, contradiction, norm_ppf
from meta_engine.analysis.mixed import Arm, DoseRow, Estimate, arms_of_contrasts, at_dose, dose_response, network, several
from meta_engine.analysis.model_plots import Row, dose_svg, network_funnel, network_funnel_svg, network_svg, ranks_svg, rows_svg
from meta_engine.analysis.network_more import LEVELS, bayes_network, cinema, concern_of
from meta_engine.analysis.models import EffectMeasure, OutcomeType, StudyInput, ZeroEventMethod
from meta_engine.core.db import Database
from meta_engine.core.models import new_id, utc_now_iso
from meta_engine.web.common import NotFound, file_name, require_project, table_csv
from meta_engine.web.methods import METHODS, is_on, need

LOG, PREFIX = "model_run", "mod-"
KINDS = ("network", "several", "dose")
_TWO_SIDED = 2 * norm_ppf(0.975)

_STUDY = ("study", "Study")
_ARM = [_STUDY, ("treatment", "Treatment")]
_ONE = [("ratio", "Ratio"), ("low", "95% CI lower"), ("high", "95% CI upper")]
_DIFFERENCE = [("ratio", "Difference"), *_ONE[1:]]
_PAIR = [*_ARM, ("against", "Compared with")]
_OWN = [_STUDY, ("result", "Which result")]
_DOSE = [_STUDY, ("dose", "Dose"), ("cases", "Cases")]
_JUDGED = [("bias", "Risk of bias (optional)"), ("indirect", "Indirectness (optional)")]  # of the study, for the certainty of each comparison


def _of(kind: OutcomeType) -> list[tuple[str, str]]:
    return [(k, label) for k, (label, _) in OUTCOME_ROLES[kind].items()]


# For each model: what the numbers are, the word for the result, whether it is a ratio, and the columns to fill in
INPUTS: dict[str, dict[str, tuple[str, str, bool, list[tuple[str, str]]]]] = {
    "network": {
        "OR": ("Events in each group, as odds ratios", "Odds ratio", True, [*_ARM, ("events", "Events"), ("total", "Total"), *_JUDGED]),
        "RR": ("Events in each group, as risk ratios", "Risk ratio", True, [*_ARM, ("events", "Events"), ("total", "Total"), *_JUDGED]),
        "MD": ("Mean and SD of each group", "Mean difference", False, [*_ARM, ("mean", "Mean"), ("sd", "SD"), ("n", "N"), *_JUDGED]),
        "RATIO": ("Ratios between two treatments, such as hazard ratios", "Ratio", True, [*_PAIR, *_ONE, *_JUDGED]),
        "DIFF": ("Differences between two treatments", "Difference", False, [*_PAIR, *_DIFFERENCE, *_JUDGED]),
    },
    "several": {
        "OR": ("Events in two groups, as odds ratios", "Odds ratio", True, [*_OWN, *_of(OutcomeType.BINARY)]),
        "RR": ("Events in two groups, as risk ratios", "Risk ratio", True, [*_OWN, *_of(OutcomeType.BINARY)]),
        "MD": ("Mean and SD of two groups", "Mean difference", False, [*_OWN, *_of(OutcomeType.CONTINUOUS)]),
        "HEDGES_G": ("Mean and SD of two groups, on different scales", "Hedges' g", False, [*_OWN, *_of(OutcomeType.CONTINUOUS)]),
        "ZCOR": ("Correlations", "Correlation", False, [*_OWN, *_of(OutcomeType.CORRELATION)]),
        "RATIO": ("Ratios, such as hazard ratios", "Ratio", True, [*_OWN, *_ONE]),
        "DIFF": ("Differences", "Difference", False, [*_OWN, *_DIFFERENCE]),
    },
    "dose": {
        "cc": ("Case-control studies, odds ratios", "Odds ratio", True, [*_DOSE, ("total", "Cases and controls"), *_ONE]),
        "ci": ("Cohorts with numbers of people, risk ratios", "Risk ratio", True, [*_DOSE, ("total", "People"), *_ONE]),
        "ir": ("Cohorts with person-years, rate or hazard ratios", "Rate ratio", True, [*_DOSE, ("total", "Person-years"), *_ONE]),
    },
}
_EXTRACTED = {"OR": OutcomeType.BINARY, "RR": OutcomeType.BINARY, "MD": OutcomeType.CONTINUOUS, "HEDGES_G": OutcomeType.CONTINUOUS, "ZCOR": OutcomeType.CORRELATION, "RATIO": OutcomeType.TIME_TO_EVENT}
_WHO = "No biostatistician has reviewed this method in Murph yet. Ask one before you publish."


def runs(db: Database, pid: str) -> list[dict[str, Any]]:
    """Oldest first."""
    return [e.payload for e in db.list_audit_events(pid, entity_type=LOG)]


def latest(db: Database, pid: str) -> list[dict[str, Any]]:
    """The last run of each kind for each outcome."""
    return list({(r["kind"], r["outcome"].lower()): r for r in runs(db, pid)}.values())


def get_forms(db: Database, request: Request, body: Any) -> Any:
    """The models that are turned on, and which extracted outcomes can fill their tables."""
    from meta_engine.web.analysis import extracted_outcomes

    pid = request.path_params["pid"]
    require_project(db, pid)
    outcomes = extracted_outcomes(db, pid)
    return [
        {
            "id": k, "name": METHODS[k][0], "about": METHODS[k][1],
            "inputs": [
                {"id": i, "name": name, "columns": [{"id": c, "label": label} for c, label in columns],
                 "outcomes": [o["name"] for o in outcomes if k != "dose" and o["type"] == getattr(_EXTRACTED.get(i), "value", "")]}
                for i, (name, _, _, columns) in INPUTS[k].items()
            ],
        }
        for k in KINDS if is_on(k)
    ]


def get_rows(db: Database, request: Request, body: Any) -> Any:
    """The checked values of an extracted outcome, as rows of the table. Treatments get the names of the columns, to be typed over."""
    from meta_engine.web.analysis import _build

    pid, q = request.path_params["pid"], request.query_params
    require_project(db, pid)
    kind, measure, outcome = q.get("kind", ""), q.get("input", ""), q.get("outcome", "")
    if kind not in ("network", "several") or measure not in INPUTS[kind] or measure not in _EXTRACTED:
        raise ValueError("These numbers cannot be filled in from the extraction.")
    of = _EXTRACTED[measure]
    first = _build(db, pid, outcome, of, True)
    rows: list[dict[str, str]] = []

    def cells(s: StudyInput) -> dict[str, str]:
        return {k: f"{v:g}" if isinstance(v, float) else str(v) for k in OUTCOME_ROLES[of] if (v := getattr(s, k)) is not None}

    if kind == "several":
        names = {p["id"]: p for p in first.papers}
        rows += [{"study": s.label, "result": outcome, **cells(s)} for s in first.studies if s.human_verified and s.study_id not in names]
        for paper in first.papers:
            for r in [{"id": "", "name": "Whole study"}, *paper["results"]]:  # type: ignore[misc]
                got = _build(db, pid, outcome, of, True, {paper["id"]: [r["id"]]} if r["id"] else None)
                rows += [{"study": paper["label"], "result": r["name"], **cells(s)} for s in got.studies if s.study_id == (r["id"] or paper["id"]) and s.human_verified]  # type: ignore[dict-item]
    else:
        for s in (s for s in first.studies if s.human_verified):
            judged = {"bias": str(getattr(s, "risk_of_bias", "") or "")}  # the project's own judgement of the study, if it has one
            if measure == "RATIO":
                rows.append({"study": s.label, "treatment": "Treatment", "against": "Control", **judged})
                continue
            for end, name in (("_treat", "Treatment"), ("_ctrl", "Control")):
                rows.append({"study": s.label, "treatment": name, **{k.removesuffix(end): v for k, v in cells(s).items() if k.endswith(end)}, **judged})
    if measure == "RATIO":
        kept = {s.label: s for s in first.studies}
        for row in rows:
            if row["study"] in kept and not row.get("ratio"):
                c = {k: row.pop(k, "") for k in ("hr", "ci_lower_hr", "ci_upper_hr")}
                c = c if c["hr"] else cells(kept[row["study"]])
                row |= {"ratio": c.get("hr", ""), "low": c.get("ci_lower_hr", ""), "high": c.get("ci_upper_hr", "")}
    return {"rows": rows}


def _number(value: Any, what: str, where: str) -> float:
    text = str(value or "").strip().replace("\u2212", "-")
    if not text:
        raise ValueError(f"{where} has no {what}.")
    try:
        number = float(text.replace(",", ".") if text.count(",") == 1 and "." not in text else text)
    except ValueError:
        raise ValueError(f"{where}: {what} is “{text[:30]}”, which is not a number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{where}: {what} is not a number.")
    return number


def _with_interval(row: dict[str, Any], ratio: bool, where: str) -> tuple[float, float]:
    """The result, as a log for ratios, and its variance from the 95% interval."""
    value, low, high = (_number(row.get(k), label, where) for k, label in (_ONE if ratio else _DIFFERENCE))
    if ratio and min(value, low, high) <= 0:
        raise ValueError(f"{where}: a ratio is above 0. Do not type its logarithm.")
    if not low < high or not low <= value <= high:
        raise ValueError(f"{where}: the result has to lie inside its interval.")
    if ratio:
        value, low, high = math.log(value), math.log(low), math.log(high)
    return value, ((high - low) / _TWO_SIDED) ** 2


def _same_words(rows: list[dict[str, Any]], keys: tuple[str, ...]) -> None:
    """“placebo” and “Placebo ” are one treatment, and so are the names of a study. The first spelling counts."""
    for group in ((keys[0],), keys[1:]):
        first: dict[str, str] = {}
        for row in rows:
            for k in group:
                word = " ".join(str(row.get(k) or "").split())
                row[k] = first.setdefault(word.casefold(), word) if word else ""


def _arms(rows: list[dict[str, Any]], measure: str, notes: list[str]) -> list[Arm]:
    if measure in ("RATIO", "DIFF"):
        found: dict[str, list[tuple[str, str, float, float]]] = {}
        for r in rows:
            where = f"{r['study']}, {r['treatment']}"
            if not r["treatment"] or not r["against"]:
                raise ValueError(f"{r['study']}: name both treatments.")
            found.setdefault(r["study"], []).append((r["treatment"], r["against"], *_with_interval(r, measure == "RATIO", where)))
        return [a for name, own in found.items() for a in arms_of_contrasts(name, own)]
    arms, cells = [], []
    for r in rows:
        where = f"{r['study']}, {r['treatment'] or 'a group without a treatment'}"
        if not r["treatment"]:
            raise ValueError(f"{r['study']}: name the treatment of each group.")
        if measure == "MD":
            mean, sd, n = _number(r.get("mean"), "mean", where), _number(r.get("sd"), "SD", where), _number(r.get("n"), "N", where)
            if sd <= 0 or n < 2:
                raise ValueError(f"{where}: the SD has to be above 0, and N at least 2.")
            arms.append(Arm(r["study"], r["treatment"], mean, sd * sd / n, n))
            continue
        events, total = _number(r.get("events"), "events", where), _number(r.get("total"), "total", where)
        if not 0 <= events <= total or total < 1 or not events.is_integer() or not total.is_integer():
            raise ValueError(f"{where}: events and total are whole numbers, and events are not more than the total.")
        cells.append((r["study"], r["treatment"], events, total))
    by_study: dict[str, list[tuple[str, str, float, float]]] = {}
    for c in cells:
        by_study.setdefault(c[0], []).append(c)
    corrected, left = [], []
    for study, own in by_study.items():
        if all(e == 0 for *_, e, _ in own) or measure == "OR" and all(e == n for *_, e, n in own):
            left.append(study)
            continue
        add = 0.5 if any(e == 0 or e == n and measure == "OR" for *_, e, n in own) else 0.0
        if add:
            corrected.append(study)
        for _, treatment, e, n in own:
            a, m = e + add, n + 2 * add
            arms.append(Arm(study, treatment, math.log(a / (m - a)) if measure == "OR" else math.log(a / m), 1 / a + 1 / (m - a) if measure == "OR" else 1 / a - 1 / m, n))
    if corrected:
        notes.append(f"0.5 was added to the counts of studies with no events in a group: {', '.join(corrected)}.")
    if left:
        notes.append(f"Left out, because no group or every person had an event: {', '.join(left)}.")
    if any(a.v <= 0 for a in arms):
        raise ValueError("In one group everybody had an event, so its risk ratio has no error. Use odds ratios.")
    return arms


def _p(p: float | None) -> str:
    return "" if p is None else "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def _digits(v: float) -> str:
    return f"{v:.2f}" if abs(v) >= 0.1 or v == 0 else f"{v:.2g}"


class _Words:
    """How a result is written: ratios are calculated as logarithms, and correlations as Fisher's z."""

    def __init__(self, measure: str, ratio: bool) -> None:
        self.back: Callable[[float], float] = math.exp if ratio else math.tanh if measure == "ZCOR" else float

    def __call__(self, e: Estimate, ci: bool = True) -> str:
        v, low, high = (_digits(self.back(x)) for x in (e.value, e.low, e.high))
        return f"{v} ({'95% CI ' if ci else ''}{low} to {high})"

    def row(self, name: str, e: Estimate, size: float = 0, note: str = "") -> Row:
        return Row(name, self.back(e.value), self.back(e.low), self.back(e.high), size, note)


def _run_network(rows: list[dict[str, Any]], measure: str, outcome: str, options: dict[str, Any]) -> dict[str, Any]:
    _, name, ratio, _ = INPUTS["network"][measure]
    notes: list[str] = []
    _same_words(rows, ("study", "treatment", "against") if measure in ("RATIO", "DIFF") else ("study", "treatment"))
    arms = _arms(rows, measure, notes)
    treatments = {a.treatment for a in arms}
    usual = next((t for t in sorted(treatments) if any(w in t.lower() for w in ("placebo", "control", "no treatment", "usual", "standard"))), "")
    wanted = str(options.get("reference") or "").strip().casefold()
    reference = next((t for t in treatments if t.casefold() == wanted), "") or usual or max(sorted(treatments), key=lambda t: sum(a.treatment == t for a in arms), default="")
    if wanted and reference.casefold() != wanted:
        raise ValueError("The treatment to compare with is not in the table.")
    options["reference"], higher = reference, options.get("better") == "higher"
    made, say = network(arms, reference), _Words(measure, ratio)
    better = (lambda t: made.scores[t]) if higher else (lambda t: 1 - made.scores[t])
    order = sorted(made.treatments, key=better, reverse=True)
    others = [t for t in order if t != reference]
    split = [s for s in made.sides if s.indirect]
    alarm = [f"{s.a} and {s.b}" for s in split if s.p is not None and s.p < 0.1]
    if alarm:
        notes.append(f"Direct and indirect evidence differ for {', '.join(alarm)} (p below 0.10). Look for differences between these studies before you trust the network.")
    if made.p_between is not None and made.p_between < 0.1:
        notes.append(f"The studies do not fit together as one network ({_p(made.p_between)} for inconsistency).")
    about = f"{name}, random effects. Below 1: less with the named treatment" if ratio else f"{name}, random effects. Below 0: lower with the named treatment"
    facts = [
        ["Studies and treatments", f"{made.studies} studies, {len(made.treatments)} treatments, {len(made.edges)} direct comparisons"],
        *([["People", f"{sum(made.people.values()):,.0f}"]] if any(made.people.values()) else []),
        ["Differences between studies", f"τ {made.tau:.3f}, I² {made.i2:.0f}%, {_p(made.p)} (Q test)" if made.df else "Cannot be calculated: no comparison has more than one study"],
        ["Inconsistency", f"Q {made.q_between:.2f}, df {made.df_between}, {_p(made.p_between)}" if made.df_between else "Cannot be tested: no comparison has both direct and indirect evidence"],
    ]
    tables = [
        {"title": f"Compared with {reference}", "heads": ["Treatment", f"{name} (95% CI)", "p", "P-score"],
         "rows": [[t, say(made.league[t, reference], False), _p(made.league[t, reference].p), f"{better(t):.2f}"] for t in others] + [[reference, "", "", f"{better(reference):.2f}"]],
         "about": f"The P-score goes from 0 to 1: how certain it is that a treatment is better than the others, when {'higher' if higher else 'lower'} is better. It says nothing about how much better, or how good the studies are."},
        {"title": "Every treatment against every other", "heads": ["Row compared with column", *order], "rows": [[a, *("" if a == b else say(made.league[a, b], False) for b in order)] for a in order], "about": ""},
        {"title": "Direct and indirect evidence", "heads": ["Comparison", "Studies", "Direct", "Indirect", "Network", "Difference"],
         "rows": [[f"{s.a} and {s.b}", str(s.studies), say(s.direct, False), say(s.indirect, False) if s.indirect else "None", say(s.network, False), _p(s.p)] for s in made.sides],
         "about": "Direct: from studies that compared the two. Indirect: from the rest of the network. A small p means that they disagree." + (" In studies with more than two groups this split is an approximation." if len(arms) > 2 * made.studies else "")},
    ]
    pictures = {
        "network": ("Network of treatments", network_svg(f"Network: {outcome}", made)),
        "forest": ("Forest plot", rows_svg(f"{outcome}: compared with {reference}", about, [say.row(t, made.league[t, reference], 0.6) for t in others], ratio, _digits, name)),
    }
    points, funnel_p = network_funnel(arms, made, [reference, *sorted(others)])
    if len(points) >= 3:
        pictures["funnel"] = ("Comparison-adjusted funnel plot", network_funnel_svg(f"Funnel: {outcome}", points, funnel_p, ratio))
        if funnel_p is not None:
            facts.append(["Comparison-adjusted funnel", f"Egger's test {_p(funnel_p)}" + (". Small studies may differ from large ones" if funnel_p < 0.1 else "")])
    first = others[0]
    more_methods, more_results = _certainty(rows, arms, made, measure, ratio, options, say, order, reference, tables, facts, notes)
    if options.get("bayes") == "yes":
        m, r_ = _bayes(arms, made, measure, ratio, options, say, order, others, reference, higher, tables, facts, pictures, outcome)
        more_methods, more_results = more_methods + m, more_results + r_
    return {
        "headline": f"{len(made.treatments)} treatments in {made.studies} studies", "facts": facts, "tables": tables, "pictures": pictures, "warnings": [*notes, *made.warnings], "studies": made.studies,
        "methods": f"a network meta-analysis with a random-effects model for contrasts ({name.lower()}), one variance between studies for the whole network, estimated by restricted maximum likelihood (REML), and {reference} as the reference. "
                   "Inconsistency was examined with the Q statistic between designs and by separating direct from indirect evidence. Treatments were ordered by P-scores" + more_methods,
        "results": f"{made.studies} studies compared {len(made.treatments)} treatments. Compared with {reference}, the {name.lower()} was " + "; ".join(f"{say(made.league[t, reference])} for {t}" for t in others)
                   + f". Differences between studies: τ {made.tau:.3f}, I² {made.i2:.0f}%." + (f" Test for inconsistency: {_p(made.p_between)}." if made.df_between else " Inconsistency could not be tested.")
                   + f" {order[0]} had the highest P-score ({better(order[0]):.2f})." + more_results,
        "r": r_models.network_script(outcome, arms, made, ratio), "short": f"{first} {say(made.league[first, reference])}",
    }


_CONCERN_WORD = ("No", "Some", "Major")


def _certainty(rows: list[dict[str, Any]], arms: list[Arm], made: Any, measure: str, ratio: bool, options: dict[str, Any], say: _Words, order: list[str], reference: str,
               tables: list[dict[str, Any]], facts: list[list[str]], notes: list[str]) -> tuple[str, str]:
    """The certainty of every comparison, by the six domains of CINeMA."""
    text = str(options.get("important") or "").strip()
    if not text and not ratio:
        notes.append("Give the smallest important difference to judge the certainty of each comparison (CINeMA).")
        return "", ""
    try:
        given = float(text.replace(",", ".")) if text else 1.25
    except ValueError:
        raise ValueError("The smallest important effect has to be a number.") from None
    if ratio and (given <= 0 or given == 1):
        raise ValueError("The smallest important ratio has to be above 0 and not 1, such as 1.25.")
    if not math.isfinite(given):
        raise ValueError("The smallest important effect has to be a number, such as 1.25.")
    important = abs(math.log(given)) if ratio else abs(given)
    if not important > 0:
        raise ValueError("The smallest important difference has to be more than 0.")
    bias: dict[str, int | None] = {}
    indirect: dict[str, int | None] = {}
    for r in rows:
        for key, into in (("bias", bias), ("indirect", indirect)):
            word = str(r.get(key) or "").strip()
            level = concern_of(word)
            if word and level is None:
                raise ValueError(f"{r['study']}: write the {'risk of bias' if key == 'bias' else 'indirectness'} as Low, Some concerns or High.")
            if level is not None and into.get(r["study"]) not in (None, level):
                raise ValueError(f"{r['study']}: its rows give two different judgements of {'risk of bias' if key == 'bias' else 'indirectness'}. Give one for the study.")
            if into.get(r["study"]) is None:
                into[r["study"]] = level
    for a in arms:
        bias.setdefault(a.study, None)
        indirect.setdefault(a.study, None)
    reporting = {"": None, "no": 0, "suspected": 1, "strong": 2}.get(str(options.get("reporting") or ""), None)
    judged = cinema(arms, made, important, bias, indirect, reporting)
    notes += judged.notes
    shown = (f"{math.exp(important):.2f}" if ratio else f"{important:g}")
    pairs = [(a, b) for i, a in enumerate(order) for b in order[i + 1:]]
    by = {(r.a, r.b): r for r in judged.ratings} | {(r.b, r.a): r for r in judged.ratings}
    heads = ["Comparison", "Within-study bias", "Reporting bias", "Indirectness", "Imprecision", "Heterogeneity", "Incoherence", "Certainty"]
    table_rows = []
    for a, b in pairs:
        r = by[a, b]
        table_rows.append([f"{a} vs {b}: {say(made.league[a, b], False)}", *("Not judged" if d.level is None else _CONCERN_WORD[d.level] for d in r.domains.values()), r.certainty])
    tables.append({
        "title": "Certainty of each comparison (CINeMA)", "heads": heads, "rows": table_rows,
        "about": f"Each concern lowers the certainty from High: some concerns by one step, major by two. Smallest important effect: {shown}" + (" (the usual 0.8 to 1.25 when none is given)" if ratio and not text else "")
                 + ". Within-study bias and indirectness count each study by how much it adds to the comparison. You can change any judgement: CINeMA leaves the last word to the reviewers.",
        "why": [[f"{r.a} vs {r.b}", name, d.why] for r in judged.ratings for name, d in r.domains.items()],
    })
    counts = {lv: sum(by[p].certainty == lv for p in pairs) for lv in LEVELS}
    facts.append(["Certainty (CINeMA)", ", ".join(f"{n} {lv.lower()}" for lv, n in counts.items() if n)])
    return (f". The certainty of each comparison was judged with the six domains of CINeMA (within-study bias, reporting bias, indirectness, imprecision, heterogeneity and incoherence), "
            f"with a smallest important effect of {shown} and the contribution of each study found by a random walk on the network's flow (Davies 2022)"), ""


def _bayes(arms: list[Arm], made: Any, measure: str, ratio: bool, options: dict[str, Any], say: _Words, order: list[str], others: list[str], reference: str, higher: bool,
           tables: list[dict[str, Any]], facts: list[list[str]], pictures: dict[str, Any], outcome: str) -> tuple[str, str]:
    text = str(options.get("prior") or "").strip()
    if not text and not ratio:
        raise ValueError("Give the scale of the prior for τ, in the units of the outcome: about half the largest difference between studies you think plausible.")
    try:
        scale = float(text.replace(",", ".")) if text else 0.5
    except ValueError:
        raise ValueError("The scale of the prior for τ has to be a number.") from None
    if not 0 < scale <= 100:
        raise ValueError("The scale of the prior for τ has to be above 0 and not more than 100.")
    b = bayes_network(arms, made, scale, higher)
    by_sucra = sorted(made.treatments, key=lambda t: -b.sucra[t])

    def cri(iv: Any) -> str:
        return f"{_digits(say.back(iv.median))} ({_digits(say.back(iv.low))} to {_digits(say.back(iv.high))})"

    tables.append({
        "title": f"Bayesian network, compared with {reference}", "heads": ["Treatment", "Median (95% credible interval)", "Chance of being better", "SUCRA"],
        "rows": [[t, cri(b.league[t, reference]), f"{(1 - b.league[t, reference].better) if higher else b.league[t, reference].better:.0%}", f"{b.sucra[t]:.2f}"] for t in by_sucra if t != reference]
                + [[reference, "", "", f"{b.sucra[reference]:.2f}"]],
        "about": f"Flat prior for the effects, half-normal prior for τ with scale {scale:g}{' on the log scale' if ratio else ''}. SUCRA goes from 0 to 1: the surface under the curve of the chances of each place.",
    })
    tables.append({"title": "Chance of each place (Bayesian)", "heads": ["Treatment", *(str(i + 1) for i in range(len(order)))],
                   "rows": [[t, *(f"{p:.0%}" for p in b.ranks[t])] for t in by_sucra], "about": "1 is the best place."})
    pictures["ranks"] = ("Chance of each place", ranks_svg(f"Ranks: {outcome}", b.ranks, by_sucra))
    facts.append(["Bayesian τ", f"{b.tau.median:.3f} (95% CrI {b.tau.low:.3f} to {b.tau.high:.3f})"])
    return (f". The network was also fitted as a Bayesian model with a flat prior for the effects and a half-normal prior for τ (scale {scale:g}), integrated over a grid of τ; "
            "treatments were ranked by SUCRA from 20,000 draws of the posterior"), f" In the Bayesian model, {by_sucra[0]} had the highest SUCRA ({b.sucra[by_sucra[0]]:.2f})."


def _run_several(rows: list[dict[str, Any]], measure: str, outcome: str, options: dict[str, Any]) -> dict[str, Any]:
    _, name, ratio, columns = INPUTS["several"][measure]
    _same_words(rows, ("study", "result"))
    rho = _number(options.get("rho") or "0.6", "correlation", "The model")
    options["rho"] = rho
    notes, effects = [], []
    for n, r in enumerate(rows, 1):
        r["result"] = r["result"] or f"Result {n}"
        where = f"{r['study']}, {r['result']}"
        if measure in ("RATIO", "DIFF"):
            effects.append((r["study"], r["result"], *_with_interval(r, ratio, where)))
            continue
        values = {c: _number(r.get(c), label.lower(), where) for c, label in columns[2:]}
        try:
            study = StudyInput(study_id=str(n), label=where, human_verified=True, **values)
        except ValidationError as exc:
            raise ValueError(f"{where}: {exc.errors()[0]['msg'].removeprefix('Value error, ')}.") from None
        if wrong := contradiction(study):
            raise ValueError(f"{where}: {wrong}")
        effect, reason = compute_study_effect(study, EffectMeasure(measure), zero_event_method=ZeroEventMethod.CONTINUITY_0_5)
        if effect is None:
            notes.append(f"Left out: {where}. {reason}")
        else:
            effects.append((r["study"], r["result"], effect.estimate, effect.variance))
    made, say = several([(s, y, v) for s, _, y, v in effects], rho), _Words(measure, ratio)
    if (made.pooled.low > 0 or made.pooled.high < 0) != (made.robust.low > 0 or made.robust.high < 0):
        notes.append("The two intervals lead to different conclusions. Report both, and do not rest a claim on one of them.")
    # The same with other correlations, because nobody reports the true one
    others = [(x, several([(s, y, v) for s, _, y, v in effects], x)) for x in (0.0, 0.3, 0.6, 0.9)]
    half = norm_ppf(0.975)
    single = [Estimate(y, math.sqrt(v), y - half * math.sqrt(v), y + half * math.sqrt(v), 0) for _, _, y, v in effects]
    top = max(made.weights)
    lines = [say.row(f"{s}: {r}", e, w / top, f"{w:.1f}%") for (s, r, _, _), e, w in zip(effects, single, made.weights)] + [say.row("Pooled", made.pooled)]
    return {
        "headline": say(made.pooled), "studies": made.studies, "warnings": [*notes, *made.warnings],
        "facts": [
            ["Studies and results", f"{made.results} results from {made.studies} studies"], ["Test of no effect", _p(made.pooled.p)],
            ["With a robust standard error", f"{say(made.robust)}, {_p(made.robust.p)}"],
            ["Differences between studies", f"I² {made.i2_between:.0f}%, τ² {made.tau_between ** 2:.3f}"], ["Differences inside studies", f"I² {made.i2_within:.0f}%, τ² {made.tau_within ** 2:.3f}"],
        ],
        "tables": [{"title": "With other correlations between the results of a study", "heads": ["Correlation", f"{name} (95% CI)", "p"], "rows": [[f"{x:g}", say(m.pooled, False), _p(m.pooled.p)] for x, m in others],
                    "about": "Studies almost never report this correlation. If the result changes with it, say so."}],
        "pictures": {"forest": ("Forest plot", rows_svg(f"{outcome}: several results from one study", f"{name}, three-level random-effects model, {made.results} results from {made.studies} studies", lines, ratio, _digits, name))},
        "methods": f"a three-level random-effects model ({name.lower()}), with results inside studies, estimated by restricted maximum likelihood (REML). The errors of results from one study were taken to correlate by {rho:g}. "
                   "Intervals use a t distribution with the number of studies less one as degrees of freedom, and a cluster-robust standard error was calculated beside it",
        "results": f"{made.results} results from {made.studies} studies were combined. The pooled {name.lower()} was {say(made.pooled)}, {_p(made.pooled.p)}, and with a robust standard error {say(made.robust)}. "
                   f"I² was {made.i2_between:.0f}% between studies and {made.i2_within:.0f}% inside them.",
        "r": r_models.several_script(outcome, effects, made, ratio, measure == "ZCOR"), "short": say(made.pooled),
    }


def _run_dose(rows: list[dict[str, Any]], measure: str, outcome: str, options: dict[str, Any]) -> dict[str, Any]:
    _, name, _, columns = INPUTS["dose"][measure]
    _same_words(rows, ("study",))
    data = []
    for r in rows:
        where = f"{r['study']}, dose {r.get('dose') or 'missing'}"
        dose, cases, total = _number(r.get("dose"), "dose", where), _number(r.get("cases"), "cases", where), _number(r.get("total"), columns[3][1].lower(), where)
        empty = [not str(r.get(k) or "").strip() for k in ("low", "high")]
        if all(empty):
            if str(r.get("ratio") or "").strip() and _number(r.get("ratio"), "ratio", where) != 1:
                raise ValueError(f"{where}: this ratio has no interval. Only the group that the others are compared with has none, and its ratio is 1.")
            data.append(DoseRow(r["study"], dose, 0.0, None, cases, total))
        else:
            value, variance = _with_interval(r, True, where)
            data.append(DoseRow(r["study"], dose, value, math.sqrt(variance), cases, total))
    curve, unit = options.get("shape") == "curve", " ".join(str(options.get("unit") or "").split())[:40]
    made = dose_response(data, measure, curve)
    line = dose_response(data, measure, False) if curve else made
    reference = _number(options.get("reference"), "dose to compare with", "The model") if str(options.get("reference") or "").strip() else made.low
    step = _number(options.get("step"), "step", "The model") if str(options.get("step") or "").strip() else 1.0
    if step <= 0 or not made.low <= reference <= made.high:
        raise ValueError(f"The step has to be above 0, and the dose to compare with between {made.low:g} and {made.high:g}, which the studies cover.")
    options |= {"reference": reference, "step": step, "unit": unit, "shape": "curve" if curve else "line"}
    say, each = _Words(measure, True), at_dose(line, reference + step, reference)
    doses = sorted({reference, *(float(f"{d:.3g}") for d in [made.low + (made.high - made.low) * f for f in (0.2, 0.4, 0.6, 0.8, 1.0)])})
    doses = [d for d in doses if made.low - 1e-9 <= d <= made.high * (1 + 1e-9)]
    per = f"{step:g} {unit}".strip()
    facts = [
        ["Studies", f"{made.studies} studies, {len(data)} dose groups from {made.low:g} to {made.high:g} {unit}".strip()],
        [f"For each {per} more, as a straight line", f"{say(each)}, {_p(line.p)}"],
        *([["Does a curve fit better than a line?", f"{_p(made.p_curve)}. {'Yes, the line hides a part of it' if (made.p_curve or 0) < 0.05 else 'There is no sign of it'}"], ["Test of any effect", _p(made.p)]] if curve else []),
        ["Differences between studies", f"Q {made.q:.2f}, df {made.df}, {_p(made.p_q)}" if made.df else "Cannot be tested"],
    ]
    shape = f"a restricted cubic spline with knots at the 10th, 50th and 90th percentile of the doses ({', '.join(f'{k:g}' for k in made.knots)})" if curve else "a straight line on the log scale"
    return {
        "headline": f"{say(each)} for each {per} more", "studies": made.studies, "facts": facts, "warnings": [*made.warnings, "The line only holds for doses that the studies cover."],
        "tables": [{"title": f"Compared with {reference:g} {unit}".strip(), "heads": ["Dose", f"{name} (95% CI)"], "rows": [[f"{d:g} {unit}".strip(), "1" if d == reference else say(at_dose(made, d, reference), False)] for d in doses], "about": ""}],
        "pictures": {"curve": ("Dose-response plot", dose_svg(f"Dose-response: {outcome}", made, data, reference, unit, name))},
        "methods": f"a one-stage random-effects dose-response model with {shape}, estimated by restricted maximum likelihood (REML). The covariance of ratios that share a reference group was reconstructed by the method of Greenland and Longnecker",
        "results": f"{made.studies} studies with {len(data)} dose groups were combined. For each {per} more, the {name.lower()} was {say(each)}, {_p(line.p)}." + (f" Test for a curve: {_p(made.p_curve)}." if curve else ""),
        "r": r_models.dose_script(outcome, data, measure, made), "short": f"{say(each)} for each {per}",
    }


_RUN = {"network": _run_network, "several": _run_several, "dose": _run_dose}


def run(db: Database, request: Request, body: Any) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    kind, measure, outcome = str(body.get("kind")), str(body.get("input")), " ".join(str(body.get("outcome") or "").split())[:200]
    if kind not in KINDS or measure not in INPUTS[kind]:
        raise ValueError("There is no such analysis.")
    need(kind)
    if not outcome:
        raise ValueError("Name the outcome.")
    if not body.get("checked"):
        raise ValueError("Confirm that you checked these numbers against the papers.")
    allowed = [c for c, _ in INPUTS[kind][measure][3]]
    rows = [{c: str(r.get(c) or "").strip()[:200] for c in allowed} for r in body.get("rows") or [] if isinstance(r, dict)]
    rows = [r for r in rows if any(r.values())]
    if not rows:
        raise ValueError("There are no numbers yet.")
    if len(rows) > 1000:
        raise ValueError("These are more than 1,000 rows.")
    if nameless := [n for n, r in enumerate(rows, 1) if not r["study"]]:
        raise ValueError(f"Row {nameless[0]} has no study name.")
    options = {k: str(v)[:100] for k, v in (body.get("options") or {}).items() if k in ("reference", "better", "rho", "shape", "unit", "step", "important", "reporting", "prior", "bayes")}
    typed = [dict(r) for r in rows]
    made = _RUN[kind](rows, measure, outcome, options)
    aid = PREFIX + new_id()
    db.append_audit_event(project_id=pid, entity_type=LOG, entity_id=aid, action="calculated", payload={
        "id": aid, "kind": kind, "input": measure, "outcome": outcome, "date": utc_now_iso(), "rows": typed, "options": options, **made,
    })
    return {"id": aid}


def _find(db: Database, request: Request) -> dict[str, Any]:
    for r in runs(db, request.path_params["pid"]):
        if r["id"] == request.path_params["aid"]:
            return r
    raise NotFound("This analysis is not in the project.")


def get(db: Database, request: Request, body: Any) -> Any:
    r = _find(db, request)
    return {k: r[k] for k in ("id", "kind", "input", "outcome", "date", "headline", "facts", "tables", "rows", "options")} | {
        "name": METHODS[r["kind"]][0], "warnings": [_WHO, *r["warnings"]], "pictures": [{"id": k, "name": name} for k, (name, _) in r["pictures"].items()],
    }


def get_file(db: Database, request: Request, body: Any) -> Response:
    from meta_engine.web.analysis import _XLSX, _download

    r, name = _find(db, request), request.path_params["name"]
    stem, _, ending = name.rpartition(".")
    saved = f"{r['kind']}-{stem}-{file_name(r['outcome'], 'outcome')}.{ending}"
    if ending == "svg" and stem in r["pictures"]:
        return _download(r["pictures"][stem][1].encode(), "image/svg+xml", saved)
    if name == "model.R":
        return _download(r["r"].encode(), "text/plain", saved)
    if name == "model.xlsx":
        return _download(_workbook(r), _XLSX, saved)
    if name == "model.csv":
        labels = dict(INPUTS[r["kind"]][r["input"]][3])
        return _download(table_csv([{labels[k]: v for k, v in row.items()} for row in r["rows"]]), "text/csv", saved)
    raise NotFound("There is no such file.")


def _workbook(r: dict[str, Any]) -> bytes:
    import pandas as pd

    safe = lambda t: f"'{t}" if str(t)[:1] in ("=", "+", "@") or str(t)[:1] == "-" and not str(t)[1:2].isdigit() else t  # noqa: E731  (such a cell would run as a formula)
    labels = dict(INPUTS[r["kind"]][r["input"]][3])
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as book:
        facts = [["Outcome", r["outcome"]], ["Analysis", METHODS[r["kind"]][0]], ["Result", r["headline"]], *r["facts"], ["Calculated on", r["date"][:10]], *(["Option: " + k, v] for k, v in r["options"].items()), *(["Warning", w] for w in [_WHO, *r["warnings"]])]
        pd.DataFrame([[safe(c) for c in f] for f in facts], columns=["What", "Value"]).to_excel(book, sheet_name="Result", index=False)
        for i, t in enumerate(r["tables"], 1):
            pd.DataFrame([[safe(c) for c in row] for row in t["rows"]], columns=[safe(h) for h in t["heads"]]).to_excel(book, sheet_name=f"Table {i}", index=False)
            if t.get("why"):
                pd.DataFrame([[safe(c) for c in row] for row in t["why"]], columns=["Comparison", "Domain", "Why"]).to_excel(book, sheet_name=f"Table {i}, why", index=False)
        pd.DataFrame([{labels[k]: safe(v) for k, v in row.items()} for row in r["rows"]]).to_excel(book, sheet_name="Numbers", index=False)
    return out.getvalue()


def history(db: Database, pid: str) -> list[dict[str, Any]]:
    """For the list of saved analyses, newest first."""
    return [{"id": r["id"], "outcome": r["outcome"], "date": r["date"], "studies": r["studies"], "estimate": f"{METHODS[r['kind']][0]}: {r['short']}", "measure": "MODEL", "fixed": False, "outdated": False} for r in reversed(runs(db, pid))]
