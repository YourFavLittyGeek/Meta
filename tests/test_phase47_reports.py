"""The Word files a journal asks for: excluded full texts, PRISMA 2020, AMSTAR 2 and the use of AI. And the prediction interval."""

from __future__ import annotations

import io
import math
import re
import zipfile

import pytest
from starlette.testclient import TestClient

from meta_engine.analysis import MetaAnalysisConfig, StudyInput, run_meta_analysis
from meta_engine.analysis.convert import to_mean_sd
from meta_engine.web import checklists
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase9_review_flow import _seed, _study_of


def _text(response) -> str:
    assert response.status_code == 200, response.text
    xml = zipfile.ZipFile(io.BytesIO(response.content)).read("word/document.xml").decode()
    return re.sub(r"<[^>]+>", " ", xml)


@pytest.fixture
def made(tmp_path):
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600")
    yield client, f"/api/projects/{pid}", db, pid, [_study_of(db, pid, r) for r in raw.values()], rev
    db.close()


def _decide(client, b, rev, study, stage, decision, reason=None):
    r = client.post(f"{b}/decisions", json={"study_id": study, "stage": stage, "decision": decision, "reviewer_id": rev, "reason": reason})
    assert r.status_code == 200, r.text


def test_excluded_full_texts_with_reasons(made) -> None:
    client, b, db, pid, ids, rev = made
    assert client.get(f"{b}/excluded-studies.docx").status_code == 404
    code = client.get(b).json()["criteria"]["exclusion"][0]
    _decide(client, b, rev, ids[0], "abstract", "include")
    assert client.post(f"{b}/pdfs?study_id={ids[0]}", content=_build_text_pdf_bytes([["A paper."]]), headers={"Content-Type": "application/pdf"}).status_code == 200
    _decide(client, b, rev, ids[0], "fulltext", "exclude", code["code"])
    text = _text(client.get(f"{b}/excluded-studies.docx"))
    title = next(s.title for s in db.list_canonical_studies(pid) if s.study_id == ids[0])
    assert title in text and code["text"] in text and "have no reason" not in text
    assert "excluded-studies.docx" in [f["path"] for f in client.get(f"{b}/files").json()]
    assert client.get(f"{b}/files.zip").status_code == 200
    row = next(r for r in client.get(f"{b}/amstar").json()["rows"] if r["id"] == "7")
    assert row["answer"] == "yes"


def test_prisma_has_every_item_once(made) -> None:
    client, b, *_ = made
    numbers = [i[2] for i in checklists.PRISMA]
    assert len(numbers) == len(set(numbers)) == 42 and [int(re.match(r"\d+", n)[0]) for n in numbers] == sorted(int(re.match(r"\d+", n)[0]) for n in numbers)
    assert {int(re.match(r"\d+", n)[0]) for n in numbers} == set(range(1, 28))
    text = _text(client.get(f"{b}/prisma-checklist.docx"))
    assert "Not yet" in text and "CC BY 4.0" in text and "Page" in text


def test_amstar_rating_and_own_answers(made) -> None:
    client, b, *_ = made
    now = client.get(f"{b}/amstar").json()
    assert [r["id"] for r in now["rows"]] == [str(n) for n in range(1, 17)] and {r["id"] for r in now["rows"] if r["critical"]} == {"2", "4", "7", "9", "11", "13", "15"}
    assert next(r for r in now["rows"] if r["id"] == "11")["answer"] == "na" and now["open"] > 0
    for r in now["rows"]:
        now = client.post(f"{b}/amstar", json={"id": r["id"], "answer": "yes"}).json()
    assert (now["rating"], now["open"]) == ("High", 0)
    for change, rating in ({"5": "no"}, "High"), ({"6": "no"}, "Moderate"), ({"4": "partial"}, "Moderate"), ({"13": "no"}, "Low"), ({"9": "no"}, "Critically low"):
        for k, v in change.items():
            now = client.post(f"{b}/amstar", json={"id": k, "answer": v}).json()
        assert now["rating"] == rating, change
    assert client.post(f"{b}/amstar", json={"id": "5", "answer": "partial"}).status_code == 400
    back = client.post(f"{b}/amstar", json={"id": "11", "answer": ""}).json()
    assert next(r for r in back["rows"] if r["id"] == "11")["own"] is None
    assert "Critically low" in _text(client.get(f"{b}/amstar-2.docx"))


