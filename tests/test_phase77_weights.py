"""The AI's own opinion, how much each criterion counts, and whether a sentence proves its point. All papers are made up."""

from __future__ import annotations

import pytest

from meta_engine.core.models import PICO, CanonicalStudy, Criteria, Criterion, Project
from meta_engine.pipeline import judge
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.pipeline.screener import ScreeningResultItem, build_screening_prompt, settle_proposal
from meta_engine.web import criteria_check
from tests.test_phase18_autopilot import QUOTE, auto, whole_paper  # noqa: F401
from tests.test_phase74_screening_help import many  # noqa: F401
from tests.test_phase75_looking_back import _check, full  # noqa: F401

F, N, O = "fits", "does not fit", "not reported"


def _found(opinion, *answers, second=None, orders=False):
    """`answers`: (answer, holds) for population, intervention, comparison, outcome, English, and the reason to exclude."""
    names = [("part", "Population", ""), ("part", "Intervention", ""), ("part", "Comparison", ""), ("part", "Outcome", ""), ("include", "Include", "I1"), ("exclude", "Exclude", "E1")]
    points = [{"kind": k, "name": n, "code": c, "text": n, "answer": a[0], "holds": a[1], "quote": "q", "page": 1} for (k, n, c), a in zip(names, answers)]
    return {"points": points, "orders": orders, "opinion": {"verdict": opinion} if opinion else None, **({"second": {"agrees": second}} if second is not None else {})}


LEVELS = {"Population": "must", "Intervention": "must", "Comparison": "important", "Outcome": "nice", "I1": "important", "E1": "must"}
Y, C, H, Q = (F, "clear"), (N, "clear"), (N, "hint"), (O, None)


@pytest.mark.parametrize("opinion,answers,expected,why", [
    ("include", (Y, Y, Y, Y, Y, Q), "include", ""),
    ("include", (Y, Y, Y, Q, Q, Q), "include", ""),  # the outcome and the language are often not mentioned
    ("include", (Y, Q, Y, Y, Y, Q), "uncertain", "no sentence for a must: Intervention"),
    ("include", (Y, Y, C, Y, Y, Q), "uncertain", "speaks against this: Comparison"),  # one slip does not exclude a good paper
    ("exclude", (Y, Y, C, Y, Y, Q), "uncertain", "no clear sentence speaks against one of your musts"),
    ("include", (Y, Y, H, Y, Y, Q), "include", ""),  # only a hint against something that is no must
    ("include", (Y, Y, Y, C, Y, Q), "include", ""),  # only nice to have
    ("exclude", (C, Y, Y, Y, Y, Q), "exclude", ""),  # children stay out, whatever else fits
    ("include", (C, Y, Y, Y, Y, Q), "uncertain", "but a sentence speaks against a must: Population"),
    ("unsure", (C, Y, Y, Y, Y, Q), "uncertain", "opinion is unsure"),
    ("exclude", (H, Y, Y, Y, Y, Q), "uncertain", "no clear sentence"),
    ("unsure", (Y, Y, Y, Y, Y, Q), "uncertain", "is not sure"),
    (None, (C, Y, Y, Y, Y, Q), "uncertain", "no usable opinion"),
    ("include", (Q, Q, Q, Q, Q, Q), "uncertain", "no sentence for a must"),
])
def test_opinion_and_levels_together(opinion, answers, expected, why) -> None:
    decision, _, said = criteria_check.weigh(_found(opinion, *answers), LEVELS)
    assert decision == expected and why in said and bool(said) == (expected == "uncertain")


def test_a_reason_a_second_reading_and_orders() -> None:
    against = (Y, Y, Y, Y, Y, ("applies", "clear"))
    assert criteria_check.suggestion(_found("exclude", *against), LEVELS) == ("exclude", "E1")
    assert criteria_check.suggestion(_found("exclude", *against, second=False), LEVELS) == ("uncertain", None)
    assert criteria_check.suggestion(_found("exclude", *against, orders=True), LEVELS) == ("uncertain", None)
    assert criteria_check.suggestion(_found("exclude", *against), LEVELS | {"E1": "important"}) == ("uncertain", None)
    assert criteria_check.suggestion(_found("exclude", Y, Y, C, Y, Y, Q), LEVELS | {"Comparison": "must"}) == ("exclude", None)


