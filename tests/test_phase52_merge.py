"""Two people work on their own computers in the same project, and one file brings their work together."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningStage, StudyStatus
from meta_engine.pipeline.fulltext import keep_pdf, resolve_pdf_path
from meta_engine.pipeline.pdf_parser import parse_pdf
from tests.test_phase9_review_flow import _seed, _study_of
from tests.test_phase35_backup import _app, _pdf, _send

QUOTE = "7 or 9 or 50 or 51 of 100 died"


def _doc(db: Database, report: str):
    return parse_pdf(resolve_pdf_path(db, db.get_report(report)))


class Side:
    def __init__(self, folder: Path, pid: str, who: str) -> None:
        self.client, self.path, self.pid, self.who = _app(folder), folder / "t.db", pid, who

    def db(self) -> Database:
        return Database(self.path)

    def decide(self, study: str, decision: str, stage: str = "abstract", **more):
        r = self.client.post(f"/api/projects/{self.pid}/decisions", json={"study_id": study, "stage": stage, "decision": decision, "reviewer_id": self.who} | more)
        assert r.status_code == 200, r.text

    def take(self, other: Side, how: str = "merge") -> dict:
        saved = other.client.get(f"/api/projects/{self.pid}/backup.dalil").content
        seen = _send(self.client, saved).json()
        done = self.client.post(f"/api/backups/{seen['id']}", json={how: True})
        assert done.status_code == 200, done.text
        assert not list((self.path.parent / "backups").glob("sending-*")) and not list((self.path.parent / "backups").glob("waiting-*"))
        with self.db() as db:
            assert db.integrity_check() == "ok" and not db.foreign_key_check()
        return {"seen": seen["merge"], **done.json()}


@pytest.fixture
def two(tmp_path):
    db, pid, raw, reviewer = _seed(tmp_path / "a" / "t.db") if (tmp_path / "a").mkdir() is None else None  # type: ignore[misc]
    papers = {k: _study_of(db, pid, r) for k, r in raw.items()}
    create_outcome_fields(db, pid, "Death", OutcomeType.BINARY)
    fields = [f.field_id for f in db.list_extraction_fields(pid)]
    from meta_engine.core.models import Reviewer, ReviewerRole
    second = db.create_reviewer(Reviewer(project_id=pid, display_name="Ben", role=ReviewerRole.REVIEWER_A)).reviewer_id
    db.close()
    a = Side(tmp_path / "a", pid, reviewer)
    (tmp_path / "b").mkdir()
    _seed(tmp_path / "b" / "t.db")[0].close()  # this computer has a project of its own
    b = Side(tmp_path / "b", pid, second)
    seen = _send(b.client, a.client.get(f"/api/projects/{pid}/backup.dalil").content).json()
    assert b.client.post(f"/api/backups/{seen['id']}", json={}).status_code == 200
    return a, b, papers, fields


def _content(s: Side) -> dict:
    """Everything that matters, without the notes about files and merging."""
    with s.db() as db:
        return {
            "events": sorted((e.event_id, e.decision.value) for e in db.list_screening_events(s.pid, include_waiting=True)), "status": {p.study_id: p.status.value for p in db.list_canonical_studies(s.pid)},
            "values": {k: (v.raw_value, v.verified_by_reviewer_id) for k, v in db.map_effective_extraction_values(s.pid).items()},
            "history": sorted((e.entity_type, e.entity_id, e.action, e.created_at) for e in db.list_audit_events(s.pid) if e.entity_type not in ("project_backup", "project_merge", "project_name")),
        }


def test_the_work_of_both_comes_together(two) -> None:
    a, b, p, _ = two
    a.decide(p["a"], "include")
    b.decide(p["b"], "exclude", rule_code="E1")
    came = a.take(b)
    assert came["merged"]["decisions"] == came["seen"]["decisions"] == 1 and came["merged"]["both"] == [] and came["merged"]["disagree"] == 0
    with a.db() as db:
        status = {s.study_id: s.status for s in db.list_canonical_studies(a.pid)}
    assert status[p["a"]] == StudyStatus.NEEDS_FULLTEXT and status[p["b"]] == StudyStatus.EXCLUDED_ABSTRACT
    b.take(a)
    assert _content(a) == _content(b)  # both now have the same review
    once = _content(a)
    assert a.take(b)["seen"]["history"] <= 1 and _content(a) == once  # and nothing comes in twice
    assert Path(came["kept"]).is_file()


def test_two_people_who_disagree_settle_it(two) -> None:
    a, b, p, _ = two
    a.decide(p["a"], "include")
    b.decide(p["a"], "exclude", rule_code="E1")
    assert a.take(b)["merged"]["disagree"] == 1
    with a.db() as db:
        assert db.get_canonical_study(p["a"]).status == StudyStatus.UNCERTAIN
    assert "conflict" in json.dumps(a.client.get(f"/api/projects/{a.pid}/screening").json())


def test_the_same_person_twice_is_named(two) -> None:
    a, b, p, _ = two
    b.who = a.who
    a.decide(p["a"], "include")
    b.decide(p["a"], "exclude", rule_code="E1")
    came = a.take(b)["merged"]
    assert len(came["both"]) == 1 and "“include” here and “exclude” in the file" in came["both"][0]
    with a.db() as db:
        assert db.get_canonical_study(p["a"]).status == StudyStatus.EXCLUDED_ABSTRACT


def test_values_pdfs_and_versions(two) -> None:
    from meta_engine.pipeline.extractor import record_human_verification
    a, b, p, f = two
    for side, value in ((a, "7"), (b, "9")):
        with side.db() as db:
            report = keep_pdf(db, side.pid, p["a"], _pdf(QUOTE)).report_id
            record_human_verification(db, side.pid, f[0], side.who, report_id=report, raw_value=value, source_quote=QUOTE, page_number=1, parsed_doc=_doc(db, report))
            if side is b:
                record_human_verification(db, side.pid, f[1], side.who, report_id=report, raw_value="100", source_quote=QUOTE, page_number=1, parsed_doc=_doc(db, report))
    with b.db() as db:
        keep_pdf(db, b.pid, p["b"], _pdf("only here"))
    came = a.take(b)["merged"]
    assert came["values"] == 2 and len(came["both"]) == 1 and "“7” here and “9” in the file" in came["both"][0]
    with a.db() as db:
        values = {k[1]: v for k, v in db.map_effective_extraction_values(a.pid).items()}
        assert values[f[0]].raw_value == "9" and values[f[0]].version_number == 2 and values[f[1]].raw_value == "100"
        reports = [r for r in db.list_reports(a.pid) if r.pdf_path]
        assert len(reports) == 2 and all((a.path.parent / r.pdf_path).is_file() for r in reports)


def test_what_both_made_alike_becomes_one(two) -> None:
    from meta_engine.core.models import Reviewer, ReviewerRole
    a, b, *_ = two
    for side in (a, b):
        with side.db() as db:
            create_outcome_fields(db, side.pid, "Pain", OutcomeType.CONTINUOUS)
            db.create_reviewer(Reviewer(project_id=side.pid, display_name="Cleo", role=ReviewerRole.REVIEWER_B))
    a.take(b)
    with a.db() as db:
        names = [x.name for x in db.list_extraction_fields(a.pid)]
        assert len(names) == len(set(names)) and sum(r.display_name == "Cleo" for r in db.list_reviewers(a.pid)) == 1


RIS = "TY  - JOUR\nTI  - A new trial of zinc lozenges\nAU  - Novak, J\nPY  - 2024\nDO  - 10.5555/new1\nAB  - Zinc for colds.\nER  - \n"


def test_a_paper_that_both_found_counts_once(two) -> None:
    a, b, *_ = two
    for side in (a, b):
        r = side.client.post(f"/api/projects/{side.pid}/import?name=x.ris&source=scopus", content=RIS.encode(), headers={"Content-Type": "application/octet-stream"})
        assert r.status_code == 200, r.text
    with a.db() as db:
        before = len(db.list_canonical_studies(a.pid))
        new = next(s for s in db.list_canonical_studies(a.pid) if s.doi == "10.5555/new1").study_id
    with b.db() as db:
        theirs = next(s for s in db.list_canonical_studies(b.pid) if s.doi == "10.5555/new1").study_id
    assert theirs != new
    b.decide(theirs, "include")
    assert a.take(b)["merged"]["papers"] == 0
    with a.db() as db:
        assert len(db.list_canonical_studies(a.pid)) == before and db.get_canonical_study(new).status == StudyStatus.NEEDS_FULLTEXT
        log = [e for e in db.list_dedup_log(a.pid) if e.canonical_study_id == new]
        assert len(log) == 2 and [e.match_method for e in log].count("primary") == 1
        assert len([r for r in db.list_reports(a.pid) if r.doi == "10.5555/new1"]) <= 1
    assert a.client.get(f"/api/projects/{a.pid}/prisma.svg").status_code == 200


def test_two_independent_reviewers(two) -> None:
    a, b, p, f = two
    with a.db() as db:
        name = db.get_reviewer(a.who).display_name
    assert a.client.post(f"/api/projects/{a.pid}/double", json={"on": True, "names": [name, "Ben"], "values": True, "bias": True}).status_code == 200
    b.take(a)
    a.decide(p["a"], "include")
    b.decide(p["a"], "include")
    b.decide(p["b"], "exclude", rule_code="E1")
    from meta_engine.web import double_values
    for side, second in ((a, "50"), (b, "51")):
        with side.db() as db:
            report = keep_pdf(db, side.pid, p["a"], _pdf(QUOTE)).report_id
            for field, value in ((f[0], "7"), (f[1], second)):
                assert double_values.save(db, side.pid, field, side.who, report_id=report, research_study_id=None, raw_value=value, source_quote=QUOTE, page_number=1, parsed_doc=_doc(db, report)) is None
    came = a.take(b)["merged"]
    assert came["differ"] == 1 and came["disagree"] == 0 and came["values"] == 2
    with a.db() as db:
        assert db.get_canonical_study(p["a"]).status == StudyStatus.NEEDS_FULLTEXT
        assert db.get_canonical_study(p["b"]).status == StudyStatus.PENDING_SCREEN  # the other one has not decided yet, and cannot see it
        assert len(db.list_screening_events(a.pid, stage=ScreeningStage.ABSTRACT)) == 2
        values = {k[1]: v for k, v in db.map_effective_extraction_values(a.pid).items()}
        assert values[f[0]].raw_value == "7" and f[1] not in values
    stage = a.client.get(f"/api/projects/{a.pid}/double").json()["stages"][0]
    assert stage["both"] == 1 and stage["same"] == 1


def test_the_later_plan_counts(two) -> None:
    a, b, *_ = two
    for side, words in ((a, "First question"), (b, "Second question")):
        with side.db() as db:
            pr = db.get_project(side.pid)
            db.create_protocol_version(project_id=side.pid, research_question=words, pico=pr.pico, criteria=pr.criteria)
    came = a.take(b)["merged"]
    assert any("protocol" in x for x in came["both"])
    with a.db() as db:
        assert db.get_project(a.pid).research_question == "Second question"
        assert [v.version_number for v in db.list_protocol_versions(a.pid)] == list(range(1, len(db.list_protocol_versions(a.pid)) + 1))


def test_other_projects_and_damage_change_nothing(two, tmp_path, monkeypatch) -> None:
    from meta_engine.web import backup
    a, b, p, _ = two
    with b.db() as db:
        own = next(x.project_id for x in db.list_projects() if x.project_id != b.pid)
    seen = _send(a.client, b.client.get(f"/api/projects/{own}/backup.dalil").content).json()
    assert seen["merge"] is None and a.client.post(f"/api/backups/{seen['id']}", json={"merge": True}).status_code == 400
    a.decide(p["a"], "include")
    b.decide(p["b"], "include")
    before = _content(a)

    def broken(*_):
        raise RuntimeError("full disk")
    monkeypatch.setattr(backup.double_values, "confirm_alike", broken)
    seen = _send(a.client, b.client.get(f"/api/projects/{a.pid}/backup.dalil").content).json()
    with pytest.raises(RuntimeError):
        a.client.post(f"/api/backups/{seen['id']}", json={"merge": True})
    assert _content(a) == before
