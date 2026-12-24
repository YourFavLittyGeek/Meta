"""Work that no longer fits after a change is marked, disagreements end in the app, and numbers that cannot be right are not pooled."""

from __future__ import annotations

import io
import math
import zipfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.engine import run_meta_analysis
from meta_engine.analysis.models import (
    CIMethod,
    EffectMeasure,
    MetaAnalysisConfig,
    OutcomeType,
    StudyInput,
)
from meta_engine.core.models import (
    CanonicalStudy,
    ExtractionField,
    ExtractionValueVersion,
    FieldDataType,
)
from meta_engine.pipeline.checks import check_numbers
from meta_engine.pipeline.fulltext import add_study_pdf, decide
from meta_engine.pipeline.screener import ScreeningResultItem, settle_proposal
from meta_engine.web.server import create_app
from tests.test_phase11_fulltext_dataset import FULL, INC, _pdf, _screened, _verify


@pytest.fixture
def web(tmp_path: Path):
    db, pid, s, rev = _screened(tmp_path / "t.db")
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1")
    base = f"/api/projects/{pid}"
    create_outcome_fields(db, pid, "HTN", OutcomeType.PROPORTION)
    reports = {}
    for key, events in (("a", 12), ("b", 30)):
        reports[key] = add_study_pdf(db, pid, s[key], _pdf(events))
        decide(db, pid, rev, FULL, INC, s[key])
        _verify(db, pid, rev, reports[key], "HTN", {"Events": events, "Total": 100})
    yield client, base, db, pid, s, rev, reports
    db.close()


def _run(client, base, **extra) -> str:
    answer = client.post(f"{base}/analysis", json={"outcome": "HTN", "type": "proportion", "measure": "PLOGIT", "model": "random"} | extra)
    assert answer.status_code == 200, answer.text
    return answer.json()["id"]


def _why(client, base, run: str) -> str:
    return " ".join(client.get(f"{base}/analysis/{run}").json()["outdated"])


def _again(client, base) -> dict[str, str]:
    return {s["name"]: s["again"] for s in client.get(base).json()["stages"] if s["again"]}


def _protocol(client, base, **change) -> None:
    old = client.get(f"{base}/protocol").json()
    body = old | {"note": "changed"} | change
    answer = client.post(f"{base}/protocol", json=body)
    assert answer.status_code == 200, answer.text


def test_a_changed_value_marks_everything_made_from_it(web) -> None:
    client, base, db, pid, _, rev, reports = web
    run = _run(client, base)
    assert not _why(client, base, run) and "Analysis" not in _again(client, base)
    _verify(db, pid, rev, reports["a"], "HTN", {"Events": 12})  # the same number, confirmed again
    assert not _why(client, base, run)

    # The page of the paper still says 12, and the reviewer read it again as 21
    fields = {f.name: f.field_id for f in db.list_extraction_fields(pid)}
    db.append_extraction_value_version(
        project_id=pid, field_id=fields["HTN: Events"], report_id=reports["a"].report_id, raw_value="21", normalized_value="21",
        source_quote="x", page_number=2, is_human_verified=True, verified_by_reviewer_id=rev,
    )
    assert "numbers of 1 study changed" in _why(client, base, run)
    assert "out of date" in _again(client, base)["Analysis"]
    assert client.get(f"{base}/analysis").json()["history"][0]["outdated"] is True
    check = client.get(f"{base}/final-check").json()
    assert any(i["must"] and "out of date" in i["text"] for g in check["groups"] for i in g["items"])
    pictures = [f for f in client.get(f"{base}/files").json() if f["path"].startswith("analysis/")]
    assert pictures and all(f["old"] and f["about"].startswith("Out of date. ") for f in pictures)
    with zipfile.ZipFile(io.BytesIO(client.get(f"{base}/files.zip").content)) as z:
        assert not any("forest" in n and not n.startswith("Out of date or earlier/") for n in z.namelist())
    assert "The data changed" in client.get(f"{base}/today").text

    new = _run(client, base)
    assert not _why(client, base, new) and _why(client, base, run) and "Analysis" not in _again(client, base)


def test_a_study_that_comes_or_goes_marks_the_result(web) -> None:
    client, base, _, _, s, rev, _ = web
    run = _run(client, base)
    body = {"study_id": s["b"], "stage": "fulltext", "decision": "exclude", "reason": "E1", "note": "", "reviewer_id": rev}
    answer = client.post(f"{base}/decisions", json=body)
    assert answer.status_code == 200, answer.text
    assert "1 study is no longer included" in _why(client, base, run)
    alone = _run(client, base)
    client.post(f"{base}/decisions", json=body | {"decision": "include", "reason": None})
    assert "1 study was added" in _why(client, base, alone) and not _why(client, base, run)


