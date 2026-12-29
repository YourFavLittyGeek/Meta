"""Networks of treatments, several results from one study and dose-response, compared with netmeta, metafor and dosresmeta."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from meta_engine.analysis.mixed import Arm, DoseRow, arms_of_contrasts, at_dose, dose_response, network, reconstruct, several

HERE = Path(__file__).parent / "reference"
near = lambda x, rel=1e-4, tol=1e-4: pytest.approx(x, rel=rel, abs=tol)  # noqa: E731


def load(part: str):
    return json.loads((HERE / f"models_{part}.json").read_text())


def arms_of(rows, sm: str) -> list[Arm]:
    out, zero = [], {r["study"] for r in rows if "e" in r and r["e"] in (0, r["n"])}
    for r in rows:
        if sm == "MD":
            out.append(Arm(r["study"], r["t"], r["mean"], r["sd"] ** 2 / r["n"], r["n"]))
            continue
        e, n = (r["e"] + 0.5, r["n"] + 1) if r["study"] in zero else (r["e"], r["n"])
        out.append(Arm(r["study"], r["t"], *((math.log(e / (n - e)), 1 / e + 1 / (n - e)) if sm == "OR" else (math.log(e / n), 1 / e - 1 / n)), r["n"]))
    return out


def same_network(made, s, close=2e-3) -> None:
    assert made.tau == near(s["tau"], 1e-3, 2e-3)
    for i, a in enumerate(s["trts"]):
        for j, b in enumerate(s["trts"]):
            if a != b:
                assert (made.league[str(a), str(b)].value, made.league[str(a), str(b)].se) == (near(s["te"][i][j], close, close), near(s["se"][i][j], close, close))
    assert (made.q, made.df) == (near(s["q"], 1e-3, 1e-3), s["df"])


@pytest.mark.parametrize("at", range(4))
def test_networks_equal_netmeta(at) -> None:
    for s in load("net")["sets"][at::4]:
        made = network(arms_of(s["arms"], s["sm"]), "A")
        same_network(made, s)
        assert (made.i2, made.q_within, made.df_within, made.q_between, made.df_between) == (near(s["i2"] * 100, 1e-3, 1e-2), near(s["qh"], 1e-3, 1e-3), s["dfh"], near(s["qi"], 1e-3, 1e-3), s["dfi"])
        assert [made.scores[t] for t in s["trts"]] == near(s["score"], 2e-3, 2e-3)
        many = len({a["study"] for a in s["arms"]}) * 2 < len(s["arms"])
        for x in made.sides:
            turned = f"{x.a}:{x.b}" not in s["split"]["cmp"]
            i, sign = s["split"]["cmp"].index(f"{x.b}:{x.a}" if turned else f"{x.a}:{x.b}"), -1 if turned else 1
            assert x.studies == s["split"]["k"][i]
            if not many:  # with three arms the two programs divide the evidence in slightly different ways
                assert (x.direct.value, x.direct.se) == near((sign * s["split"]["direct"][i], s["split"]["sed"][i]), 2e-3, 2e-3)
                assert (x.indirect is None) == (s["split"]["ind"][i] is None)
                if x.indirect and x.indirect.se < 10:
                    assert (x.indirect.value, x.indirect.se, x.p) == near((sign * s["split"]["ind"][i], s["split"]["sei"][i], s["split"]["p"][i]), 1e-2, 1e-2)


def test_published_networks() -> None:
    whole = load("net")
    raw = whole["smoke"]["raw"]
    rows = [{"study": f"S{i}", "t": str(r[f"treat{j}"]), "e": r[f"event{j}"], "n": r[f"n{j}"]} for i, r in enumerate(raw) for j in (1, 2, 3) if r.get(f"event{j}") is not None]
    same_network(network(arms_of(rows, "OR"), "A"), whole["smoke"])
    found: dict[str, list] = {}
    for r in whole["senn"]["raw"]:
        found.setdefault(r["studlab"], []).append((r["treat1"], r["treat2"], r["TE"], r["seTE"] ** 2))
    arms = [a for name, own in found.items() for a in arms_of_contrasts(name, own)]
    made, exact = network(arms, "plac"), whole["senn"]["exact"]
    assert made.tau == near(exact["tau"], 1e-3) and (made.q, made.df) == (near(whole["senn"]["q"], 1e-3), whole["senn"]["df"])
    for t, b, se in zip(exact["trts"], exact["b"], exact["se"]):
        assert (made.league[t, "plac"].value, made.league[t, "plac"].se) == near((b, se), 2e-3, 2e-3)


def test_several_results_equal_metafor() -> None:
    for s in load("several"):
        made = several(list(zip(map(str, s["s"]), s["y"], s["v"])), s["rho"])
        e, r = made.pooled, made.robust
        assert [e.value, e.se, e.low, e.high, e.p] == near(s["est"], 1e-3, 1e-4)
        assert [r.se, r.low, r.high, r.p] == near(s["rob"], 2e-3, 2e-4)
        assert [made.tau_between**2, made.tau_within**2] == near(s["sigma2"], 1e-2, 1e-4) and [made.i2_between, made.i2_within] == near(s["i2"], 1e-2, 0.1)
        assert (made.q, made.p) == near((s["q"], s["qp"]), 1e-4, 1e-5) and made.weights == near(s["w"], 1e-2, 1e-2)


def dose_rows(s) -> list[DoseRow]:
    return [DoseRow(str(r["id"]), r["dose"], r["logrr"], r.get("se"), r["cases"], r["n"]) for r in s["rows"]]


@pytest.mark.parametrize("at", range(3))
def test_dose_response_equals_dosresmeta(at) -> None:
    compared = 0
    for s in load("dose")[at::3]:
        rows = dose_rows(s)
        assert reconstruct([r for r in rows if r.study == "1"], s["type"]) == near(np.array(s["cov1"]), 1e-4, 1e-7)
        for curve in (False, True):
            r = s["spline" if curve else "linear"]
            if r is None:
                continue
            made = dose_response(rows, s["type"], curve)
            assert made.b == near(np.atleast_1d(r["b"]).tolist(), 5e-3, 1e-4), (s["type"], curve)
            assert np.array(made.cov) == near(np.array(r["cov"]).reshape(np.shape(made.cov)), 2e-2, 1e-6)
            compared += 1
        assert dose_response(rows, s["type"], True).knots == near(s["knots"])
    assert compared > 8


def test_a_line_is_one_ratio_for_each_step() -> None:
    made = dose_response(dose_rows(load("dose")[0]), load("dose")[0]["type"], False)
    assert at_dose(made, 5, 3).value == pytest.approx(2 * made.b[0]) and at_dose(made, 3, 3).value == 0


def test_what_cannot_be_calculated_is_refused() -> None:
    a = lambda s, t: Arm(s, t, 0.1, 0.1, 10)  # noqa: E731
    with pytest.raises(ValueError, match="2 parts"):
        network([a("1", "A"), a("1", "B"), a("2", "C"), a("2", "D")], "A")
    with pytest.raises(ValueError, match="three treatments"):
        network([a("1", "A"), a("1", "B")], "A")
    with pytest.raises(ValueError, match="twice"):
        network([a("1", "A"), a("1", "A"), a("2", "B"), a("2", "C")], "A")
    with pytest.raises(ValueError, match="all 3"):
        arms_of_contrasts("S", [("A", "B", 1, 1), ("A", "C", 1, 1)])
    with pytest.raises(ValueError, match="contradict"):
        arms_of_contrasts("S", [("A", "B", 1, 0.1), ("B", "C", 1, 0.1), ("A", "C", -2, 0.1)])
    with pytest.raises(ValueError, match="one result"):
        several([("a", 1, 1), ("b", 1, 1), ("c", 1, 1)], 0.5)
    with pytest.raises(ValueError, match="exactly one group"):
        dose_response([DoseRow("a", 0, 0, None, 5, 50), DoseRow("a", 1, 0, None, 5, 50), DoseRow("b", 1, 0, None, 5, 50)], "ci", False)
