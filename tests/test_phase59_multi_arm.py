"""Arms of one trial that are compared with the same group (Cochrane Handbook 23.3.4): combined into one, or the shared group split."""

import math

import pytest

from meta_engine.analysis import MetaAnalysisConfig, run_meta_analysis
from meta_engine.analysis.dataset import DatasetBuild, _multi_arm, combine_means
from meta_engine.analysis.models import OutcomeType, StudyInput


def _two(**arms) -> StudyInput:
    return StudyInput(human_verified=True, **arms)


def _build(rows: list[StudyInput], other: bool = True) -> tuple[DatasetBuild, dict[str, str]]:
    rest = [_two(study_id="b", label="Other 2020", events_treat=8, total_treat=40, events_ctrl=12, total_ctrl=41)] if other else []
    build = DatasetBuild(studies=[*rows, *rest])
    owner = {r.study_id: "trial" for r in rows} | {r.study_id: "b" for r in rest}
    return build, owner


def test_two_groups_as_one_with_the_cochrane_formula() -> None:
    mean, sd, n = combine_means([(10.0, 2.0, 20), (14.0, 3.0, 30)])
    assert n == 50 and mean == pytest.approx(12.4)
    assert sd == pytest.approx(math.sqrt((19 * 4 + 29 * 9 + 20 * 30 / 50 * 16) / 49))  # 3.286


def test_combined_groups_have_the_sd_of_all_their_people() -> None:
    a, b, c = [1.0, 2.0, 4.0, 7.0], [3.0, 5.0, 6.0], [10.0, 2.0, 8.0, 9.0, 4.0]

    def summary(x: list[float]) -> tuple[float, float, int]:
        m = sum(x) / len(x)
        return m, math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1)), len(x)

    assert combine_means([summary(a), summary(b), summary(c)]) == pytest.approx(summary(a + b + c))


def test_events_combined_against_the_shared_control_once() -> None:
    rows = [_two(study_id="r1", label="Trial: low dose", events_treat=10, total_treat=50, events_ctrl=20, total_ctrl=50),
            _two(study_id="r2", label="Trial: high dose", events_treat=15, total_treat=50, events_ctrl=20, total_ctrl=50)]
    build, owner = _build(rows)
    _multi_arm(build, "trial", "combine", "Trial", ["Low dose", "High dose"], owner, OutcomeType.BINARY)
    one = build.studies[0]
    assert len(build.studies) == 2 and (one.events_treat, one.total_treat, one.events_ctrl, one.total_ctrl) == (25, 100, 20, 50)
    assert one.label == "Trial: Low dose + High dose" and "counts once" in build.issues[0] and one.study_id == "r1+r2~combined"
    r = run_meta_analysis(build.studies, MetaAnalysisConfig(outcome_type="binary", effect_measure="RR", estimator="FE"))
    assert sum(s.raw_inputs["total_ctrl"] for s in r.included_studies) == 50 + 41  # the control group is in it once


def test_the_shared_control_split_between_the_comparisons() -> None:
    rows = [_two(study_id="r1", label="Trial: low dose", events_treat=10, total_treat=50, events_ctrl=21, total_ctrl=51),
            _two(study_id="r2", label="Trial: high dose", events_treat=15, total_treat=50, events_ctrl=21, total_ctrl=51)]
    build, owner = _build(rows)
    _multi_arm(build, "trial", "split", "Trial", ["Low dose", "High dose"], owner, OutcomeType.BINARY)
    split = build.studies[:2]
    assert [(s.events_ctrl, s.total_ctrl) for s in split] == [(11, 26), (11, 26)]  # 21/2 and 51/2, halves upward
    assert [s.events_treat for s in split] == [10, 15] and "split into 2 parts" in build.issues[0]