@pytest.mark.parametrize("holds,answer,expected", [("clear", N, "exclude"), ("hint", N, "uncertain"), ("wrong", O, "uncertain")])
def test_a_sentence_has_to_prove_its_point(holds, answer, expected) -> None:
    def ask(prompt, schema):
        told = whole_paper(prompt, schema, "exclude", holds)
        return schema.model_validate_json(told) if told else schema.model_validate({"answers": [{"question": "1", "answer": N, "quote": "80 children were studied", "page": 1}]})

    doc = ParsedDocument(source_path="x", parser_name="t", total_pages=1, pages=[ParsedPage(page_number=1, markdown="In another trial 80 children were studied. We enrolled 100 adults.")])
    found = criteria_check.look(doc, Project(title="T", pico=PICO(population="Adults"), criteria=Criteria()), ask)
    point = found["points"][0]
    assert point["answer"] == answer and criteria_check.suggestion(found)[0] == expected
    assert (point["quote"] is None and point["doubt"] == "Something else.") == (holds == "wrong")


TEXT = "Mean age was 46 years (SD 11). We enrolled 100 patients with low mood.\n\nPatients were not blinded to the treatment. Doses of 6 to 12 drops were given to 50 people."


@pytest.mark.parametrize("said,found", [
    ("46 years", "Mean age was 46 years (SD 11)."),
    ("Mean age was 46 years (SD 11) ... enrolled 100 patients with low mood", "Mean age was 46 years (SD 11)."),
    ("Doses of 6-12 drops were given to 50 people", "Doses of 6 to 12 drops were given to 50 people."),
    ("We enrolled 100 patients with a low mood", "We enrolled 100 patients with low mood."),
    ("We enrolled 120 patients with low mood", None),  # another number
    ("Patients were blinded to the treatment", None),  # the opposite
    ("Nobody wrote this sentence here", None),
    ("patients", None), ("", None),
])
def test_small_mistakes_in_a_quote(said, found) -> None:
    assert judge.near_quote(TEXT, said) == found


def _abstract(decision, *checks, title="Vitamin D trial", abstract="We studied 80 children aged 6 to 12 years.", quote="80 children aged 6 to 12 years", rule="Only children", levels=None):
    item = ScreeningResultItem(study_id="s", decision=decision, rationale="r", evidence_quote=quote, rule_code="E1" if decision == "exclude" else None, checks=[{"part": p, "met": m, "sure": s, "finding": "f"} for p, m, s in checks])
    return settle_proposal(item, CanonicalStudy(project_id="p", title=title, abstract=abstract), rule=rule, levels=levels)


def test_the_levels_in_abstracts() -> None:
    good = [("Population", "yes", "clear"), ("Intervention", "yes", "clear")]
    assert _abstract("exclude", ("Population", "no", "clear")).decision.value == "exclude"
    assert _abstract("exclude", ("Population", "no", "hint")).decision.value == "uncertain"
    only = _abstract("exclude", *good, ("Comparison", "no", "clear"))
    assert only.decision.value == "uncertain" and "not a must for you" in only.rationale
    assert _abstract("exclude", *good, ("Comparison", "no", "clear"), levels={"Comparison": "must"}).decision.value == "exclude"
    assert _abstract("exclude", *good, ("Comparison", "no", "clear"), rule="No control group").decision.value == "exclude"  # the reviewer's own reason says so
    assert _abstract("exclude", ("Population", "no", "clear"), levels={"E1": "nice"}).decision.value == "uncertain"
    hint = _abstract("include", *good, ("Comparison", "no", "hint"))
    assert hint.decision.value == "include" and "Comparison: not met. f (only a hint)" in hint.rationale
    assert _abstract("include", *good, ("Comparison", "no", "clear")).decision.value == "uncertain"
    near = _abstract("exclude", ("Population", "no", "clear"), quote="80 children aged 6-12 years")
    assert near.decision.value == "exclude" and near.evidence_quote == "We studied 80 children aged 6 to 12 years."


