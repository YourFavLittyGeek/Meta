"""Correlations, further plots, the looks of a forest plot and the formats of pictures. Compared with metafor on 90 random sets."""

from __future__ import annotations

import io
import json
import math
from pathlib import Path
from xml.etree import ElementTree

import pypdfium2
import pytest
from PIL import Image

from meta_engine.ai import abilities
from meta_engine.analysis.engine import run_meta_analysis
from meta_engine.analysis.forest_table import STYLES, _ticks, render_forest_table_svg
from meta_engine.analysis.models import CIMethod, EffectMeasure, Estimator, MetaAnalysisConfig, OutcomeType, StudyInput
from meta_engine.analysis.more_plots import baujat_points, labbe_curve, radial_points, render_baujat_svg, render_filled_funnel_svg, render_labbe_svg, render_radial_svg
from meta_engine.analysis.plots import render_forest_plot_svg
from meta_engine.core.config import get_settings
from meta_engine.web import preferences
from tests.test_phase16_appraisal import web  # noqa: F401
from tests.test_phase30_files import HEAD
from tests.test_phase39_web import on  # noqa: F401

REF = json.loads((Path(__file__).parent / "reference" / "correlation_plots.json").read_text())


def run(kind: OutcomeType, measure: str, studies: list[StudyInput], method: str = "REML", test: str = "z", name: str = "X"):
    return run_meta_analysis(studies, MetaAnalysisConfig(
        outcome_name=name, outcome_type=kind, effect_measure=EffectMeasure(measure), estimator=Estimator(method), ci_method=CIMethod.HKSJ if test == "knha" else CIMethod.NORMAL,
    ))


def correlations(s) -> list[StudyInput]:
    return [StudyInput(study_id=str(i), label=f"S{i}", human_verified=True, r=r, n=n) for i, (r, n) in enumerate(zip(s["r"], s["n"]))]


def binary(s, groups=()) -> list[StudyInput]:
    return [
        StudyInput(study_id=str(i), label=f"S{i}", human_verified=True, events_treat=a, total_treat=n, events_ctrl=c, total_ctrl=m, subgroup=groups[i % len(groups)] if groups else None)
        for i, (a, n, c, m) in enumerate(zip(s["e1"], s["n1"], s["e2"], s["n2"]))
    ]


@pytest.mark.parametrize("part", range(3))
def test_correlations_and_points_equal_metafor(part) -> None:
    for s in REF[part::15]:  # all 90 were compared when this was written
        r = run(OutcomeType.CORRELATION, "ZCOR", correlations(s), s["method"], s["test"])
        p = r.pooled_fixed if s["method"] == "FE" else r.pooled_random
        assert [p.display_estimate, p.display_ci_lower, p.display_ci_upper] == pytest.approx(s["est"], abs=1e-5)
        assert p.p_value == pytest.approx(s["p"], rel=1e-3, abs=1e-6)
        assert s["method"] == "FE" or p.heterogeneity.tau2 == pytest.approx(s["tau2"], abs=1e-5)
        if fill := s.get("fill"):
            assert (r.publication_bias.trim_and_fill_k0, r.publication_bias.trim_and_fill_adjusted_display) == (fill["k0"], pytest.approx(fill["est"], abs=1e-5))
            if fill["k0"]:
                svg = render_filled_funnel_svg(r)
                assert svg.count("Added by trim-and-fill") == fill["k0"] and svg.count("<circle") == len(fill["y"])
        o = run(OutcomeType.BINARY, s["measure"], binary(s), s["method"], s["test"])
        for result, x, y, gx, gy in ((r, "bx", "by", "gx", "gy"), (o, "obx", "oby", "ogx", "ogy")):
            points = baujat_points(result)
            assert [q[1] for q in points] == pytest.approx(s[x], rel=1e-3, abs=1e-4) and [q[2] for q in points] == pytest.approx(s[y], rel=2e-3, abs=1e-4)
            points = radial_points(result)
            assert [q[1] for q in points] == pytest.approx(s[gx], rel=1e-4) and [q[2] for q in points] == pytest.approx(s[gy], rel=1e-4, abs=1e-5)


def test_labbe_curve() -> None:
    assert labbe_curve(EffectMeasure.OR, math.log(2), 0.5) == pytest.approx(2 / 3) and labbe_curve(EffectMeasure.OR, 1, 1) == 1
    assert labbe_curve(EffectMeasure.RR, math.log(0.5), 0.4) == pytest.approx(0.2) and labbe_curve(EffectMeasure.RD, -0.1, 0.4) == pytest.approx(0.3)


