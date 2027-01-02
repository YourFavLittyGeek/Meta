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
    edges = _gutters([r for r in columned if not _CAPTION.match(_text(r))] or columned)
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


def page_tables(page: Any) -> list[str]:
    """The tables of a pdfplumber page, each with its caption."""
    words = _level([w for w in page.extract_words(x_tolerance=1.5, y_tolerance=2) if w.get("upright", True)])
    if not words:
        return []
    middle = page.width / 2
    found = []
    for start in words:
        if start["text"].lower().rstrip(".:") not in ("table",) and not _CAPTION.match(start["text"]):
            continue
        line = [w for w in words if abs(w["top"] - start["top"]) < 3 and w["x0"] >= start["x0"]]
        before = [w for w in words if abs(w["top"] - start["top"]) < 3 and w["x1"] <= start["x0"] and start["x0"] - w["x1"] < 12]
        if before or not _CAPTION.match(_text(sorted(line, key=lambda w: w["x0"]))):
            continue  # the word stands inside a sentence
        below = [w for w in words if w["top"] >= start["top"] - 1]
        left, right = [w for w in below if w["x1"] < middle + 5], [w for w in below if w["x0"] > middle - 5]
        near = lambda side: _rows([w for w in side if w["top"] < start["top"] + 220])  # noqa: E731
        if start["x0"] > middle - 5:
            below = right
        elif left and right and _is_prose(near(right)):
            below = left  # the other column is running text
        if text := _table(_rows(below)):
            found.append(text)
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
