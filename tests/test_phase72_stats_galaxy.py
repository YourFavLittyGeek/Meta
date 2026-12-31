"""Stats Galaxy: the lessons are Markdown files, and the app reads those same files."""

import importlib.util
import io
import json
import re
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


def test_finished_lessons_are_kept_with_the_library(tmp_path):
    web = lambda: TestClient(create_app(tmp_path / "a.db"), base_url="http://127.0.0.1")  # noqa: E731
    assert web().get("/api/galaxy").json() == {"done": [], "last": ""}
    web().post("/api/galaxy", json={"done": ["earth/1", "../x", 5], "last": "earth/2"})
    web().post("/api/galaxy", json={"done": ["mars/5"], "last": "<b>"})  # another window that knows nothing of the first
    assert web().get("/api/galaxy").json() == {"done": ["earth/1", "mars/5"], "last": "earth/2"}
    (tmp_path / "galaxy.json").write_text("{broken")
    assert web().post("/api/galaxy", json={"done": ["io/3"]}).json() == {"done": ["io/3"], "last": ""}