def test_what_a_correlation_cannot_use() -> None:
    few = [StudyInput(study_id="a", label="A", human_verified=True, r=0.4, n=3), *correlations(REF[0])]
    r = run(OutcomeType.CORRELATION, "ZCOR", few)
    assert [e.label for e in r.excluded_studies] == ["A"] and any("no proof" in w for w in r.limitations)
    with pytest.raises(ValueError):
        StudyInput(study_id="a", label="A", r=1.0, n=30)


def _numbers(svg: str) -> None:
    """The picture is sound XML, and everything is inside it."""
    root = ElementTree.fromstring(svg)
    w, h = float(root.get("width")), float(root.get("height"))
    for e in root.iter():
        for k, most in (("x", w), ("cx", w), ("x1", w), ("x2", w), ("y", h), ("cy", h), ("y1", h), ("y2", h)):
            if e.get(k):
                assert -1 <= float(e.get(k)) <= most + 1, (e.tag, k, e.get(k), most)
    assert "nan" not in svg and "inf" not in svg.lower().replace("influence", "")


def test_every_look_of_a_forest_plot_draws_every_measure() -> None:
    s = REF[0]
    k = range(6)
    means = [StudyInput(study_id=str(i), label=f"A very long name of a study that has far too many letters {i}", human_verified=True, mean_treat=5.25 + i, sd_treat=2, n_treat=40, mean_ctrl=6, sd_ctrl=2.5, n_ctrl=41, mean=5 + i, sd=2, n=40, events=3 + i, total=60, time=900 + i, hr=0.5 + i / 9, ci_lower_hr=0.3 + i / 9, ci_upper_hr=1.0 + i / 5, events_treat=3 + i, time_treat=900, events_ctrl=5, time_ctrl=950.5) for i in k]
    results = [run(OutcomeType.BINARY, m, binary(s, ("Young", "Old <65>", "")), method) for m in ("OR", "RR", "RD") for method in ("REML", "FE")]
    results += [run(OutcomeType(t), m, means, "GLMM" if m == "PLOGIT" else "REML") for t, m in (
        ("continuous", "MD"), ("continuous", "HEDGES_G"), ("single_mean", "MEAN"), ("proportion", "PLOGIT"), ("proportion", "PFT"), ("time_to_event", "HR"), ("rate", "IR"), ("rate_ratio", "IRR"))]
    results.append(run(OutcomeType.CORRELATION, "ZCOR", correlations(s)))
    results.append(run(OutcomeType.CORRELATION, "ZCOR", correlations(s)[:1]))
    for r in results:
        _numbers(render_forest_plot_svg(r))
        for style in STYLES:
            if style != "dalil":
                svg = render_forest_table_svg(r, style)
                _numbers(svg)
                assert all(f">{x.label}<" in svg or "very long" in x.label for x in r.included_studies) and "Weight" in svg
    svg = render_forest_table_svg(results[0], "cochrane")
    assert "Old &lt;65&gt;" in svg and svg.count("Subtotal (95% CI)") == 2 and "Test for subgroup differences: Chi²" in svg and "IV, Random, 95% CI" in svg
    assert f">{sum(s['n1']):,}<" in svg and "No subgroup given" in svg
    assert "P &lt; .001" in render_forest_table_svg(results[-2], "jama") and "(95% CI)" in render_forest_table_svg(results[-2], "jama")


def test_the_forest_plot_shows_the_model_of_the_analysis() -> None:
    s = REF[0]
    r = run(OutcomeType.BINARY, "OR", binary(s), "FE")
    for draw in (render_forest_plot_svg, lambda x: render_forest_table_svg(x, "cochrane")):
        assert f"{r.pooled_fixed.display_estimate:.2f} [{r.pooled_fixed.display_ci_lower:.2f}, {r.pooled_fixed.display_ci_upper:.2f}]" in draw(r)


def test_ticks() -> None:
    assert _ticks(0.09, 11, True) == pytest.approx([0.1, 0.2, 0.5, 1, 2, 5, 10]) and _ticks(0.01, 100, True) == pytest.approx([0.01, 0.1, 1, 10, 100])
    assert _ticks(-0.31, 0.42, False) == pytest.approx([-0.2, 0, 0.2, 0.4])


