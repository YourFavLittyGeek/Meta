"""A second reading of full texts, learning from decisions there, decisions to look at again, and how often Murph was right. All papers are made up."""

from __future__ import annotations

import pytest

from meta_engine.core.db import Database
from meta_engine.core.models import PICO, Criteria, Criterion, Project, ScreeningEvent, ScreeningStage, ScreeningVerdict
from meta_engine.pipeline.fulltext import decide
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.web import autopilot, criteria_check, screen_review
from tests.test_phase18_autopilot import QUOTE, SEARCH, _done, _project, auto, whole_paper  # noqa: F401
from tests.test_phase74_screening_help import many  # noqa: F401

AGAINST = [{"question": "1", "answer": "does not fit", "quote": QUOTE, "page": 2}]


@pytest.mark.parametrize("second,expected", [({"verdict": "exclude"}, "exclude"), ({"verdict": "keep", "reason": "Table 1 says adults."}, "uncertain"), ({"verdict": "unsure"}, "uncertain"), ({"verdict": "perhaps"}, "uncertain")])
def test_both_readings_of_a_full_text_must_agree(second, expected) -> None:
    asked = []

    def ask(prompt, schema):
        if told := whole_paper(prompt, schema, "exclude"):
            return schema.model_validate_json(told)
        asked.append(prompt)
        if schema.__name__ == "_Answers":
            return schema.model_validate({"answers": [{"question": "1", "answer": "does not fit", "quote": "We studied 100 children", "page": 1}]})
        try:
            return schema.model_validate(second)
        except ValueError as exc:
            raise ValueError("The AI gave an answer that could not be read.") from exc

    doc = ParsedDocument(source_path="x.pdf", parser_name="test", total_pages=1, pages=[ParsedPage(page_number=1, markdown="We studied 100 children in Egypt.")])
    found = criteria_check.look(doc, Project(title="T", pico=PICO(population="Adults"), criteria=Criteria()), ask, twice=True)
    assert criteria_check.suggestion(found)[0] == expected and len(asked) == 2 and "We studied 100 children” (page 1)" in asked[1]
    assert found["second"]["reason"] == second.get("reason", "")

    def broken(prompt, schema):
        if schema.__name__ != "_Second":
            return ask(prompt, schema)
        raise ValueError("No connection") from RuntimeError("gone")

    with pytest.raises(ValueError, match="No connection"):  # a broken connection is not an answer
        criteria_check.look(doc, Project(title="T", pico=PICO(population="Adults"), criteria=Criteria()), broken, twice=True)


@pytest.fixture
def full(auto):  # noqa: F811
    """One paper with a PDF at the full-text stage."""
    client, ai, path = auto
    base = _project(client)
    reviewer = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    client.post(f"{base}/auto/run", json=SEARCH)
    state = _done(client, base)
    client.post(f"{base}/auto/screening", json={"reviewer_id": reviewer, "decisions": [{"id": r["id"], "decision": r["ai"]["decision"]} for r in state["records"]]})
    _done(client, base)
    return client, ai, path, base, reviewer, next(p for p in client.get(f"{base}/fulltext").json() if p["has_pdf"])


def _check(client, base, paper):
    client.post(f"{base}/fulltext/criteria", json={"id": paper["id"], "consent": True})
    assert not _done(client, base)["job"]["error"]
    return next(p for p in client.get(f"{base}/fulltext").json() if p["id"] == paper["id"])["checked"]


