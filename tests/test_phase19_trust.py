"""Practice rounds, the search check, several results per paper, and the second look at numbers."""

from __future__ import annotations

import json

import pytest

from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchRun
from meta_engine.pipeline.checks import check_numbers, compare_readings
from meta_engine.core.models import ExtractionField, ExtractionValueVersion, FieldDataType
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.fulltext import add_study_pdf
from meta_engine.web import autopilot, known
from tests.test_phase11_fulltext_dataset import _pdf
from tests.test_phase18_autopilot import QUOTE, SEARCH, FakeAi, _done, _project, auto  # noqa: F401


def _many(monkeypatch, n: int) -> None:
    def search(db, request, body):
        pid = request.path_params["pid"]
        run = db.create_search_run(SearchRun(project_id=pid, source_db="pubmed", method="api", query_string="q", raw_hit_count=n))
        words = ["heart", "kidney", "village", "teacher", "farmer", "student", "nurse", "driver", "miner", "sailor", "baker", "writer", "singer", "tailor", "pilot"]
        db.insert_raw_records([
            RawRecord(project_id=pid, run_id=run.run_id, source_db="pubmed", title=f"{w} {w[::-1]} {'review' if i % 5 == 0 else 'survey'}", abstract="text", doi=f"10.1/{i}")
            for i, w in enumerate(words[:n])
        ])
        deduplicate_project(db, pid, auto_merge_fuzzy=False)

    monkeypatch.setattr(autopilot.setup, "run_search", search)


def test_practice_on_abstracts_is_blind_and_counts(auto, monkeypatch) -> None:
    client, ai, _ = auto
    _many(monkeypatch, 12)
    base = _project(client)
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    client.post(f"{base}/auto/run", json={**SEARCH, "practice": True})
    state = _done(client, base)
    assert state["waiting"] == 12 and state["practice"]["status"] == "offer"  # the AI has not read anything yet
    state = client.post(f"{base}/auto/practice", json={"action": "start"}).json()
    ids = [i["id"] for i in state["practice"]["items"]]
    assert len(ids) == 12 and state["practice"]["status"] == "decide"
    client.post(f"{base}/auto/run", json={"what": "practice", "consent": True})
    assert all(i["ai"] is None for i in _done(client, base)["practice"]["items"])  # hidden until every answer is given
    assert client.post(f"{base}/auto/practice", json={"action": "answer", "id": "other", "decision": "include"}).status_code == 400
    for i in ids:
        state = client.post(f"{base}/auto/practice", json={"action": "answer", "id": i, "decision": "include"}).json()
    assert state["practice"]["status"] == "compare"
    assert sorted(i["ai"] for i in state["practice"]["items"]) == ["exclude"] * 3 + ["include"] * 9
    assert client.post(f"{base}/auto/practice", json={"action": "answer", "id": ids[0], "decision": "exclude"}).status_code == 400
    assert client.post(f"{base}/auto/practice", json={"action": "finish", "reviewer_id": rev, "decisions": {ids[0]: "include"}}).status_code == 400
    state = client.post(f"{base}/auto/practice", json={"action": "finish", "reviewer_id": rev, "decisions": dict.fromkeys(ids, "include")}).json()
    assert state["practice"]["status"] == "" and all(r["decision"] == "include" for r in state["records"])


def test_few_abstracts_are_screened_without_practice(auto) -> None:
    client, *_ = auto
    base = _project(client)
    client.post(f"{base}/auto/run", json={**SEARCH, "practice": True})
    assert _done(client, base)["waiting"] == 0


def _with_pdfs(client, path, monkeypatch, n: int):
    _many(monkeypatch, n)
    base = _project(client)
    rev = client.post(f"{base}/reviewers", json={"name": "R"}).json()["id"]
    client.post(f"{base}/auto/run", json=SEARCH)
    rows = [{"id": r["id"], "decision": "include"} for r in _done(client, base)["records"]]
    client.post(f"{base}/auto/screening", json={"reviewer_id": rev, "decisions": rows})
    _done(client, base)
    with Database(path) as db:
        for r in rows:
            add_study_pdf(db, base.rsplit("/", 1)[-1], r["id"], _pdf())
    return base, rev