def test_the_use_of_ai_comes_from_the_log(made) -> None:
    client, b, db, pid, *_ = made
    assert "No AI was used in the software" in _text(client.get(f"{b}/use-of-ai.docx"))
    by = {"model": "some-model:7b", "model_version": "abcdef1234567890", "app": "1.14.0", "prompts": [{"name": "extraction", "version": "2", "sha256": "f" * 64}]}
    db.append_audit_event(project_id=pid, entity_type="ai_run", entity_id="r1", action="extraction", payload=by)
    text = _text(client.get(f"{b}/use-of-ai.docx"))
    assert "some-model:7b" in text and "to suggest values from the papers" in text and "extraction 2 (ffffffffffff)" in text


# metafor 4.4: predict(rma(yi, vi, test = "knha")), and rma(yi, vi) with b +- qt(.975, k - 1) * sqrt(tau2 + se^2), as Cochrane does it
@pytest.mark.parametrize(("method", "want"), [("normal", (-0.53035917, 1.02110689)), ("hksj", (-0.53335759, 1.02410531))])
def test_prediction_interval_has_k_minus_1_degrees_of_freedom(method, want) -> None:
    y, v = [0.10, 0.35, -0.20, 0.60, 0.42], [0.02, 0.04, 0.03, 0.05, 0.01]
    studies = [StudyInput(study_id=str(i), label=str(i), human_verified=True, log_hr=a, se_log_hr=math.sqrt(b)) for i, (a, b) in enumerate(zip(y, v))]
    pooled = run_meta_analysis(studies, MetaAnalysisConfig(outcome_type="time_to_event", effect_measure="HR", ci_method=method)).pooled_random
    assert [math.log(pooled.display_pi_lower), math.log(pooled.display_pi_upper)] == pytest.approx(want, abs=1e-5)


def test_further_conversions() -> None:
    # Cochrane Handbook 6.5.2.3: 4.69 with t rounded to 2.78
    assert to_mean_sd("p", {"mean": 3.8, "other_mean": 0, "p": 0.008, "other_n": 22}, 25).sd == pytest.approx(4.69, abs=0.01)
    # 6.5.2.8, and 6.5.2.10 against the SD of the people themselves
    assert to_mean_sd("change", {"mean_before": 10, "sd_before": 4, "mean_after": 7, "sd_after": 3, "r": 0.5}, 20).sd == pytest.approx(math.sqrt(13))
    a, c = [1.0, 2, 4, 9], [3.0, 3, 8]
    mean = lambda x: sum(x) / len(x)  # noqa: E731
    sd = lambda x: math.sqrt(sum((i - mean(x)) ** 2 for i in x) / (len(x) - 1))  # noqa: E731
    both = to_mean_sd("join", {"n1": 4, "mean1": mean(a), "sd1": sd(a), "n2": 3, "mean2": mean(c), "sd2": sd(c)}, 7)
    assert (both.mean, both.sd) == pytest.approx((mean(a + c), sd(a + c)))
    for kind, x, n in (("p", {"mean": 1, "other_mean": 1, "p": 0.5, "other_n": 5}, 5), ("p", {"mean": 1, "other_mean": 2, "p": 0, "other_n": 5}, 5), ("change", {"mean_before": 1, "sd_before": 1, "mean_after": 1, "sd_after": 1, "r": 1}, 5),
                       ("join", {"n1": 4, "mean1": 1, "sd1": 1, "n2": 3, "mean2": 1, "sd2": 1}, 8), ("join", {"n1": 4.5, "mean1": 1, "sd1": 1, "n2": 3.5, "mean2": 1, "sd2": 1}, 8)):
        with pytest.raises(ValueError):
            to_mean_sd(kind, x, n)
