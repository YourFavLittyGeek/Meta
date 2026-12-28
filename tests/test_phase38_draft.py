"""The draft of methods and results: no number without a source, nothing invented, and out of date when a value changes."""

from __future__ import annotations

import io
import re
import zipfile

import pytest
from starlette.testclient import TestClient

from meta_engine.analysis.appraisal import DOWN
from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.models import OutcomeType
from meta_engine.core.models import ScreeningVerdict
from meta_engine.export import manuscript
from meta_engine.export.manuscript import Slot
from meta_engine.pipeline.fulltext import add_study_pdf, decide
from meta_engine.web.server import create_app
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase11_fulltext_dataset import FULL, INC, _screened, _verify
from tests.test_phase16_appraisal import _analyse, web  # noqa: F401

# Numbers that belong to fixed sentences and not to a result
FIXED = r"DALIL \d+\.\d+\.\d+|95%|0\.5 was added|per 1,000|I²|tau²"


@pytest.fixture
def review(tmp_path):
    db, pid, s, rev = _screened(tmp_path / "t.db")
    create_outcome_fields(db, pid, "Death", OutcomeType.BINARY)
    reports = {}
    for k, e in (("a", 3), ("b", 4)):
        reports[k] = add_study_pdf(db, pid, s[k], _build_text_pdf_bytes([["Methods."], [f"{e} of 100 died, against 6 of 98. Later 5."]]))
        decide(db, pid, rev, FULL, INC, s[k])
        _verify(db, pid, rev, reports[k], "Death", {"Events, treatment": e, "Total, treatment": 100, "Events, control": 6, "Total, control": 98})
    add_study_pdf(db, pid, s["c"], _build_text_pdf_bytes([["Not a trial."]]))
    decide(db, pid, rev, FULL, ScreeningVerdict.EXCLUDE, s["c"], rule_code="E1")
    client = TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1")
    yield client, f"/api/projects/{pid}", db, pid, reports, rev
    db.close()


def _run(client, b) -> str:
    return client.post(f"{b}/analysis", json={"outcome": "Death", "type": "binary", "measure": "RR", "model": "random", "checked": True}).json()["id"]


def _bare_numbers(found) -> list[str]:
    fixed = [p for style, body in found for p in ([x for row in body for cell in row for x in cell] if style == "Table" else body) if not isinstance(p, Slot)]
    return [p for p in fixed if re.search(r"\d", re.sub(FIXED, "", p))]


def _text(found) -> str:
    return "\n".join(t if isinstance(t, str) else str(t) for _, t in manuscript.plain(found))


def test_every_number_has_a_source(review) -> None:
    client, b, db, pid, _, rev = review
    assert _bare_numbers(manuscript.lines(db, pid)) == []  # before any analysis
    aid = _run(client, b)
    ratings = {k: {"levels": 0, "reason": ""} for k in DOWN} | {"imprecision": {"levels": -2, "reason": "13 events"}}
    client.post(f"{b}/analysis/{aid}/grade", json={"start": "high", "ratings": ratings, "reviewer_id": rev})
    found = manuscript.lines(db, pid)
    assert _bare_numbers(found) == []
    start = next(i for i, (_, p) in enumerate(found) if p == ["Study characteristics"])
    results = [s for s in manuscript.slots(found[start:]) if s.source not in ("Included study in this project", "Note under the summary of findings")]
    assert results and {s.analysis for s in results} == {aid}
    r, text = list_analysis_history(db, pid)[-1], _text(found)
    p = r.pooled_random
    assert f"The pooled risk ratio was {p.display_estimate:.2f} (95% CI {p.display_ci_lower:.2f} to {p.display_ci_upper:.2f})" in text
    assert "2 studies with 396 people" in text and "Certainty of the evidence (GRADE): low." in text and "Summary of findings" in text
    assert "3 full texts were assessed, and 1 was excluded" in text


def test_numbers_typed_by_hand_are_named(web) -> None:  # noqa: F811
    from meta_engine.core.db import Database

    client, base, pid, path, *_ = web
    _analyse(client, base)
    rows = [{"label": f"S{i}", "events": str(5 + i), "total": "50"} for i in range(4)]
    _analyse(client, base, type="proportion", measure="PLOGIT", rows=rows, outcome="Rate")
    _analyse(client, base, model="fixed")
    with Database(path) as db:
        found = manuscript.lines(db, pid)
    text = _text(found)
    assert _bare_numbers(found) == [] and text.count("typed by hand and have no quote") == 3
    assert "random-effects logistic model (GLMM)" in text and "=Death (risk ratio, fixed effects)" in text and "in more than one way" in text
    assert "Data were collected in DALIL" not in text and "Titles and abstracts were screened" not in text


def test_only_studies_and_words_of_the_project(review) -> None:
    client, b, db, pid, *_ = review
    _run(client, b)
    found = manuscript.lines(db, pid)
    studies = [s.text for s in manuscript.slots(found) if s.source == "Included study in this project"]
    assert len(studies) == 2 and all(any(s.title in t for s in db.list_canonical_studies(pid)) for t in studies)
    fixed = "".join(p for style, body in found if style != "Table" for p in body if not isinstance(p, Slot))
    assert not re.search(r"et al|doi|PMID|https?:|\(\d{4}\)|\[\d+\]", fixed)


def test_a_changed_value_marks_the_draft(review) -> None:
    client, b, db, pid, reports, rev = review
    first = _run(client, b)
    assert client.get(f"{b}/draft").json()["saved"] is None
    word = lambda: zipfile.ZipFile(io.BytesIO(client.get(f"{b}/draft.docx").content)).read("word/document.xml").decode()  # noqa: E731
    assert "OUT OF DATE" not in word()
    assert client.get(f"{b}/draft").json()["saved"]["changed"] == []

    _verify(db, pid, rev, reports["a"], "Death", {"Events, treatment": 5})
    data = client.get(f"{b}/draft").json()
    text = "".join(p["text"] for line in data["lines"] for p in line.get("parts", []))
    assert "OUT OF DATE: Death" in text and "The numbers of 1 study changed" in text and data["saved"]["changed"]

    second = _run(client, b)
    data = client.get(f"{b}/draft").json()
    linked = {p["analysis"] for line in data["lines"] for p in line.get("parts", []) if p.get("analysis")}
    assert linked == {second} and first != second
    changed = {c["name"]: c for c in data["saved"]["changed"]}
    assert changed["Death: result"]["old"] != changed["Death: result"]["new"] and "Death: why it is out of date" not in changed
    assert "OUT OF DATE" not in word() and client.get(f"{b}/draft").json()["saved"]["changed"] == []
    before = len(db.list_audit_events(pid, entity_type="draft_saved"))
    word()
    assert len(db.list_audit_events(pid, entity_type="draft_saved")) == before  # the same draft is not noted twice


def test_it_is_among_the_files(review) -> None:
    client, b, *_ = review
    assert "draft.docx" in [f["path"] for f in client.get(f"{b}/files").json()]
    assert any("draft-methods-results.docx" in n for n in zipfile.ZipFile(io.BytesIO(client.get(f"{b}/files.zip").content)).namelist())


def test_two_reviewers_who_did_not_do_it_all(review) -> None:
    client, b, db, pid, *_ = review
    client.post(f"{b}/double", json={"on": True, "names": ["Ann", "Bo"], "bias": False})
    text = _text(manuscript.lines(db, pid))
    assert "Title and abstract: only 0 of" in text and "were decided by both reviewers independently" in text
