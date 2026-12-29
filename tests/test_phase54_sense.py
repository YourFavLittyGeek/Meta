"""Numbers that look like a mistake, and settings that do not fit, are named before an analysis runs."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from meta_engine.analysis import sense
from meta_engine.analysis.engine import compute_study_effect
from meta_engine.analysis.models import EffectMeasure, OutcomeType, StudyInput
from meta_engine.core.db import Database
from meta_engine.web import example
from meta_engine.web.server import create_app

MEANS = ("mean_treat", "sd_treat", "n_treat", "mean_ctrl", "sd_ctrl", "n_ctrl")
COUNTS = ("events_treat", "total_treat", "events_ctrl", "total_ctrl")
PRESSURE = [(130, 12, 60, 138, 13, 60), (128, 11, 80, 135, 12, 80), (132, 14, 50, 139, 13, 50)]
DEATHS = [(10, 100, 20, 100), (12, 120, 22, 118), (8, 90, 15, 92)]


def studies(names, rows):
    return [StudyInput(study_id=str(i), label=f"S{i + 1}", human_verified=True, **dict(zip(names, r))) for i, r in enumerate(rows)]


def look(names, rows, measure):
    made = studies(names, rows)
    effects = {s.study_id: (e.estimate, e.se) for s in made if (e := compute_study_effect(s, EffectMeasure(measure))[0])}
    return sense.check(made, effects)


@pytest.mark.parametrize("names, rows, measure, words", [
    (MEANS, [*PRESSURE, (1290, 13, 70, 136, 12, 70)], "MD", "decimal point"),
    (MEANS, [*PRESSURE, (-129, 13, 70, 136, 12, 70)], "MD", "minus sign"),
    (MEANS, [*PRESSURE, (129, 1.5, 70, 136, 1.5, 70)], "MD", "standard error"),
    (MEANS, [*PRESSURE, (4.1, 1.2, 70, 5.0, 1.3, 70)], "MD", "another scale"),
    (MEANS, [*PRESSURE, (136, 12, 70, 129, 13, 70)], "MD", "swapped"),
    (MEANS, [(-7, 0.8, 60, -2, 0.7, 60), (-6, 8, 60, -1, 9, 60)], "MD", "standard deviations apart"),
    (COUNTS, [*DEATHS, (21, 110, 11, 112)], "OR", "swapped"),
    (COUNTS, [*DEATHS, (99, 110, 91, 112)], "OR", "survivors"),
    (COUNTS, [*DEATHS, (10, 1100, 19, 1120)], "OR", "percentage"),
    (COUNTS, [*DEATHS, DEATHS[0]], "OR", "exactly the same numbers"),
])
def test_a_common_mistake_is_named_with_its_study(names, rows, measure, words) -> None:
    found = [f for f in look(names, rows, measure) if f.sure]
    assert any(words in f.text and f"S{1 if 'apart' in words else len(rows)}" in f.study for f in found), found
    assert len(found) == 1  # one mistake, one alarm


@pytest.mark.parametrize("names, rows, measure", [
    (MEANS, [*PRESSURE, (129, 13, 70, 136, 12, 70)], "MD"),
    (MEANS, [(-8, 12, 60, -2, 11, 60), (-6, 10, 80, 1, 12, 80), (-7, 14, 50, -1, 13, 50)], "MD"),  # changes since the start
    (COUNTS, [*DEATHS, (11, 110, 21, 112)], "OR"),
    (COUNTS, [*DEATHS, (16, 110, 14, 112)], "OR"),  # no effect in one study is no mistake
    (COUNTS, [*DEATHS, (0, 40, 2, 41)], "OR"),
])
def test_ordinary_numbers_raise_no_alarm(names, rows, measure) -> None:
    assert look(names, rows, measure) == []


def test_skewed_values_are_a_remark_and_no_alarm() -> None:
    [found] = look(MEANS, [(5, 9, 40, 7, 12, 40), (4, 8, 50, 6, 10, 50)], "MD")
    assert not found.sure and "median" in found.text


def advise(names, rows, kind, measure, model="random", method="FE", interval="hksj", zero="continuity_0.5", i2=0.0):
    return [a.use for a in sense.advise(studies(names, rows), kind, measure, model, method, interval, zero, i2)]


def test_settings_that_do_not_fit_the_data() -> None:
    two, means = OutcomeType.BINARY, OutcomeType.CONTINUOUS
    assert advise(COUNTS, DEATHS, two, "RR") == []
    assert advise(COUNTS, [(60, 100, 75, 100), (55, 100, 70, 100)], two, "OR") == [{"measure": "RR"}]
    assert advise(COUNTS, [(1, 900, 2, 900), (0, 800, 3, 800)], two, "RR") == [{"model": "fixed", "fixed_method": "MH"}]
    assert advise(COUNTS, [(1, 900, 2, 900), (0, 800, 3, 800)], two, "RR", model="fixed", method="MH", i2=60) == []
    assert advise(COUNTS, DEATHS, two, "RR", model="fixed", method="MH", i2=70) == [{"model": "random"}]
    assert advise(COUNTS, DEATHS, two, "RR", interval="normal") == [{"interval": "hksj"}]
    assert advise(COUNTS, [*DEATHS, (0, 40, 2, 41)], two, "RR", zero="exclude") == [{"zero": "continuity_0.5"}]
    assert advise(MEANS, [*PRESSURE, (4.1, 1.2, 70, 5.0, 1.3, 70)], means, "MD") == [{"measure": "HEDGES_G"}]
    assert advise(("events", "total"), [(5, 50), (6, 70)], OutcomeType.PROPORTION, "PFT") == [{"measure": "PLOGIT"}]


def test_before_the_run_and_on_the_result(tmp_path) -> None:
    web = TestClient(create_app(tmp_path / "m.db"), base_url="http://127.0.0.1")
    setup = {"title": "Pressure", "question": "Does it work?", "framework": "pico", "elements": {"population": "adults"}, "inclusion": [{"text": "Trials"}], "exclusion": []}
    pid = web.post("/api/projects", json=setup).json()["id"]
    rows = [{"label": f"S{i + 1}", **{k: str(v) for k, v in zip(MEANS, r)}} for i, r in enumerate([*PRESSURE, (1290, 13, 70, 136, 12, 70)])]
    body = {"outcome": "Pressure", "type": "continuous", "measure": "MD", "model": "random", "ci_method": "normal", "fixed_method": "FE", "zero_events": "continuity_0.5", "checked": True, "rows": rows}
    seen = web.post(f"/api/projects/{pid}/analysis/check", json={**body, "rows": [*rows, {"label": "Half"}]}).json()  # a row that is not finished is no mistake yet
    assert [n["sure"] for n in seen["numbers"]] == [True] and "S4" in seen["numbers"][0]["text"] and "1,290" in seen["numbers"][0]["text"]
    assert {"interval": "hksj"} in [s["use"] for s in seen["settings"]]
    assert web.post(f"/api/projects/{pid}/analysis/check", json={**body, "rows": []}).json() == {"numbers": [], "settings": []}
    assert web.post(f"/api/projects/{pid}/analysis/check", json={**body, "measure": "OR"}).status_code == 400
    aid = web.post(f"/api/projects/{pid}/analysis", json=body).json()["id"]  # it warns, the reviewer decides
    assert any("1,290" in w for w in web.get(f"/api/projects/{pid}/analysis/{aid}").json()["warnings"])


def test_a_table_without_titles_is_refused_instead_of_adding_papers_without_a_name(tmp_path) -> None:
    web = TestClient(create_app(tmp_path / "m.db"), base_url="http://127.0.0.1")
    pid = web.post("/api/projects", json={"title": "T", "question": "Q", "framework": "pico", "elements": {"population": "adults"}, "inclusion": [{"text": "Trials"}], "exclusion": []}).json()["id"]
    head = {"Content-Type": "application/octet-stream"}
    refused = web.post(f"/api/projects/{pid}/import?source=library&name=a.csv", content=b"Study,Events\nSmith 2019,12\n", headers=head)
    assert refused.status_code == 400 and "Title" in refused.json()["error"]
    assert web.get(f"/api/projects/{pid}/search").json()["records"] == 0


def test_the_advice_names_an_extracted_number_before_any_analysis(tmp_path) -> None:
    web = TestClient(create_app(tmp_path / "m.db"), base_url="http://127.0.0.1")
    assert web.post("/api/example", json={"on": True}).status_code == 200
    with Database(example.shown(tmp_path / "m.db")) as db:
        for p in db.list_projects():
            pid = p.project_id
            fields = {f.field_id: f for f in db.list_extraction_fields(pid)}
            hits = [(key, fid, v) for (key, fid), v in db.map_effective_extraction_values(pid).items() if fid in fields and fields[fid].name.endswith(": Total, treatment") and v.is_human_verified]
            if len(hits) > 3:
                break
        ask = lambda: [i for i in web.get(f"/api/projects/{pid}/advice").json()["items"] if "wrong number" in i["text"]]  # noqa: E731
        assert ask() == []
        key, fid, value = hits[0]
        slip = str(int(value.normalized_value) * 100)
        control = next(f for f in fields.values() if f.name == fields[fid].name.replace("treatment", "control"))
        for f in (fid, control.field_id):
            db.append_extraction_value_version(project_id=pid, field_id=f, report_id=value.report_id, raw_value=slip, normalized_value=slip, is_human_verified=True, verified_by_reviewer_id=value.verified_by_reviewer_id, verified_at=value.verified_at)
    [found] = ask()
    assert found["must"] and "percentage" in found["why"]
