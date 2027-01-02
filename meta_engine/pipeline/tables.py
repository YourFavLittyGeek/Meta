"""Tables of a PDF as rows with their columns kept apart.

Plain text loses which column a number belongs to. Most journals draw tables without a grid, so this looks for the
caption ("Table 1") and takes the columns from the white space between the words below it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_CAPTION = re.compile(r"^table\s*(\d+|[ivx]+)\b(?!\s*(?:shows?|presents?|summari[sz]es|lists?|and|to|\)|,))", re.IGNORECASE)
_MOST_ROWS = 90


def _rows(words: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Words on the same line, from top to bottom."""
    rows: list[list[dict[str, Any]]] = []
    for w in sorted(words, key=lambda w: ((w["top"] + w["bottom"]) / 2, w["x0"])):
        middle = (w["top"] + w["bottom"]) / 2
        if rows and middle - sum((x["top"] + x["bottom"]) / 2 for x in rows[-1]) / len(rows[-1]) < 0.45 * (w["bottom"] - w["top"]):
            rows[-1].append(w)
        else:
            rows.append([w])
    return [sorted(r, key=lambda w: w["x0"]) for r in rows]


def _level(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Some journals draw the ± of "72 ± 8" lower than its numbers. It goes back to the line that has a gap for it."""
    fixed = []
    for w in words:
        if w["text"] == "±":
            height = w["bottom"] - w["top"]
            near = [x for x in words if x is not w and abs(x["top"] - w["top"]) < 0.95 * height]
            before = [x for x in near if -1 < w["x0"] - x["x1"] < 0.5 * height and x["text"][-1].isdigit()]
            after = [x for x in near if -1 < x["x0"] - w["x1"] < 0.5 * height and x["text"][0].isdigit()]
            lines = {x["top"]: x for x in before if any(abs(x["top"] - y["top"]) < 1 for y in after)}
            line = next(iter(lines.values())) if len(lines) == 1 else w
            if abs(line["top"] - w["top"]) >= 0.45 * height:  # nearer than this, it is already read as the same line
                w = {**w, "top": line["top"], "bottom": line["bottom"]}
        fixed.append(w)
    return fixed


def _pieces(row: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Parts of a line with a wide space between them."""
    pieces = [[row[0]]]
    for before, w in zip(row, row[1:]):
        if w["x0"] - before["x1"] > 0.9 * (w["bottom"] - w["top"]):
            pieces.append([])
        pieces[-1].append(w)
    return pieces


def _text(words: list[dict[str, Any]]) -> str:
    return " ".join(w["text"] for w in words)


def _running(row: list[dict[str, Any]]) -> bool:
    """A line of running text, or of two columns of it."""
    return all(len(p) >= 5 and sum(any(c.isdigit() for c in w["text"]) for w in p) < 0.4 * len(p) for p in _pieces(row)) and len(row) >= 7


def _numbers(row: list[dict[str, Any]]) -> int:
    """How many parts of a line hold a number."""
    return sum(any(c.isdigit() for w in p for c in w["text"]) for p in _pieces(row))


def _is_prose(rows: list[list[dict[str, Any]]]) -> bool:
    """Running text: lines of many words, without wide spaces."""
    full = [r for r in rows if len(r) >= 6 and len(_pieces(r)) == 1]
    return len(rows) >= 4 and len(full) >= 0.6 * len(rows)


def _gutters(rows: list[list[dict[str, Any]]]) -> list[float]:
    """Where the columns are apart: strips that almost no row has a word in."""
    left, right = min(w["x0"] for r in rows for w in r), max(w["x1"] for r in rows for w in r)
    covered = [0] * (int(right - left) + 2)
    for r in rows:
        for x in {x for w in r for x in range(int(w["x0"] - left), int(w["x1"] - left) + 1)}:
            covered[x] += 1
    allowed = 0.08 * len(rows)
    found, start = [], None
    for x, n in enumerate(covered):
        if n <= allowed:
            start = x if start is None else start
        elif start is not None:
            if x - start >= 4 and start > 0:
                found.append(left + (start + x) / 2)
            start = None
    return found


def _table(rows: list[list[dict[str, Any]]]) -> str | None:
    """The lines below a caption, up to where the running text goes on."""
    body: list[list[dict[str, Any]]] = []
    plain = 0
    for row in rows[:_MOST_ROWS]:
        if body and _CAPTION.match(_text(row)):
            break
        body.append(row)
        plain = plain + 1 if _running(row) else 0
        if plain == 2 and sum(len(_pieces(r)) > 1 and not _running(r) for r in body) >= 3:
            break  # these two lines are often the notes, so they stay
    columned = [r for r in body if len(_pieces(r)) > 1 and not _running(r)]
    if len(columned) < 2:
        return None
    # The caption goes across the columns, so it would hide the space between them
    inside = [r for r in columned if not _CAPTION.match(_text(r))] or columned
    edges = _gutters(inside)
    # A heading over two columns hides the space between them as well. The lines with the numbers show it
    numbers: list[list[dict[str, Any]]] = []
    for row in body:
        if len(numbers) >= 3 and _running(row):
            break  # the notes, and after them the text of the paper
        if _numbers(row) >= 2 and not _running(row) and not _CAPTION.match(_text(row)):
            numbers.append(row)
    if len(numbers) >= 3 and len(more := _gutters(numbers)) > len(edges):
        edges = more
    if not edges:
        return None
    lines = []
    for row in body:
        if _running(row):
            lines.append(_text(row))  # a note or a long heading
            continue
        cells: list[list[str]] = [[] for _ in range(len(edges) + 1)]
        for w in row:
            cells[sum(1 for e in edges if (w["x0"] + w["x1"]) / 2 > e)].append(w["text"])
        lines.append(" | ".join(" ".join(c) for c in cells))
    return "\n".join(lines)


def _above(rows: list[list[dict[str, Any]]], caption: list[dict[str, Any]]) -> str | None:
    """A table with its caption under it: the lines above, up to where running text or another caption stands."""
    body: list[list[dict[str, Any]]] = []
    for row in reversed(rows[-_MOST_ROWS:]):
        if _running(row) or _CAPTION.match(_text(row)):
            break
        body.insert(0, row)
    if sum(_numbers(r) >= 2 for r in body) < 3:
        return None
    return text if (text := _table(body)) is None else f"{_text(caption)}\n{text}"


def _tables_of(words: list[dict[str, Any]], width: float) -> list[str]:
    words = _level(words)
    middle = width / 2
    found = []
    captions = []
    for start in words:
        if start["text"].lower().rstrip(".:") not in ("table",) and not _CAPTION.match(start["text"]):
            continue
        line = sorted((w for w in words if abs(w["top"] - start["top"]) < 3 and w["x0"] >= start["x0"]), key=lambda w: w["x0"])
        before = [w for w in words if abs(w["top"] - start["top"]) < 3 and w["x1"] <= start["x0"] and start["x0"] - w["x1"] < 12]
        # Two columns of text can stand close together, but many lines start where the second one does
        if before and (start["x0"] - max(w["x1"] for w in before) < 6 or sum(abs(w["x0"] - start["x0"]) < 1 for w in words) < 12) or not _CAPTION.match(_text(line)):
            continue  # the word stands inside a sentence
        captions.append((start, line))
    for start, line in captions:
        below = [w for w in words if w["top"] >= start["top"] - 1]
        left, right = [w for w in below if w["x1"] < middle + 5], [w for w in below if w["x0"] > middle - 5]
        near = lambda side: _rows([w for w in side if w["top"] < start["top"] + 220])  # noqa: E731
        side = None
        if start["x0"] > middle - 5:
            below, side = right, "right"
        elif left and right and _pieces(line)[0][-1]["x1"] < middle + 5 and (_is_prose(near(right)) or any(c["x0"] > middle - 5 and abs(c["top"] - start["top"]) < 220 for c, _ in captions)):
            below, side = left, "left"  # the other column is running text, or a table of its own
        text = _table(_rows(below))
        if not text or not any(re.search(r"\d", x) and " | " in x for x in text.split("\n")[1:]):
            over = [w for w in words if w["bottom"] <= start["top"] + 1 and (side is None or (w["x0"] > middle - 5 if side == "right" else w["x1"] < middle + 5))]
            text = _above(_rows(over), line) or text
        if text:
            found.append(text)
    return found


def _turned(characters: list[dict[str, Any]], width: float, height: float, up: bool) -> list[dict[str, Any]]:
    """Characters of a table that is printed sideways, as if the page were turned. `up`: its lines run from the bottom to the top."""
    return [
        {**c, "upright": True, "x0": height - c["bottom"] if up else c["top"], "x1": height - c["top"] if up else c["bottom"],
         "top": c["x0"] if up else width - c["x1"], "bottom": c["x1"] if up else width - c["x0"],
         "doctop": c["x0"] if up else width - c["x1"], "width": c["bottom"] - c["top"], "height": c["x1"] - c["x0"]}
        for c in characters
    ]


def page_tables(page: Any) -> list[str]:
    """The tables of a pdfplumber page, each with its caption."""
    from pdfplumber.utils import extract_words

    words = [w for w in page.extract_words(x_tolerance=1.5, y_tolerance=2) if w.get("upright", True)]
    found = _tables_of(words, page.width) if words else []
    sideways = [c for c in getattr(page, "chars", []) if not c.get("upright", True) and c.get("matrix")]
    for up in (True, False):
        mine = [c for c in sideways if (c["matrix"][1] > 0) == up]
        if len(mine) > 200:  # less is a note in the margin
            found += _tables_of(extract_words(_turned(mine, page.width, page.height, up), x_tolerance=1.5, y_tolerance=2), page.height)
    return found


def tables_by_page(path: str | Path, pages: list[int]) -> dict[int, list[str]]:
    """Tables on these pages. A page that cannot be read has none: its plain text is still there."""
    import pdfplumber
    from meta_engine.pipeline.symbols import mend_characters

    found: dict[int, list[str]] = {}
    with pdfplumber.open(str(path)) as pdf:
        for number in pages:
            try:
                mend_characters(pdf.pages[number - 1].chars)
                if tables := page_tables(pdf.pages[number - 1]):
                    found[number] = tables
                pdf.pages[number - 1].close()
            except Exception:  # malformed drawing commands raise many unrelated types
                continue
    return found