def test_practice_on_papers_compares_with_the_ai(auto, monkeypatch) -> None:
    client, ai, path = auto
    base, rev = _with_pdfs(client, path, monkeypatch, 6)
    assert client.get(f"{base}/auto").json()["paper_practice"]["status"] == "offer"
    state = client.post(f"{base}/auto/practice-papers", json={"action": "start"}).json()
    papers = state["paper_practice"]["papers"]
    assert len(papers) == 3 and state["paper_practice"]["status"] == "fill" and state["step"] == "papers"
    for p in papers:
        for f in client.get(f"{base}/papers/{p['key']}").json()["fields"]:
            assert f["value"] is None
            value = {"Events": "12", "Total": "100"}.get(f["label"])
            fix = {"field_id": f["id"], "reviewer_id": rev, "value": value or "not reported", "quote": QUOTE if value else "", "page": 2 if value else None}
            assert client.post(f"{base}/papers/{p['key']}/verify", json=fix).status_code == 200
    assert client.get(f"{base}/auto").json()["paper_practice"]["status"] == "ready"
    client.post(f"{base}/auto/run", json={"what": "practice_read", "consent": True})
    state = _done(client, base)
    rows = {r["field"]: r for r in state["paper_practice"]["rows"] if r["key"] == papers[0]["key"]}
    assert state["paper_practice"]["status"] == "compare" and state["step"] == "papers"
    assert {n: r["same"] for n, r in rows.items()} == {"Hypertension: Events": True, "Hypertension: Total": False, "Country": True, "Design": False}
    assert (rows["Hypertension: Total"]["mine"], rows["Hypertension: Total"]["ai"]) == ("100", "999")
    change = {"action": "describe", "field_id": rows["Hypertension: Total"]["field_id"], "description": "Everyone who was measured"}
    client.post(f"{base}/auto/practice-papers", json=change)
    client.post(f"{base}/auto/run", json={"what": "practice_read", "consent": True})
    _done(client, base)
    assert "Everyone who was measured" in ai.prompts[-1]
    state = client.post(f"{base}/auto/practice-papers", json={"action": "finish"}).json()
    assert state["paper_practice"]["status"] == "" and sum(p["read"] for p in state["papers"]) == 3


def test_a_second_reading_that_differs_has_to_be_looked_at(auto, monkeypatch) -> None:
    client, ai, path = auto
    first = FakeAi.generate_json

    def answer(self, prompt, schema):
        text = first(self, prompt, schema)
        asked = list(schema.model_fields)
        if "hypertension_total" in asked and asked.index("hypertension_total") < asked.index("hypertension_events"):  # the other way round: the second reading
            return json.dumps(json.loads(text) | {"hypertension_events": {"raw_value": "21", "page_number": 3}, "hypertension_total": {"raw_value": "999"}})
        return text

    monkeypatch.setattr(FakeAi, "generate_json", answer)
    base, rev = _with_pdfs(client, path, monkeypatch, 1)
    client.post(f"{base}/auto/run", json={"what": "read", "consent": True})
    state = _done(client, base)
    key = state["papers"][0]["key"]
    fields = {f["name"]: f for f in client.get(f"{base}/auto/papers/{key}").json()["fields"]}
    events = fields["Hypertension: Events"]
    assert events["checks"] == ["The second reading gave 21 (page 3)."] and fields["Hypertension: Total"]["read_twice"]
    seen = {f["id"]: f["value"] for f in fields.values()}
    url = f"{base}/auto/papers/{key}"
    after = {f["name"]: f["status"] for f in client.post(url, json={"reviewer_id": rev, "seen": seen}).json()["fields"]}
    assert after["Hypertension: Events"] == "check" and after["Design"] == "verified"
    after = {f["name"]: f for f in client.post(url, json={"reviewer_id": rev, "seen": seen, "checked": [events["id"]]}).json()["fields"]}
    assert after["Hypertension: Events"]["status"] == "verified" and after["Hypertension: Events"]["checks"] == []


