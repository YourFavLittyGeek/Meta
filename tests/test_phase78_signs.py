"""Signs that a PDF names wrong, and lists of references around a table. The PDFs are made here and hold invented text."""

from __future__ import annotations

from pathlib import Path

import pytest

from meta_engine.pipeline.extractor import _without_references, find_exact_quote
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage, parse_pdf


def _pdf(path: Path, pieces: list[tuple[str, str, int, int]], *, name: str = "ABCDEF+AdvPS586B") -> str:
    """`pieces`: the font (F1 for text, F2 for signs), the text, and its place."""
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject as N, NumberObject

    w = PdfWriter()
    page = w.add_blank_page(600, 400)
    text = DictionaryObject({N("/Type"): N("/Font"), N("/Subtype"): N("/Type1"), N("/BaseFont"): N("/Helvetica"), N("/Encoding"): N("/WinAnsiEncoding")})
    about = DictionaryObject({N("/Type"): N("/FontDescriptor"), N("/FontName"): N(f"/{name}"), N("/Flags"): NumberObject(4)})
    signs = DictionaryObject({
        N("/Type"): N("/Font"), N("/Subtype"): N("/Type1"), N("/BaseFont"): N(f"/{name}"), N("/Encoding"): N("/WinAnsiEncoding"), N("/FirstChar"): NumberObject(35), N("/LastChar"): NumberObject(57),
        N("/Widths"): ArrayObject(FloatObject(833) for _ in range(23)), N("/FontDescriptor"): w._add_object(about),
    })
    page[N("/Resources")] = DictionaryObject({N("/Font"): DictionaryObject({N("/F1"): w._add_object(text), N("/F2"): w._add_object(signs)})})
    stream = DecodedStreamObject()
    stream.set_data("\n".join(f"BT /{f} 10 Tf {x} {y} Td ({t}) Tj ET" for f, t, x, y in pieces).encode())
    page[N("/Contents")] = w._add_object(stream)
    with path.open("wb") as out:
        w.write(out)
    return str(path)


LINE = [("F1", "Cholesterol decreased by ", 50, 300), ("F2", "2", 162, 300), ("F1", "7.9 mg in people aged ", 171, 300), ("F2", "$", 272, 300), ("F1", "18 years, P ", 281, 300), ("F2", ",", 337, 300), ("F1", "0.001.", 346, 300)]


def _plain(path: str) -> str:
    return "".join(parse_pdf(path).pages[0].markdown.split())


def test_a_minus_is_no_two(tmp_path) -> None:
    assert _plain(_pdf(tmp_path / "a.pdf", LINE)) == "Cholesteroldecreasedby−7.9mginpeopleaged≥18years,P<0.001."


def test_the_same_character_means_something_else_in_another_font(tmp_path) -> None:
    six = [("F1", "We used a 4", 50, 300), ("F2", "6", 101, 300), ("F1", "2 design", 110, 300)]
    assert _plain(_pdf(tmp_path / "x.pdf", six, name="ABCDEF+AdvPi1")) == "Weuseda4×2design"
    assert _plain(_pdf(tmp_path / "y.pdf", six, name="AdvPS586B")) == "Weuseda4±2design"
    less = [("F1", "P ", 50, 300), ("F2", "\\\\", 60, 300), ("F1", "0.05", 70, 300)]
    assert _plain(_pdf(tmp_path / "z.pdf", less, name="AdvPSMP4")) == "P<0.05"


@pytest.mark.parametrize("name", ["ABCDEF+Helvetica-Extended", "ABCDEF+AdvPS586", "AdvP40319B"])
def test_an_unknown_font_stays_as_it_is(tmp_path, name) -> None:
    assert "decreasedby27.9mg" in _plain(_pdf(tmp_path / "b.pdf", LINE, name=name))


def test_a_list_of_names_in_the_pdf_is_corrected_and_kept(tmp_path) -> None:
    """Some PDFs carry a list of what each character means. It repeats the wrong name, and the other names in it stay."""
    from pypdf import PdfReader
    from pypdf.generic import DecodedStreamObject, NameObject

    from meta_engine.pipeline.symbols import mend

    page = PdfReader(_pdf(tmp_path / "u.pdf", [("F2", "2", 50, 300), ("F1", "7.9", 59, 300), ("F2", "7", 90, 300)])).pages[0]
    names = DecodedStreamObject()
    names.set_data(b"1 begincodespacerange\n<00> <FF>\nendcodespacerange\n2 beginbfchar\n<32> <0032>\n<37> <2022>\nendbfchar\n")
    page["/Resources"]["/Font"]["/F2"][NameObject("/ToUnicode")] = names
    mend(page)
    assert "".join(page.extract_text().split()) == "−7.9•"


def test_signs_in_tables(tmp_path) -> None:
    rows = [("F1", "Table 1. Change after 12 weeks", 50, 340), ("F1", "Outcome", 50, 320), ("F1", "Drug", 250, 320), ("F1", "Placebo", 400, 320)]
    for n, (name, a, b) in enumerate((("Weight", "1.5", "0.4"), ("Pressure", "8.2", "3.1"), ("Pulse", "4.6", "1.9"), ("Glucose", "0.8", "0.2"))):
        y = 300 - 15 * n
        rows += [("F1", name, 50, y), ("F2", "2", 250, y), ("F1", a, 258, y), ("F2", "2", 400, y), ("F1", b, 408, y)]
    tables = parse_pdf(_pdf(tmp_path / "c.pdf", rows)).pages[0].tables
    table = tables[0].replace("− ", "−")
    assert "Pressure | −8.2 | −3.1" in table and "Glucose | −0.8 | −0.2" in table and "2 8.2" not in table


def test_a_quote_copied_from_the_viewer_is_still_found() -> None:
    page = "LDL decreased by −7.9 mg (P < 0.001)."
    assert find_exact_quote(page, "decreased by 27.9 mg (P , 0.001)") == "decreased by −7.9 mg (P < 0.001)"  # the page's own signs are kept
    assert find_exact_quote(page, "decreased by 37.9 mg") is None


def test_references_go_on_after_a_table() -> None:
    def entries(a: int, b: int) -> str:
        return "\n".join(f"{n}. Made AB, Up CD. An invented title number {n}. J Nothing. {1990 + n};3:1–9." for n in range(a, b))

    pages = ["Text about the trial. " * 200, f"The end.\nREFERENCES\n{entries(1, 9)}\nTABLE 4 Outcomes\nPain 12 14", f"{entries(9, 20)}\nFigure 2 The flow"]
    doc = ParsedDocument(source_path="x", parser_name="t", total_pages=3, pages=[ParsedPage(page_number=i, markdown=m) for i, m in enumerate(pages, 1)])
    left = _without_references(doc).pages
    assert "TABLE 4 Outcomes\nPain 12 14" in left[1].markdown and "invented title" not in left[1].markdown + left[2].markdown and "Figure 2 The flow" in left[2].markdown
    steps = "1. Wash the hands.\n2. Open the box.\n3. Take one tablet.\n4. Close the box."  # a numbered list without years is no list of papers
    doc.pages[2] = ParsedPage(page_number=3, markdown=steps)
    assert _without_references(doc).pages[2].markdown == steps
