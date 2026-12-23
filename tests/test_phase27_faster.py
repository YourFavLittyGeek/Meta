"""Less for the AI to read, and the text reader of macOS for scans."""

import sys
import time
from pathlib import Path

import pytest

from meta_engine.pipeline import ocr
from meta_engine.pipeline.extractor import _without_references
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage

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
