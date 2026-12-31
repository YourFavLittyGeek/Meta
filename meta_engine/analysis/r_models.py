"""R scripts that calculate the models of mixed.py again and show R's numbers beside Murph's."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timezone

from meta_engine.analysis.mixed import Arm, DoseResponse, DoseRow, Network, Several
from meta_engine.analysis.r_script import _column, _compare, _head, number, text


def _frame(*columns: str) -> list[str]:
    return ["studies <- data.frame(", ",\n".join([*columns, "  stringsAsFactors = FALSE"]), ")", ""]


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _end(rows: Sequence[tuple[str, float | None, str]], close: float, pictures: Sequence[str]) -> str:
    return "\n".join([*_compare(rows, close), "", "# ---- Pictures ---- (with Rscript they go to the file Rplots.pdf)", *pictures, "", "sessionInfo()  # the versions of R and its packages, for your methods section", ""])


def network_script(outcome: str, arms: Sequence[Arm], made: Network, ratio: bool) -> str:
    lines = _head(f"{outcome}: network meta-analysis, {made.studies} studies", _today(), "netmeta")
    lines += ["# One row for each group: its value (log odds, log risk or mean) and the variance of it. The comparisons of a study are the differences"]
    lines += _frame(_column("study", (text(a.study) for a in arms)), _column("treat", (text(a.treatment) for a in arms)), _column("y", (number(float(a.y)) for a in arms)), _column("v", (number(float(a.v)) for a in arms)))
    lines += [
        "pairs <- do.call(rbind, lapply(split(studies, studies$study), function(s) {",
        "  i <- combn(nrow(s), 2)", "  data.frame(study = s$study[1], t1 = s$treat[i[1, ]], t2 = s$treat[i[2, ]], TE = s$y[i[1, ]] - s$y[i[2, ]], se = sqrt(s$v[i[1, ]] + s$v[i[2, ]]))", "}))",
        f'fit <- netmeta(TE, se, t1, t2, study, data = pairs, sm = "{"OR" if ratio else "MD"}", common = FALSE, method.tau = "REML", reference.group = {text(made.reference)})', "print(fit)", "print(netsplit(fit))", "",
    ]
    rows: list[tuple[str, float | None, str]] = [("tau", made.tau, "fit$tau"), ("Q", made.q, "fit$Q")]
    for t in made.treatments:
        if t != made.reference:
            e, at = made.league[t, made.reference], f"[{text(t)}, {text(made.reference)}]"
            rows += [(f"{t}{' (log)' if ratio else ''}", e.value, f"fit$TE.random{at}"), (f"{t}, standard error", e.se, f"fit$seTE.random{at}")]
    rows += [(f"P-score of {t}, when higher is better", made.scores[t], f'netrank(fit, small.values = "undesirable")$ranking.random[[{text(t)}]]') for t in made.treatments]
    extra = [
        "netgraph(fit, number.of.studies = TRUE)", "forest(fit)",
        "# How much each direct comparison adds to each estimate, as Murph's certainty table (CINeMA) counts it",
        'print(netcontrib(fit, method = "randomwalk"))',
    ]
    return "\n".join(lines) + "\n" + _end(rows, 0.005, extra)


def several_script(outcome: str, effects: Sequence[tuple[str, str, float, float]], made: Several, ratio: bool, z: bool) -> str:
    lines = _head(f"{outcome}: {made.results} results from {made.studies} studies", _today(), "metafor")
    lines += [f"# yi: the {'log of the ratio' if ratio else 'Fisher z of the correlation' if z else 'result'}, vi: its variance"]
    lines += _frame(_column("study", (text(s) for s, *_ in effects)), _column("result", (text(r) for _, r, *_ in effects)), _column("yi", (number(float(y)) for *_, y, _ in effects)), _column("vi", (number(float(v)) for *_, v in effects)))
    lines += [
        "studies$id <- seq_len(nrow(studies))", f"V <- vcalc(vi, cluster = study, obs = id, data = studies, rho = {number(made.rho)})", 'fit <- rma.mv(yi, V, random = ~ 1 | study / id, data = studies, test = "t", dfs = "contain")',
        "safe <- robust(fit, cluster = studies$study)", "print(fit)", "print(safe)", "",
    ]
    rows: list[tuple[str, float | None, str]] = [
        ("Pooled", made.pooled.value, "c(fit$beta)"), ("CI low", made.pooled.low, "fit$ci.lb"), ("CI high", made.pooled.high, "fit$ci.ub"), ("p value", made.pooled.p, "fit$pval"),
        ("Robust CI low", made.robust.low, "safe$ci.lb"), ("Robust CI high", made.robust.high, "safe$ci.ub"), ("tau between studies", made.tau_between, "sqrt(fit$sigma2[1])"), ("tau inside studies", made.tau_within, "sqrt(fit$sigma2[2])"), ("Q", made.q, "fit$QE"),
    ]
    back = ", atransf = exp" if ratio else ", atransf = transf.ztor" if z else ""
    return "\n".join(lines) + "\n" + _end(rows, 0.005, [f'forest(fit, slab = paste(studies$study, studies$result, sep = ": "){back})'])


def dose_script(outcome: str, data: Sequence[DoseRow], design: str, made: DoseResponse) -> str:
    lines = _head(f"{outcome}: dose-response, {made.studies} studies", _today(), "dosresmeta")
    # The group that the others are compared with comes first in its study
    ordered = sorted(data, key=lambda r: (list(dict.fromkeys(d.study for d in data)).index(r.study), r.se is not None, r.dose))
    lines += _frame(
        _column("study", (text(r.study) for r in ordered)), _column("dose", (number(float(r.dose)) for r in ordered)), _column("cases", (number(float(r.cases)) for r in ordered)),
        _column("total", (number(float(r.total)) for r in ordered)), _column("logrr", (number(float(r.log_rr)) for r in ordered)), _column("se", (number(None if r.se is None else float(r.se)) for r in ordered)),
    )
    formula = "logrr ~ dose"
    if made.knots:
        a, b, c = (number(float(k)) for k in made.knots)
        lines += [
            "# The curved part of a restricted cubic spline with three knots", f"k <- c({a}, {b}, {c})", "cube <- function(x) pmax(x, 0)^3",
            "bend <- function(x) (cube(x - k[1]) - cube(x - k[2]) * (k[3] - k[1]) / (k[3] - k[2]) + cube(x - k[3]) * (k[2] - k[1]) / (k[3] - k[2])) / (k[3] - k[1])^2", "studies$curve <- bend(studies$dose)", "",
        ]
        formula += " + curve"
    lines += [
        f'fit <- dosresmeta({formula}, id = study, type = {text(design)}, se = se, cases = cases, n = total, data = studies, proc = "1stage", control = list(reltol = 1e-12, maxit = 500))', "print(summary(fit))", "",
    ]
    rows: list[tuple[str, float | None, str]] = []
    for i, what in enumerate(("Dose", "Curved part")[: len(made.b)], 1):
        rows += [(f"{what} (log)", made.b[i - 1], f"coef(fit)[[{i}]]"), (f"{what}, standard error", math.sqrt(made.cov[i - 1][i - 1]), f"sqrt(vcov(fit)[{i}, {i}])")]
    new = f"at <- data.frame(dose = seq({number(float(made.low))}, {number(float(made.high))}, length.out = 60))"
    return "\n".join(lines) + "\n" + _end(rows, 0.01, [new, *(["at$curve <- bend(at$dose)"] if made.knots else []), "p <- predict(fit, newdata = at, expo = TRUE)", 'matplot(at$dose, p[, c("pred", "ci.lb", "ci.ub")], type = "l", lty = c(1, 2, 2), col = 1, log = "y", xlab = "Dose", ylab = "Ratio")'])
