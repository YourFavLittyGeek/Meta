"""Continuing a review from other tools: Web of Science files, the search as typed on a database's site, Covidence and ASReview decisions, and tables of risk of bias. All data is made up."""

import csv
import io
import re

import pytest

from meta_engine.connectors.file_importer import parse_wos, text_kind
from meta_engine.core.models import SourceDB
from meta_engine.web import bring_read as read
from tests.test_phase55_bring import _ris, work  # noqa: F401


def _csv(head, *rows) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(head)
    w.writerows(rows)
    return out.getvalue().encode()


WOS = """FN Clarivate Analytics Web of Science
VR 1.0
PT J
AU Smith, J
   Lee, K
AF Smith, John
   Lee, Kim
TI Drug A for blood pressure after a brain bleed: a made-up
   randomised trial
SO STROKE
PY 2019
AB A made-up abstract.
DI 10.5555/wos.1
PM 30100001
UT WOS:000000000000001
ER

PT J
AU Khan, A
TI Drug B for blood pressure after a brain bleed, a second made-up trial
SO NEUROLOGY
PY 2021
DI 10.5555/wos.2
UT WOS:000000000000002
ER

EF
"""


def test_web_of_science_plain_text_is_read_with_its_continued_lines():
    assert text_kind(WOS) == "wos" and text_kind("TY  - JOUR\nER  - \n") == "ris" and text_kind("PMID- 1\nTI  - A\n") == "medline"
    first, second = parse_wos(WOS, run_id="r", project_id="p", source_db=SourceDB.WOS)
    assert first.title == "Drug A for blood pressure after a brain bleed: a made-up randomised trial"
    assert first.authors == ["Smith, John", "Lee, Kim"] and first.year == 2019 and first.doi == "10.5555/wos.1" and first.pmid == "30100001"
    assert second.title.startswith("Drug B") and second.journal.lower() == "neurology"


def test_a_web_of_science_file_is_named_and_counted_in_the_chat(work):
    view = work.start().add("savedrecs.txt", WOS.encode())
    said = view["messages"][-1]["text"]
    assert said.startswith("savedrecs.txt is an export from Web of Science with 2 rows.") and view["summary"]["papers"] == 2


def test_the_tab_delimited_file_of_web_of_science_is_a_table():
    text = "PT\tAU\tTI\tSO\tPY\tDI\tUT (Unique WOS ID)\nJ\tSmith, J\tDrug A after a brain bleed\tSTROKE\t2019\t10.5555/wos.1\tWOS:1\n"
    assert text_kind(text) == "table"


@pytest.fixture
def project(work):
    return work.post("/api/projects", {"title": "Made-up review", "framework": "pico", "elements": {}, "inclusion": [], "exclusion": [{"text": "Wrong population"}]})["id"]


