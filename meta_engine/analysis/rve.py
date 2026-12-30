"""Cluster-robust variance (Hedges, Tipton and Johnson 2010), with the small-sample CR2 correction and Satterthwaite degrees of
freedom of Tipton (2015) and Pustejovsky and Tipton (2018): what metafor's robust(fit, cluster, clubSandwich = TRUE) gives.

The working model is the random-effects model of the result, with its weights. Effects of one paper form a cluster, such as
comparisons that share a control group. The standard error then holds even if the effects within a paper depend on each other,
or the model's weights are not quite right. With few papers the degrees of freedom are small: below 4 the test is not to be trusted.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from meta_engine.analysis.engine import t_crit, t_sf_two_sided
from meta_engine.analysis.models import MetaAnalysisResult


@dataclass(frozen=True)
class Robust:
    estimate: float
    se: float
    df: float
    low: float
    high: float
    p: float
    clusters: int
    effects: int


def _inverse_root(m: np.ndarray) -> np.ndarray:
    values, vectors = np.linalg.eigh((m + m.T) / 2)
    if np.any(values <= 1e-10 * max(float(np.max(np.abs(values))), 1e-300)):
        raise ValueError("A paper's effects leave no information of their own (CR2 cannot be used).")
    return vectors @ np.diag(values**-0.5) @ vectors.T


def robust(y: np.ndarray, v: np.ndarray, tau2: float, cluster: list[str], alpha: float = 0.05) -> Robust:
    y, v = np.asarray(y, dtype=float), np.asarray(v, dtype=float)
    k = len(y)
    names = sorted(set(cluster))
    if len(names) < 2:
        raise ValueError("Robust variance needs at least 2 papers.")
    phi = v + tau2  # the working model: independent effects, each with its random-effects variance
    w = 1 / phi
    m = 1 / float(np.sum(w))  # bread: (X'WX)^-1 with X a column of ones
    estimate = m * float(np.sum(w * y))
    e = y - estimate
    hat = np.full((k, k), m) * w[None, :]  # H = X M X'W
    resid = np.eye(k) - hat
    groups = [np.array([i for i, c in enumerate(cluster) if c == n]) for n in names]
    pieces = []  # p_j: what each cluster's residuals add to the estimate, after the CR2 adjustment
    for idx in groups:
        root = np.diag(phi[idx] ** 0.5)  # D_j, with D_j' D_j = Phi_j
        b = root @ (np.diag(phi[idx]) - m * np.ones((len(idx), len(idx)))) @ root  # D_j (Phi_j - X_j M X_j') D_j'
        a = root @ _inverse_root(b) @ root  # A_j = D_j' B_j^(-1/2) D_j
        pieces.append((idx, m * (a @ w[idx])))  # c' M X_j' W_j A_j, as a vector over the effects of cluster j
    variance = float(sum((p @ e[idx]) ** 2 for idx, p in pieces))
    # Satterthwaite: the variance is a quadratic form e'Pe with e ~ N(0, Omega), Omega = (I-H) Phi (I-H)'
    big = np.zeros((k, k))
    for idx, p in pieces:
        full = np.zeros(k)
        full[idx] = p
        big += np.outer(full, full)
    omega = resid @ np.diag(phi) @ resid.T
    po = big @ omega
    df = float(np.trace(po) ** 2 / np.trace(po @ po))
    se = math.sqrt(variance)
    half = t_crit(alpha, df) * se
    return Robust(estimate, se, df, estimate - half, estimate + half, t_sf_two_sided(estimate / se, df) if se > 0 else 1.0, len(names), k)


def for_result(result: MetaAnalysisResult) -> Robust:
    s = result.included_studies
    if result.config.estimator.value == "GLMM":
        raise ValueError("Robust variance is offered for models pooled by inverse variance, not for the GLMM.")
    tau2 = 0.0 if result.config.estimator.value in ("FE", "MH", "PETO") else result.pooled_random.heterogeneity.tau2
    return robust(np.array([e.estimate for e in s]), np.array([e.variance for e in s]), tau2, [e.report_id or e.study_id for e in s], result.config.alpha)


def r_code(result: MetaAnalysisResult, found: Robust) -> str:
    from meta_engine.analysis import r_script as r

    fixed = result.config.estimator.value in ("FE", "MH", "PETO")
    names = {c: f"paper {i + 1}" for i, c in enumerate(dict.fromkeys(e.report_id or e.study_id for e in result.included_studies))}
    lines = r._setup(result, f"{result.config.outcome_name}: robust variance estimation")
    lines += [
        "# ---- Cluster-robust variance (CR2), the effects of one paper as one cluster ----",
        '# install.packages("clubSandwich")',
        r._column("paper", (r.text(names[e.report_id or e.study_id]) for e in result.included_studies)).replace("  paper = ", "paper <- "),
        f"held <- robust({'rma(yi, vi, data = studies, method = \"EE\")' if fixed else 'fit_random'}, cluster = paper, clubSandwich = TRUE)",
        "print(held)",
        *r._compare([
            ("Pooled", found.estimate, "c(held$beta)"), ("Robust SE", found.se, "held$se"), ("Degrees of freedom", found.df, "held$ddf"),
            ("p value", found.p, "held$pval"),
        ], 1e-4),
        "",
    ]
    text = "\n".join(lines)
    return text.replace('install.packages(c("metafor"))', 'install.packages(c("metafor", "clubSandwich"))', 1)