def test_a_decision_against_the_evidence_is_asked_about_once(full) -> None:
    client, ai, path, base, reviewer, paper = full
    ai.answers, ai.opinion = AGAINST, "exclude"
    checked = _check(client, base, paper)
    assert checked["decision"] == "exclude" and checked["second"] == {"agrees": True, "reason": "It is true."}
    say = {"study_id": paper["id"], "stage": "fulltext", "reviewer_id": reviewer}
    assert client.get(f"{base}/doubts").json() == []  # nothing is said before the decision
    client.post(f"{base}/decisions", json={**say, "decision": "include", "note": "Adults as well"})
    doubt, = client.get(f"{base}/doubts").json()
    assert doubt["id"] == paper["id"] and QUOTE in doubt["why"]
    assert any("to look at again" in i["text"] for g in client.get(f"{base}/final-check").json()["groups"] for i in g["items"])
    assert client.post(f"{base}/doubts", json={"event": "other"}).status_code == 400
    assert client.post(f"{base}/doubts", json={"event": doubt["event"]}).json() == [] == client.get(f"{base}/doubts").json()

    score = client.get(f"{base}/screening-score").json()["fulltext"]
    assert (score["papers"], score["kept"], score["found"]) == (1, 1, 0)
    with Database(path) as db:
        pid = base.rsplit("/", 1)[1]
        told = criteria_check.examples(db, pid)
        assert QUOTE in told and "The reviewer's decision: include. Adults as well" in told
        assert any("In 1 paper screened by full text" in s for s in screen_review.sentences(db, pid))
        ai.prompts.clear()
    _check(client, base, paper)
    assert "EARLIER DECISIONS" in ai.prompts[0]


def test_an_excluded_abstract_that_fits_is_asked_about(many) -> None:  # noqa: F811
    client, _, path, base, reviewer, state = many
    pid, paper = base.rsplit("/", 1)[1], next(r for r in state["records"] if r["ai"]["decision"] == "include")
    with Database(path) as db:
        said = db.list_screening_events(pid, study_id=paper["id"])[-1]
        db.append_screening_event(ScreeningEvent(**said.model_dump(exclude={"event_id", "created_at", "rationale"}), rationale="Condition: met. f\nIt fits."))
        decide(db, pid, reviewer, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, paper["id"])
        assert [d["id"] for d in screen_review.doubts(db, pid)] == [paper["id"]]
        decide(db, pid, reviewer, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, paper["id"])
        assert screen_review.doubts(db, pid) == []
        decide(db, pid, reviewer, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, paper["id"])
        db.append_audit_event(project_id=pid, entity_type="double_screening", entity_id=pid, action="set", payload={"reviewers": [reviewer, "x"], "since": "2999"})
        assert screen_review.doubts(db, pid) == [] and criteria_check.examples(db, pid) == ""  # it would tell one reviewer what the AI thinks


def test_how_often_murph_was_right(many) -> None:  # noqa: F811
    client, _, path, base, reviewer, state = many
    pid = base.rsplit("/", 1)[1]
    out = [r["id"] for r in state["records"] if r["ai"]["decision"] == "exclude"]
    kept = [r["id"] for r in state["records"] if r["ai"]["decision"] == "include"]
    with Database(path) as db:
        assert screen_review.sentences(db, pid) == [] and screen_review.score(db, pid)["abstracts"]["interval"] is None
        for i in kept + out:
            decide(db, pid, reviewer, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE if i in kept or i == out[0] else ScreeningVerdict.EXCLUDE, i)
        s = screen_review.score(db, pid)
        assert {k: s["abstracts"][k] for k in ("papers", "kept", "found", "out", "set_aside", "same")} == {"papers": 15, "kept": 4, "found": 3, "out": 11, "set_aside": 11, "same": 14}
        assert s["abstracts"]["kappa"] == pytest.approx(0.8148, abs=1e-3) and s["blind"]["papers"] == 0  # by hand: (14/15 - 0.64) / (1 - 0.64)
        db.append_audit_event(project_id=pid, entity_type="practice_abstracts", entity_id=pid, action="started", payload={"ids": [out[0], kept[0]]})
        for i, said in ((out[0], "exclude"), (kept[0], "uncertain")):
            db.append_audit_event(project_id=pid, entity_type="practice_abstracts", entity_id=pid, action="answered", payload={"id": i, "decision": said})
        db.append_audit_event(project_id=pid, entity_type="practice_abstracts", entity_id=pid, action="finished", payload={})
        assert {k: screen_review.score(db, pid)["blind"][k] for k in ("papers", "kept", "found", "out", "set_aside")} == {"papers": 2, "kept": 1, "found": 1, "out": 1, "set_aside": 1}  # the first answers, not the final ones
        text = " ".join(screen_review.sentences(db, pid))
        assert "the AI had kept 3 (75%" in text and "could see the suggestions" in text
