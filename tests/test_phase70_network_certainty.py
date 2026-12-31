"""The certainty of each comparison in a network (CINeMA), and the network as a Bayesian model. All data is made up."""

from __future__ import annotations

import io
import math
from xml.etree import ElementTree

import openpyxl
import pytest

from meta_engine.analysis.mixed import Arm, network
from meta_engine.analysis.network_more import bayes_network, cinema, concern_of, contributions
from tests.test_phase16_appraisal import web  # noqa: F401
from tests.test_phase39_web import on  # noqa: F401
from tests.test_phase51_models_web import NET, go


def _two(arms, study, a, b, d, v):
    arms += [Arm(study, a, 0.0, v / 2, 100), Arm(study, b, d, v / 2, 100)]


def _triangle():
    arms: list[Arm] = []
    _two(arms, "S1", "A", "B", -0.3, 0.04)
    _two(arms, "S2", "B", "C", 0.2, 0.04)  # C - B = (C - A) - (B - A): the three agree, so tau is 0
    _two(arms, "S3", "A", "C", -0.1, 0.04)
    return arms


def test_contributions_follow_the_flow_of_the_network_by_hand():
    arms = _triangle()
    made = network(arms, "A")
    assert made.tau == pytest.approx(0, abs=1e-6)
    found = {(c.a, c.b): c for c in contributions(arms, made)}
    # with equal variances, two thirds of A against B is direct and a third goes round through C: half on each of its two edges
    ab = found["A", "B"]
    assert ab.edges[("A", "B")] == pytest.approx(2 / 3) and ab.edges[("A", "C")] == pytest.approx(1 / 6) and ab.edges[("B", "C")] == pytest.approx(1 / 6)
    assert ab.studies == pytest.approx({"S1": 2 / 3, "S3": 1 / 6, "S2": 1 / 6})
    for c in found.values():
        assert sum(c.edges.values()) == pytest.approx(1) and sum(c.studies.values()) == pytest.approx(1)


def test_a_second_study_on_one_edge_shares_it_by_weight():
    arms = _triangle()
    _two(arms, "S4", "A", "B", -0.3, 0.04)
    made = network(arms, "A")
    ab = {(c.a, c.b): c for c in contributions(arms, made)}["A", "B"]
    assert ab.studies["S1"] == pytest.approx(ab.studies["S4"]) and ab.studies["S1"] + ab.studies["S4"] == pytest.approx(ab.edges[("A", "B")])
    # the direct edge now weighs twice: 4/5 of the estimate, as its share of the precision says
    assert ab.edges[("A", "B")] == pytest.approx(0.8, abs=1e-9)


def test_cinema_rules_for_each_domain():
    arms = _triangle()
    made = network(arms, "A")
    important = math.log(1.25)
    judged = {(r.a, r.b): r for r in cinema(arms, made, important, {"S1": 2, "S2": 0, "S3": 0}, {"S1": None, "S2": None, "S3": None}, 1).ratings}
    ab = judged["A", "B"]
    # two thirds of the evidence for A against B is at high risk: the average, 4/3, is some concerns
    assert ab.domains["Within-study bias"].level == 1 and "67% of the evidence" in ab.domains["Within-study bias"].why
    assert ab.domains["Indirectness"].level is None and ab.domains["Reporting bias"].level == 1
    e = made.league["A", "B"]
    regions = sum(1 for lo, hi in ((-math.inf, -important), (-important, important), (important, math.inf)) if e.low < hi and e.high > lo)
    assert ab.domains["Imprecision"].level == regions - 1
    assert ab.domains["Heterogeneity"].level == 0  # tau is 0
    assert ab.domains["Incoherence"].level == 0  # the three agree exactly
    down = sum(d.level or 0 for d in ab.domains.values())
    assert ab.certainty == ("High", "Moderate", "Low", "Very low")[min(3, down)]
    assert concern_of("Some concerns") == 1 and concern_of("High risk") == 2 and concern_of("low") == 0 and concern_of("") is None and concern_of("maybe") is None


def test_incoherence_with_numbers_that_disagree():
    arms: list[Arm] = []
    for i in range(4):  # each comparison agrees with itself, but A to C directly says +0.9 and the way round B says 0
        _two(arms, f"AB{i}", "A", "B", -0.9, 0.01)
        _two(arms, f"BC{i}", "B", "C", 0.9, 0.01)
        _two(arms, f"AC{i}", "A", "C", 0.9, 0.01)
    made = network(arms, "A")
    side = next(s for s in made.sides if (s.a, s.b) == ("A", "C"))
    assert side.p < 0.01
    rating = {(r.a, r.b): r for r in cinema(arms, made, 0.1, {}, {}, None).ratings}["A", "C"]
    assert rating.domains["Incoherence"].level == 2 and "direct and indirect" in rating.domains["Incoherence"].why
    assert rating.domains["Within-study bias"].level is None
    with pytest.raises(ValueError, match="above no effect"):
        cinema(arms, made, 0, {}, {}, None)


