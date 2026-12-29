"""Version 1.4: scans, tables, variables with a group and time point, files with evidence, and the star map."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont

from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    ExtractionField,
    FieldDataType,
    Project,
)
from meta_engine.core.normalize import surname
from meta_engine.pipeline import extractor, ocr, tables
from meta_engine.pipeline.pdf_parser import parse_pdf
from meta_engine.web.export import column_names
from tests.test_phase18_autopilot import (  # noqa: F401
    QUOTE,
    SEARCH,
    _done,
    _project,
    auto,
)


def _scan(path: Path) -> Path:
    page = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(page)
    for n, line in enumerate(["Results", "Live birth 27 of 128 women", "Mean age 28.4 years"]):
        draw.text((120, 200 + 90 * n), line, fill="black", font=ImageFont.load_default(44))
    page.save(path, resolution=150)
    return path


def test_a_scan_is_read_once_and_stays_marked(tmp_path: Path, monkeypatch) -> None:
    pdf = _scan(tmp_path / "a.pdf")
    before = parse_pdf(pdf)
    assert before.ocr_needed_pages == [1] and not before.pages[0].markdown.strip()
    ocr.read_scans(pdf, [1])
    after = parse_pdf(pdf)
    assert after.ocr_needed_pages == [1] and "27 of 128" in after.pages[0].markdown and "28.4" in after.pages[0].markdown
    monkeypatch.setattr(ocr, "_read", lambda *a: pytest.fail("read twice"))
    ocr.read_scans(pdf, [1])


def test_two_columns_are_read_one_after_the_other() -> None:
    left = [(50.0, 100.0 + 20 * n, 480.0, 115.0 + 20 * n, f"left {n}") for n in range(6)]
    right = [(520.0, 100.0 + 20 * n, 950.0, 115.0 + 20 * n, f"right {n}") for n in range(6)]
    title = (50.0, 20.0, 950.0, 40.0, "Title")
    text = ocr._in_order([*right, title, *left], 1000).split("\n")
    assert text == ["Title", *(f"left {n}" for n in range(6)), *(f"right {n}" for n in range(6))]
    row = [(50.0, 100.0, 200.0, 115.0, "Age"), (400.0, 101.0, 450.0, 116.0, "41.2"), (700.0, 99.0, 750.0, 114.0, "40.8")]
    assert ocr._in_order(row, 1000) == "Age | 41.2 | 40.8"


def test_table_columns_stay_apart() -> None:
    class Page:
        width, height = 600, 800

        def extract_words(self, **_):
            rows = [["Table 1. Baseline", 50], ["Variable", 50, "Metformin", 250, "Placebo", 400], ["Age", 50, "41.2", 250, "40.8", 400], ["Women", 50, "12", 250, "14", 400]]
            out = []
            for n, row in enumerate(rows):
                for text, x in zip(row[::2], row[1::2]):
                    for word in text.split():
                        out.append({"text": word, "x0": x, "x1": x + 5 * len(word), "top": 100 + 15 * n, "bottom": 110 + 15 * n})
                        x += 5 * len(word) + 3
            return out

        def __getattr__(self, name):
            return []

    found = str(tables.page_tables(Page()))
    assert "41.2 | 40.8" in found and "12 | 14" in found


def test_a_quote_from_a_table_is_found_without_its_bars() -> None:
    assert extractor.find_exact_quote("Age 41.2 40.8", "Age | 41.2 | 40.8") == "Age 41.2 40.8"


def test_a_long_list_is_asked_in_groups(tmp_path: Path) -> None:
    fields = [ExtractionField(project_id="p", name=f"V{n}", data_type=FieldDataType.STRING) for n in range(23)]
    groups = extractor._in_groups(fields)
    assert all(len(g) <= extractor.FIELDS_AT_ONCE for g in groups) and [f for g in groups for f in g] == fields


def test_one_variable_for_each_group(auto) -> None:  # noqa: F811
    client, _, path = auto
    base = _project(client)
    row = {"name": "BMI", "type": "number", "description": "Mean BMI.", "unit": "kg/m²", "who": "each group", "when": "12 weeks"}
    assert client.post(f"{base}/fields", json={"variables": [row]}).json()["created"] == 2
    assert client.post(f"{base}/fields", json={"variables": [row]}).json()["created"] == 0
    made = {f.name: f.description for f in Database(path).list_extraction_fields(base.rsplit("/", 1)[1])}
    assert made["BMI, treatment"] == "Mean BMI. Time point: 12 weeks. Only in this group: treatment group" and "BMI, control" in made


def _read(client, base) -> str:
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    client.post(f"{base}/auto/run", json=SEARCH)
    rows = [{"id": r["id"], "decision": r["ai"]["decision"]} for r in _done(client, base)["records"]]
    client.post(f"{base}/auto/screening", json={"reviewer_id": rev, "decisions": rows})
    _done(client, base)
    client.post(f"{base}/auto/run", json={"what": "read", "consent": True, "twice": False})
    _done(client, base)
    return rev


def test_new_variables_are_collected_from_papers_already_read(auto) -> None:  # noqa: F811
    client, ai, _ = auto
    base = _project(client)
    _read(client, base)
    client.post(f"{base}/fields", json={"variables": [{"name": "Funding", "type": "text"}]})
    assert [p["new_fields"] for p in _done(client, base)["papers"] if p["has_pdf"]] == [1]
    ai.prompts.clear()
    usual = ai.generate_json
    ai.generate_json = lambda prompt, schema: json.dumps({**json.loads(usual(prompt, schema)), "funding": {"raw_value": None}})
    client.post(f"{base}/auto/run", json={"what": "read_new", "consent": True})
    state = _done(client, base)
    assert state["job"]["error"] == "" and all(not p["new_fields"] for p in state["papers"])
    assert ai.prompts and all("Funding" in p and "Country" not in p.split("PAGE 2")[-1] for p in ai.prompts)


def test_files_with_evidence(auto) -> None:  # noqa: F811
    client, _, _ = auto
    base = _project(client)
    rev = _read(client, base)
    key = next(p["key"] for p in client.get(f"{base}/auto").json()["papers"] if p["has_pdf"])
    seen = {f["id"]: f["value"] for f in client.get(f"{base}/auto/papers/{key}").json()["fields"]}
    client.post(f"{base}/auto/papers/{key}", json={"reviewer_id": rev, "seen": seen})
    book = load_workbook(io.BytesIO(client.get(f"{base}/extracted.xlsx").content))
    assert book.sheetnames == ["Data", "Evidence", "Variables", "AI"]
    proof = {r[2]: r for r in book["Evidence"].iter_rows(min_row=2, values_only=True) if r[10] == "Hypertension among adults"}
    assert proof["Hypertension: Events"][3] == 12 and proof["Hypertension: Events"][5:8] == ("Confirmed", QUOTE, 2)
    assert proof["Hypertension: Total"][5] == "Suggested, not confirmed" and proof["Country"][5] == "Not reported (confirmed)"
    data = [dict(zip([c.value for c in book["Data"][1]], r)) for r in book["Data"].iter_rows(min_row=2, values_only=True)]
    mine = next(d for d in data if d["Title"] == "Hypertension among adults")
    assert mine["Hypertension: Events"] == 12 and mine["Hypertension: Total"] is None  # not confirmed, so not in the clean data
    table = list(csv.DictReader(io.StringIO(client.get(f"{base}/extracted.csv").text)))
    mine = next(d for d in table if d["title"] == "Hypertension among adults")
    assert (mine["hypertension_events"], mine["hypertension_total"], mine["country"], mine["design"]) == ("12", "NA", "NA", "survey")


def test_names_that_statistics_programs_accept() -> None:
    names = ["BMI (kg/m²)", "BMI kg m2", "6-week weight", "Year", "Âge moyen", "???"]
    fields = [ExtractionField(project_id="p", name=n, data_type=FieldDataType.STRING) for n in names]
    assert column_names(fields) == ["bmi_kg_m2", "bmi_kg_m2_2", "v_6_week_weight", "year_2", "age_moyen", "variable"]


@pytest.mark.parametrize(("name", "last"), [("Haddad, Rami", "Haddad"), ("Haddad R", "Haddad"), ("De Leo V", "De Leo"), ("Rami A. Haddad", "Haddad"), ("WHO", "WHO"), ("", "")])
def test_surnames(name: str, last: str) -> None:
    assert surname(name) == last


@pytest.fixture
def library(tmp_path: Path, monkeypatch):
    from starlette.testclient import TestClient

    from meta_engine.web.server import create_app

    path = tmp_path / "t.db"
    client = TestClient(create_app(path), base_url="http://127.0.0.1")
    db = Database(path)
    pid, second = (db.create_project(Project(title=t)).project_id for t in ("P", "Q"))
    text = "Metformin and ovulation in polycystic ovary syndrome"
    study = lambda n, p=pid: db.upsert_canonical_study(CanonicalStudy(project_id=p, title=f"Paper {n} about {text}", abstract=f"<p>UNLABELLED: {text}, where p < 0.05 and n > 3.</p>", doi=f"10.1000/{n}", authors=["Haddad R", "Aziz M"], year=2000 + n)).study_id  # noqa: E731
    ids, twin = [study(n) for n in range(3)], study(0, second)
    verdicts = {pid: dict.fromkeys(ids[:2], "include"), second: {twin: "exclude"}}
    monkeypatch.setattr("meta_engine.web.starmap._verdicts", lambda db, p: verdicts[p])
    asked: list[str] = []

    def answer(self, params):
        asked.append(params["filter"])
        if params["filter"].startswith("doi:"):
            return {"results": [{"id": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.1000/{n}", "referenced_works": (["https://openalex.org/W2"] if n == 0 else []) + ["https://openalex.org/W9"]} for n in range(3)]}
        return {"results": [{"id": "https://openalex.org/W9", "title": "Landmark trial", "doi": None, "publication_year": 1998, "type": "article"}]}

    monkeypatch.setattr(OpenAlexClient, "_get_with_retry", answer)
    return client, db, pid, second, ids, asked


def test_the_library_map(library) -> None:
    client, db, pid, second, ids, asked = library
    first = client.get("/api/library").json()
    assert len(first["papers"]) == 3 and first["date"] is None and first["new"] == 3 and not asked  # nothing leaves before someone asks
    both = next(p for p in first["papers"] if len(p["in"]) == 2)
    assert {(i["project"], i["verdict"]) for i in both["in"]} == {(pid, "include"), (second, "exclude")}
    assert len(first["ideas"]) == 3 and len(first["authors"]) == 3
    found = client.post("/api/library/citations", json={}).json()
    place = {p["in"][-1]["id"] if len(p["in"]) == 1 else ids[0]: i for i, p in enumerate(found["papers"])}
    assert found["cites"] == [[place[ids[0]], place[ids[2]]]] and found["new"] == 0
    assert [(m["title"], len(m["by"])) for m in found["missed"]] == [("Landmark trial", 2)]
    assert all("Paper" not in a and "Haddad" not in a for a in asked)  # only DOIs and PubMed numbers leave
    before = len(asked)
    client.post("/api/library/citations", json={})
    assert len(asked) == before  # what is known is not asked again
    assert client.get(f"/api/projects/{pid}/missed").json() == {"count": 1} and client.get(f"/api/projects/{second}/missed").json() == {"count": 0}
    assert len(client.get(f"/api/library?project={second}").json()["papers"]) == 1


def test_a_star_shows_its_abstract_and_a_missed_paper_can_be_added(library) -> None:
    client, db, pid, second, ids, _ = library
    star = client.get(f"/api/library/paper?project={pid}&id={ids[1]}").json()
    assert star["abstract"] == "Metformin and ovulation in polycystic ovary syndrome, where p < 0.05 and n > 3."
    assert client.get(f"/api/library/paper?project={second}&id={ids[1]}").status_code == 400
    client.post("/api/library/citations", json={})
    assert client.get("/api/library/paper?work=W9").status_code == 200
    assert client.post("/api/library/add", json={"project": second, "work": "W9"}).status_code == 200
    assert [r.method.value for r in db.list_search_runs(second)] == ["citations"]
    assert any(s.title == "Landmark trial" for s in db.list_canonical_studies(second))
    assert client.post("/api/library/add", json={"project": pid, "work": "W9|W1"}).status_code == 400


def test_the_value_of_one_group_comes_from_the_table_first() -> None:
    from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage

    pages = [ParsedPage(page_number=n, markdown="Median age was 56.4 years in all the people. " * 200) for n in range(1, 5)]
    pages[2].tables = ["Table 1 | Metformin | Placebo\nAge (y) | 56.5 | 56.2"]
    doc = ParsedDocument.model_construct(pages=pages)
    age = ExtractionField(project_id="p", name="Age", data_type=FieldDataType.FLOAT, description=f"Median age. {extractor.ONE_GROUP}metformin")
    country = ExtractionField(project_id="p", name="Country", data_type=FieldDataType.STRING)
    prompts: list[str] = []

    class Hurried:
        def generate_json(self, prompt, schema) -> str:
            prompts.append(prompt)
            value = "56.5" if len(prompt) < 25_000 else "56.4"
            return json.dumps({"age": {"raw_value": value, "source_quote": "x", "page_number": 3}} if "Age" in schema.model_fields or "age" in schema.model_fields else {"country": {"raw_value": "Spain"}})

    found = extractor.ask_for_fields(Hurried(), Project(title="P"), doc, [country, age])
    assert found[age.field_id].raw_value == "56.5" and found[country.field_id].raw_value == "Spain" and len(prompts) == 2


def test_the_apps_own_licence_is_listed() -> None:
    from meta_engine.web.licences import python_text

    assert "DALIL\nLicence: All rights reserved" in python_text()


def test_what_was_overlooked_is_asked_again_with_the_right_table() -> None:
    from meta_engine.pipeline.pdf_parser import ParsedDocument, ParsedPage

    long = "Nothing to see in this sentence about methods. " * 200
    pages = [ParsedPage(page_number=n, markdown=long) for n in range(1, 5)]
    pages[2].tables = ["Table 1 | Metformin | Placebo\nCurrent smokers | 7 | 4"]
    doc = ParsedDocument.model_construct(pages=pages)
    field = ExtractionField(project_id="p", name="Smokers", data_type=FieldDataType.INTEGER, description="Number of current smokers")
    other = ExtractionField(project_id="p", name="Country", data_type=FieldDataType.STRING)
    prompts: list[str] = []

    class Overlooks:
        def generate_json(self, prompt, schema) -> str:
            prompts.append(prompt)
            if len(prompts) == 1:
                return json.dumps({"smokers": {"raw_value": None}, "country": {"raw_value": "Spain"}})
            return json.dumps({"smokers": {"raw_value": "7", "source_quote": "Current smokers | 7 | 4", "page_number": 3}})

    found = extractor.ask_for_fields(Overlooks(), Project(title="P"), doc, [field, other])
    assert found[field.field_id].raw_value == "7" and found[other.field_id].raw_value == "Spain"
    assert len(prompts) == 2 and len(prompts[1]) < len(prompts[0]) / 2 and "Current smokers | 7 | 4" in prompts[1] and "Country" not in prompts[1]
    assert len(doc.pages) == 4  # the paper itself is not changed


def test_a_shortened_table_quote_becomes_the_whole_row() -> None:
    table = "Table 1 | Metformin Group | Placebo Group\n | (n = 19) | (n = 21)\nAge (y) | 56.5 (53-62) | 56.2 (53-59)\nFemale | 7 (36.8) | 5 (23.8)\nFemale smokers | 7 (36.8) | 4 (19.0)"
    row = extractor._table_row
    assert row("Placebo Group\n(n = 21)\nAge (y) | 56.2 (53-59)", [table]) == "Age (y) | 56.5 (53-62) | 56.2 (53-59)"
    assert row("Female | 5 (23.8)", [table]) == "Female | 7 (36.8) | 5 (23.8)"
    assert row("Female | 9 (42.9)", [table]) is None  # a number that is not in the paper
    assert row("Age (y) | 5 (23.8)", [table]) is None  # a number from another row
    assert row("Age (y)", [table]) is None
    assert row("Female | 5 (23.8)", [table, table.replace("7 (36.8) | 5", "8 (40.0) | 5")]) is None  # two rows fit


def test_plain_numbers_keep_their_digits() -> None:
    read = lambda v: extractor.GroundedFieldValue.model_validate(json.loads('{"raw_value": %s}' % v, parse_float=str)).raw_value  # noqa: E731
    assert [read(v) for v in ("24.80", "19", "-0.50", "true", "null", '"x"')] == ["24.80", "19", "-0.50", "yes", None, "x"]


def test_the_table_of_all_values_marks_drafts_and_keeps_two_readers_apart(auto) -> None:  # noqa: F811
    client, _, _ = auto
    base = _project(client)
    _read(client, base)

    def cells() -> dict:
        table = client.get(f"{base}/values").json()
        names = [f["name"] for f in table["fields"]]
        row = next(r for r in table["rows"] if r["title"] == "Hypertension among adults")
        return dict(zip(names, row["cells"]))

    draft = cells()["Hypertension: Events"]
    assert (draft["value"], draft["sure"], draft["page"]) == ("12", False, 2) and draft["quote"]
    client.post(f"{base}/double", json={"on": True, "names": ["Me", "Kim"], "values": True})
    hidden = cells()["Hypertension: Events"]
    assert hidden["value"] is None and hidden["quote"] is None and hidden["status"] == "Not confirmed yet"


def test_a_plot_is_shown_from_a_saved_analysis_without_asking_an_ai(auto) -> None:  # noqa: F811
    client, _, _ = auto
    base = _project(client)
    said = client.post(f"{base}/assistant", json={"messages": [{"role": "user", "text": "Can you show me the funnel plot?"}]}).json()
    assert "no analysis has been run" in said["reply"] and said["actions"][0]["view"] == "analysis"
