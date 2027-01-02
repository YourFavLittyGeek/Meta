"""Printed numbers that do not fit, pictures at journal size, and the visual summary. All texts and numbers are invented."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET

import pytest
from PIL import Image

from meta_engine.core.db import Database
from meta_engine.pipeline.number_checks import about_quote, check_printed_numbers
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.web import example, visual_summary
from tests.test_phase48_figures_registers_updates import project  # noqa: F401


def _doc(text: str = "", table: str = "") -> ParsedDocument:
    return ParsedDocument(source_path="x", parser_name="t", total_pages=1, pages=[ParsedPage(page_number=1, markdown=text, tables=[table] if table else [])])


@pytest.mark.parametrize(("text", "said"), [
    ("Relief came in 12 of 100 patients (21%).", "12 of 100 is 12.0%, but the paper says 21%"),
    ("Relief came in 12 (21%) of 100.", "12 of 100 is 12.0%"), ("In 21% (12/100) it came back.", "12 of 100 is 12.0%"), ("1,200 of 2,400 adults (40.0%)", "is 50.0%"),
    ("OR 2.50 (95% CI 1.10 to 2.05)", "lies outside its own interval"),
    ("odds ratio 1.50 (95% CI 1.10 to 2.05; p = 0.30)", "gives p about 0.011, but the paper says p = 0.30"),
    ("HR 0.90, 95% CI 0.70–1.16, p < 0.001", "but the paper says p < 0.001"),
    ("t(28) = 1.20, p = .01", "gives p about 0.24"), ("F(2, 57) = 1.10, p = 0.02", "F(2, 57) = 1.10"), ("χ2(1, N = 90) = 0.50, p = 0.03", "chi-square(1)"), ("z = 0.80, p = 0.01", "z = 0.80"),
])
def test_numbers_that_do_not_fit_are_told(text, said) -> None:
    found = check_printed_numbers(_doc(text))
    assert len(found) == 1 and said in found[0]["text"] and found[0]["page"] == 1


@pytest.mark.parametrize("text", [
    "12 of 100 patients (12%)", "1 of 3 (33%)", "2 of 3 (66%)", "2 of 3 (67%)", "12/100 (95% CI 7 to 20)", "20/200 vision", "5 of 2019 (3%)", "120 of 100 (20%)", "about 12.5 of 100 (40%)",
    "odds ratio 1.50 (95% CI 1.10 to 2.05; p = 0.01)", "OR 1.5 (95% CI 1.1 to 2.1, p < 0.05)", "RR 0.80 (95% CI 0.60 to 1.07), p = 0.13", "OR 1.50 (90% CI 1.10 to 2.05; p = 0.30)",
    "t(28) = 2.10, p = .045", "t(28) = 2.10, p = .02", "t(27) = 2.05, p = .052", "F(1, 28) = 4.41, p = 0.045", "χ2(1) = 3.84, p = 0.05", "z = 1.96, p = 0.05", "t(28) = 5.10, p < .001",
])
def test_rounding_one_sided_tests_and_unclear_text_raise_no_doubt(text) -> None:
    assert check_printed_numbers(_doc(text)) == []


def test_a_table_cell_with_too_small_a_percentage_is_told() -> None:
    head, right = "| Drug (n = 50) | Placebo (n = 40)", "\nWomen | 20 (40) | 22 (55)\nSmoker | 10 (20) | 8 (20)\nDiabetes | 5 (10) | 4 (10)"
    assert check_printed_numbers(_doc(table=head + right)) == []
    odd = check_printed_numbers(_doc(table=f"{head}{right}\nAsthma | 15 (20) | 6 (15)"))
    assert [x["text"] for x in odd] == ["Asthma: 15 of 50 is 30.0%, but the table says 20%."]
    # Missing people make a percentage larger, and a mean with its SD is no count
    assert check_printed_numbers(_doc(table=f"{head}{right}\nAsthma | 15 (33) | 6 (15)\nAge | 45 (70) | 30 (60)")) == []


def test_a_value_from_such_a_passage_is_told() -> None:
    found = check_printed_numbers(_doc("Relief came in 12 of 100 patients (21%)."))
    assert about_quote(found, "Relief came in 12 of 100 patients (21%).", 1) and not about_quote(found, "Relief came in 12 of 100 patients (21%).", 2) and not about_quote(found, "Something else here.", 1) and not about_quote(found, None, 1)


def test_a_picture_is_saved_at_its_width_in_print(project) -> None:  # noqa: F811
    client, *_ = project
    raw = io.BytesIO()
    Image.new("RGB", (2102, 1000), "white").save(raw, "PNG")
    key = client.post("/api/pictures", content=raw.getvalue(), headers={"Content-Type": "image/png"}).json()["id"]
    for ending in ("png", "tiff", "jpg"):
        made = Image.open(io.BytesIO(client.get(f"/api/pictures/{key}/x.{ending}?mm=89").content))
        assert made.size == (2102, 1000) and abs(float(made.info["dpi"][0]) - 600) < 1.5
    assert b"/MediaBox [0 0 252.283 " in client.get(f"/api/pictures/{key}/x.pdf?mm=89").content  # 89 mm in points
    assert client.get(f"/api/pictures/{key}/x.png").content == raw.getvalue()
    assert client.get(f"/api/pictures/{key}/x.png?mm=9999").status_code == 400


def test_the_visual_summary_has_the_saved_numbers(tmp_path, monkeypatch) -> None:
    from meta_engine.analysis.engine import list_analysis_history

    with Database(tmp_path / "e.db") as db:
        example.build(db)
        done = 0
        for p in db.list_projects():
            if not (results := list_analysis_history(db, p.project_id)):
                with pytest.raises(visual_summary.NotFound):
                    visual_summary.render(db, p.project_id)
                continue
            done += 1
            svg = visual_summary.render(db, p.project_id)
            words, r = " ".join(t.text or "" for t in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text")), results[0]
            assert f"{r.pooled_random.display_ci_lower:.2f} to {r.pooled_random.display_ci_upper:.2f}" in words and f"{r.k_included} studies" in words and "certainty" in words and "OUT OF DATE" not in words
        assert done
        pid = next(p.project_id for p in db.list_projects() if list_analysis_history(db, p.project_id))
        monkeypatch.setattr(visual_summary.dependencies, "outdated", lambda db, pid, history: {r.analysis_id: ["x"] for r in history})
        assert "OUT OF DATE" in visual_summary.render(db, pid)
