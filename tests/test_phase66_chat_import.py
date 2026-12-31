"""Bringing in outside work from the project chat: what Murph says about a file, read by fixed rules, before anything is saved."""

import csv
import io

from tests.test_phase55_bring import _ris, work  # noqa: F401


def _csv(head, *rows) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(head)
    w.writerows(rows)
    return out.getvalue().encode()


PUBMED = ["PMID", "Title", "Authors", "Citation", "First Author", "Journal/Book", "Publication Year", "Create Date", "PMCID", "NIHMS ID", "DOI"]
SCOPUS = ["Authors", "Author full names", "Author(s) ID", "Title", "Year", "Source title", "Volume", "Cited by", "DOI", "Link", "Abstract", "Document Type", "Source", "EID"]


def _roles(view):
    return {c["name"]: c["role"] for f in view["files"] for t in f["sheets"] for c in t["columns"]}


def test_a_pubmed_export_is_named_and_its_columns_matched(work):
    view = work.start().add("pubmed-export.csv", _csv(PUBMED, ["30100001", "Drug A after stroke", "Smith J, Lee K", "Stroke. 2019;50:1-9", "Smith J", "Stroke", "2019", "2019/01/01", "", "", "10.1/a"]))
    said = view["messages"][-1]["text"]
    assert said.startswith("pubmed-export.csv is an export from PubMed with 1 row. I matched titles, authors, years, journals, DOIs and PubMed numbers.")
    assert "You go on with screening titles and abstracts." in said and "not sure" not in said
    roles = _roles(view)
    assert roles["Journal/Book"] == "journal" and roles["Citation"] == "skip" and roles["Create Date"] == "skip"
    assert work.get("/api/projects") == []  # nothing is saved before the person agrees


def test_a_scopus_export_asks_about_none_of_its_own_columns(work):
    row = ["Smith J.; Lee K.", "", "", "Drug A after stroke", "2019", "Stroke", "50", "12", "10.1/a", "https://x", "An abstract.", "Article", "Scopus", "2-s2.0-1"]
    view = work.start().add("scopus.csv", _csv(SCOPUS, row))
    assert "an export from Scopus" in view["messages"][-1]["text"]
    assert not any(c.get("unsure") for f in view["files"] for t in f["sheets"] for c in t["columns"])
    assert _roles(view)["EID"] == "skip" and _roles(view)["Abstract"] == "abstract"


def test_the_decisions_in_a_rayyan_csv_are_read_from_its_notes(work):
    head = ["key", "title", "authors", "journal", "year", "abstract", "notes", "doi"]
    rows = [[f"r{i}", f"Drug A after stroke, trial {i}", "Smith J", "Stroke", "2019", "", f'RAYYAN-INCLUSION: {{"Kim"=>"{d}"}}' + (" | RAYYAN-EXCLUSION-REASONS: wrong population" if d == "Excluded" else ""), f"10.1/{i}"]
            for i, d in enumerate(["Included", "Excluded", "Included", "Maybe"])]
    view = work.start().add("rayyan-export.csv", _csv(head, *rows))
    assert view["stage"] == "decisions" and "is a Rayyan export" in view["messages"][-1]["text"]
    assert view["summary"]["excluded_abstract"] == 1 and view["summary"]["to_read"] == 2 and view["summary"]["open"] == 1
    assert _roles(view)["notes"] == "skip" and _roles(view)["key"] == "skip"
    view = work.say("the rest were excluded by title and abstract")
    assert view["rest"] == "exclude" and view["ready"]


def test_the_same_paper_twice_is_counted_once_and_said(work):
    view = work.start().add("zotero-library.ris", _ris(["Smith", "Lee", "Khan"]) + _ris(["Smith"]))
    assert view["summary"]["rows"] == 4 and view["summary"]["papers"] == 3 and view["summary"]["duplicates"] == 1
    assert "a file from a reference manager" in view["messages"][-1]["text"] and "1 row was the same paper again" in view["messages"][-1]["text"]


def test_a_paper_that_two_databases_found_counts_once(work):
    work.start().add("pubmed-export.csv", _csv(PUBMED, ["1", "Drug A after stroke", "Smith J", "", "", "Stroke", "2019", "", "", "", "10.1/a"], ["2", "Drug B after stroke", "Lee K", "", "", "Stroke", "2020", "", "", "", "10.1/b"]))
    row = lambda t, d: ["Smith J.", "", "", t, "2019", "Stroke", "", "", d, "", "", "Article", "Scopus", "e"]  # noqa: E731
    view = work.add("scopus.csv", _csv(SCOPUS, row("Drug A after stroke", "10.1/a"), row("Drug C after stroke", "10.1/c")))
    assert view["summary"]["papers"] == 3 and view["summary"]["duplicates"] == 1
    assert "1 row was the same paper again" in view["messages"][-1]["text"]