def test_risk_of_bias_marks_the_result(web) -> None:
    client, base, _, _, s, rev, _ = web
    run = _run(client, base)
    body = {"id": s["a"], "tool": "rob2", "answers": ["low"] * 5, "overall": "low", "note": "", "reviewer_id": rev}
    assert client.post(f"{base}/risk-of-bias", json=body).status_code == 200
    assert "risk of bias of 1 study" in _why(client, base, run)


def test_typed_numbers_never_go_out_of_date(web) -> None:
    client, base, db, pid, _, rev, reports = web
    rows = [{"label": n, "events": e, "total": "100"} for n, e in (("A", "12"), ("B", "30"))]
    run = _run(client, base, rows=rows, checked=True)
    _verify(db, pid, rev, reports["a"], "HTN", {"Events": 12})
    assert not _why(client, base, run)


def test_a_new_protocol_marks_earlier_work_until_someone_looks(web) -> None:
    client, base, _, _, _, rev, _ = web
    run = _run(client, base)
    old = client.get(f"{base}/protocol").json()
    _protocol(client, base, title="Only another name")
    assert not _again(client, base)
    _protocol(client, base, elements=old["elements"] | {"population": "Children under 5", "outcome": "Stroke"})
    again = _again(client, base)
    assert {"Screening", "Full text", "Extraction"} <= set(again) and "The question and the outcome" in again["Screening"]
    assert "outcome in the protocol changed" in _why(client, base, run)

    data = client.get(f"{base}/final-check").json()
    version = data["fits"]["version"]
    assert client.post(f"{base}/still-fits", json={"version": version - 1, "reviewer_id": rev}).status_code == 400
    assert client.post(f"{base}/still-fits", json={"version": version, "reviewer_id": ""}).status_code == 400
    assert client.post(f"{base}/still-fits", json={"version": version, "reviewer_id": rev}).status_code == 200
    assert not _again(client, base) and not _why(client, base, run)
    assert client.get(f"{base}/final-check").json()["fits"] is None

    _protocol(client, base, exclusion=[*old["exclusion"], {"text": "Animal studies"}])
    again = _again(client, base)
    assert set(again) == {"Screening", "Full text"} and "reasons to include or exclude" in again["Screening"].lower()


def test_two_reviewers_settle_a_disagreement(web) -> None:
    client, base, _, _, s, _, _ = web
    other = client.post(f"{base}/reviewers", json={"name": "Second"}).json()["id"]
    for stage, listing in (("abstract", "screening"), ("fulltext", "fulltext")):
        body = {"study_id": s["a"], "stage": stage, "reason": "E1", "note": "Not adults", "reviewer_id": other}
        assert client.post(f"{base}/decisions", json=body | {"decision": "exclude", "settle": True}).status_code == 400  # they agree
        body = body | {"settle": False}
        split = client.post(f"{base}/decisions", json=body | {"decision": "exclude"}).json()
        assert split["decision"] == "conflict" and {(o["reviewer"], o["decision"]) for o in split["opinions"]} >= {("Second", "exclude")}
        assert len(split["opinions"]) == 2 and split["opinions"][1]["note"] == "Not adults"
        row = next(r for r in client.get(f"{base}/{listing}").json() if r["id"] == s["a"])
        assert row["decision"] == "conflict"  # it stays on the list
        assert any(i["must"] and "disagree" in i["text"].lower() for g in client.get(f"{base}/final-check").json()["groups"] for i in g["items"])
        assert client.post(f"{base}/decisions", json=body | {"decision": "uncertain", "settle": True}).status_code == 400
        done = client.post(f"{base}/decisions", json=body | {"decision": "include", "reason": None, "settle": True}).json()
        assert "error" not in done, done
        assert done["decision"] == "include" and done["final"] and len(done["opinions"]) == 2
        row = next(r for r in client.get(f"{base}/{listing}").json() if r["id"] == s["a"])
        assert row["decision"] == "include" and row["final"]
    assert client.get(f"{base}/analysis/{_run(client, base)}").json()["outdated"] == []


def _hr(name: str, hr: float, low: float, high: float) -> StudyInput:
    return StudyInput(study_id=name, label=name, human_verified=True, hr=hr, ci_lower_hr=low, ci_upper_hr=high)


def _config(measure: EffectMeasure, kind: OutcomeType, **extra) -> MetaAnalysisConfig:
    return MetaAnalysisConfig(outcome_name="x", outcome_type=kind, effect_measure=measure, ci_method=CIMethod.HKSJ, **extra)


def test_equal_effects_do_not_get_a_width_of_zero() -> None:
    rows = [StudyInput(study_id=f"s{i}", label=f"S{i}", human_verified=True, events_treat=10 * n, total_treat=100 * n, events_ctrl=20 * n, total_ctrl=100 * n) for i, n in enumerate((1, 2, 3))]
    r = run_meta_analysis(rows, _config(EffectMeasure.RR, OutcomeType.BINARY))
    assert r.pooled_random.se > 0 and r.pooled_random.ci_lower < r.pooled_random.estimate < r.pooled_random.ci_upper
    assert r.pooled_random.p_value < 0.01 and r.pooled_random.ci_method == CIMethod.NORMAL
    assert any("same effect" in w for w in r.warnings)


