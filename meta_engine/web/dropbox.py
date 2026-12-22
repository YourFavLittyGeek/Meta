"""PDF drop box: which paper of the review does each dropped file belong to?

This only looks. Nothing is stored until the reviewer has seen the matches and saves them.
"""

from __future__ import annotations

import hashlib
import io
import re
from typing import Any

from rapidfuzz import fuzz
from starlette.requests import Request

from meta_engine.analysis.dataset import list_standalone_reports
from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningVerdict
from meta_engine.core.normalize import normalize_doi, normalize_title
from meta_engine.pipeline.fulltext import list_fulltext_items, resolve_pdf_path
from meta_engine.web.common import require_project

SAME, CLOSE, GUESS = 100, 93, 80
_SHORTEST = 20  # letters. A shorter title can stand in any paper


def _front(content: bytes) -> tuple[str, str]:
    """Text of the first page, and the title and other details saved in the file. Later pages cite other papers."""
    import pypdf

    try:
        reader = pypdf.PdfReader(io.BytesIO(content), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("This PDF is locked with a password. Save a copy without it, then add that.")
        text = reader.pages[0].extract_text() or ""
        if len(text.strip()) < 300 and len(reader.pages) > 1:  # a cover
            text += "\n" + (reader.pages[1].extract_text() or "")
        details = " ".join(str(v) for v in (reader.metadata or {}).values())
    except ValueError:
        raise
    except Exception as exc:  # damaged files raise many unrelated types
        raise ValueError("This file could not be read as a PDF. Download it again.") from exc
    return text, details


def _letters(text: str) -> str:
    return normalize_title(text).replace(" ", "")


def _has_doi(doi: str | None, text: str) -> bool:
    doi = normalize_doi(doi)
    return bool(doi) and re.search(rf"(?<![\w.]){re.escape(doi)}(?![\w/-]|\.\w)", text.lower()) is not None  # type: ignore[arg-type]


def _likeness(title: str, front: str) -> float:
    wanted = _letters(title)
    if len(wanted) < _SHORTEST or len(front) < len(wanted):
        return 0
    return SAME if wanted in front else min(fuzz.partial_ratio(wanted, front), SAME - 1)


def match(db: Database, request: Request, body: bytes) -> Any:
    pid = request.path_params["pid"]
    require_project(db, pid)
    digest = hashlib.sha256(body).hexdigest()[:12]
    listed = {i.study.study_id: i for i in list_fulltext_items(db, pid)}
    stored = [i.report for i in listed.values() if i.report] + list_standalone_reports(db, pid)
    for report in stored:
        if resolve_pdf_path(db, report) and digest in (report.pdf_path or ""):  # the name of a stored PDF holds its hash
            return {"status": "stored", "study_id": None, "title": report.title}

    text, details = _front(body)
    front, name = _letters(text), _letters(re.sub(r"\.pdf$", "", request.query_params.get("name", ""), flags=re.IGNORECASE))
    scored = []
    for study in db.list_canonical_studies(pid):
        doi = _has_doi(study.doi, f"{text}\n{details}")
        title = max(_likeness(study.title, front), _likeness(study.title, _letters(details)))
        # Saved files often have a shortened title as their name
        named = GUESS if len(name) >= _SHORTEST and name in _letters(study.title) else _likeness(study.title, name)
        # A DOI alone can be that of a paper this one comments on, so the title has to fit too
        points = 200 + title if doi and title >= GUESS else title if title >= CLOSE else 0
        guess = max(points, 100 if doi else 0, title if title >= GUESS else 0, named if named >= GUESS else 0)
        if guess:
            scored.append((points, guess, _letters(study.title), study))
    if not scored:
        return {"status": "none", "study_id": None, "title": None}
    scored.sort(key=lambda s: (s[0], s[1], len(s[2])), reverse=True)
    points, guess, title, best = scored[0]
    # A longer title that holds a shorter one wins. Two papers with the same title need a person
    tied = any(s[:2] == (points, guess) and (s[2] == title or s[2] not in title) for s in scored[1:])
    sure = points > 0 and not tied
    item = listed.get(best.study_id)
    if item is None:
        status = "not_chosen"
    elif item.state.effective_decision == ScreeningVerdict.EXCLUDE:
        status = "excluded"
    elif item.report and resolve_pdf_path(db, item.report):
        status = "has_pdf"
    else:
        return {"status": "match" if sure else "guess", "study_id": best.study_id, "title": best.title}
    return {"status": status if sure else "none", "study_id": None, "title": best.title if sure else None}
