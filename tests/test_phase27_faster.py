"""Less for the AI to read, and the text reader of macOS for scans."""

import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from meta_engine.pipeline import ocr, screener
from meta_engine.pipeline.extractor import _without_references
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage


class _Any(BaseModel):
    x: str = ""


REFS = "\n1. Gale SA. Dementia. Am J Med. 2018;131:1161.\n2. Raz L. Women. Lancet. 2016;3:55.\n"


def _doc(*pages: str, tables: dict[int, list[str]] | None = None) -> ParsedDocument:
    return ParsedDocument.model_construct(pages=[ParsedPage(page_number=n, markdown=t, tables=(tables or {}).get(n, [])) for n, t in enumerate(pages, 1)])


def test_references_are_not_sent_but_what_follows_them_is() -> None:
    doc = _doc("The mean age was 61. " * 50, "Discussion.\nReferences" + REFS, "3. Other B. Unavailability of\nsupplementary files. 2011.\nAppendix 1\nWomen: 44", "Table 3 Outcomes", tables={3: ["| a | 5 |"]})
    text = _without_references(doc).full_markdown()
    assert "Gale" not in text and "Other B" not in text
    assert all(x in text for x in ("mean age", "Discussion.", "Women: 44", "| a | 5 |", "Table 3 Outcomes", "[[PAGE 3]]"))
    assert "Gale" in doc.full_markdown()  # quotes are still checked in the whole paper


@pytest.mark.parametrize("pages", [
    ("Contents\nReferences\n1 Methods 2019 and 2020", "The mean age was 61. " * 50),  # in a list of contents
    ("The mean age was 61. " * 50, "References\nWe gave the reference dose to 40 people."),  # no list follows
    ("The mean age was 61. " * 50, "All references" + REFS),  # not a heading
])
def test_when_in_doubt_nothing_is_cut(pages: tuple[str, ...]) -> None:
    doc = _doc(*pages)
    assert _without_references(doc).full_markdown() == doc.full_markdown()


@pytest.mark.skipif(sys.platform != "darwin", reason="needs macOS")
def test_macos_reads_a_scan(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    page = Image.new("RGB", (1700, 2200), "white")
    draw, font = ImageDraw.Draw(page), ImageFont.load_default(44)
    for n, row in enumerate([("Outcome", "Drug", "Placebo"), ("Deaths", "17/402", "31/398"), ("Mean HbA1c", "7.05", "8.61")]):
        for x, cell in zip((150, 800, 1250), row):
            draw.text((x, 300 + 90 * n), cell, fill="black", font=font)
    page.save(tmp_path / "scan.pdf", resolution=200)
    lines = ocr._apple(page)  # fails here, not silently in the other reader
    assert lines
    began = time.monotonic()
    text = ocr._read(tmp_path / "scan.pdf", 1)
    print("seconds for a page:", round(time.monotonic() - began, 2))
    assert "Deaths | 17/402 | 31/398" in text and "7.05 | 8.61" in text


def test_ollama_reads_the_paper_first_and_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(screener, "_in_memory", {})
    sent: list[tuple[str, dict[str, Any]]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append((request.url.path, body))
        if body.get("_debug_render_only"):
            return httpx.Response(200, json={"_debug_info": {"rendered_template": "<user>" + body["messages"][1]["content"] + "<end>"}})
        return httpx.Response(200, json={"message": {"content": "{}"}})

    paper = "A long paper. " * 1000 + screener.PAPER_ENDS
    with httpx.Client(transport=httpx.MockTransport(answer)) as client:
        ai = screener.OllamaBackend(http_client=client)
        for question in (paper + "Age?", paper + "Women?", "Short " + screener.PAPER_ENDS):
            assert ai.generate_json(question, _Any) == "{}"
    assert [path for path, _ in sent] == ["/api/chat", "/api/generate", "/api/chat", "/api/chat", "/api/chat"]
    first = sent[1][1]
    assert first["raw"] and first["prompt"] == "<user>" + paper
    assert first["options"]["num_ctx"] == sent[2][1]["options"]["num_ctx"]


def test_an_older_ollama_still_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(screener, "_in_memory", {})

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "{}"}}) if request.url.path == "/api/chat" else httpx.Response(500)

    with httpx.Client(transport=httpx.MockTransport(answer)) as client:
        assert screener.OllamaBackend(http_client=client).generate_json("A long paper. " * 1000 + screener.PAPER_ENDS + "Age?", _Any) == "{}"


def test_short_names_of_papers_stay_different() -> None:
    names = screener._short_names(["abcdef11", "abcdef12", "999999xx"])
    assert names == {"abcdef11": "abcdef11", "abcdef12": "abcdef12", "999999xx": "999999xx"}
    assert screener._short_names(["1" * 32, "2" * 32]) == {"111111": "1" * 32, "222222": "2" * 32}


def test_a_quote_with_only_numbers_shows_nothing() -> None:
    from meta_engine.core.models import ExtractionField, FieldDataType
    from meta_engine.pipeline.extractor import validate_extracted_cell
    from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage

    text = "The mean difference was 1.223, 95% CI 0.321 to 2.125."
    doc = ParsedDocument(source_path="x", parser_name="x", pages=[ParsedPage(page_number=1, markdown=text)])
    field = ExtractionField(project_id="p", name="Lower limit", data_type=FieldDataType.FLOAT, description="")
    check = lambda quote: validate_extracted_cell(field, raw_value="0.321", source_quote=quote, page_number=1, parsed_doc=doc)  # noqa: E731
    assert check(text).validation_status.value == "valid"
    assert check("0.321 to 2.125").validation_status.value == "invalid"
