"""RevMan 5 files, read into Murph and written back out. All data is made up."""

import math
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from meta_engine.web import bring_read as read
from meta_engine.web import revman
from tests.test_phase55_bring import work  # noqa: F401

RM5 = (Path(__file__).parent / "data" / "made_up.rm5").read_bytes()


def test_a_revman_file_becomes_tables_of_studies_and_of_each_outcome():
    tables = read.sheets("review.rm5", RM5)
    assert [t["name"] for t in tables] == ["Studies", "Drug X versus placebo: Pain free at 2 hours", "Drug X versus placebo: Pain score", "Drug X versus placebo: Rescue medicine"]
    studies = tables[0]
    assert studies["rows"][0][:3] == ["Alder 2019", "2019", "A made-up trial of drug X"] and studies["rows"][0][5] == "10.9999/example.1"
    assert studies["rows"][3][7:] == ["Excluded", "Not randomised"]
    assert tables[1]["rows"][1][1:] == ["22", "80", "12", "82"] and "Subgroup" not in tables[1]["columns"]  # no subgroups, so no column for them
    rescue = tables[3]["rows"]
    assert float(rescue[0][1]) == pytest.approx(math.exp(-0.5)) and rescue[0][2] == "0.25"  # the odds ratio back from its log, its SE still of the log
    assert "RoB 1" in tables[0]["left"][0]
    guessed = [(g["role"], g.get("what")) for g in read.guess(tables[3])]
    assert guessed[1:] == [("result", "estimate"), ("result", "se")]