def test_a_hazard_ratio_outside_its_interval_is_not_pooled(web) -> None:
    good = [_hr("A", 0.8, 0.6, 1.0667), _hr("B", 0.7, 0.5, 0.98)]
    r = run_meta_analysis([*good, _hr("C", 0.5, 0.8, 1.2)], _config(EffectMeasure.HR, OutcomeType.TIME_TO_EVENT))
    assert r.k_included == 2 and "outside its interval" in r.excluded_studies[0].reason
    r = run_meta_analysis([*good, _hr("C", 0.85, 0.8, 1.6)], _config(EffectMeasure.HR, OutcomeType.TIME_TO_EVENT))
    assert r.k_included == 3 and any("not centred" in w for w in r.warnings) and sum("not centred" in w for w in r.warnings) == 1
    client, base, *_ = web
    rows = [{"label": n, "hr": h, "ci_lower_hr": lo, "ci_upper_hr": hi} for n, h, lo, hi in (("A", "0.8", "0.6", "1.07"), ("C", "0.5", "0.8", "1.2"))]
    answer = client.post(f"{base}/analysis", json={"outcome": "Death", "type": "time_to_event", "measure": "HR", "model": "random", "rows": rows, "checked": True})
    assert answer.status_code == 400 and "outside its interval" in answer.json()["error"]


def test_a_standard_error_typed_as_sd_is_pointed_out() -> None:
    def rows(last: float) -> list[StudyInput]:
        return [
            StudyInput(study_id=f"s{i}", label=f"S{i}", human_verified=True, mean_treat=10 + i, sd_treat=sd, n_treat=100, mean_ctrl=12, sd_ctrl=5, n_ctrl=100)
            for i, sd in enumerate((5, 5.5, 4.6, last))
        ]

    config = _config(EffectMeasure.MD, OutcomeType.CONTINUOUS)
    warned = [w for w in run_meta_analysis(rows(5 / math.sqrt(100)), config).warnings if "standard error" in w and w.startswith("S")]
    assert len(warned) == 1 and warned[0].startswith("S3: 0.5")
    assert not [w for w in run_meta_analysis(rows(3), config).warnings if w.startswith("S3")]


def _version(field: ExtractionField, quote: str) -> ExtractionValueVersion:
    return ExtractionValueVersion(project_id="p", field_id=field.field_id, version_number=1, raw_value="4.1", normalized_value="4.1", source_quote=quote, page_number=1)


def test_a_median_is_not_taken_for_a_mean() -> None:
    field = ExtractionField(project_id="p", name="Pain: Mean, treatment", description="", data_type=FieldDataType.FLOAT)
    told = {quote: check_numbers([field], {field.field_id: _version(field, quote)}) for quote in ("The median was 4.1 (IQR 2 to 6).", "The mean was 4.1 (SD 2).")}
    assert "median" in str(told["The median was 4.1 (IQR 2 to 6)."]) and not told["The mean was 4.1 (SD 2)."]


def test_a_missing_outcome_alone_does_not_exclude() -> None:
    study = CanonicalStudy(project_id="p", title="Zelotriptan in migraine", abstract="We randomised 320 adults.")
    checks = [{"part": "Intervention", "met": "yes", "finding": "Zelotriptan."}, {"part": "Outcome", "met": "no", "finding": "Not named."}]
    item = ScreeningResultItem(study_id="s", decision="exclude", rule_code="E4", evidence_quote="We randomised 320 adults", rationale="Out.", checks=checks)
    held = settle_proposal(item, study, rule="Does not study zelotriptan", outcome="Pain freedom at 2 hours")
    assert held.decision.value == "uncertain" and "only because of the outcome" in held.rationale
    assert settle_proposal(item, study, rule="Does not report the outcome", outcome="Pain").decision.value == "exclude"
    both = item.model_copy(update={"checks": [item.checks[0].model_copy(update={"met": "no"}), item.checks[1]]})
    assert settle_proposal(both, study, rule="Does not study zelotriptan", outcome="Pain").decision.value == "exclude"


def test_prisma_uses_the_words_of_the_reasons(web) -> None:
    client, base, _, _, s, rev, _ = web
    client.post(f"{base}/decisions", json={"study_id": s["b"], "stage": "fulltext", "decision": "exclude", "reason": "E1", "note": "", "reviewer_id": rev})
    text = next(c["text"] for c in client.get(base).json()["criteria"]["exclusion"] if c["code"] == "E1")
    _protocol(client, base, exclusion=[{"text": "Another reason"}])
    figure = client.get(f"{base}/prisma.svg").text
    assert "E1: n" not in figure and text.split()[0] in figure
