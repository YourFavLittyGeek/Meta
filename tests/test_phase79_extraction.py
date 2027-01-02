"""Does a value fit its quote, can it be read in any harmless form, and can variables be changed in plain words. All texts are invented."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from meta_engine.core.db import Database
from meta_engine.core.models import ExtractionField, ExtractionValueVersion, FieldDataType, Report, Reviewer, ReviewerRole
from meta_engine.pipeline.checks import compare_readings
from meta_engine.pipeline.extractor import ValueState, classify_value_state, record_human_verification, tidy_number, validate_extracted_cell
from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage
from meta_engine.pipeline.quote_checks import check_quotes, same_text
from meta_engine.pipeline.tables import page_tables
from meta_engine.web.intent import find_wanted
from meta_engine.web.variables import order, understand
from tests.test_phase14_assistant import chat  # noqa: F401
from tests.test_phase18_autopilot import auto  # noqa: F401
from tests.test_phase29_checks import _line, _Page

NUMBER, WHOLE, TEXT = FieldDataType.FLOAT, FieldDataType.INTEGER, FieldDataType.STRING
TABLE = "Table 1 Baseline\n | Drug A | Placebo | Total\n | (n = 50) | (n = 52) | (n = 102)\nAge, years | 41.2 | 58.8 | 50.1\nWomen | 20 (40) | 22 (42.3) | 42\nValues are mean ± SE"
DOC = ParsedDocument(source_path="x", parser_name="t", total_pages=1, pages=[ParsedPage(page_number=1, markdown="x", tables=[TABLE])])
AGES = "Age, years | 41.2 | 58.8 | 50.1"


def _check(name: str, value: str, quote: str, kind=NUMBER, unit=None, elsewhere=None) -> str:
    f = ExtractionField(project_id="p", name=name, data_type=kind, unit=unit)
    v = ExtractionValueVersion(project_id="p", field_id=f.field_id, report_id="r", raw_value=value, normalized_value=value, source_quote=quote, page_number=1, version_number=1)
    return " ".join(check_quotes([f], {f.field_id: v}, DOC, {f.field_id: elsewhere} if elsewhere else None).get(f.field_id, []))


@pytest.mark.parametrize(("name", "value", "quote", "more", "said"), [
    ("Change in LDL", "7.9", "LDL changed by −7.9 mg", {}, "with a minus"),
    ("Change in LDL", "7.9", "LDL decreased by 7.9 mg", {}, "Should this change be negative"),
    ("LDL", "-7.9", "LDL was 7.9 mg", {}, "without a minus"),
    ("Mean age", "9.1", "mean age was 58.3 ± 9.1 years", {}, "after ±"),
    ("Mean age", "9.1", "age 58.3 (9.1)", {}, "in brackets"),
    ("BMI: SD", "28.1", "BMI 28.1 ± 1.2", {}, "looks like the mean"),
    ("BMI: SD", "1.2", "BMI 28.1 (SE 1.2)", {}, "standard error"),
    ("Mean age, control", "41.2", AGES, {}, "control group is another column"),
    ("Mean age, treatment", "58.8", AGES, {}, "looks like the control group"),
    ("Mean age, control", "50.1", AGES, {}, "under “Total"),
    ("Weight", "154", "weight 154 lb", {"unit": "kg"}, "has to be in kg"),
    ("Weight", "154", "weight 154 lb", {"elsewhere": {(1, "kg")}}, "another paper gives kg"),
    ("Country", "Japan", "The trial took place in Egypt", {"kind": TEXT}, "does not mention “Japan”"),
    ("Dose", "20 mg daily", "10 mg was given daily", {"kind": TEXT}, "20 does not appear"),
])
def test_a_value_that_does_not_fit_its_quote_is_told(name, value, quote, more, said) -> None:
    assert said in _check(name, value, quote, **more)


@pytest.mark.parametrize(("name", "value", "quote", "more"), [
    ("Mean age, control", "58.8", AGES, {}), ("Mean age, treatment", "41.2", AGES, {}),
    ("Events, control", "22", "Women | 20 (40) | 22 (42.3) | 42", {}),
    ("Change in LDL", "-7.9", "LDL decreased by 7.9 mg", {}), ("Change", "-7.9", "change −7.9 (−9.1 to −2.0)", {}),
    ("Reduction in pain", "3", "pain fell by 3 points", {}), ("Upper limit", "12", "range 5-12 points", {}), ("Upper limit", "12", "range 5–12 points", {}),
    ("Mean age", "58.3", "58.3 ± 9.1 years", {"unit": "years"}), ("Age: SD", "9.1", "58.3 (9.1)", {}), ("Standard error of BMI", "1.2", "28.1 ± 1.2", {}),
    ("Country", "Japan", "Japanese patients were asked", {"kind": TEXT}), ("Country", "USA", "a hospital in the United States", {"kind": TEXT}), ("Dose", "10 mg", "10 mg daily", {"kind": TEXT}),
])
def test_a_right_value_raises_no_doubt(name, value, quote, more) -> None:
    assert _check(name, value, quote, **more) == ""


@pytest.mark.parametrize(("kind", "raw", "quote", "tidy"), [
    (NUMBER, "−7.9", None, "-7.9"), (NUMBER, "45.2%", None, "45.2"), (NUMBER, "58.3 years", None, "58.3"), (NUMBER, "58·3", None, "58.3"), (NUMBER, "7,9", "it was 7,9 points", "7.9"),
    (WHOLE, "n = 45", None, "45"), (WHOLE, "45 patients", None, "45"), (WHOLE, "45.0", None, "45"), (WHOLE, "1 234", None, "1234"),
    # These could mean something else, so a person looks at them
    (NUMBER, "58.3 ± 9.1", None, None), (NUMBER, "<0.001", None, None), (NUMBER, "~58", None, None), (NUMBER, "5 to 7", None, None), (WHOLE, "45%", None, None), (WHOLE, "45 (30%)", None, None), (NUMBER, "7,9", "it was 7.9", None),
])
def test_harmless_forms_of_a_number(kind, raw, quote, tidy) -> None:
    assert tidy_number(ExtractionField(project_id="p", name="V", data_type=kind), raw, quote) == (tidy or raw)


def test_a_number_in_another_unit_is_not_tidied_away() -> None:
    assert tidy_number(ExtractionField(project_id="p", name="Weight", data_type=NUMBER, unit="kg"), "154 lb") == "154 lb"


def test_numbers_that_a_quote_writes_in_another_way() -> None:
    field = ExtractionField(project_id="p", name="People", data_type=WHOLE)
    for value, quote in (("45", "Forty-five patients took part"), ("1234", "1 234 patients took part")):
        assert not validate_extracted_cell(field, raw_value=value, source_quote=quote, page_number=1).warnings
    assert validate_extracted_cell(field, raw_value="46", source_quote="Forty-five patients took part", page_number=1).warnings


def test_nothing_found_is_not_an_answer() -> None:
    for text in ("Not mentioned", "not specified in the paper", "NR (not reported)", "—", "null", "No information provided"):
        assert classify_value_state(text) == ValueState.NOT_REPORTED, text
    for text in ("None", "Unclear", "Not blinded"):
        assert classify_value_state(text) == ValueState.PRESENT, text


def test_texts_are_compared_by_what_they_say() -> None:
    assert same_text("Egypt", "Cairo, Egypt") and same_text("Randomized trial", "randomised controlled trial") and same_text("yes", "True")
    assert not same_text("Egypt", "Japan") and not same_text("10 mg", "20 mg") and not same_text("yes", "no")
    first = ExtractionValueVersion(project_id="p", field_id="f", report_id="r", raw_value="Egypt", normalized_value="Egypt", version_number=1)
    assert compare_readings(first, {"value": "Japan", "page": 2})[0] == "different"


# --- Tables --------------------------------------------------------------------------------------

ROWS = [("Age", "30.1", "31.2"), ("Height", "160", "161"), ("Weight", "70.1", "71.2"), ("Pulse", "80", "82")]


def test_a_caption_under_its_table() -> None:
    words = [w for n, (name, a, b) in enumerate(ROWS) for w in _line(100 + 12 * n, (name, 50), (a, 200), (b, 300))]
    words += _line(160, ("Table 1. Characteristics of the two groups at the start of the study.", 50))
    (table,) = page_tables(_Page(words))
    assert table.startswith("Table 1.") and "Weight | 70.1 | 71.2" in table


def test_a_heading_over_two_columns_does_not_join_them() -> None:
    words = _line(100, ("Table 1. Results", 50)) + _line(112, ("Both groups of the study at the end of it", 190))
    words += [w for n, (name, a, b) in enumerate(ROWS) for w in _line(124 + 12 * n, (name, 50), (a, 200), (b, 300))]
    (table,) = page_tables(_Page(words))
    assert "Pulse | 80 | 82" in table


@pytest.mark.parametrize("up", [True, False])
def test_a_table_that_is_printed_sideways(up) -> None:
    lines = [(0, "Table 1. Characteristics of people in the two groups of this study", 50)] + [(12 * (n + 1), t, x) for n, row in enumerate([*ROWS, *(("Again " + a, b, c) for a, b, c in ROWS), *(("Later " + a, b, c) for a, b, c in ROWS)]) for t, x in zip(row, (50, 200, 300))]
    chars = []
    for top, text, x in lines:
        for i, c in enumerate(text):
            a, b = x + 4 * i, x + 4 * i + 4
            at = {"x0": 100 + top, "x1": 108 + top, "top": 800 - b, "bottom": 800 - a} if up else {"x0": 492 - top, "x1": 500 - top, "top": a, "bottom": b}
            chars.append({"text": c, "upright": False, "matrix": (0, 1 if up else -1, 0, 0, 0, 0), "size": 8, "fontname": "F", **at})
    page = SimpleNamespace(width=600, height=800, chars=chars, extract_words=lambda **_: [])
    (table,) = page_tables(page)
    assert "Weight | 70.1 | 71.2" in table


# --- Variables in plain words --------------------------------------------------------------------


def test_a_list_in_plain_words() -> None:
    rows = {r["name"]: r for r in understand("mean age in each group, dose, country, HbA1c at 12 months, study design (RCT, cohort), blinding (yes/no)")}
    assert (rows["Mean age"]["type"], rows["Mean age"]["unit"], rows["Mean age"]["who"]) == ("number", "years", "each group")
    assert rows["Dose"]["type"] == rows["Country"]["type"] == "text" and rows["Country"]["who"] == ""
    assert (rows["HbA1c"]["type"], rows["HbA1c"]["when"]) == ("number", "12 months")
    assert (rows["Study design"]["type"], rows["Study design"]["options"], rows["Blinding"]["type"]) == ("choice", "RCT, cohort", "yes or no")
    assert [r["who"] for r in understand("country, age and weight in each group")] == ["", "each group", "each group"]
    assert [r["name"] for r in understand("mean and SD of age")] == ["Mean age", "SD of age"]
    assert find_wanted("I need mean age in each group, dose and country from each paper") == ["mean age in each group", "dose", "country"]


def test_only_orders_about_variables_are_taken() -> None:
    empty = SimpleNamespace(list_extraction_fields=lambda pid, removed=False: [])
    for text in ("mean age in each group, dose, country", "please collect age and dose from each paper", "can you add the variable smoking?"):
        assert order(empty, "p", text)["type"] == "add_variables", text
    for text in ("extract data from paper 3", "add the outcome mortality", "I need help with my search", "What is the mean age, dose, and country?", "collect more papers from pubmed", "add a rule: adults only"):
        assert order(empty, "p", text) is None, text


def test_variables_are_added_renamed_and_removed_in_the_chat(chat) -> None:
    client, base, path, model, ask, approve = chat
    (card,) = ask(None, "mean age in each group, dose, country").json()["actions"]
    assert model.prompts == [] and len(card["rows"]) == 3 and client.get(f"{base}/fields").json()["fields"] == []
    card["rows"][1]["type"] = "number"  # changed on the card
    assert approve(card).json() == {"message": "4 variables were added to every paper."}
    names = lambda key="fields": [f["name"] for f in client.get(f"{base}/fields").json()[key]]  # noqa: E731
    assert names() == ["Mean age, treatment", "Mean age, control", "Dose", "Country"]
    assert "Already in the project" in ask(None, "add variables: dose, country").json()["reply"]
    (card,) = ask(None, "rename mean age to Average age").json()["actions"]
    assert approve(card).status_code == 200 and names()[:2] == ["Average age, treatment", "Average age, control"]
    (card,) = ask(None, "remove the variable dose").json()["actions"]
    assert "Dose" in names() and approve(card).status_code == 200 and "Dose" not in names() and names("removed") == ["Dose"]
    gone = client.get(f"{base}/fields").json()["removed"][0]["id"]
    assert client.post(f"{base}/fields/{gone}", json={"back": True}).status_code == 200 and "Dose" in names()
    assert client.post(f"{base}/fields/{gone}", json={"name": "country"}).status_code == 400


def test_the_ai_can_suggest_many_variables_on_one_card(chat) -> None:
    *_, ask, _ = chat
    (card,) = ask([{"type": "add_variable", "name": f"Thing {i}", "kind": "number", "who": "each group", "when": "12 months"} for i in range(12)]).json()["actions"]
    assert len(card["rows"]) == 12 and card["rows"][0]["who"] == "each group" and card["rows"][0]["when"] == "12 months"


def test_the_numbers_of_an_outcome_keep_their_names(chat) -> None:
    client, base, _, _, ask, _ = chat
    client.post(f"{base}/fields", json={"outcome": "Death", "outcome_type": "proportion"})
    first = client.get(f"{base}/fields").json()["fields"][0]
    assert not first["own"] and client.post(f"{base}/fields/{first['id']}", json={"name": "x"}).status_code == 400
    assert "cannot be renamed" in ask(None, "rename Death to Mortality").json()["reply"]


def test_a_removed_variable_keeps_its_values(tmp_path) -> None:
    from meta_engine.core.models import Project

    db = Database(tmp_path / "a.db")
    pid = db.create_project(Project(title="T", research_question="Q")).project_id
    rev = db.create_reviewer(Reviewer(project_id=pid, display_name="R", role=ReviewerRole.REVIEWER_A)).reviewer_id
    report = db.create_report(Report(project_id=pid, title="P")).report_id
    field = db.create_extraction_field(ExtractionField(project_id=pid, name="Country", data_type=TEXT)).field_id
    record_human_verification(db, pid, field, rev, report_id=report, raw_value="Egypt", source_quote="in Egypt", page_number=1)
    db.show_extraction_fields(pid, [field], False)
    assert db.list_extraction_fields(pid) == [] and db.map_effective_extraction_values(pid) == {}
    db.show_extraction_fields(pid, [field], True)
    assert db.map_effective_extraction_values(pid)[report, field].raw_value == "Egypt"
