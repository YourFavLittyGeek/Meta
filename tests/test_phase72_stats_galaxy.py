"""Stats Galaxy: the lessons are Markdown files, and the app reads those same files."""

import csv
import importlib.util
import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from meta_engine.web.server import create_app

LESSONS = Path(__file__).parent.parent / "lessons"
spec = importlib.util.spec_from_file_location("lessons_build", LESSONS / "build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
PLANETS = sorted(LESSONS.glob("[01][0-9]-*.md"))


def lessons(path):
    return re.split(r"^## (?=\d+\. )", path.read_text(encoding="utf-8"), flags=re.M)[1:]


def test_every_planet_and_lesson_is_there():
    assert len(PLANETS) == 16
    assert sum(len(lessons(p)) for p in PLANETS) == 138


@pytest.mark.parametrize("path", PLANETS, ids=lambda p: p.stem)
def test_each_lesson_has_the_same_flow(path):
    for text in lessons(path):
        name = text.splitlines()[0]
        parts = re.findall(r"^### (.+)$", text, flags=re.M)
        starts = ["Example 1", "Example 2", "In short", "In medicine", "Check yourself"]
        assert len(parts) == 5 and all(p.startswith(s) for p, s in zip(parts, starts)), (name, parts)
        assert re.search(r"^\|.+\|$", text, flags=re.M), f"{name}: no table that says what the values mean"
        for kind, data in re.findall(r"<!--board (\S+) (.*?)-->", text, flags=re.S):
            assert isinstance(json.loads(data), dict), (name, kind)
        groups = [g for g in re.split(r"\n(?!- \[)", text.split("### Check yourself")[1]) if "- [" in g]
        assert groups, f"{name}: no questions"
        for g in groups:
            assert g.count("- [x]") == 1, f"{name}: a question needs exactly one right answer"


def test_index_and_zip_match_the_lessons():
    files = build.build()
    for name, text in files.items():
        assert (LESSONS / name).read_text(encoding="utf-8") == text, f"run python3 lessons/build.py ({name})"
    # The bytes of a zip differ between systems, so what is inside is compared
    with zipfile.ZipFile(LESSONS / "stats-galaxy-lessons.zip") as saved, zipfile.ZipFile(io.BytesIO(build.pack(files))) as fresh:
        assert {n: saved.read(n) for n in saved.namelist()} == {n: fresh.read(n) for n in fresh.namelist()}, "run python3 lessons/build.py"


NONE = {"seen": {}, "did": {}, "of": {}, "asked": {}}


def test_finished_lessons_are_kept_with_the_library(tmp_path):
    web = lambda: TestClient(create_app(tmp_path / "a.db"), base_url="http://127.0.0.1")  # noqa: E731
    assert web().get("/api/galaxy").json() == {"done": [], "last": "", "notes": NONE}
    web().post("/api/galaxy", json={"done": ["earth/1", "../x", 5], "last": "earth/2"})
    web().post("/api/galaxy", json={"done": ["mars/5"], "last": "<b>"})  # another window that knows nothing of the first
    assert web().get("/api/galaxy").json() == {"done": ["earth/1", "mars/5"], "last": "earth/2", "notes": NONE}
    (tmp_path / "galaxy.json").write_text("{broken")
    assert web().post("/api/galaxy", json={"done": ["io/3"]}).json() == {"done": ["io/3"], "last": "", "notes": NONE}


def test_what_was_tried_and_answered_is_kept(tmp_path):
    web = TestClient(create_app(tmp_path / "a.db"), base_url="http://127.0.0.1")
    old = {"seen": {"lab/neptune-meta": 5}, "did": {"path/review/3": 6}, "of": {"earth/1": 4}, "asked": {"lab/neptune-meta?bui-weight": {"ok": False, "step": 0, "due": 9, "at": 9}}}
    web.post("/api/galaxy", json={"done": ["lab/neptune-meta", "path/ai/1"], "notes": old, "last": "path/review/3"})
    # Another window knows an older answer to one question, and a new one to another. Rubbish is thrown away.
    late = {"asked": {"lab/neptune-meta?bui-weight": {"ok": True, "step": 1, "due": 1, "at": 1}, "earth/1?q1": {"ok": True, "step": 0, "due": 0, "at": 7}, "<b>?x": {"ok": True, "step": 0, "due": 0, "at": 7}, "earth/2?q1": "x"}, "seen": {"../x": 1, "mars/1": "y"}}
    web.post("/api/galaxy", json={"done": [], "notes": late})
    got = web.get("/api/galaxy").json()
    assert got["done"] == ["lab/neptune-meta", "path/ai/1"] and got["last"] == "path/review/3"
    assert got["notes"] == {**old, "asked": {**old["asked"], "earth/1?q1": {"ok": True, "step": 0, "due": 0, "at": 7}}}


def test_an_old_progress_file_still_opens(tmp_path):
    (tmp_path / "galaxy.json").write_text('{"done": ["earth/1"], "last": "earth/1"}')
    web = TestClient(create_app(tmp_path / "a.db"), base_url="http://127.0.0.1")
    assert web.get("/api/galaxy").json() == {"done": ["earth/1"], "last": "earth/1", "notes": NONE}


def run_check(name):
    node = shutil.which("node")
    if not node or int(subprocess.run([node, "-v"], capture_output=True, text=True).stdout[1:].split(".")[0]) < 22:
        pytest.skip("needs Node 22")
    out = subprocess.run([node, "--experimental-strip-types", f"check/{name}.ts"], cwd=LESSONS, capture_output=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return out.stdout


def test_extreme_and_impossible_inputs():
    assert run_check("edges").strip() == "all fine"


def test_the_boards_still_calculate_what_was_checked_in_r():
    """docs/STATSGALAXY_CALCULATION_AUDIT.csv holds every number, worked out a second time in R."""
    now = [(b["id"].split(", ")[0], f"{b['id'].split(', ', 1)[1]}, {b['kind']} board", k, v) for b in json.loads(run_check("dump")) for k, v in b["got"].items()]
    with (LESSONS.parent / "docs/STATSGALAXY_CALCULATION_AUDIT.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert {r["test_status"] for r in rows} == {"pass"}
    checked = {(r["lesson"], r["example"], r["quantity"]): r["recalculated_result"] for r in rows}
    assert len(now) > 780
    for lesson, example, name, value in now:
        want = checked.get((lesson, example, name))
        assert want is not None, f"not checked yet: {lesson} {example} {name} (see lessons/check/recalculate.R)"
        same = value == want if isinstance(value, str) else value == pytest.approx(float(want), rel=2e-3, abs=2e-3)
        assert same, f"{lesson} {example} {name}: the board says {value}, R says {want}"


def test_the_labs_still_calculate_what_was_checked_in_r():
    """docs/STATSGALAXY_LAB_CHECK.csv holds the reference cases of the laboratories, worked out a second time by lessons/check/labs.R."""
    got = json.loads(run_check("labs"))["got"]
    with (LESSONS.parent / "docs/STATSGALAXY_LAB_CHECK.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["case"]: r for r in csv.DictReader(f)}
    assert {r["status"] for r in rows.values()} == {"pass"} and set(rows) == set(got) and len(got) > 500
    for case, value in got.items():
        want = float(rows[case]["R"])
        assert abs(value - want) <= float(rows[case]["tolerance"]) * max(1, abs(want)) * 1.0001, f"{case}: the lab says {value}, R says {want}"


def test_hidden_answers_are_not_another_question_mark():
    for path in PLANETS:
        for data in re.findall(r"<!--board table (.*?)-->", path.read_text(encoding="utf-8")):
            b = json.loads(data)
            assert all(b["rows"][r][c] != "?" for r, c in b.get("hide", [])), path.stem


def test_old_mistakes_do_not_come_back():
    text = "\n".join(p.read_text(encoding="utf-8") for p in PLANETS)
    for wrong in ["The true one is probably in there", "At any time, 30% less likely", "nearly surely the flu", "always moves to the one who’s surer",
                  "how often would luck alone do this", "always, instead of the plain funnel plot",
                  "it’s probably real", "Probably a real difference", "very probably helps", "very probably disagree", "The groups probably differ", "Real, but too small"]:
        assert wrong not in text, wrong


def test_a_small_p_is_never_called_the_chance_that_it_is_real():
    """Saturn 4 teaches this, so no other lesson may say the opposite."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in PLANETS)
    assert not re.search(r"(?:significant|p-value|p is|interval)[^.\n|]{0,60}\b(?:probably|very likely) (?:real|true|works|different)", text)


def test_the_fragility_board_uses_the_test_from_the_definition():
    rimal = next(p for p in PLANETS if p.stem.endswith("rimal")).read_text(encoding="utf-8")
    lesson = rimal[rimal.index("## 6. Fragility index"):rimal.index("## 7. ")]
    assert lesson.count('"show":["fisher"]') == 2 and '"show":["p"]' not in lesson


def test_every_phase_a_change_has_its_own_verdict():
    docs = LESSONS.parent / "docs"
    with (docs / "STATSGALAXY_PHASE_A_REGISTER.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["id"] for r in rows] == [f"A{n:03d}" for n in range(1, 200)]
    allowed = {"VERIFIED", "VERIFIED WITH LIMITATION", "PARTIALLY VERIFIED", "INCORRECT", "REGRESSION", "NOT IMPLEMENTED", "UNVERIFIABLE"}
    assert {r["status_at_47a6efb"] for r in rows} <= allowed
    for r in rows:
        titles = re.findall(r"(?m)^## (\d+)\. (.*)$", (LESSONS.parent / r["source_file"]).read_text(encoding="utf-8"))
        assert (r["lesson"], r["lesson_title"]) in titles, r["id"]
        if r["status_at_47a6efb"] in {"INCORRECT", "PARTIALLY VERIFIED"}:
            assert r["final_status"] == "CORRECTED IN THIS AUDIT", r["id"]
