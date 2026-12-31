"""What a result means for 1,000 people: the sums, where the baseline risk comes from, and the table."""

from __future__ import annotations

import io
import zipfile

import openpyxl
import pytest

from meta_engine.analysis.absolute import _risk, absolute, control_risk, in_words
from meta_engine.analysis.appraisal import DOWN
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import EffectMeasure as M
from meta_engine.core.db import Database
from meta_engine.web.summary import absolute_view
from tests.test_phase16_appraisal import _analyse, web  # noqa: F401


@pytest.mark.parametrize(("measure", "effect", "base", "expected"), [
    (M.RR, 0.5, 0.2, 0.1), (M.RR, 1, 0.37, 0.37), (M.OR, 0.73, 0.3, 0.219 / 0.919), (M.OR, 1, 0.37, 0.37), (M.RD, -0.05, 0.2, 0.15), (M.HR, 2, 0.5, 0.75), (M.HR, 1, 0.37, 0.37),
])
def test_the_sums(measure, effect, base, expected) -> None:
    assert _risk(measure, effect, base) == pytest.approx(expected)


def _rate(client, base, aid, me) -> None:
    ratings = {k: {"levels": 0, "reason": ""} for k in DOWN} | {"imprecision": {"levels": -1, "reason": "Few events"}}
    assert client.post(f"{base}/analysis/{aid}/grade", json={"start": "high", "ratings": ratings, "reviewer_id": me}).status_code == 200


def _word(client, base) -> str:
    return zipfile.ZipFile(io.BytesIO(client.get(f"{base}/summary.docx").content)).read("word/document.xml").decode()


def test_the_studies_give_the_baseline(web) -> None:  # noqa: F811
    client, base, pid, path, _, me = web
    aid = _analyse(client, base)
    _rate(client, base, aid, me)
    row = client.get(f"{base}/summary").json()[0]
    with Database(path) as db:
        result = list_analysis_history(db, pid)[0]
    p = result.pooled_random
    words = dict(row["absolute"]["words"])
    assert "through no difference" in words.pop("nnt")  # the interval of the difference crosses 0
    assert words == {
        "without": "205", "with_it": f"{205 * p.display_estimate:.0f} ({205 * p.display_ci_lower:.0f} to {205 * p.display_ci_upper:.0f})",
        "difference": f"{205 * (1 - p.display_estimate):.0f} fewer ({205 * (1 - p.display_ci_lower):.0f} fewer to {205 * (p.display_ci_upper - 1):.0f} more)",
    }
    assert "82 of 400 people. It was 150 to 250 per 1,000" in row["absolute"]["source"]
    sheet = [[c.value for c in r] for r in openpyxl.load_workbook(io.BytesIO(client.get(f"{base}/summary.xlsx").content)).active.iter_rows()]
    assert "205" in sheet[1] and "Baseline risk" in sheet[0]
    text = _word(client, base)
    assert "205 [1]" in text and "[2] Imprecision: lowered by 1. Few events" in text and "Moderate [2]" in text
    assert [f["path"] for f in client.get(f"{base}/files").json() if f["path"].startswith("summary")] == ["summary.docx", "summary.xlsx"]
    assert any(n.endswith("summary-of-findings.docx") for n in zipfile.ZipFile(io.BytesIO(client.get(f"{base}/files.zip").content)).namelist())


def test_another_baseline_needs_a_source(web) -> None:  # noqa: F811
    client, base, *_, me = web
    aid = _analyse(client, base)
    _rate(client, base, aid, me)
    url, body = f"{base}/analysis/{aid}/baseline", {"per": "100", "source": "National registry 2020", "reviewer_id": me}
    for change in ({"source": " "}, {"per": "0"}, {"per": "1000"}, {"per": "x"}, {"per": "nan"}, {"reviewer_id": "x"}):
        assert client.post(url, json=body | change).status_code == 400, change
    made = client.post(url, json=body).json()[0]["absolute"]
    assert made["words"]["without"] == "100" and made["source"].startswith("Baseline risk from: National registry 2020.") and made["chosen"]
    assert client.post(url, json={"per": None, "reviewer_id": me}).json()[0]["absolute"]["words"]["without"] == "205"


def test_measures_without_a_risk_and_without_counts(web) -> None:  # noqa: F811
    client, base, *_, me = web
    means = [{"label": f"S{i}", "mean_treat": "5", "sd_treat": "2", "n_treat": "30", "mean_ctrl": str(6 + i / 4), "sd_ctrl": "2", "n_ctrl": "30"} for i in range(3)]
    aid = _analyse(client, base, type="continuous", measure="MD", rows=means)
    _rate(client, base, aid, me)
    assert client.get(f"{base}/summary").json()[0]["absolute"] is None and "Does not apply" in _word(client, base)
    assert client.post(f"{base}/analysis/{aid}/baseline", json={"per": "10", "source": "x", "reviewer_id": me}).status_code == 400


def test_limits(web) -> None:  # noqa: F811
    client, base, pid, path, _, me = web
    rows = [{"label": f"S{i}", "events_treat": str(9 + i), "total_treat": "100", "events_ctrl": "0" if i == 3 else "5", "total_ctrl": "100"} for i in range(4)]
    _rate(client, base, _analyse(client, base, rows=rows), me)
    row = client.get(f"{base}/summary").json()[0]["absolute"]
    assert row["words"]["without"] == "50" and "1 study left out of the analysis does not count here" in row["source"]
    with Database(path) as db:
        result = list_analysis_history(db, pid)[0]
    held = absolute(result, 0.7)
    assert held.stopped and held.with_high == 1 and "held at 0 or 1,000" in absolute_view(result, {"risk": 0.7, "source": "x"})["source"]
    assert in_words(absolute(result, 0.004))["without"] == "4.0"
    for s in result.included_studies:
        s.raw_inputs["events_ctrl"] = 0
    assert control_risk(result).risk == 0
    row = absolute_view(result, None)
    assert row["words"] is None and "Give another baseline risk" in row["source"]
    result.included_studies[0].raw_inputs.pop("events_ctrl")
    assert "has to be typed" in absolute_view(result, None)["source"]