def test_more_than_one_result_per_paper(auto, monkeypatch) -> None:
    client, ai, path = auto
    base, rev = _with_pdfs(client, path, monkeypatch, 2)
    key, other = [p["key"] for p in client.get(f"{base}/auto").json()["papers"]]
    study = client.get(f"{base}/auto").json()["papers"][0]["id"]
    add = lambda **b: client.post(f"{base}/papers/{key}/results", json=b)  # noqa: E731
    men, women, later = (add(name=n, separate=s).json()["id"] for n, s in (("Men", True), ("Women", True), ("12 months", False)))
    assert "already has" in add(name="men", separate=True).json()["error"]
    assert client.get(f"{base}/papers/{other}?result={men}").status_code == 400  # another paper's result
    fields = {f["label"]: f["id"] for f in client.get(f"{base}/papers/{key}").json()["fields"]}

    def save(result: str, events: str) -> None:
        for label, value in (("Events", events), ("Total", "100")):
            body = {"field_id": fields[label], "reviewer_id": rev, "value": value, "quote": QUOTE, "page": 2}
            assert client.post(f"{base}/papers/{key}/verify" + (f"?result={result}" if result else ""), json=body).status_code == 200

    save("", "12")
    save(men, "12")
    save(women, "100")
    whole = {f["label"]: f for f in client.get(f"{base}/papers/{key}").json()["fields"]}
    assert whole["Events"]["value"] == "12"  # the other results did not touch it
    assert "add up to 200" in whole["Total"]["checks"][0]
    for p in client.get(f"{base}/auto").json()["papers"]:
        client.post(f"{base}/decisions", json={"study_id": p["id"], "stage": "fulltext", "decision": "include", "reviewer_id": rev})

    def rows(chosen=None):
        return client.get(f"{base}/dataset", params={"outcome": "Hypertension", "type": "proportion", "choices": json.dumps({study: chosen} if chosen else {})})

    data = rows().json()
    assert [r["events"] for r in data["rows"]] == [12, None] and [r["name"] for r in data["papers"][0]["results"]] == ["Men", "Women", "12 months"]
    data = rows([men, women]).json()
    assert [r["events"] for r in data["rows"]] == [12, 100, None] and data["rows"][0]["label"].endswith(": Men")
    assert any("each counted as a study" in i for i in data["issues"])
    assert "count twice" in rows([men, later]).json()["error"] and "count twice" in rows(["", men]).json()["error"]
    assert "only for events or means" in rows([men, later, "=combine"]).json()["error"]  # a proportion has one group
    body = {"outcome": "Hypertension", "type": "proportion", "measure": "PLOGIT", "choices": {study: [men, women]}}
    made = client.post(f"{base}/analysis", json=body)
    assert made.status_code == 200, made.text
    assert client.get(f"{base}/analysis/{made.json()['id']}").json()["studies"] == 2

    assert [r["name"] for r in client.get(f"{base}/auto/table").json()["rows"]] == ["Whole study", "Men", "Women", "12 months", "Whole study"]
    client.post(f"{base}/papers/{key}/propose?result={later}", json={"consent": True})
    assert '"12 months"' in ai.prompts[-1] and '"12 months"' in ai.prompts[-2]
    assert client.get(f"{base}/auto").json()["papers"][0]["read"] is False  # only this result was read
    client.post(f"{base}/papers/{key}/results", json={"remove": later})
    assert [r["name"] for r in client.get(f"{base}/papers/{key}").json()["results"]] == ["Men", "Women"]


def test_only_groups_with_a_real_quote_are_offered(auto, monkeypatch) -> None:
    client, ai, path = auto
    base, _ = _with_pdfs(client, path, monkeypatch, 1)
    key = client.get(f"{base}/auto").json()["papers"][0]["key"]
    groups = [
        {"name": "Adults", "different_people": True, "source_quote": QUOTE, "page_number": 2},
        {"name": "Invented", "different_people": True, "source_quote": "Hypertension was present in 90 women.", "page_number": 2},
        {"name": "No number", "different_people": True, "source_quote": "Hypertension was present", "page_number": 2},
    ]
    monkeypatch.setattr(FakeAi, "generate_json", lambda self, prompt, schema: json.dumps({"groups": groups}))
    url = f"{base}/papers/{key}/results/find"
    assert client.post(url, json={}).status_code == 400
    assert [g["name"] for g in client.post(url, json={"consent": True}).json()["groups"]] == ["Adults"]


def _values(numbers: dict[str, tuple[str, str]]):
    fields, values = [], {}
    for name, (value, quote) in numbers.items():
        f = ExtractionField(project_id="p", name=name, data_type=FieldDataType.FLOAT, unit="%" if "Percent" in name else None)
        fields.append(f)
        values[f.field_id] = ExtractionValueVersion(project_id="p", report_id="r", field_id=f.field_id, version_number=1, raw_value=value, normalized_value=value, source_quote=quote)
    found = check_numbers(fields, values)
    return {f.name: found[f.field_id] for f in fields if f.field_id in found}