def test_the_bayesian_network_without_spread_is_the_fixed_network():
    arms = _triangle()
    made = network(arms, "A")
    b = bayes_network(arms, made, scale=1e-4, higher_is_better=False)
    for pair, e in made.league.items():
        assert b.league[pair].median == pytest.approx(e.value, abs=1e-4)
        assert b.league[pair].low == pytest.approx(e.low, abs=1e-3) and b.league[pair].high == pytest.approx(e.high, abs=1e-3)
    assert b.league["B", "A"].better == pytest.approx(0.5 * math.erfc(made.league["B", "A"].value / made.league["B", "A"].se / math.sqrt(2)), abs=1e-4)
    for name, chances in b.ranks.items():
        assert sum(chances) == pytest.approx(1)
    assert [sum(b.ranks[n][r] for n in b.ranks) for r in range(3)] == pytest.approx([1, 1, 1])
    assert max(b.sucra, key=b.sucra.get) == "B"  # the lowest, and lower is better here
    again = bayes_network(arms, made, scale=1e-4, higher_is_better=False)
    assert again.ranks == b.ranks  # the same answer every time


def test_the_bayesian_network_is_wider_when_studies_differ():
    arms: list[Arm] = []
    for i, d in enumerate((-0.6, 0.1, -0.5, 0.2)):
        _two(arms, f"AB{i}", "A", "B", d, 0.02)
    for i, d in enumerate((-0.2, 0.3, -0.4)):
        _two(arms, f"AC{i}", "A", "C", d, 0.02)
    _two(arms, "BC0", "B", "C", 0.1, 0.03)
    made = network(arms, "A")
    b = bayes_network(arms, made, scale=0.5, higher_is_better=False)
    e = made.league["B", "A"]
    assert b.league["B", "A"].median == pytest.approx(e.value, abs=0.05)
    assert b.league["B", "A"].high - b.league["B", "A"].low > e.high - e.low  # it counts the uncertainty in tau
    assert 0 < b.tau.low < b.tau.median < b.tau.high
    with pytest.raises(ValueError, match="above 0"):
        bayes_network(arms, made, scale=0, higher_is_better=False)


def test_certainty_and_the_bayesian_network_in_the_app(web, on):  # noqa: F811
    client, base, *_ = web
    rows = [dict(r) | {"bias": {"Ada 2001": "Low", "Bell 2003": "High", "Cole 2005": "Some concerns", "Dahl 2008": "low"}.get(r["study"], "")} for r in NET]
    made = go(client, base, "network", "OR", rows, {"important": "1.25", "reporting": "suspected", "bayes": "yes"})
    assert made.status_code == 200, made.text
    a = f"{base}/models/{made.json()['id']}"
    view = client.get(a).json()
    tables = {t["title"]: t for t in view["tables"]}
    rated = tables["Certainty of each comparison (CINeMA)"]
    assert rated["heads"][-1] == "Certainty" and len(rated["rows"]) == 3
    assert all(r[2] == "Some" for r in rated["rows"])  # reporting bias, as said
    assert all(r[-1] in ("High", "Moderate", "Low", "Very low") for r in rated["rows"]) and len(rated["why"]) == 18
    assert "Bayesian network, compared with Placebo" in tables and "Chance of each place (Bayesian)" in tables
    assert any(f[0] == "Certainty (CINeMA)" for f in view["facts"]) and any(f[0] == "Bayesian τ" for f in view["facts"])
    assert {p["id"] for p in view["pictures"]} >= {"network", "forest", "ranks"}
    ElementTree.fromstring(client.get(f"{a}/ranks.svg").text)
    book = openpyxl.load_workbook(io.BytesIO(client.get(f"{a}/model.xlsx").content))
    assert any(n.endswith(", why") for n in book.sheetnames)
    wrong = go(client, base, "network", "OR", [dict(r) | {"bias": "maybe"} for r in NET], {})
    assert wrong.status_code == 400 and "Low, Some concerns or High" in wrong.text
    diff = go(client, base, "network", "DIFF", [{"study": "X", "treatment": "B", "against": "A", "ratio": "1", "low": "0", "high": "2"}, {"study": "Y", "treatment": "C", "against": "A", "ratio": "1", "low": "0", "high": "2"}, {"study": "Z", "treatment": "C", "against": "B", "ratio": "0", "low": "-1", "high": "1"}], {"bayes": "yes"})
    assert diff.status_code == 400 and "scale of the prior" in diff.text
