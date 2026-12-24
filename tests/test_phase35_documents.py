"""The protocol and the table of included studies as Word files: complete, and nothing in them is made up."""

from __future__ import annotations

import io
import re
import xml.dom.minidom
import zipfile

import pytest
from starlette.testclient import TestClient

from meta_engine.core.models import ExtractionField, FieldDataType
from meta_engine.web.protocol_report import _lines, split_fields
from meta_engine.web.server import create_app
from meta_engine.web.study_table import NONE, OPEN, lines
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes
from tests.test_phase9_review_flow import _seed, _study_of

BLANK = "[to be filled in]"
ITEMS = [
    "1. Title", "2. Registration", "3. Authors", "4. Amendments", "5. Support", "6. Rationale", "7. Objectives", "8. Eligibility criteria", "9. Information sources", "10. Search strategy",
    "11. Study records", "12. Data items", "13. Outcomes and priorities", "14. Risk of bias in individual studies", "15. Data synthesis", "16. Meta-bias", "17. Confidence in the evidence",
]


def _text(content: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        for name in z.namelist():
            xml.dom.minidom.parseString(z.read(name))
        return re.sub(r"<[^>]+>", " ", z.read("word/document.xml").decode())


@pytest.fixture
def made(tmp_path):
    db, pid, raw, rev = _seed(tmp_path / "t.db")
    yield TestClient(create_app(tmp_path / "t.db"), base_url="http://127.0.0.1:8600"), f"/api/projects/{pid}", pid, db, {k: _study_of(db, pid, r) for k, r in raw.items()}, rev
    db.close()


def _section(lines_: list, heading: str) -> str:
    at = next(i for i, (_, t) in enumerate(lines_) if t == heading)
    out = []
    for style, text in lines_[at + 1 :]:
        if style.startswith("Heading"):
            break
        out.append(str(text))
    return "\n".join(out)


def test_every_item_is_there_and_open_ones_are_marked(made) -> None:
    client, b, pid, db, *_ = made
    out = _lines(db, pid)
    assert [t for s, t in out if s == "Heading2" and re.match(r"\d", t)] == ITEMS
    for item in ITEMS:
        assert _section(out, item), item
    for item in ("2. Registration", "3. Authors", "5. Support", "6. Rationale", "12. Data items"):
        assert BLANK in _section(out, item)
    assert "drug X" in _section(out, "8. Eligibility criteria") and f"Comparison: {BLANK}" in _section(out, "8. Eligibility criteria")
    assert "E1. Animal" in _section(out, "8. Eligibility criteria")
    text = _text(client.get(f"{b}/protocol.docx").content)
    with zipfile.ZipFile(io.BytesIO(client.get(f"{b}/protocol.docx").content)) as z:
        assert {i.date_time[0] for i in z.infolist()} == {1980}  # the same content gives the same file
    assert "PROSPERO" in text and "one reviewer decides" in text
    assert "protocol.docx" in [f["path"] for f in client.get(f"{b}/files").json()]


def test_the_analysis_plan_says_what_dalil_does(made) -> None:
    _, _, pid, db, *_ = made
    for label in ("Events, treatment", "Total, treatment", "Events, control", "Total, control"):
        db.create_extraction_field(ExtractionField(project_id=pid, name=f"Death: {label}", data_type=FieldDataType.INTEGER))
    db.create_extraction_field(ExtractionField(project_id=pid, name="Country", description="Where it was done"))
    outcomes, describing = split_fields(db.list_extraction_fields(pid))
    assert [n for n, _ in outcomes] == ["Death"] and [f.name for f in describing] == ["Country"]
    plan = _section(_lines(db, pid), "15. Data synthesis")
    assert "Death. Measure: risk ratio" in plan and "REML" in plan and "Hartung-Knapp" in plan and "0.5 is added" in plan


def test_a_review_dalil_cannot_pool_gets_no_plan_to_pool(made) -> None:
    client, b, pid, db, *_ = made
    now = client.get(f"{b}/protocol").json()
    assert client.post(f"{b}/protocol", json={**now, "framework": "pird", "note": "A test and how accurate it is"}).status_code == 200
    out = _lines(db, pid)
    assert "REML" not in str(out) and "DALIL cannot pool" in _section(out, "15. Data synthesis") and "QUADAS-2" in _section(out, "14. Risk of bias in individual studies")


def test_amendments_and_two_reviewers_are_reported(made) -> None:
    client, b, pid, db, *_ = made
    now = client.get(f"{b}/protocol").json()
    assert client.post(f"{b}/protocol", json={**now, "question": "New question?", "note": "The team narrowed it"}).status_code == 200
    client.post(f"{b}/double", json={"on": True, "names": ["Me", "Kim"]})
    out = _lines(db, pid)
    assert "The team narrowed it" in _section(out, "4. Amendments") and "Cohen's kappa" in _section(out, "11. Study records")
    assert "New question?" in _section(out, "7. Objectives")


def test_the_table_has_only_confirmed_values(made) -> None:
    client, b, pid, db, ids, rev = made
    country = db.create_extraction_field(ExtractionField(project_id=pid, name="Country"))
    people = db.create_extraction_field(ExtractionField(project_id=pid, name="People", data_type=FieldDataType.INTEGER))
    assert client.get(f"{b}/included-studies.docx").status_code == 404
    for k in ("a", "b"):
        client.post(f"{b}/decisions", json={"study_id": ids[k], "stage": "abstract", "decision": "include", "reviewer_id": rev})
        client.post(f"{b}/pdfs?study_id={ids[k]}", content=_build_text_pdf_bytes([[f"Done in Egypt with 40 people {k}"]]), headers={"Content-Type": "application/pdf"})
        client.post(f"{b}/decisions", json={"study_id": ids[k], "stage": "fulltext", "decision": "include", "reviewer_id": rev})
    report = next(i for i in client.get(f"{b}/fulltext").json() if i["id"] == ids["a"])["report"]
    db.append_extraction_value_version(project_id=pid, field_id=country.field_id, report_id=report, raw_value="Egypt", is_human_verified=True, verified_by_reviewer_id=rev)
    db.append_extraction_value_version(project_id=pid, field_id=people.field_id, report_id=report, raw_value="4000")
    table = next(t for s, t in lines(db, pid) if s == "Table")
    assert table[0] == ["Study", "Country", "People"] and len(table) == 3
    assert sorted(r[1:] for r in table[1:]) == sorted([["Egypt", OPEN], [OPEN, OPEN]]) and "4000" not in str(lines(db, pid))
    assert len({r[0] for r in table[1:]}) == 2 and NONE == "NR"
    text = _text(client.get(f"{b}/included-studies.docx").content)
    assert "3 values are not confirmed" in text
    assert "included-studies.docx" in [f["path"] for f in client.get(f"{b}/files").json()] and client.get(f"{b}/files.zip").status_code == 200
