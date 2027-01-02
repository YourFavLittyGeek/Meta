"""Signs that a PDF draws right and names wrong.

Many journals, mostly before 2014, set − < > ≥ with a symbol font that says it holds "2", "\\" or "o". Every program that copies the text
then reads "decreased by 27.9" where the page shows "decreased by −7.9", and "P , 0.001" for "P < 0.001".

The fonts below were found in 54 open papers of PubMed Central, and what they mean was read from the official text of the same papers.
Each character had one meaning in all of them. The same character means something else in another font, so nothing is guessed from it.
"""

from __future__ import annotations

import re
from typing import Any

_MATH = {",": "<", ".": ">", "2": "−", "3": "×", "5": "=", "6": "±", "#": "≤", "$": "≥"}
FONTS: dict[str, dict[str, str]] = {
    "AdvP7DA6": _MATH, "AdvPS7DA6": _MATH, "AdvPS586B": _MATH, "AdvP3D3256": _MATH,
    "AdvPSMP4": {"[": ">", "\\": "<"},
    "AdvTir_symb": {"-": "−", "9": "×", "?": "+", "B": "≤", "C": "≥"},
    "AdvPSMP13": {"D": "Δ", "l": "μ", "v": "χ"},
    "AdvPSMP10": {"v": "χ"},
    "AdvPi1": {"4": ">", "6": "×", "*": "~"},
    "AdvP0004": {"0": "="},
    "AdvP4C4E74": {"\x02": "−", "\x03": "×", "\xbc": "=", "\xfe": "+"},
    "AdvEls-ent4": {"o": "<", "p": "≤"},
    "AdvEls-ent5": {"X": "≥"},
}
_GLYPHS = {"<": "less", ">": "greater", "−": "minus", "×": "multiply", "=": "equal", "±": "plusminus", "≤": "lessequal", "≥": "greaterequal", "+": "plus", "~": "asciitilde", "Δ": "Delta", "μ": "mu", "χ": "chi"}
# What a PDF viewer may copy instead of a sign
CALLED: dict[str, set[str]] = {}
for _signs in FONTS.values():
    for _name, _sign in _signs.items():
        CALLED.setdefault(_sign, set()).add(_name)
_CID = re.compile(r"\(cid:(\d+)\)")


def _signs_of(name: Any) -> dict[str, str]:
    return FONTS.get(str(name).lstrip("/").split("+")[-1], {})  # "ABCDEF+" stands before a font that is only partly in the file


def mend(page: Any) -> None:
    """Give the signs their right names before pypdf reads the text of the page. Only in memory."""
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject

    resources = page.get("/Resources")
    fonts = resources.get_object().get("/Font") if resources else None
    for entry in fonts.get_object().values() if fonts else []:
        font = entry.get_object()
        signs = _signs_of(font.get("/BaseFont"))
        if not signs:
            continue
        if "/ToUnicode" in font:  # this list wins over the names, and a later line in it over an earlier one
            lines = "\n".join(f"<{ord(name):02X}> <{ord(sign):04X}>" for name, sign in signs.items())
            table = DecodedStreamObject()
            table.set_data(font["/ToUnicode"].get_object().get_data() + f"\n{len(signs)} beginbfchar\n{lines}\nendbfchar\n".encode())
            font[NameObject("/ToUnicode")] = table
        before = font.get("/Encoding")
        before = before.get_object() if before is not None else None
        encoding = DictionaryObject(before if isinstance(before, dict) else {NameObject("/BaseEncoding"): before} if before is not None else {})
        named = ArrayObject(x for name, sign in signs.items() for x in (NumberObject(ord(name)), NameObject(f"/{_GLYPHS[sign]}")))
        encoding[NameObject("/Differences")] = ArrayObject([*encoding.get("/Differences", []), *named])
        font[NameObject("/Encoding")] = encoding


def mend_characters(characters: list[dict[str, Any]]) -> None:
    """The same for the characters of pdfplumber."""
    for c in characters:
        if signs := _signs_of(c.get("fontname")):
            unknown = _CID.fullmatch(c["text"])  # how it writes a character without a name
            c["text"] = signs.get(chr(int(unknown[1])) if unknown else c["text"], c["text"])


def find_as_called(text: str, wanted: str) -> int:
    """Where `wanted` stands in `text` if a viewer copied signs under their wrong names, or -1. Both without spaces."""
    for start in range(len(text) - len(wanted) + 1):
        if all(w == t or w in CALLED.get(t, ()) for t, w in zip(text[start : start + len(wanted)], wanted)):
            return start
    return -1
