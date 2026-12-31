"""The R script of an analysis. Where R and its packages are installed, the scripts are run too."""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import zipfile

import pytest

from meta_engine.analysis.accuracy import bivariate
from meta_engine.analysis.engine import run_meta_analysis
from meta_engine.analysis.models import (
    CIMethod,
    EffectMeasure,
    Estimator,
    MetaAnalysisConfig,
    OutcomeType,
    StudyInput,
    ZeroEventMethod,
)
from meta_engine.analysis.r_script import text, write, write_accuracy
from tests.test_phase16_appraisal import web  # noqa: F401
from tests.test_phase39_web import on  # noqa: F401
from tests.test_phase41_accuracy import BODY

T, M, E = OutcomeType, EffectMeasure, Estimator
COUNTS = [(4, 119, 11, 128), (0, 306, 29, 303), (3, 231, 11, 220), (62, 1000, 90, 1000), (33, 500, 47, 510), (18, 150, 10, 149), (8, 251, 12, 260), (5, 90, 9, 88), (29, 740, 45, 720), (17, 170, 65, 172), (6, 77, 9, 80)]


def _run(outcome: OutcomeType, measure: EffectMeasure, rows: list[dict], label: str = "Study", name: str = "Death", **settings):
    studies = [StudyInput(study_id=str(i), label=f"{label} {i}", human_verified=True, subgroup="ab"[i % 2], **r) for i, r in enumerate(rows)]
    return run_meta_analysis(studies, MetaAnalysisConfig(outcome_name=name, outcome_type=outcome, effect_measure=measure, zero_event_method=ZeroEventMethod.CONTINUITY_0_5, **settings))


def _two(**more):
    return _run(T.BINARY, more.pop("measure", M.OR), [dict(events_treat=a, total_treat=n, events_ctrl=c, total_ctrl=m) for a, n, c, m in COUNTS], **more)


CASES = {
    "OR": lambda: _two(ci_method=CIMethod.HKSJ),
    "RR": lambda: _two(measure=M.RR, estimator=E.DL, alpha=0.1),
    "MH": lambda: _two(measure=M.RD, estimator=E.FE, fixed_method=E.MH),
    "Peto": lambda: _two(estimator=E.FE, fixed_method=E.PETO),
    "g": lambda: _run(T.CONTINUOUS, M.HEDGES_G, [dict(mean_treat=10 + i / 3, sd_treat=3.1, n_treat=20 + i, mean_ctrl=11.0, sd_ctrl=2.8, n_ctrl=31) for i in range(5)]),
    "HR": lambda: _run(T.TIME_TO_EVENT, M.HR, [dict(hr=0.8, ci_lower_hr=0.6, ci_upper_hr=1.07), dict(hr=0.7, se_log_hr=0.2), dict(log_hr=-0.1, se_log_hr=0.15)]),
    "GLMM": lambda: _run(T.PROPORTION, M.PLOGIT, [dict(events=a, total=n) for a, n, *_ in COUNTS]),
    "PFT": lambda: _run(T.PROPORTION, M.PFT, [dict(events=a, total=n) for a, n, *_ in COUNTS]),
    "IRR": lambda: _run(T.RATE_RATIO, M.IRR, [dict(events_treat=a, time_treat=n * 1.5, events_ctrl=c, time_ctrl=m * 1.5) for a, n, c, m in COUNTS]),
    "one": lambda: _run(T.PROPORTION, M.PLOGIT, [dict(events=7, total=60)]),
}


def _accuracy() -> str:
    return write_accuracy(bivariate([(f"S{i}", 40 + 3 * i, 9 + i % 4, 8 + i % 5, 90 + 2 * i) for i in range(12)]), "Test", "2026-01-01")


def test_names_cannot_become_code() -> None:
    assert text('a"b\\c\nd') == '"a\\"b\\\\c d"' and text("Ünal 😀") == '"\\u00dcnal \\U0001f600"'
    script = write(_two(label='x"); system("rm"); c("', name="Death\nsystem('rm')"))
    assert script.isascii() and not [x for x in script.splitlines() if x.lstrip().startswith("system")]
    without = re.sub(r'"(?:[^"\\]|\\.)*"', '""', "\n".join(x for x in script.splitlines() if not x.startswith("#")))
    assert "system" not in without


@pytest.mark.parametrize("name", CASES)
def test_holds_the_numbers_and_the_results(name) -> None:
    result = CASES[name]()
    script = write(result)
    assert repr(result.pooled_random.display_estimate) in script and script.count("(") == script.count(")")
    assert max(map(len, script.splitlines())) < 1000  # the R console cuts off lines of 4,096
    if name in ("OR", "Peto"):
        assert "events1 = c(4, 0, 3, 62, 33, 18, 8, 5,\n    29, 17, 6)" in script
    if name == "OR":
        assert "add = c(0, 0.5, 0" in script and 'test = "knha"' in script
    if name == "GLMM":
        assert 'install.packages(c("metafor", "lme4"))' in script


def test_a_result_saved_without_its_counts_still_works() -> None:
    result = _two()
    for e in result.included_studies:
        e.raw_inputs = {}
    assert "yi = c(" in write(result) and "events1" not in write(result)


def test_r_gives_the_same_results(tmp_path) -> None:
    r = shutil.which("Rscript")
    start = '.libPaths(c("~/Rlib", .libPaths())); '
    if not r or subprocess.run([r, "-e", start + "library(metafor); library(lme4)"], capture_output=True).returncode:
        assert not os.environ.get("NEEDS_R"), "R with metafor and lme4 is not installed"
        pytest.skip("needs R with metafor and lme4")
    for name, make in CASES.items():
        (tmp_path / f"{name}.R").write_text(write(make()), encoding="ascii")
    (tmp_path / "accuracy.R").write_text(_accuracy(), encoding="ascii")
    (tmp_path / "all.r").write_text(start + 'pdf(NULL); for (f in list.files(pattern = "[.]R$")) { e <- new.env(); suppressWarnings(source(f, local = e)); if (!isTRUE(all(e$check$same))) stop(f) }')
    done = subprocess.run([r, "all.r"], cwd=tmp_path, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-500:]


def test_in_the_app(web, on) -> None:  # noqa: F811
    client, base, *_ = web
    aid = client.post(f"{base}/analysis", json=BODY).json()["id"]
    script = client.get(f"{base}/accuracy/{aid}/accuracy.R")
    assert script.status_code == 200 and "glmer(" in script.text and ".R" in script.headers["content-disposition"]
    files = client.get(f"{base}/files").json()
    assert f"accuracy/{aid}/accuracy.R" in [f["path"] for f in files]
    packed = zipfile.ZipFile(io.BytesIO(client.get(f"{base}/files.zip").content))
    assert any(n.endswith(".R") and b"glmer(" in packed.read(n) for n in packed.namelist())
