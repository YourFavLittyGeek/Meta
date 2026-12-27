"""A number has to be in its quote, tables keep ± and their first column, and the local AI is named exactly and stays local."""

from __future__ import annotations

import json

import httpx
import pytest

from meta_engine.core.config import Settings
from meta_engine.core.models import ExtractionField, FieldDataType
from meta_engine.pipeline.extractor import ValidationStatus, validate_extracted_cell
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.pipeline.screener import OllamaBackend
from meta_engine.pipeline.tables import page_tables
from meta_engine.web import local_ai


@pytest.mark.parametrize(
    ("kind", "value", "quote", "status", "inside"),
    [
        (FieldDataType.INTEGER, "97", "present in 97 of 1,410 adults", ValidationStatus.VALID, True),
        (FieldDataType.INTEGER, "1410", "present in 97 of 1,410 adults", ValidationStatus.VALID, True),
        (FieldDataType.INTEGER, "79", "present in 97 of 1,410 adults", ValidationStatus.FLAGGED, False),
        (FieldDataType.INTEGER, "7", "present in 97 of 1,410 adults", ValidationStatus.FLAGGED, False),
        (FieldDataType.FLOAT, "-0.5", "a change of \u22120\u00b75 points", ValidationStatus.VALID, True),
        (FieldDataType.STRING, "adults", "present in 97 of 1,410 adults", ValidationStatus.VALID, None),
    ],
)
def test_a_number_that_is_not_in_its_quote_is_flagged(kind, value, quote, status, inside) -> None:
    page = "Hypertension was present in 97 of 1,410 adults, with a change of \u22120\u00b75 points."
    doc = ParsedDocument(source_path="a.pdf", parser_name="t", total_pages=1, pages=[ParsedPage(page_number=1, markdown=page)])
    result = validate_extracted_cell(
        ExtractionField(project_id="p", name="Value", data_type=kind), raw_value=value, source_quote=quote, page_number=1, parsed_doc=doc
    )
    assert (result.validation_status, result.value_in_quote, result.quote_verified) == (status, inside, True)
    assert result.normalized_value is not None  # a person can still confirm it


class _Page:
    width = 600

    def __init__(self, words: list[tuple[str, float, float]]) -> None:
        self.words = [{"text": t, "x0": x, "x1": x + 4.0 * len(t), "top": y, "bottom": y + 8, "upright": True} for t, x, y in words]

    def extract_words(self, **_: object) -> list[dict[str, object]]:
        return self.words


def _line(y: float, *cells: tuple[str, float]) -> list[tuple[str, float, float]]:
    words = []
    for text, x in cells:
        for part in text.split():
            words.append((part, x, y))
            x += 4.0 * len(part) + 1.5
    return words


def test_a_low_plus_minus_goes_back_between_its_numbers() -> None:
    words = _line(100, ("Table 1. Age", 50)) + _line(112, ("Group", 50), ("Drug", 200), ("Placebo", 300))
    for y, a, b in ((124, "72", "71"), (148, "27", "28")):
        words += _line(y, ("Mean", 50), (a, 200), ("8", 217), (b, 300), ("9", 317))
        words += [("±", 210.5, y + 5.6), ("±", 310.5, y + 5.6)]
        words += _line(y + 12, ("Women", 50), ("7 (47%)", 200), ("12 (86%)", 300))
    (table,) = page_tables(_Page(words))
    assert "Mean | 72 ± 8 | 71 ± 9" in table and "Mean | 27 ± 8 | 28 ± 9" in table
    assert "Women | 7 (47%) | 12 (86%)" in table


def test_a_long_caption_does_not_join_the_first_two_columns() -> None:
    words = _line(100, ("Table 1. Comparison of the general data among all three of the groups here", 50))
    for y, name in ((112, "Age"), (124, "Height"), (136, "Weight"), (148, "Pulse")):
        words += _line(y, (name, 50), ("30.1", 200), ("31.2", 300))
    (table,) = page_tables(_Page(words))
    assert "Age | 30.1 | 31.2" in table and "Pulse | 30.1 | 31.2" in table


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(200, json={"models": [{"name": "other:1b", "digest": "bb"}, {"name": "small:latest", "digest": "aa"}]}), "aa"),
        (httpx.Response(200, json={"models": []}), None),
        (httpx.Response(200, content=b"no json"), None),
        (httpx.Response(500), None),
    ],
)
def test_the_exact_model_is_known_by_its_digest(answer: httpx.Response, expected: str | None) -> None:
    with httpx.Client(transport=httpx.MockTransport(lambda _: answer)) as client:
        assert OllamaBackend(Settings(_env_file=None, llm_provider="ollama"), model="small", http_client=client).model_version() == expected