def test_numbers_that_do_not_add_up() -> None:
    assert _values({"H: Events": ("359", "affected 359 (26.3%), 95% CI 24 to 29"), "H: Total": ("1369", "")}) == {}
    assert "26.2%, but the quote says 62.3%" in _values({"H: Events": ("359", "359 (62.3%)"), "H: Total": ("1369", "")})["H: Events"][0]
    assert "cannot be 20 events among 10" in _values({"H: Events, control": ("20", ""), "H: Total, control": ("10", "")})["H: Events, control"][0]
    assert "from 0 to 100" in _values({"Percent male": ("120", "")})["Percent male"][0]
    assert "one group" in _values({"Percent male": ("45.6", "45.6% of RHTN cases were male")})["Percent male"][0]
    hr = {"D: Hazard ratio": ("0.8", ""), "D: HR 95% CI lower": ("0.64", ""), "D: HR 95% CI upper": ("1.0", "")}
    assert _values(hr) == {}
    assert "not inside" in _values({**hr, "D: Hazard ratio": ("1.2", "")})["D: Hazard ratio"][0]
    assert "not centred" in _values({**hr, "D: Hazard ratio": ("0.97", "")})["D: Hazard ratio"][0]


def test_readings_are_compared_as_numbers() -> None:
    v = ExtractionValueVersion(project_id="p", report_id="r", field_id="f", version_number=1, raw_value="1,369")
    assert compare_readings(v, {"value": "1369.0"}) == ("same", "")
    assert compare_readings(v, {"value": None}) == ("once", "") and compare_readings(v, {"value": "9"})[0] == "different" and compare_readings(v, None) == ("", "")


@pytest.mark.parametrize("line, kind, value", [
    ("https://doi.org/10.5334/GH.1211.", "doi", "10.5334/gh.1211"), ("PMID: 37334401", "pmid", "37334401"),
    ("https://pubmed.ncbi.nlm.nih.gov/37334401/", "pmid", "37334401"), ("Hypertension in 2020", "title", "Hypertension in 2020"),
])
def test_known_papers_are_recognised(line, kind, value) -> None:
    assert known.parse_paper(line)[kind] == value


def test_search_parts() -> None:
    assert known.split_parts('("a AND b"[tiab] OR c) AND (d) AND "x"[ad]') == ['("a AND b"[tiab] OR c)', "(d)", '"x"[ad]']
    assert known.split_parts("a OR b") == [] and known.split_parts("a AND b OR c") == []


def test_search_check(auto, monkeypatch) -> None:
    client, *_ = auto
    base = _project(client)

    class PubMed:
        def __init__(self, **_): ...
        def __enter__(self): return self
        def __exit__(self, *_): ...

        def esearch(self, query, *, retmax, retstart=0):
            if "[aid]" in query:
                return (0, []) if "none" in query else (1, ["11" if "10.1/0" in query else "22"])
            hits = [i for i in ("11", "22") if f"{i}[uid]" in query and not (i == "22" and "(b)" in query)]
            return len(hits), hits

    monkeypatch.setattr(known, "PubMedClient", PubMed)
    body = {"papers": "10.1/0\n- 10.1/missed\n10.1/none", "searches": [{"source": "pubmed", "query": "(a) AND (b)"}]}
    answer = client.post(f"{base}/known-papers", json=body).json()["papers"]
    assert [(p["status"], p["because"]) for p in answer] == [("found", []), ("missed", ["(b)"]), ("absent", [])]
    assert client.get(f"{base}/search").json()["known"] == {"text": "10.1/0\n10.1/missed\n10.1/none", "missing": []}
    client.post(f"{base}/auto/run", json=SEARCH)
    _done(client, base)
    assert client.get(f"{base}/auto").json()["known_missing"] == ["10.1/missed", "10.1/none"]
    client.post(f"{base}/known-papers", json={"papers": "", "searches": []})
    assert client.get(f"{base}/auto").json()["known_missing"] == []


def test_one_group_is_noticed_even_when_the_number_is_not_usable() -> None:
    f = ExtractionField(project_id="p", name="Mean age", data_type=FieldDataType.FLOAT)
    v = ExtractionValueVersion(project_id="p", report_id="r", field_id=f.field_id, version_number=1, raw_value="62.13 ± 7.56", source_quote="true RHTN group (mean ± Std. = 62.13 ± 7.56)")
    assert "one group" in check_numbers([f], {f.field_id: v})[f.field_id][0]
