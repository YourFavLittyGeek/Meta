"""An R script that repeats a saved analysis from the numbers of the studies, and shows R's results beside Murph's.

R calculates everything again: effects and intervals with the package metafor, the accuracy of a test with lme4.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

from meta_engine import __version__
from meta_engine.analysis.accuracy import Accuracy
from meta_engine.analysis.models import (
    CIMethod,
    EffectMeasure,
    Estimator,
    MetaAnalysisResult,
    OutcomeType,
    PooledEstimate,
    StudyEffect,
)

M = EffectMeasure
_TWO = {"events_treat": "events1", "total_treat": "total1", "events_ctrl": "events2", "total_ctrl": "total2"}
_MEANS = {"mean_treat": "mean1", "sd_treat": "sd1", "n_treat": "n1", "mean_ctrl": "mean2", "sd_ctrl": "sd2", "n_ctrl": "n2"}
_COUNTS = "ai = events1 + add, bi = total1 - events1 + add, ci = events2 + add, di = total2 - events2 + add, add = 0, to = \"none\""
_THREE = "m1i = mean1, sd1i = sd1, n1i = n1, m2i = mean2, sd2i = sd2, n2i = n2"
# The columns of the table, and what turns them into an effect for each study
_EFFECTS: dict[EffectMeasure, tuple[dict[str, str], str]] = {
    M.OR: (_TWO, f'measure = "OR", {_COUNTS}'),
    M.RR: (_TWO, f'measure = "RR", {_COUNTS}'),
    M.RD: (_TWO, f'measure = "RD", {_COUNTS}'),
    M.MD: (_MEANS, f'measure = "MD", {_THREE}'),
    M.SMD: (_MEANS, f'measure = "SMD", correct = FALSE, {_THREE}'),
    M.HEDGES_G: (_MEANS, f'measure = "SMD", {_THREE}'),
    M.ROM: (_MEANS, f'measure = "ROM", {_THREE}'),
    M.PLOGIT: ({"events": "events", "total": "total"}, 'measure = "PLO", xi = events + add, mi = total - events + add, add = 0, to = "none"'),
    M.PFT: ({"events": "events", "total": "total"}, 'measure = "PFT", xi = events, ni = total, add = 0, to = "none"'),
    M.MEAN: ({"mean": "mean", "sd": "sd", "n": "n"}, 'measure = "MN", mi = mean, sdi = sd, ni = n'),
    M.IR: ({"events": "events", "time": "years"}, 'measure = "IRLN", xi = events + add, ti = years / 1000, add = 0, to = "none"'),
    M.IRR: ({"events_treat": "events1", "time_treat": "years1", "events_ctrl": "events2", "time_ctrl": "years2"}, 'measure = "IRR", x1i = events1 + add, t1i = years1, x2i = events2 + add, t2i = years2, add = 0, to = "none"'),
    M.ZCOR: ({"r": "r", "n": "n"}, 'measure = "ZCOR", ri = r, ni = n'),
}
_SHOW = {M.ZCOR: "tanh(x)", M.PLOGIT: "plogis(x)", M.PFT: "transf.ipft.hm(x, targs = list(ni = studies$total))"}
_CORRECTED = (M.OR, M.RR, M.RD, M.PLOGIT, M.IR, M.IRR)


def text(value: str) -> str:
    """A string of R in plain ASCII. A name of a study can hold anything, and must never end the string."""
    out = []
    for c in value:
        n = ord(c)
        out.append("\\" + c if c in "\\\"" else " " if n < 32 or 127 <= n < 160 or 0xD800 <= n < 0xE000 else c if n < 127 else f"\\u{n:04x}" if n < 65536 else f"\\U{n:08x}")
    return '"' + "".join(out) + '"'


def _note(value: str) -> str:
    """For a comment: one line, ASCII."""
    return " ".join(value.split()).encode("ascii", "replace").decode()


def number(value: Any) -> str:
    return "NA" if value is None else repr(float(value)) if isinstance(value, float) else str(int(value))


def _column(name: str, values: Iterable[str]) -> str:
    """In lines of eight values: the R console cuts off very long ones."""
    v = list(values)
    return f"  {name} = c(" + ",\n    ".join(", ".join(v[i:i + 8]) for i in range(0, len(v), 8)) + ")"


def _head(title: str, date: str, *packages: str) -> list[str]:
    needed = ", ".join(text(p) for p in packages)
    return [
        f"# {_note(title)}", f"# Calculated by Murph on {date[:10]}. Script written by Murph {__version__}.",
        "# R calculates everything again from the numbers of the studies. The last table shows its results beside Murph's.",
        f"# If R says that a package is missing, run this once: install.packages(c({needed}))", "", f"library({packages[0]})", "",
    ]


def _hazard(effects: Sequence[StudyEffect]) -> tuple[list[str], list[str]]:
    """What each paper gave decides how its effect is calculated, in the same order as in the engine."""
    columns: dict[str, list[str]] = {k: [] for k in ("hr", "low", "high", "log_hr", "se")}
    for e in effects:
        r = e.raw_inputs
        known = r.get("se_log_hr") is not None
        by_log = known and r.get("log_hr") is not None
        columns["hr"].append(number(None if by_log else r.get("hr")))
        columns["low"].append(number(None if known else r.get("ci_lower_hr")))
        columns["high"].append(number(None if known else r.get("ci_upper_hr")))
        columns["log_hr"].append(number(r.get("log_hr") if by_log else None))
        columns["se"].append(number(r.get("se_log_hr") if known else None))
    lines = [
        "# The log of the hazard ratio, and its standard error from the 95% interval where the paper gave no other",
        "studies$yi <- ifelse(is.na(studies$log_hr), log(studies$hr), studies$log_hr)",
        "studies$vi <- ifelse(is.na(studies$se), (log(studies$high) - log(studies$low)) / (2 * qnorm(0.975)), studies$se)^2",
    ]
    return [_column(k, v) for k, v in columns.items()], lines


def _given(effects: Sequence[StudyEffect], ratio: bool) -> tuple[list[str], list[str]]:
    """Results as the papers gave them: the SE where given, or else from the 95% interval, as in the engine."""
    columns: dict[str, list[str]] = {k: [] for k in ("estimate", "low", "high", "se")}
    for e in effects:
        r = e.raw_inputs
        known = r.get("se_estimate") is not None
        columns["estimate"].append(number(r.get("estimate")))
        columns["low"].append(number(None if known else r.get("ci_lower")))
        columns["high"].append(number(None if known else r.get("ci_upper")))
        columns["se"].append(number(r.get("se_estimate") if known else None))
    scale = ("log(", ")") if ratio else ("", "")
    lines = [
        "# Each result as the paper gave it (generic inverse variance)" + (", on the log scale" if ratio else "") + ", with its SE from the 95% interval where the paper gave no SE",
        f"studies$yi <- {scale[0]}studies$estimate{scale[1]}",
        f"studies$vi <- ifelse(is.na(studies$se), ({scale[0]}studies$high{scale[1]} - {scale[0]}studies$low{scale[1]}) / (2 * qnorm(0.975)), studies$se)^2",
    ]
    return [_column(k, v) for k, v in columns.items()], lines


def _table(result: MetaAnalysisResult) -> tuple[list[str], list[str]]:
    effects, measure = result.included_studies, result.config.effect_measure
    names = [_column("study", (text(e.label) for e in effects))]
    if result.subgroups:
        names.append(_column("subgroup", (text((e.subgroup or "").strip()) for e in effects)))
    if result.config.outcome_type == OutcomeType.ADJUSTED:
        columns, how = _given(effects, measure in (M.OR, M.RR, M.HR))
        return names + columns, how
    if measure == M.HR:
        columns, how = _hazard(effects)
        return names + columns, how
    roles, call = _EFFECTS[measure]
    if any(e.raw_inputs.get(k) is None for e in effects for k in roles):  # a very old result
        return [*names, _column("yi", (number(e.estimate) for e in effects)), _column("vi", (number(e.variance) for e in effects))], [
            "# The numbers of the studies were not saved with this old result, so the script starts from their effects (yi) and variances (vi)"]
    columns = [_column(name, (number(e.raw_inputs[k]) for e in effects)) for k, name in roles.items()]
    if result.config.fixed_method == Estimator.PETO:
        return names + columns, ["# Peto odds ratio of each study", 'studies <- escalc(measure = "PETO", ai = events1, n1i = total1, ci = events2, n2i = total2, data = studies, add = 0, to = "none")']
    how = []
    if measure in _CORRECTED:
        columns.append(_column("add", (number(e.continuity_correction_applied or 0) for e in effects)))
        if any(e.continuity_correction_applied for e in effects):
            how.append("# `add` is the 0.5 that is added to the counts of studies where a zero stops the calculation")
    pairs: list[str] = []
    if any(e.raw_inputs.get("pair_r") is not None for e in effects):
        columns.append(_column("pair", (number(e.raw_inputs.get("pair_r")) for e in effects)))
        vi = "(sd1^2 + sd2^2 - 2 * pair * sd1 * sd2) / n1" if measure == M.MD else "(1 / n1 + yi^2 / (2 * n1)) * 2 * (1 - pair)"
        pairs = ["# Crossover trials: everybody is in both groups, and `pair` says how closely the two values go together", f"studies$vi <- with(studies, ifelse(is.na(pair), vi, {vi}))"]
    if any(e.raw_inputs.get("people") and e.raw_inputs.get("pair_r") is None for e in effects):
        how.append("# Cluster trials have fewer people here than in their papers: their numbers were divided by the design effect")
    return names + columns, [*how, "# The effect (yi) and its variance (vi) for each study", f"studies <- escalc({call}, data = studies)", *pairs]


def _models(result: MetaAnalysisResult) -> list[str]:
    c = result.config
    level = f"level = {number(100 * (1 - c.alpha))}"
    settings = "control = list(stepadj = 0.5, threshold = 1e-10, maxiter = 10000)"
    if c.estimator == Estimator.GLMM:
        # metafor does not fit this model to one study. Then it is the logit of that study
        call = f'if (nrow(d) == 1) rma(yi, vi, data = d, method = "EE", {level}) else ' + 'rma.glmm(measure = "PLO", xi = events, ni = total, data = d, nAGQ = {n}, method = "{m}", ' + level + ")"
        common, mixed = call.format(n=1, m="EE"), call.format(n=15, m="ML")
    else:
        method = "DL" if c.estimator == Estimator.DL else "REML"
        mixed = f'rma(yi, vi, data = d, method = "{method}", test = test, {level}, {settings})'
        if c.fixed_method == Estimator.MH:
            common = f'rma.mh(measure = "{c.effect_measure.value}", ai = events1, n1i = total1, ci = events2, n2i = total2, data = d, add = 0, to = "none", drop00 = FALSE, correct = FALSE, {level})'
        else:
            common = f'rma(yi, vi, data = d, method = "EE", {level})'
    return [
        "# The common (fixed) effect model, and the random-effects model",
        f"common <- function(d) {common}",
        f'random <- function(d, test = "z") {mixed}',
    ]


def _test(p: PooledEstimate) -> str:
    return ', test = "knha"' if p.ci_method == CIMethod.HKSJ else ""


def _compare(rows: Sequence[tuple[str, float | None, str]], close: float, note: str = "") -> list[str]:
    kept = [(name, value, code) for name, value, code in rows if value is not None and math.isfinite(value)]
    return [
        "# ---- R beside Murph ----", "check <- data.frame(",
        _column("result", (text(n) for n, _, _ in kept)) + ",", _column("Murph", (number(float(v)) for _, v, _ in kept)) + ",",  # type: ignore[arg-type]
        "  R = c(" + ",\n    ".join(code for _, _, code in kept) + ")", ")",
        *([f"# {note}"] if note else []),
        f"check$same <- abs(check$Murph - check$R) <= {close:g} * pmax(1, abs(check$Murph))",
        "print(format(check, digits = 6), row.names = FALSE)",
        'cat(if (isTRUE(all(check$same))) "\\nR gives the same results as Murph.\\n" else "\\nSome results differ. Look at the rows with FALSE.\\n")',
    ]


def _setup(result: MetaAnalysisResult, title: str = "") -> list[str]:
    """The studies, their effects and both models: what every part of the script starts from."""
    c = result.config
    glmm, fixed = c.estimator == Estimator.GLMM, c.estimator == Estimator.FE
    columns, how = _table(result)
    ratio = result.included_studies[0].on_log_scale
    lines = _head(title or f"{c.outcome_name}: {c.effect_measure.value}, {result.k_included} studies", str(result.created_at), "metafor", *(["lme4"] if glmm else []))
    lines += ["studies <- data.frame(", ",\n".join([*columns, "  stringsAsFactors = FALSE"]), ")"]
    if result.excluded_studies:
        lines += ["", "# Left out by Murph:"] + [f"#   {_note(e.label)}: {_note(e.reason)}" for e in result.excluded_studies]
    lines += ["", *how, "", *_models(result), "", "# From the scale of the calculation to the one of the report", f"show <- function(x) {'exp(x)' if ratio else _SHOW.get(c.effect_measure, 'x')}", ""]
    name = "common" if fixed else "random"
    return lines + ["fit_common <- common(studies)", f"fit_random <- random(studies{_test(result.pooled_random)})", "print(fit_" + name + ")", ""]


def _filled(fit: str) -> str:
    """Trim-and-fill with the model of the result. metafor fills a fixed-effect result by inverse variance, as Murph does."""
    return 'filled <- trimfill(rma(yi, vi, data = studies, method = "EE"), estimator = "L0")' if fit == "fit_common" else 'filled <- trimfill(fit_random, estimator = "L0")'


# What draws each picture in R. `fit` is the model of the result, `back` turns its axis into the scale of the report.
_FIGURES = {
    "forest": ("The forest plot", lambda fit, back: [f'forest({fit}, slab = studies$study{back}, header = "Study")']),
    "funnel": ("The funnel plot", lambda fit, back: [f"funnel({fit}{back.replace('transf', 'atransf') if 'atransf' not in back else back})"]),
    "funnel-filled": ("The funnel plot with the studies that trim-and-fill adds", lambda fit, back: [_filled(fit), "print(filled)", f"funnel(filled{back if 'atransf' in back else ''})"]),
    "leave-one-out": ("Leave one out: the pooled result without each study in turn", lambda fit, back: [f"without <- leave1out({fit})", "print(without)", f'forest(without$estimate, sei = without$se, slab = paste("Without", studies$study), refline = c({fit}$beta){back}, header = "Left out")']),
    "sensitivity": ("The same studies pooled in other ways", lambda fit, back: [
        "ways <- list(", '  "Random effects, REML" = rma(yi, vi, data = studies, method = "REML"),', '  "Random effects, DerSimonian-Laird" = rma(yi, vi, data = studies, method = "DL"),',
        '  "Fixed effect" = rma(yi, vi, data = studies, method = "EE"),', f'  "Trim-and-fill" = {_filled(fit).split(" <- ")[1]}', ")",
        "# Murph also pools the studies without those at high risk of bias, when risk of bias is judged",
        "print(data.frame(way = names(ways), pooled = show(sapply(ways, function(m) c(m$beta))), low = show(sapply(ways, function(m) m$ci.lb)), high = show(sapply(ways, function(m) m$ci.ub)), row.names = NULL), digits = 4)",
        f"forest(sapply(ways, function(m) c(m$beta)), sei = sapply(ways, function(m) m$se), slab = names(ways){back}, header = \"Way of pooling\")"]),
    "cumulative": ("Cumulative meta-analysis: the pooled result as the studies came out", lambda fit, back: ["# Give each study its year in `year` first, if the table has none", 'order_by <- if ("year" %in% names(studies)) studies$year else seq_len(nrow(studies))', f"over_time <- cumul({fit}, order = order_by)", "print(over_time)", f"forest(over_time{back})"]),
    "influence": ("Influence of each study", lambda fit, back: [f"which <- influence({fit})", "print(which)", "plot(which)"]),
    "contour": ("Contour-enhanced funnel plot", lambda fit, back: [f'funnel({fit}, level = c(90, 95, 99), shade = c("white", "gray75", "gray55"), refline = 0, legend = TRUE{back if "atransf" in back else ""})']),
    "baujat": ("Baujat plot: what each study adds to the differences and to the result", lambda fit, back: ["baujat(fit_random)"]),
    "galbraith": ("Galbraith (radial) plot", lambda fit, back: ["radial(fit_random)"]),
    "labbe": ("L'Abbe plot: the events in both groups", lambda fit, back: [f"labbe(fit_random{back if 'atransf' not in back else ''})"]),
}


def figure(result: MetaAnalysisResult, kind: str) -> str | None:
    """The R code behind one picture: the studies and models, then what draws it. None for a picture R does not draw this way."""
    if kind not in _FIGURES:
        return None
    c = result.config
    about, draw = _FIGURES[kind]
    ratio = result.included_studies[0].on_log_scale
    fit = "fit_common" if c.estimator == Estimator.FE else "fit_random"
    back = ", atransf = exp" if ratio else ", transf = plogis" if c.effect_measure == M.PLOGIT else ", transf = tanh" if c.effect_measure == M.ZCOR else ""
    lines = _setup(result, f"{c.outcome_name}: {about}")
    return "\n".join([*lines, f"# ---- {about} ----", *draw(fit, back), ""])


def write(result: MetaAnalysisResult) -> str:
    c = result.config
    glmm, fixed = c.estimator == Estimator.GLMM, c.estimator == Estimator.FE
    ratio = result.included_studies[0].on_log_scale
    lines = _setup(result)
    main, name = (result.pooled_fixed, "common") if fixed else (result.pooled_random, "random")
    rows: list[tuple[str, float | None, str]] = []

    def add(what: str, p: PooledEstimate, fit: str) -> None:
        rows.extend([
            (what, p.display_estimate, f"show(c({fit}$beta))"), (f"{what}, CI low", p.display_ci_lower, f"show({fit}$ci.lb)"),
            (f"{what}, CI high", p.display_ci_upper, f"show({fit}$ci.ub)"), (f"{what}, p value", p.p_value, f"{fit}$pval"),
        ])

    add("Random effects", result.pooled_random, "fit_random")
    add("Common effect", result.pooled_fixed, "fit_common")
    h, random = main.heterogeneity, result.pooled_random
    rows.append(("tau2", random.heterogeneity.tau2, "fit_random$tau2"))
    if result.k_included > 1:
        centre = "c(fit_common$beta)" if c.fixed_method == Estimator.MH and fixed else "sum(studies$yi / studies$vi) / sum(1 / studies$vi)"
        lines += ["# How much the studies differ", f"centre <- {centre}", "Q <- sum((studies$yi - centre)^2 / studies$vi)", "df <- nrow(studies) - 1", "I2 <- if (Q > 0) max(0, 100 * (Q - df) / Q) else 0", ""]
        rows += [("Q", h.q, "Q"), ("Q, p value", h.q_pvalue, "pchisq(Q, df, lower.tail = FALSE)"), ("I2 (%)", h.i2, "I2")]
    if h_r := (random.heterogeneity if random.heterogeneity.tau2_ci_lower is not None and not glmm else None):
        lines += [f"# {number(100 * (1 - c.alpha))}% intervals of tau2, I2 and H2 by the Q-profile method", "spread <- confint(rma(yi, vi, data = studies, method = \"REML\"), level = " + number(100 * (1 - c.alpha)) + ", control = list(tol = 1e-10))$random", "print(spread)", ""]
        rows += [("tau2, CI low", h_r.tau2_ci_lower, 'spread["tau^2", "ci.lb"]'), ("tau2, CI high", h_r.tau2_ci_upper, 'spread["tau^2", "ci.ub"]'),
                 ("I2 (%), CI low", h_r.i2_ci_lower, 'spread["I^2(%)", "ci.lb"]'), ("I2 (%), CI high", h_r.i2_ci_upper, 'spread["I^2(%)", "ci.ub"]')]
    if random.display_pi_lower is not None:
        lines += [
            "# The range for a new study (Cochrane Handbook 10.10.4.3)",
            f"half <- qt(1 - {number(c.alpha)} / 2, {random.pi_df or random.k_studies - 2}) * sqrt(fit_random$tau2 + fit_random$se^2)", "range <- show(c(fit_random$beta) + c(-half, half))", "",
        ]
        rows += [("Prediction interval, low", random.display_pi_lower, "range[1]"), ("Prediction interval, high", random.display_pi_upper, "range[2]")]
    if result.subgroups:
        lines += ["# Subgroups, and the test for a difference between them", "groups <- list()"]
        for i, g in enumerate(result.subgroups.subgroups, 1):
            part, fit = (g.pooled_fixed, f"common(groups[[{i}]])") if fixed else (g.pooled_random, f"random(groups[[{i}]]{_test(g.pooled_random)})")
            lines.append(f"groups[[{i}]] <- studies[studies$subgroup == {text(g.subgroup_name)}, ]")
            # The double arcsine goes back with the sizes of the subgroup's own studies
            shown = f"transf.ipft.hm(c({fit}$beta), targs = list(ni = groups[[{i}]]$total))" if c.effect_measure == M.PFT else f"show(c({fit}$beta))"
            rows.append((f"Subgroup: {g.subgroup_name}", part.display_estimate, shown))
        # The test compares the subtotals of the model that is shown
        lines += [f"parts <- lapply(groups, {'common' if fixed else 'random'})", 'between <- rma(sapply(parts, function(p) c(p$beta)), sei = sapply(parts, function(p) p$se), method = "EE")', ""]
        rows.append(("Difference between subgroups, p value", result.subgroups.p_between, "between$QEp"))
    bias = result.publication_bias
    if bias.performed and bias.egger_p is not None:
        lines += ["# Small-study effects: Egger's test, and trim-and-fill", 'egger <- regtest(fit_random, model = "lm")',
                  'filled <- trimfill(rma(yi, vi, data = studies, method = "EE"), estimator = "L0")  # fixed effect, as the result' if fixed else 'filled <- trimfill(fit_random, estimator = "L0")', ""]
        rows.append(("Egger's test, p value", bias.egger_p, "egger$pval"))
        if bias.pet_display is not None:
            lines += [
                "# More checks of small studies: a step-function selection model, PET and PEESE, and Rosenthal's fail-safe N",
                *([f'chosen <- selmodel({"rma(yi, vi, data = studies, method = \"EE\")" if fixed else "rma(yi, vi, data = studies, method = \"ML\")"}, type = "stepfun", steps = c(0.025, 1), alternative = "{bias.selection_side}")', "print(chosen)"] if bias.selection_display is not None else []),
                "pet <- lm(yi ~ sqrt(vi), weights = 1 / vi, data = studies)", "peese <- lm(yi ~ vi, weights = 1 / vi, data = studies)",
                'safe <- fsn(yi, vi, data = studies, type = "Rosenthal")', "begg <- ranktest(rma(yi, vi, data = studies, method = \"EE\"))  # Murph: exact p below 50 studies without ties, as cor.test()", "",
            ]
            if bias.selection_display is not None:
                rows += [("Selection model, pooled", bias.selection_display, "show(c(chosen$beta))"), ("Selection model, delta", bias.selection_delta, "chosen$delta[2]")]
            rows += [("PET", bias.pet_display, "show(coef(pet)[1])"), ("PEESE", bias.peese_display, "show(coef(peese)[1])"), ("Fail-safe N", float(bias.fail_safe_n or 0), "safe$fsnum")]
            if bias.begg_p is not None:
                rows += [("Begg's test, Kendall's tau", bias.begg_tau, "begg$tau"), ("Begg's test, p value", bias.begg_p, "begg$pval")]
        if bias.trim_and_fill_side is not None:  # older results were calculated in another way
            rows += [("Trim-and-fill, studies added", float(bias.trim_and_fill_k0 or 0), "filled$k0"), ("Trim-and-fill, pooled", bias.trim_and_fill_adjusted_display, "show(c(filled$beta))")]
    if result.leave_one_out:
        lines += [
            "# Without each study in turn, with the model of the result", f"without <- sapply(seq_len(nrow(studies)), function(i) {{\n  left <- studies[-i, ]\n  c({'common(left)' if fixed else f'random(left{_test(random)})'}$beta)\n}})",
            "print(data.frame(without = studies$study, pooled = " + ("sapply(seq_along(without), function(i) transf.ipft.hm(without[i], targs = list(ni = studies$total[-i])))" if c.effect_measure == M.PFT else "show(without)") + "), digits = 4, row.names = FALSE)", "",
        ] if not (glmm and len(result.leave_one_out) < result.k_included) else []
    lines += _compare(rows, 0.005 if glmm else 1e-4, "R and Murph look for the best model in different ways, so the last decimals can differ" if glmm else "")
    lines += [
        "", "# ---- Pictures ---- (with Rscript they go to the file Rplots.pdf)",
        *(["# On the double arcsine scale: only the pooled value can be turned back into a share"] if c.effect_measure == M.PFT else []),
        f"forest(fit_{name}, slab = studies$study" + (", atransf = exp" if ratio else ", transf = plogis" if c.effect_measure == M.PLOGIT else ", transf = tanh" if c.effect_measure == M.ZCOR else "") + ', header = "Study")',
        f"funnel(fit_{name}" + (", atransf = exp" if ratio else "") + ")", "", "sessionInfo()  # the versions of R and its packages, for your methods section", "",
    ]
    return "\n".join(lines)


def write_accuracy(r: Accuracy, outcome: str, date: str) -> str:
    """The bivariate model as a logistic model with two random effects for each study."""
    s = r.studies
    lines = _head(f"{outcome}: accuracy of a test, {len(s)} studies", date, "lme4") + [
        "studies <- data.frame(",
        ",\n".join([_column("study", (text(x.label) for x in s)), *(_column(k, (number(getattr(x, k)) for x in s)) for k in ("tp", "fp", "fn", "tn")), "  stringsAsFactors = FALSE"]), ")", "",
        "# One row for the people with the disease and one for the others: right and wrong answers of the test",
        "k <- nrow(studies)", "long <- data.frame(", "  study = factor(rep(seq_len(k), 2)),", '  group = factor(rep(c("sens", "spec"), each = k), levels = c("sens", "spec")),',
        "  right = c(studies$tp, studies$tn),", "  wrong = c(studies$fn, studies$fp)", ")", "",
        "# Bivariate model (Reitsma 2005, with the binomial likelihood of Chu and Cole 2006)",
        "fit <- glmer(cbind(right, wrong) ~ 0 + group + (0 + group | study), data = long, family = binomial,",
        '  control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 1e5, rhoend = 1e-8), tolPwrss = 1e-10))', "print(summary(fit))", "",
        "centre <- unname(fixef(fit))", "se <- unname(sqrt(diag(as.matrix(vcov(fit)))))", 'spread <- unname(attr(VarCorr(fit)$study, "stddev"))',
        "low <- plogis(centre - qnorm(0.975) * se)", "high <- plogis(centre + qnorm(0.975) * se)", "sens <- plogis(centre[1])", "spec <- plogis(centre[2])", "",
    ]
    rows: list[tuple[str, float | None, str]] = []
    for i, (name, v) in enumerate((("Sensitivity", r.sensitivity), ("Specificity", r.specificity)), 1):
        rows += [(name, v.value, f"plogis(centre[{i}])"), (f"{name}, CI low", v.low, f"low[{i}]"), (f"{name}, CI high", v.high, f"high[{i}]")]
    rows += [
        ("Likelihood ratio, positive", r.positive_ratio.value, "sens / (1 - spec)"), ("Likelihood ratio, negative", r.negative_ratio.value, "(1 - sens) / spec"),
        ("SD between studies, sensitivity", r.sd[0], "spread[1]"), ("SD between studies, specificity", r.sd[1], "spread[2]"), ("Log-likelihood (higher is better)", r.log_likelihood, "as.numeric(logLik(fit))"),
    ]
    lines += _compare(rows, 0.005, "")
    lines += [
        "if (!isTRUE(all(check$same))) cat(", '  "lme4 can go wrong with a few difficult data sets. If its log-likelihood is below Murph\'s, it stopped too early.\\n",',
        '  "If only the intervals differ, its standard errors are often wrong. Ask a biostatistician before you use either result.\\n")',
    ]
    return "\n".join([*lines, "", "sessionInfo()  # the versions of R and its packages, for your methods section", ""])