def test_means_combined_and_split() -> None:
    rows = [_two(study_id="r1", label="Trial: A", mean_treat=10.0, sd_treat=2.0, n_treat=20, mean_ctrl=15.0, sd_ctrl=4.0, n_ctrl=30),
            _two(study_id="r2", label="Trial: B", mean_treat=14.0, sd_treat=3.0, n_treat=30, mean_ctrl=15.0, sd_ctrl=4.0, n_ctrl=30)]
    build, owner = _build(rows, other=False)
    _multi_arm(build, "trial", "combine", "Trial", ["A", "B"], owner, OutcomeType.CONTINUOUS)
    one = build.studies[0]
    assert (one.n_treat, one.mean_treat, one.n_ctrl) == (50, pytest.approx(12.4), 30) and one.sd_treat == pytest.approx(3.2857, abs=1e-4)
    build, owner = _build(rows, other=False)
    _multi_arm(build, "trial", "split", "Trial", ["A", "B"], owner, OutcomeType.CONTINUOUS)
    assert [(s.n_ctrl, s.mean_ctrl, s.sd_ctrl) for s in build.studies] == [(15, 15.0, 4.0), (15, 15.0, 4.0)]  # only the size is divided


def test_a_shared_treatment_arm_is_found_too() -> None:
    rows = [_two(study_id="r1", label="Trial: vs placebo", events_treat=10, total_treat=60, events_ctrl=20, total_ctrl=50),
            _two(study_id="r2", label="Trial: vs usual care", events_treat=10, total_treat=60, events_ctrl=18, total_ctrl=55)]
    build, owner = _build(rows)
    _multi_arm(build, "trial", "split", "Trial", ["vs placebo", "vs usual care"], owner, OutcomeType.BINARY)
    assert [(s.events_treat, s.total_treat) for s in build.studies[:2]] == [(5, 30), (5, 30)]


def test_results_that_share_no_group_are_not_guessed() -> None:
    rows = [_two(study_id="r1", label="Trial: A", events_treat=10, total_treat=50, events_ctrl=20, total_ctrl=50),
            _two(study_id="r2", label="Trial: B", events_treat=15, total_treat=40, events_ctrl=18, total_ctrl=45)]
    build, owner = _build(rows)
    _multi_arm(build, "trial", "combine", "Trial", ["A", "B"], owner, OutcomeType.BINARY)
    assert [s.study_id for s in build.studies] == ["b"] and "neither group has the same numbers" in build.issues[0]


def _shared(**extra) -> list[StudyInput]:
    return [_two(study_id="r1", label="Trial: A", events_treat=10, total_treat=50, events_ctrl=1, total_ctrl=3, **extra),
            _two(study_id="r2", label="Trial: B", events_treat=15, total_treat=50, events_ctrl=1, total_ctrl=3)]


def test_a_missing_number_leaves_the_trial_out_with_a_reason() -> None:
    rows = _shared()
    rows[1] = rows[1].model_copy(update={"events_treat": None})
    build, owner = _build(rows)
    _multi_arm(build, "trial", "combine", "Trial", ["A", "B"], owner, OutcomeType.BINARY)
    assert [s.study_id for s in build.studies] == ["b"] and "is missing" in build.issues[0]


def test_a_small_shared_group_is_not_split_into_more_people() -> None:
    rows = [r.model_copy(update={"events_ctrl": 1, "total_ctrl": 1}) for r in _shared()]
    build, owner = _build(rows)
    _multi_arm(build, "trial", "split", "Trial", ["A", "B"], owner, OutcomeType.BINARY)
    assert [s.study_id for s in build.studies] == ["b"] and "too small to split" in build.issues[0]


def test_the_same_result_twice_is_not_added_to_itself() -> None:
    rows = _shared()
    rows[1] = rows[0].model_copy(update={"study_id": "r2"})
    build, owner = _build(rows)
    _multi_arm(build, "trial", "combine", "Trial", ["A", "B"], owner, OutcomeType.BINARY)
    assert [s.study_id for s in build.studies] == ["b"] and "same numbers in both groups" in build.issues[0]


def test_arms_in_different_subgroups_are_pointed_out() -> None:
    build, owner = _build(_shared(subgroup="Asia"))
    _multi_arm(build, "trial", "combine", "Trial", ["A", "B"], owner, OutcomeType.BINARY)
    assert any("differ in subgroup" in i for i in build.issues)
