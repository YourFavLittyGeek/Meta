"""Regression tests for the defects confirmed in the final independent review of P2.

Each test fails on df8069c and names its finding in
research/document_ingestion_p2/final_independent_review/CONFIRMED_DEFECTS_AND_FIXES.md.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from unittest import mock

import pytest

from meta_engine.core.db import Database
from meta_engine.core.migrations import MIGRATIONS, Migration, MigrationError, get_schema_version, migrate_database
from meta_engine.core.models import Project, Report, Reviewer, ReviewerRole
from meta_engine.documents import (
    AnchorKind,
    DocumentFormat,
    EvidenceAnchor,
    ExtractionCompleteness,
    HumanVerificationStatus,
    ParseStatus,
    compute_sha256,
    get_canonical_document,
    get_latest_run_status,
    ingest_jats_document,
    parse_jats_xml,
    pdf_to_canonical,
    read_source_bytes,
    record_human_verification_status,
    register_source_document,
    resolve_anchor,
)
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage


def article(front: str = "", body: str = "", back: str = "", tail: str = "", title: str = "A trial") -> bytes:
    head = f"<title-group><article-title>{title}</article-title></title-group>" if title else ""
    return (
        f'<article article-type="research-article"><front><article-meta>{head}{front}</article-meta></front>'
        f"<body>{body}</body><back>{back}</back>{tail}</article>"
    ).encode()


def table(inner: str) -> str:
    return f'<sec><title>Results</title><table-wrap id="t1">{inner}</table-wrap></sec>'


def author(surname: str, given: str = "Ann") -> str:
    return f'<contrib contrib-type="author"><name><surname>{surname}</surname><given-names>{given}</given-names></name></contrib>'


def cell_state(cell: str, expected: str) -> str:
    raw = article(body=table(f"<table><tr><td>{cell}</td></tr></table>"))
    anchor = parse_jats_xml(raw).tables[0].cells[0].anchor
    return resolve_anchor(raw, anchor, expected_text=expected).state.value


# --- Numbers keep their meaning (D01) ---


def test_superscripts_and_line_breaks_never_merge_into_numbers() -> None:
    raw = article(body=table("<table><tr><td>45<sup>1</sup></td><td>10<sup>-5</sup></td><td>12<break/>34</td><td><p>5</p><p>6</p></td></tr></table>")
                  + "<sec><title>M</title><p>We used 10<sup>5</sup> cells.</p></sec>")
    doc = parse_jats_xml(raw)
    assert [c.text for c in doc.tables[0].cells] == ["45^{1}", "10^{-5}", "12 34", "5 6"]
    assert doc.sections[1].blocks[0].text == "We used 10^{5} cells."


# --- Anchors (D02, D03, D04) ---


@pytest.mark.parametrize(("cell", "expected", "state"), [
    ("15.2", "15.2", "verified"),
    ("15.2 (3.1)", "3.1", "verified"),
    ("1.41 [1.17, 1.70]", "1.70", "verified"),
    ("1.2-3.4", "3.4", "verified"),
    ("CD4<sup>+</sup> cells", "CD4+ cells", "verified"),
    ("15.2", "5", "ambiguous"),
    ("15.2", "15", "ambiguous"),
    ("-0.5", "0.5", "ambiguous"),
    ("(\u22120.5)", "0.5", "ambiguous"),
    ("1,753,205", "753", "ambiguous"),
    ("45<sup>1</sup>", "451", "ambiguous"),
    ("10<sup>-5</sup>", "10", "ambiguous"),
    ("5 of 5", "5", "ambiguous"),
    ("10\u2075", "105", "invalid"),
    ("15.2", "99", "invalid"),
])
def test_a_number_is_only_verified_as_a_whole(cell: str, expected: str, state: str) -> None:
    assert cell_state(cell, expected) == state


def test_a_location_without_text_is_not_verified() -> None:
    raw = article()
    anchor = EvidenceAnchor(source_sha256=compute_sha256(raw), anchor_kind=AnchorKind.XML_XPATH, xpath="/article[1]")
    assert resolve_anchor(raw, anchor).state.value == "unverified"


def test_an_excerpt_that_occurs_twice_is_ambiguous() -> None:
    raw = article(body="<sec><title>R</title><p>We saw 7 events, then 7 more.</p></sec>")
    anchor = parse_jats_xml(raw).sections[0].blocks[0].anchor.model_copy(update={"source_text": "7"})
    assert resolve_anchor(raw, anchor).state.value == "ambiguous"


def test_every_anchor_the_parser_creates_resolves() -> None:
    raw = article(
        front=f'<contrib-group>{author("Doe")}</contrib-group><abstract><p>Short.</p></abstract>',
        body='<sec><title>Methods</title><p>Methods were good. Methods again.</p><list><list-item><p>a</p></list-item><list-item><p>b</p></list-item></list></sec>'
             + table("<label>Table 1</label><table><tr><td>45<sup>a</sup></td></tr></table>") + "<sec><title>Long</title><p>" + "word " * 300 + "</p></sec>",
        back='<ack><p>Thanks.</p></ack><ref-list><ref id="r1"><mixed-citation>Doe 2020</mixed-citation></ref></ref-list>',
    )
    doc = parse_jats_xml(raw)
    found: list[dict] = []

    def collect(value: object) -> None:
        if isinstance(value, dict):
            if "anchor_kind" in value:
                found.append(value)
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(doc.model_dump(mode="json"))
    states = {a["xpath"]: resolve_anchor(raw, EvidenceAnchor(**a)).state.value for a in found if a["source_text"]}
    assert len(states) >= 14
    assert set(states.values()) == {"verified"}, states


def test_a_pdf_table_is_not_vouched_for_by_its_page() -> None:
    parsed = ParsedDocument(source_path="x.pdf", parser_name="pypdf", total_pages=1, pages=[ParsedPage(page_number=1, markdown="Page text.", tables=["a | b"])])
    doc = pdf_to_canonical(parsed, source_sha256=compute_sha256(b"pdf"), byte_size=3)
    text, tbl = doc.sections[0].blocks
    pages = {1: "Page text."}
    assert resolve_anchor(b"pdf", text.anchor, page_texts=pages).state.value == "verified"
    assert resolve_anchor(b"pdf", tbl.anchor, page_texts=pages).state.value == "unverified"


# --- Metadata belongs to the right article (D05, D06) ---


def test_reviewers_and_cited_papers_do_not_become_this_paper() -> None:
    review = f'<sub-article article-type="reviewer-report"><front-stub><article-id pub-id-type="doi">10.1/review</article-id><contrib-group>{author("Reviewer")}</contrib-group></front-stub><body><sec><title>Funding</title><p>x</p></sec></body></sub-article>'
    refs = "<ref-list><ref><element-citation><article-title>Cited paper</article-title></element-citation></ref></ref-list>"
    doc = parse_jats_xml(article(front=f"<contrib-group>{author('Doe')}</contrib-group>", back=refs, tail=review, title=""))
    assert [a.surname for a in doc.authors] == ["Doe"]
    assert doc.title == "" and "title" in doc.not_located
    assert doc.doi is None
    assert doc.funding_statements == []
    assert any("nested article" in w for w in doc.warnings)


def test_a_file_with_several_articles_is_refused_and_a_wrapped_one_is_read() -> None:
    one = article(front=f"<contrib-group>{author('Doe')}</contrib-group>")
    assert parse_jats_xml(b"<pmc-articleset>" + one + one + b"</pmc-articleset>").parse_status == ParseStatus.FAILED
    assert parse_jats_xml(b"<html><body><p>No article</p></body></html>").parse_status == ParseStatus.FAILED
    wrapped = b"<pmc-articleset>" + one + b"</pmc-articleset>"
    doc = parse_jats_xml(wrapped)
    assert (doc.title, len(doc.authors)) == ("A trial", 1)
    assert resolve_anchor(wrapped, doc.authors[0].anchor).state.value == "verified"


def test_a_study_group_stays_the_author_and_its_members_are_collaborators() -> None:
    group = f'<contrib contrib-type="author"><collab>TRIAL Group<contrib-group>{author("Member")}</contrib-group></collab></contrib>'
    doc = parse_jats_xml(article(front=f"<contrib-group>{author('Doe')}{group}</contrib-group>"))
    assert [(a.name, a.role) for a in doc.authors] == [("Ann Doe", "author"), ("TRIAL Group", "corporate_author")]
    assert [(c.name, c.role) for c in doc.other_contributors] == [("Ann Member", "collaborator")]


# --- Nothing is dropped silently (D07, D08, D09) ---


def test_text_outside_ordinary_sections_is_kept() -> None:
    back = (
        "<ack><p>ACK</p></ack><sec><title>Funding</title><p>FUND</p></sec>"
        '<app-group><app id="a1"><title>Appendix</title><p>APPENDIX</p></app></app-group>'
        '<notes notes-type="COI-statement"><title>Competing interests</title><p>COI</p></notes>'
    )
    body = "<p>LEAD</p><list><list-item><p>ITEM</p></list-item></list><sec><title>S</title><boxed-text><p>BOX" + "x" * 1500 + "END</p></boxed-text><weird>" + "y" * 1500 + "TAIL</weird></sec>"
    doc = parse_jats_xml(article(body=body, back=back))
    dumped = doc.model_dump_json()
    for text in ("ACK", "FUND", "APPENDIX", "COI", "LEAD", "ITEM", "xEND", "yTAIL"):
        assert text in dumped, text
    assert [s.kind for s in doc.back_sections] == ["ack", "", "app", "notes"]
    assert doc.funding_statements == ["Funding FUND"] and doc.coi_statements == ["Competing interests COI"]
    assert "APPENDIX" in doc.to_markdown_view()


@pytest.mark.parametrize(("title", "field"), [
    ("Ethics approval", "ethics_statements"), ("Ethical considerations", "ethics_statements"),
    ("Competing interests", "coi_statements"), ("Conflicts of interest", "coi_statements"), ("Declaration of competing interest", "coi_statements"),
    ("Funding", "funding_statements"), ("Grants", "funding_statements"),
])
def test_usual_statement_headings_are_recognized(title: str, field: str) -> None:
    assert len(getattr(parse_jats_xml(article(body=f"<sec><title>{title}</title><p>Text.</p></sec>")), field)) == 1


def test_run_in_statement_footnotes_and_awards_are_recognized() -> None:
    doc = parse_jats_xml(article(
        front="<author-notes><fn><p><bold>Competing Interests: </bold>None.</p></fn><fn><p>We thank the funding agency.</p></fn></author-notes>"
              "<funding-group><award-group><funding-source>NIH</funding-source><award-id>R01</award-id></award-group></funding-group>"))
    assert doc.coi_statements == ["Competing Interests: None."]
    assert doc.funding_statements == ["NIH R01"]


def test_not_finding_a_statement_is_reported_as_not_located() -> None:
    assert {"funding", "conflicts_of_interest", "ethics"} <= set(parse_jats_xml(article()).not_located)


def test_tables_keep_head_rows_plain_notes_and_every_grid() -> None:
    doc = parse_jats_xml(article(body=table(
        "<table><thead><tr><td>Head</td></tr></thead><tbody><tr><td>1</td></tr></tbody></table><table><tr><td>Second</td></tr></table>"
        "<table-wrap-foot><p>Values are n (%).</p><fn><p>Note a.</p></fn></table-wrap-foot>")))
    tbl = doc.tables[0]
    assert [(c.text, c.is_header, c.row) for c in tbl.cells] == [("Head", True, 1), ("1", False, 2), ("Second", False, 3)]
    assert tbl.footnotes == ["Values are n (%).", "Note a."]


def test_a_table_that_is_only_a_picture_is_never_complete() -> None:
    sections = "<sec><title>A</title><p>a</p></sec>" + table("<graphic/>")
    refs = "<ref-list><ref><mixed-citation>r</mixed-citation></ref></ref-list>"
    doc = parse_jats_xml(article(front=f"<contrib-group>{author('Doe')}</contrib-group>", body=sections, back=refs))
    assert doc.extraction_completeness == ExtractionCompleteness.PARTIAL
    assert any("no readable cells" in w for w in doc.warnings)


# --- Hostile XML (D10, D11) ---


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-16-le"])
def test_entities_are_refused_in_every_encoding(encoding: str) -> None:
    xml = '<!DOCTYPE article [<!ENTITY a "x">]><article><front><article-meta><title-group><article-title>&a;</article-title></title-group></article-meta></front></article>'
    raw = (f'<?xml version="1.0" encoding="{encoding}"?>' + xml).encode(encoding)
    doc = parse_jats_xml(raw)
    assert doc.parse_status == ParseStatus.FAILED and doc.title == ""


@pytest.mark.parametrize("span", ["99999999999", "100000", "\u00b2", "-3", "0"])
def test_hostile_or_invalid_spans_are_bounded_and_reported(span: str) -> None:
    doc = parse_jats_xml(article(body=table(f'<table><tr><td rowspan="{span}" colspan="{span}">1</td></tr></table>')))
    assert doc.tables[0].col_count <= 1000
    assert any("merged cells" in w for w in doc.warnings)


# --- Storage, transactions and projects (D12 to D15) ---


@pytest.fixture
def store(tmp_path: Path):
    with Database(tmp_path / "m.db") as db:
        a = db.create_project(Project(title="A", research_question="q"))
        b = db.create_project(Project(title="B", research_question="q"))
        yield db, a.project_id, b.project_id


def register(db: Database, pid: str, content: bytes, **kw):
    return register_source_document(db.conn, db.db_path, project_id=pid, report_id=kw.pop("report_id", None), content=content, fmt=kw.pop("fmt", DocumentFormat.JATS_XML), **kw)


def count(db: Database, sql: str) -> int:
    return db.conn.execute(sql).fetchone()[0]


def test_nothing_is_committed_for_a_caller_without_a_transaction(store) -> None:
    db, a, _ = store
    register(db, a, b"x")
    db.conn.rollback()
    ingest_jats_document(db.conn, db.db_path, project_id=a, report_id=None, content=article())
    db.conn.rollback()
    assert count(db, "SELECT COUNT(*) FROM source_documents") == count(db, "SELECT COUNT(*) FROM extraction_runs") == 0
    with pytest.raises(sqlite3.IntegrityError):
        register(db, "missing", b"x")
    assert not db.conn.in_transaction  # no lock is left behind


def test_documents_cannot_be_linked_across_projects(store) -> None:
    db, a, b = store
    foreign_report = db.create_report(Report(project_id=b, title="B's"))
    foreign_source = register(db, b, b"parent")
    db.conn.commit()
    for kw in ({"report_id": foreign_report.report_id}, {"parent_source_id": foreign_source.source_document_id}):
        with pytest.raises(sqlite3.IntegrityError, match="Cross-project"):
            register(db, a, b"child", **kw)
    assert not list((db.db_path.parent / "sources" / a).glob("*"))


def test_verification_needs_a_document_of_the_same_project(store) -> None:
    db, a, b = store
    person = db.create_reviewer(Reviewer(project_id=a, display_name="P", role=ReviewerRole.REVIEWER_A))
    _, doc = ingest_jats_document(db.conn, db.db_path, project_id=b, report_id=None, content=article())
    for canonical_id in (doc.canonical_id, "missing"):
        with pytest.raises(ValueError, match="not found in project"):
            record_human_verification_status(db.conn, project_id=a, canonical_id=canonical_id, reviewer_id=person.reviewer_id, status=HumanVerificationStatus.VERIFIED)
    assert count(db, "SELECT COUNT(*) FROM audit_events WHERE action = 'human_verification'") == 0
    assert get_canonical_document(db.conn, doc.canonical_id, project_id=a) is None
    assert get_canonical_document(db.conn, doc.canonical_id, project_id=b) is not None


def test_one_supplement_can_belong_to_two_papers(store) -> None:
    db, a, _ = store
    papers = [register(db, a, name) for name in (b"paper 1", b"paper 2")]
    linked = [register(db, a, b"data", fmt=DocumentFormat.SUPPLEMENT, parent_source_id=p.source_document_id) for p in papers]
    assert [s.parent_source_id for s in linked] == [p.source_document_id for p in papers]
    again = register(db, a, b"data", fmt=DocumentFormat.SUPPLEMENT, parent_source_id=papers[1].source_document_id)
    assert again.source_document_id == linked[1].source_document_id
    assert read_source_bytes(db.db_path, linked[0]) == read_source_bytes(db.db_path, linked[1]) == b"data"


def test_failed_run_survives_when_caught_inside_the_transaction(store) -> None:
    db, a, _ = store
    source = register(db, a, article())
    db.conn.commit()
    with db.transaction(), mock.patch("meta_engine.documents.service.parse_jats_xml", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            ingest_jats_document(db.conn, db.db_path, project_id=a, report_id=None, content=article())
    assert get_latest_run_status(db.conn, source.source_document_id) == "failed"


def test_parallel_registration_gives_one_record_and_intact_versions(store) -> None:
    db, a, _ = store
    errors: list[Exception] = []

    def work(i: int) -> None:
        try:
            with Database(db.db_path) as own:
                for content in (b"same", f"own {i}".encode()):
                    with own.transaction():
                        register(own, a, content)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    versions = [r[0] for r in db.conn.execute("SELECT document_version FROM source_documents ORDER BY document_version")]
    assert versions == list(range(1, 8))
    assert len(list((db.db_path.parent / "sources" / a).iterdir())) == 7  # and no temporary files


# --- Migration ---


def test_v1_database_upgrades_once_and_a_failed_upgrade_changes_nothing(tmp_path: Path) -> None:
    conn = sqlite3.connect(tmp_path / "old.db")
    migrate_database(conn, migrations=MIGRATIONS[:1])
    conn.execute("INSERT INTO projects (project_id, title, pico_json, criteria_json, created_at) VALUES ('p', 'Kept', '{}', '{}', 'now')")
    conn.commit()

    def broken(c: sqlite3.Connection) -> None:
        MIGRATIONS[1].apply(c)
        raise RuntimeError("power cut")

    with pytest.raises(MigrationError):
        migrate_database(conn, migrations=(MIGRATIONS[0], Migration(version=2, name="broken", apply=broken)))
    assert get_schema_version(conn) == 1
    assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name LIKE '%source_doc%' OR name LIKE '%canonical_documents%'").fetchone()[0] == 0
    assert migrate_database(conn) == [2]
    assert migrate_database(conn) == []
    assert conn.execute("SELECT title FROM projects").fetchone()[0] == "Kept"
    assert json.loads(conn.execute("SELECT payload_json FROM audit_events WHERE entity_id = 'v2'").fetchone()[0])["from_version"] == 1
    conn.close()