@pytest.mark.parametrize("draw", [render_baujat_svg, render_radial_svg, render_labbe_svg])
def test_more_plots_are_sound(draw) -> None:
    for s in REF[:20]:
        svg = draw(run(OutcomeType.BINARY, "OR", binary(s), name="A & B"))
        ElementTree.fromstring(svg)
        assert svg.count("<circle") == len(s["e1"]) and "A &amp; B" in svg


ROWS = [{"label": f"S{i}", "r": str(r), "n": str(n)} for i, (r, n) in enumerate(((0.3, 60), (0.45, 90), (-0.1, 40), (0.5, 120), (0.2, 75)))]


def test_in_the_app(web, on, monkeypatch, tmp_path) -> None:  # noqa: F811
    monkeypatch.setattr(preferences, "ENV_FILE", tmp_path / ".env")
    monkeypatch.chdir(tmp_path)  # where the settings are read from
    client, base, *_ = web
    assert "correlation" in {t["id"] for t in client.get(f"{base}/analysis").json()["types"]}
    made = client.post(f"{base}/analysis", json={"outcome": "Sleep and mood", "type": "correlation", "measure": "ZCOR", "rows": ROWS, "checked": True})
    assert made.status_code == 200, made.text
    a = f"{base}/analysis/{made.json()['id']}"
    view = client.get(a).json()
    assert view["main"].startswith("0.") and view["style"] == "cochrane" and [s["id"] for s in view["styles"]] == list(STYLES)
    assert 'measure = "ZCOR"' in client.get(f"{a}/analysis.R").text
    assert [p["id"] for p in client.get(f"{a}/further").json()["plots"]] == ["baujat", "galbraith"]
    assert client.get(f"{a}/baujat.svg").status_code == 200 and client.get(f"{a}/labbe.svg").status_code == 400
    assert {"baujat-sleep-and-mood.svg", "galbraith-sleep-and-mood.svg"} <= {f["file"] for f in client.get(f"{base}/files").json()}
    assert "correlation of 0" in client.get(f"{base}/draft").text and client.get(f"{a}/analysis.xlsx").status_code == 200
    for style, mark in (("cochrane", "Study or Subgroup"), ("jama", "Source")):
        assert client.post("/api/settings", json={"forest_style": style}).status_code == 200
        assert f">{mark}<" in client.get(f"{a}/forest.svg").text and client.get(a).json()["style"] == style
    assert client.post("/api/settings", json={"forest_style": "other"}).status_code == 400


def test_off_at_first(web) -> None:  # noqa: F811
    client, base, *_ = web
    assert "correlation" not in {t["id"] for t in client.get(f"{base}/analysis").json()["types"]}
    r = client.post(f"{base}/analysis", json={"outcome": "X", "type": "correlation", "measure": "ZCOR", "rows": ROWS, "checked": True})
    assert r.status_code == 400 and "Settings" in r.json()["error"]


def test_pdf_and_tiff(web) -> None:  # noqa: F811
    client, *_ = web
    image = Image.new("RGBA", (1000, 500), (255, 0, 0, 255))
    image.paste((0, 0, 255, 255), (0, 0, 500, 500))
    image.save(kept := io.BytesIO(), "PNG")
    key = client.post("/api/pictures", content=kept.getvalue(), headers=HEAD).json()["id"]
    tiff = client.get(f"/api/pictures/{key}/My plot.tiff")
    opened = Image.open(io.BytesIO(tiff.content))
    assert opened.format == "TIFF" and opened.size == (1000, 500) and opened.info["dpi"] == (500, 500) and opened.getpixel((100, 100)) == (0, 0, 255) and tiff.headers["content-type"] == "image/tiff"
    pdf = client.get(f"/api/pictures/{key}/My plot.pdf")
    page = pypdfium2.PdfDocument(pdf.content)[0]
    assert page.get_size() == pytest.approx((144, 72), abs=0.01) and pdf.headers["content-type"] == "application/pdf"
    drawn = page.render(scale=2).to_pil()
    assert drawn.getpixel((40, 70)) == (0, 0, 255) and drawn.getpixel((250, 70)) == (255, 0, 0)
    assert client.get(f"/api/pictures/{key}/My plot.exe").status_code == 404


def test_what_dalil_says_about_them(on) -> None:  # noqa: F811
    assert "pooled correlations" in abilities.facts("Can you pool correlations?") and "Baujat" in abilities.facts("make a Baujat plot")
    assert get_settings().method_plots_enabled