def test_the_search_typed_on_a_site_is_kept_with_the_file_and_goes_into_the_search_report(work, project):
    r = work.web.post(f"/api/projects/{project}/import", params={"name": "scopus.ris", "source": "scopus"}, content=_ris(["Smith", "Lee"]), headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 200, r.text
    rid = r.json()["imported"]
    query = 'TITLE-ABS-KEY("blood pressure" AND "intracerebral haemorrhage")'
    runs = work.post(f"/api/projects/{project}/search/runs/{rid}", {"query": query, "date": "2026-12-01"})["runs"]
    run = next(x for x in runs if x["id"] == rid) if "id" in runs[0] else next(x for x in runs if x.get("run_id") == rid)
    assert run["searched"] == "2026-12-01"
    assert work.web.post(f"/api/projects/{project}/search/runs/{rid}", json={"query": query, "date": "1 December"}).status_code == 400
    report = work.web.get(f"/api/projects/{project}/search-report.docx")
    assert report.status_code == 200
    import zipfile

    text = zipfile.ZipFile(io.BytesIO(report.content)).read("word/document.xml").decode()
    assert "TITLE-ABS-KEY" in text and "2026-12-01" in text and "the website of Scopus" in text


COVIDENCE = ["Title", "Authors", "Abstract", "Published Year", "Published Month", "Journal", "Volume", "Issue", "Pages", "Accession Number", "DOI", "Ref", "Covidence #", "Study", "Notes", "Tags"]


def _cov(n, first):
    return [[f"Made-up trial {i} of blood pressure after a brain bleed", f"Author{i} A", "An abstract.", str(2010 + i), "", "Stroke", "", "", "", "", f"10.5555/cov.{i}", "", f"#{100 + i}", f"Author{i} {2010 + i}", "", ""] for i in range(first, first + n)]


def test_the_lists_of_covidence_say_the_stage_of_every_decision(work):
    work.start()
    work.add("review_123456_included_csv_20241101.csv", _csv(COVIDENCE, *_cov(3, 0)))
    work.add("review_123456_excluded_csv_20241101.csv", _csv([*COVIDENCE, "Exclusion reason"], *[[*r, "Wrong population"] for r in _cov(2, 3)]))
    work.add("review_123456_irrelevant_csv_20241101.csv", _csv(COVIDENCE, *_cov(5, 5)))
    view = work.add("review_123456_select_csv_20241101.csv", _csv(COVIDENCE, *_cov(2, 10)))
    s = view["summary"]
    assert (s["papers"], s["included"], s["excluded_fulltext"], s["excluded_abstract"], s["to_read"], s["open"]) == (12, 3, 2, 5, 2, 0)
    said = view["messages"][-1]["text"]
    assert "an export from Covidence of included studies" in said and "of studies excluded by title and abstract" in said
    roles = {c["name"]: c["role"] for f in view["files"] for t in f["sheets"] for c in t["columns"]}
    assert roles["Covidence #"] == "skip" and roles["Study"] == "study" and roles["Exclusion reason"] == "reason"
    pid = work.confirm()
    assert work.get(f"/api/projects/{pid}")["title"]


def test_asreview_labels_are_title_and_abstract_decisions(work):
    head = ["record_id", "title", "abstract", "authors", "year", "doi", "included", "asreview_ranking"]
    rows = [[i, f"Made-up trial {i} of blood pressure after a brain bleed", "An abstract.", f"Author{i} A", 2010 + i, f"10.5555/asr.{i}", ["1", "0", "0", ""][i % 4], i + 1] for i in range(8)]
    view = work.start().add("asreview_result_bp.csv", _csv(head, *rows))
    assert "an export from ASReview" in view["messages"][-1]["text"]
    assert (view["summary"]["to_read"], view["summary"]["excluded_abstract"], view["summary"]["open"]) == (2, 4, 2)
    ris = "".join(f"TY  - JOUR\nTI  - Made-up trial {i} of blood pressure after a brain bleed\nAU  - Author{i}, A\nPY  - {2010 + i}\nN1  - {['ASReview_relevant', 'ASReview_irrelevant', 'ASReview_not_seen'][i % 3]}\nER  - \n" for i in range(6))
    view = work.start().add("asreview_result_bp.ris", ris.encode())
    assert (view["summary"]["to_read"], view["summary"]["excluded_abstract"], view["summary"]["open"]) == (2, 2, 2)


def test_judgements_of_risk_of_bias_are_read_in_the_words_of_each_tool():
    assert [read.bias_word(w) for w in ("Low risk", "+", "Some concerns", "HIGH", "?", "No information", "Serious")] == ["low", "low", "some concerns", "high", "unclear", "no information", "serious"]
    assert read.bias_word("Probably fine") is None
    assert read.bias_tool(5, {"low", "high"}) == "rob2" and read.bias_tool(7, {"moderate"}) == "robins_i" and read.bias_tool(7, {"very high"}) == "robins_e" and read.bias_tool(7, {"unclear"}) == "" and read.bias_tool(7, {"unclear"}, ["patient selection", "index test", "reference standard", "flow and timing", "applicability a", "applicability b", "applicability c"]) == "quadas2"
    assert read.bias_tool(6, {"low"}) == ""
    assert read.bias_answer("Low", ("low, except for uncontrolled confounding", "some concerns")) == "low, except for uncontrolled confounding"


ROB = ["Study", "D1", "D2", "D3", "D4", "D5", "Overall", "Weight"]


def test_a_robvis_table_brings_risk_of_bias_into_an_existing_project(work):
    included = [[f"Made-up trial {i} of drug A after a brain bleed", f"{name} J", 2015 + i, f"10.5555/rob.{i}", "Included"] for i, name in enumerate(["Smith", "Lee", "Khan"])]
    work.start().add("included.csv", _csv(["Title", "Authors", "Year", "DOI", "Full-text decision"], *included))
    pid = work.confirm()
    titles = [p["title"] for p in work.get(f"/api/projects/{pid}/risk-of-bias")["papers"]]
    assert len(titles) == 3
    rows = [[titles[0], "Low", "Some concerns", "Low", "Low", "Low", "Some concerns", 1], [titles[1], "High", "Low", "Low", "Low", "Low", "High", 1],
            [titles[2], "Low", "Low", "Low", "Low", "Unclear", "Low", 1]]
    view = work.start(pid=pid).add("rob2.csv", _csv(ROB, *rows))
    roles = {c["name"]: c["role"] for f in view["files"] for t in f["sheets"] for c in t["columns"]}
    assert [roles[f"D{i}"] for i in range(1, 6)] == ["bias_domain"] * 5 and roles["Overall"] == "bias_overall" and roles["Weight"] == "skip"
    said = view["messages"][-1]["text"]
    assert "is a table of risk of bias with 3 rows" in said and "I read them as RoB 2" in said and "2 risk of bias judgements" in said
    assert any("“Unclear” is not an answer of RoB 2" in i["text"] for i in view["issues"])
    assert view["summary"]["known"] == 3 and view["files"][0]["bias"]["tool"] == "rob2"
    work.confirm()
    judged = {p["title"]: p["judgement"] for p in work.get(f"/api/projects/{pid}/risk-of-bias")["papers"]}
    assert judged[titles[0]]["overall"] == "some concerns" and judged[titles[0]]["answers"][1] == "some concerns" and judged[titles[1]]["overall"] == "high"
    assert judged[titles[2]] is None  # left out, as it said
    assert judged[titles[0]]["note"] == "Brought in from rob2.csv."


def test_robins_i_is_known_by_its_words_and_the_tool_can_be_changed(work):
    head = ["Study", "Bias due to confounding", "Selection of participants", "Classification of interventions", "Deviations from intended interventions", "Missing data", "Measurement of outcomes", "Selection of the reported result", "Overall"]
    view = work.start().add("robins.csv", _csv(head, ["Smith 2019", "Moderate", "Low", "Low", "Low", "Low", "Serious", "Low", "Serious"], ["Lee 2020", "Serious", "Low", "Low", "Low", "No information", "Low", "Low", "Serious"]))
    f = view["files"][0]
    assert f["bias"]["tool"] == "robins_i" and set(f["bias"]["choices"]) >= {"robins_i", "robins_e", "quadas2"}
    assert view["summary"]["judged"] == 2 and view["stage"] == "final"
    view = work.change({"do": "file", "file": f["id"], "bias": "quadas2"})
    assert view["files"][0]["bias"]["tool"] == "quadas2" and view["summary"]["judged"] == 0
    assert any("is not an answer of QUADAS-2" in i["text"] for i in view["issues"])
    assert work.web.post(work.at, json={"changes": [{"do": "file", "file": f["id"], "bias": "inspect_sr"}]}).status_code == 400


def test_a_study_name_without_the_parts_of_a_tool_is_not_taken_for_risk_of_bias(work):
    view = work.start().add("data.csv", _csv(["Study", "Country", "Arm", "Overall survival"], ["Smith 2019", "Egypt", "A", "12"]))
    assert not any(c["role"].startswith("bias") for f in view["files"] for t in f["sheets"] for c in t["columns"])
    assert view["files"][0]["bias"] is None and re.search(r"is a spreadsheet", view["messages"][-1]["text"])


def test_an_old_rob_1_table_is_named_and_not_saved_as_another_tool(work):
    head = ["Study", "Random sequence generation", "Allocation concealment", "Blinding of participants", "Blinding of outcome assessment", "Incomplete outcome data", "Selective reporting", "Other bias"]
    view = work.start().add("rob1.csv", _csv(head, ["Smith 2019", "Low", "Unclear", "High", "Low", "Low", "Low", "Unclear"]))
    f = view["files"][0]
    assert f["bias"]["old"] and f["bias"]["tool"] == "" and view["summary"]["judged"] == 0
    assert "Cochrane's first tool (RoB 1)" in view["messages"][-1]["text"]


def test_a_dash_is_not_read_as_a_judgement_because_tools_mean_different_things_by_it():
    assert read.bias_word("-") is None and read.bias_word("x") == "high" and read.bias_word("+") == "low"


def test_an_overall_judgement_that_was_worked_out_or_differs_from_the_rule_is_said(work):
    view = work.start().add("rob2.csv", _csv(["Study", "D1", "D2", "D3", "D4", "D5", "Overall"],
                                             ["Smith 2019", "Low", "Some concerns", "Low", "Low", "Low", "Low"], ["Lee 2020", "Low", "Low", "Low", "Low", "Low", ""]))
    texts = [i["text"] for i in view["issues"]]
    assert any("differs from the rule of the tool" in t and "Smith 2019" in t for t in texts) and any("1 row has no overall risk of bias" in t for t in texts)
    assert view["summary"]["judged"] == 2


def test_a_date_that_does_not_exist_is_refused(work, project):
    r = work.web.post(f"/api/projects/{project}/import", params={"name": "embase.ris", "source": "embase"}, content=_ris(["Smith"]), headers={"Content-Type": "application/octet-stream"})
    rid = r.json()["imported"]
    assert work.web.post(f"/api/projects/{project}/search/runs/{rid}", json={"query": "x", "date": "2026-02-31"}).status_code == 400


def test_a_table_of_symbols_is_still_known_and_a_dash_is_asked_about(work):
    view = work.start().add("rob2-symbols.csv", _csv(["Study", "D1", "D2", "D3", "D4", "D5", "Overall"], ["Smith 2019", "+", "-", "+", "+", "+", "-"], ["Lee 2020", "+", "+", "+", "+", "+", "+"]))
    assert view["files"][0]["bias"]["tool"] == "rob2" and view["summary"]["judged"] == 1
    assert any("“-” means high risk in RevMan and some concerns in robvis" in i["text"] for i in view["issues"])