def test_damaged_or_unsafe_files_are_refused_in_words():
    with pytest.raises(ValueError, match="not a RevMan 5"):
        read.sheets("a.rm5", b"<HELLO/>")
    with pytest.raises(ValueError, match="does not open"):
        read.sheets("a.rm5", b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><COCHRANE_REVIEW/>')
    with pytest.raises(ValueError, match="could not be read"):
        read.sheets("a.rm5", b"<COCHRANE_REVIEW")


def test_a_revman_review_goes_on_in_murph(work):
    view = work.start().add("review.rm5", RM5)
    said = view["messages"][-1]["text"]
    assert "a RevMan review file" in said and "Not read from it: the risk of bias tables" in said
    assert view["summary"]["included"] == 3 and view["summary"]["excluded_fulltext"] == 1
    kinds = {o["name"]: o["type"] for o in view["outcomes"]}
    assert kinds == {"Pain free 2 hours": "binary", "Pain score": "continuous", "Rescue medicine": "adjusted"}
    pid = work.confirm()
    from meta_engine.core.db import Database

    with Database(work.path) as db:
        fields = {f.name for f in db.list_extraction_fields(pid)}
    assert {"Rescue medicine: Estimate", "Rescue medicine: Estimate SE (of the log, for a ratio)", "Pain score: Mean, treatment"} <= fields
    card = work.post(f"/api/projects/{pid}/assistant", {"messages": [{"role": "user", "text": "run the analysis of rescue medicine"}]})["actions"][0]
    assert card["type"] == "run_analysis" and "2 studies" in card["detail"]


def test_murph_writes_a_revman_file_that_reads_back_the_same():
    tables = read.sheets("review.rm5", RM5)
    from meta_engine.analysis.engine import run_meta_analysis
    from meta_engine.analysis.models import MetaAnalysisConfig, OutcomeType, StudyInput

    rows = tables[1]["rows"]
    studies = [StudyInput(study_id=r[0], label=r[0], outcome_name="Pain free", human_verified=True, events_treat=int(r[1]), total_treat=int(r[2]), events_ctrl=int(r[3]), total_ctrl=int(r[4])) for r in rows]
    result = run_meta_analysis(studies, MetaAnalysisConfig(outcome_name="Pain free", outcome_type=OutcomeType.BINARY, effect_measure="RR"))
    body = revman.write("Made-up review", [result], {"Alder 2019": {"title": "A made-up trial of drug X", "authors": "Alder A", "journal": "Journal of Examples", "year": "2019", "doi": "10.9999/example.1"}})
    root = ET.fromstring(body)
    assert root.tag == "COCHRANE_REVIEW" and root.get("REVMAN_VERSION") == "5"
    assert [s.get("NAME") for s in root.iter("STUDY")] == ["Alder 2019", "Beech 2020", "Cedar 2021"]
    data = [(d.get("EVENTS_1"), d.get("TOTAL_1"), d.get("EVENTS_2"), d.get("TOTAL_2")) for d in root.iter("DICH_DATA")]
    assert data == [("30", "100", "15", "100"), ("22", "80", "12", "82"), ("40", "150", "25", "148")]
    outcome = next(root.iter("DICH_OUTCOME"))
    assert outcome.get("EFFECT_MEASURE") == "RR" and outcome.get("RANDOM") == "YES" and outcome.get("METHOD") == "IV"  # Murph weighs random effects by inverse variance
    back = read.sheets("murph.rm5", body)
    assert back[1]["rows"] == rows
    assert sum(float(d.get("WEIGHT")) for d in root.iter("DICH_DATA")) == pytest.approx(100, abs=0.01)


def test_the_files_page_offers_a_revman_file_once_there_is_an_analysis(work):
    pid = work.start().add("review.rm5", RM5) and work.confirm()
    assert "review.rm5" not in {f["path"] for f in work.get(f"/api/projects/{pid}/files")}
    card = work.post(f"/api/projects/{pid}/assistant", {"messages": [{"role": "user", "text": "run the analysis of pain free 2 hours"}]})["actions"][0]
    work.post(f"/api/projects/{pid}/assistant/apply", {"action": card})
    files = {f["path"]: f for f in work.get(f"/api/projects/{pid}/files")}
    assert files["review.rm5"]["file"].endswith(".rm5")
    r = work.web.get(f"/api/projects/{pid}/review.rm5")
    assert r.status_code == 200, r.text
    root = ET.fromstring(r.content)
    assert {s.get("NAME") for s in root.iter("STUDY")} == {"Alder 2019", "Beech 2020", "Cedar 2021"}
    titles = {s.get("NAME"): s.find("REFERENCE/TI").text for s in root.iter("STUDY")}
    assert titles["Alder 2019"] == "A made-up trial of drug X"
    assert len(list(root.iter("DICH_DATA"))) == 3


def _review(comparisons: str) -> bytes:
    head = '<?xml version="1.0" encoding="UTF-8"?><COCHRANE_REVIEW><STUDIES_AND_REFERENCES><STUDIES><INCLUDED_STUDIES>'
    titles = {"Ada": "Drug X for adults with a made-up fever", "Bell": "A second made-up trial of drug Y in older people", "Cole": "Made-up comparison of X and Y after surgery"}
    studies = "".join(f'<STUDY ID="STD-{n}" NAME="{n} 2020" YEAR="2020"><REFERENCE PRIMARY="YES"><TI>{t}</TI></REFERENCE></STUDY>' for n, t in titles.items())
    return (head + studies + "</INCLUDED_STUDIES></STUDIES></STUDIES_AND_REFERENCES><ANALYSES_AND_DATA>" + comparisons + "</ANALYSES_AND_DATA></COCHRANE_REVIEW>").encode()


def test_the_same_outcome_in_two_comparisons_stays_two_outcomes(work):
    dich = '<DICH_DATA STUDY_ID="STD-{0}" EVENTS_1="{1}" TOTAL_1="100" EVENTS_2="{2}" TOTAL_2="100"/>'
    body = _review(
        '<COMPARISON ID="C1"><NAME>X versus placebo</NAME><DICH_OUTCOME ID="C1.1" EFFECT_MEASURE="RR"><NAME>Death</NAME>' + dich.format("Ada", 10, 20) + dich.format("Bell", 12, 18) + "</DICH_OUTCOME></COMPARISON>"
        '<COMPARISON ID="C2"><NAME>X versus Y</NAME><DICH_OUTCOME ID="C2.1" EFFECT_MEASURE="RR"><NAME>Death</NAME>' + dich.format("Cole", 9, 11) + dich.format("Ada", 8, 9) + "</DICH_OUTCOME>"
        '<O_E_OUTCOME ID="C2.2"><NAME>Time to relapse</NAME></O_E_OUTCOME></COMPARISON>'
    )
    view = work.start().add("two.rm5", body)
    names = {o["name"].lower() for o in view["outcomes"]}
    assert len(names) == 2 and all(n.startswith("death") for n in names) and names == {"death set 1", "death set 2"}  # by the number of the comparison, whose name is on its table
    assert not [i for i in view["issues"] if i["kind"] == "conflict"]
    assert "O − E and variance data" in view["messages"][-1]["text"]


def test_subgroups_large_numbers_and_unreadable_values():
    body = _review(
        '<COMPARISON ID="C1"><NAME>X versus placebo</NAME><DICH_OUTCOME ID="C1.1"><NAME>Death</NAME>'
        '<DICH_SUBGROUP><NAME>Adults</NAME><DICH_DATA STUDY_ID="STD-Ada" EVENTS_1="1234567" TOTAL_1="2345678" EVENTS_2="12" TOTAL_2="100"/></DICH_SUBGROUP>'
        '<DICH_SUBGROUP><NAME>Children</NAME><DICH_DATA STUDY_ID="STD-Bell" EVENTS_1="3" TOTAL_1="40" EVENTS_2="5" TOTAL_2="41"/></DICH_SUBGROUP></DICH_OUTCOME>'
        '<IV_OUTCOME ID="C1.2" LOG_DATA="YES"><NAME>Rescue</NAME><IV_DATA STUDY_ID="STD-Ada" EFFECT_SIZE="800" SE="1"/><IV_DATA STUDY_ID="STD-Bell" EFFECT_SIZE="-0.2" SE="0.3"/></IV_OUTCOME></COMPARISON>'
    )
    tables, left = revman.tables(body)
    death = next(t for t in tables if t["name"].endswith("Death"))
    assert death["rows"][1][:2] == ["Ada 2020", "Adults"] and death["rows"][1][2:4] == ["1234567", "2345678"]
    assert any("subgroups of Death" in x for x in left) and any("too large to be a log ratio" in x for x in left)
    assert len(next(t for t in tables if t["name"].endswith("Rescue"))["rows"]) == 2  # the head and Bell
    with pytest.raises(ValueError, match="UTF-8"):
        read.sheets("a.rm5", body.decode().encode("utf-16"))