def test_an_extraction_saves_the_digest(tmp_path) -> None:
    from meta_engine.core.db import Database
    from meta_engine.core.models import Project, Report
    from meta_engine.pipeline.extractor import extract_report_data

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "small:4b", "digest": "abc123"}]})
        return httpx.Response(200, json={"message": {"content": json.dumps({})}})

    doc = ParsedDocument(source_path="a.pdf", parser_name="t", total_pages=1, pages=[ParsedPage(page_number=1, markdown="In all, 97 adults took part.")])
    with Database(tmp_path / "a.db") as db, httpx.Client(transport=httpx.MockTransport(answer)) as client:
        project = db.create_project(Project(title="Review"))
        report = db.create_report(Report(project_id=project.project_id, title="A trial"))
        db.create_extraction_field(ExtractionField(project_id=project.project_id, name="Sample size", data_type=FieldDataType.INTEGER))
        settings = Settings(_env_file=None, llm_provider="ollama")
        backend = OllamaBackend(settings, model="small:4b", http_client=client)
        done = extract_report_data(db, project.project_id, report.report_id, doc, backend=backend, settings=settings)
        saved = db.conn.execute("SELECT model_version FROM extraction_runs").fetchone()[0]
    assert done.extraction_run.model_version == saved == "abc123"


def test_dalil_starts_ollama_without_its_cloud(tmp_path, monkeypatch) -> None:
    started: dict[str, str] = {}

    class Program:
        def __init__(self, _: list[str], *, env: dict[str, str], **__: object) -> None:
            started.update(env)

        def poll(self) -> None:
            return None

    answers = iter([None, []])
    monkeypatch.setattr(local_ai, "_models", lambda: next(answers))
    monkeypatch.setattr(local_ai, "_is_local", lambda: True)
    monkeypatch.setattr(local_ai, "_binary", lambda: tmp_path / "ollama")
    monkeypatch.setattr(local_ai, "folder", lambda: tmp_path)
    monkeypatch.setattr(local_ai, "_process", None)
    monkeypatch.setattr(local_ai.subprocess, "Popen", Program)
    local_ai.start_program()
    monkeypatch.setattr(local_ai, "_process", None)
    assert started["OLLAMA_NO_CLOUD"] == "1" and started["OLLAMA_HOST"].startswith("127.0.0.1:")


def test_every_listed_model_has_a_name_that_ollama_accepts_and_the_default_stays_small() -> None:
    names = [str(m["id"]) for m in local_ai.MODELS]
    assert {"gemma4:e4b", "gemma4:12b-it-qat", "gemma4:26b-a4b-it-qat", "gemma4:31b-it-qat", "qwen3.8:27b", "qwen4:35b-a3b"} <= set(names) and len(names) == len(set(names))
    assert all(local_ai._NAME.fullmatch(n) for n in names)
    assert names[:2] == ["qwen3.5:4b", "qwen3.5:9b"]  # `recommended` takes one of the first two


def test_a_model_that_reads_less_never_gets_a_paper_that_would_be_cut_off() -> None:
    import json

    import httpx
    from pydantic import BaseModel

    from meta_engine.pipeline.screener import OllamaBackend, PermanentLLMError

    class Answer(BaseModel):
        n: int

    asked: list[int] = []

    def reply(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content)["options"]["num_ctx"])
        return httpx.Response(200, json={"message": {"content": '{"n":1}'}})

    def ask(model: str, letters: int) -> None:
        OllamaBackend(model=model, http_client=httpx.Client(transport=httpx.MockTransport(reply))).generate_json("x" * letters, Answer)

    ask("qwen3:14b", 105_000)
    ask("qwen3:30b-instruct", 105_000)
    assert asked == [40_960, 65_536]
    with pytest.raises(PermanentLLMError, match="too long"):
        ask("qwen3:14b", 120_000)
    ask("qwen3:30b-instruct", 120_000)
    assert asked == [40_960, 65_536, 65_536]
    assert {"qwen3:14b", "qwen3:30b-instruct", "medgemma:27b"} <= {str(m["id"]) for m in local_ai.MODELS}