@pytest.mark.parametrize("title,expected", [("Vitamin D in rats", "exclude"), ("Vitamin D in schools", "uncertain")])
def test_a_title_can_settle_it_alone(title, expected) -> None:
    assert _abstract("exclude", ("Population", "no", "clear"), title=title, abstract=None, quote=title).decision.value == expected


def test_no_rule_turns_an_opinion_into_an_exclusion() -> None:
    for decision in ("include", "uncertain"):
        for met in ("yes", "no", "unclear"):
            for sure in ("clear", "hint"):
                assert _abstract(decision, ("Population", met, sure), ("Intervention", met, sure), ("Comparison", met, sure)).decision.value != "exclude"


def test_usual_levels_and_what_the_ai_is_told() -> None:
    p = Project(title="T", pico=PICO(population="Adults", comparison="Placebo", outcome="Mood"), criteria=Criteria(
        inclusion=[Criterion(code="I1", kind="include", description="Randomised trial"), Criterion(code="I2", kind="include", description="Published in English")], exclusion=[Criterion(code="E1", kind="exclude", description="Animals")]))
    assert judge.usual_levels(p) == {"Population": "must", "Comparison": "important", "Outcome": "important", "I1": "must", "I2": "important", "E1": "must"}
    prompt = build_screening_prompt(p, [CanonicalStudy(project_id="p", title="X")])
    assert "- Population: Adults [must]" in prompt and "- Outcome: Mood [important]" in prompt and "[I2] Published in English [important]" in prompt and "- Intervention: Any\n" in prompt


def test_changing_a_level(full, tmp_path) -> None:  # noqa: F811
    client, ai, path, base, reviewer, paper = full
    ai.opinion, ai.answers = "exclude", [{"question": "1", "answer": N, "quote": QUOTE, "page": 2}]
    checked = _check(client, base, paper)
    assert checked["decision"] == "exclude" and checked["opinion"]["reason"] == "My reason." and checked["points"][0]["level"] == "must"
    key = client.get(f"{base}/weights").json()[0]["key"]
    assert client.post(f"{base}/weights", json={"key": key, "level": "much"}).status_code == 400
    assert client.post(f"{base}/weights", json={"key": "Nobody", "level": "nice"}).status_code == 400
    assert client.post(f"{base}/weights", json={"key": key, "level": "important"}).json()[0]["level"] == "important"
    now = next(p for p in client.get(f"{base}/fulltext").json() if p["id"] == paper["id"])["checked"]
    assert now["decision"] == "uncertain" and "musts" in now["why"] and not now["old"]  # at once, without the AI


def test_abstracts_read_with_other_levels_are_out_of_date(many) -> None:  # noqa: F811
    client, _, _, base, _, state = many
    assert state["again"]["old"] == 0
    w = client.get(f"{base}/weights").json()[0]
    client.post(f"{base}/weights", json={"key": w["key"], "level": w["level"]})  # no change
    assert client.get(f"{base}/auto").json()["again"]["old"] == 0
    client.post(f"{base}/weights", json={"key": w["key"], "level": "nice"})
    assert client.get(f"{base}/auto").json()["again"]["old"] == 15


def test_a_changed_rule_loses_the_level_of_the_old_one() -> None:
    from meta_engine.core.db import Database

    with Database(":memory:") as db:
        def project(text):
            return Project(project_id="p", title="T", criteria=Criteria(exclusion=[Criterion(code="E1", kind="exclude", description=text)]))

        db.create_project(project("Animals"))
        db.append_audit_event(project_id="p", entity_type=judge.LOG, entity_id="p", action="changed", payload={"levels": {"exclude animals": "nice"}})
        assert judge.levels(db, project("Animals")) == {"E1": "nice"} and judge.levels(db, project("Children")) == {"E1": "must"}
        assert judge.levels(db, project("Animals"), until="2000") == {"E1": "must"}
