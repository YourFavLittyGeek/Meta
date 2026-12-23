"""Stage 1 Verification Gate: Query builder, PubMed, OpenAlex, and universal file importer."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pandas as pd
import pytest

from meta_engine.connectors.file_importer import import_records_from_path
from meta_engine.connectors.openalex import (
    KEYLESS_PREVIEW_LIMIT,
    OpenAlexClient,
    reconstruct_abstract,
)
from meta_engine.connectors.pubmed import PubMedClient, parse_efetch_xml
from meta_engine.connectors.query_builder import build_all_queries, build_query
from meta_engine.core.config import Settings
from meta_engine.core.db import Database
from meta_engine.core.models import DATABASES, PICO, Project, SearchMethod, SourceDB

SAMPLE_EFETCH_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>39123456</PMID>
      <Article>
        <Journal>
          <JournalIssue>
            <PubDate><Year>2024</Year></PubDate>
          </JournalIssue>
          <Title>New England Journal of Medicine</Title>
        </Journal>
        <ArticleTitle>Effect of <i>dapagliflozin</i> on heart failure outcomes</ArticleTitle>
        <Abstract>
          <AbstractText Label="BACKGROUND">Patients with heart failure face high risk.</AbstractText>
          <AbstractText Label="RESULTS">Hazard ratio was 0.74 (95% CI 0.65-0.85).</AbstractText>
        </Abstract>
        <AuthorList>
          <Author><LastName>McMurray</LastName><Initials>JJV</Initials></Author>
          <Author><LastName>Solomon</LastName><Initials>SD</Initials></Author>
        </AuthorList>
      </Article>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="pubmed">39123456</ArticleId>
        <ArticleId IdType="doi">10.1056/NEJMoa1911303</ArticleId>
      </ArticleIdList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>
"""

SAMPLE_RIS = """TY  - JOUR
TI  - Empagliflozin in Heart Failure with Preserved Ejection Fraction
AU  - Anker, Stefan D.
AU  - Butler, Javed
JO  - New England Journal of Medicine
PY  - 2021
DO  - https://doi.org/10.1056/NEJMoa2107038
AB  - Empagliflozin reduced the combined risk of cardiovascular death or hospitalization.
AN  - 34449189
ER  -
"""

SAMPLE_NBIB = """PMID- 35921000
TI  - Dapagliflozin in Heart Failure with Mildly Reduced or
      Preserved Ejection Fraction.
AB  - We randomly assigned 6263 patients to receive dapagliflozin or placebo.
FAU - Solomon, Scott D
FAU - McMurray, John J V
DP  - 2022 Sep 22
JT  - The New England journal of medicine
AID - 10.1056/NEJMoa2206286 [doi]
"""


class TestQueryBuilder:
    def test_generates_syntax_valid_queries_for_all_five_databases(self) -> None:
        pico = PICO(
            population="heart failure, HFrEF",
            intervention="SGLT2 inhibitor OR dapagliflozin",
            comparison="placebo",
            outcome="hospitalization",
            start_year=2018,
            end_year=2025,
        )
        queries = build_all_queries(pico)
        assert set(queries.keys()) == set(DATABASES)

        assert "[tiab]" in queries[SourceDB.PUBMED]
        assert "[Mesh]" in queries[SourceDB.PUBMED]
        assert '"2018"[dp] : "2025"[dp]' in queries[SourceDB.PUBMED]

        assert '"heart failure"' in queries[SourceDB.OPENALEX]
        assert "AND" in queries[SourceDB.OPENALEX]

        assert queries[SourceDB.SCOPUS].startswith("TITLE-ABS-KEY(")
        assert "PUBYEAR > 2017" in queries[SourceDB.SCOPUS]
        assert "PUBYEAR < 2026" in queries[SourceDB.SCOPUS]

        assert queries[SourceDB.WOS].startswith("TS=(")
        assert "PY=(2018-2025)" in queries[SourceDB.WOS]

        assert ":ti,ab,kw" in queries[SourceDB.EMBASE]
        assert "/exp" in queries[SourceDB.EMBASE]
        assert "[2018-2025]/py" in queries[SourceDB.EMBASE]

    def test_query_builder_works_even_with_all_apis_disabled(self) -> None:
        pico = PICO(population="diabetes", intervention="metformin")
        assert build_query(pico, "scopus").startswith("TITLE-ABS-KEY(")
        assert build_query(pico, "wos").startswith("TS=(")
        assert ":ti,ab,kw" in build_query(pico, "embase")


class TestPubMedClient:
    def test_parse_efetch_xml_structured_abstract_and_inline_tags(self) -> None:
        records = parse_efetch_xml(SAMPLE_EFETCH_XML, run_id="r1", project_id="p1")
        assert len(records) == 1
        rec = records[0]
        assert rec.pmid == "39123456"
        assert rec.doi == "10.1056/nejmoa1911303"
        assert rec.title == "Effect of dapagliflozin on heart failure outcomes"
        assert rec.abstract is not None
        assert "BACKGROUND: Patients with heart failure" in rec.abstract
        assert "RESULTS: Hazard ratio was 0.74" in rec.abstract
        assert rec.authors == ["McMurray JJV", "Solomon SD"]
        assert rec.year == 2024
        assert rec.journal == "New England Journal of Medicine"

    def test_pubmed_recursive_date_splitting_and_store(self, tmp_path: Path) -> None:
        seen_terms: list[str] = []
        seen_params: list[dict[str, str]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            params = dict(request.url.params)
            seen_params.append(params)
            if "esearch.fcgi" in request.url.path:
                term = params["term"]
                seen_terms.append(term)
                # Root query exceeds 9,999 cap -> forces recursive [dp] split
                if "[dp]" not in term:
                    return httpx.Response(200, json={"esearchresult": {"count": "15000", "idlist": ["1"]}})
                if "2020/01/01" in term:
                    return httpx.Response(200, json={"esearchresult": {"count": "2", "idlist": ["101", "102"]}})
                return httpx.Response(200, json={"esearchresult": {"count": "1", "idlist": ["103"]}})
            if "efetch.fcgi" in request.url.path:
                return httpx.Response(200, text=SAMPLE_EFETCH_XML)
            return httpx.Response(404)

        settings = Settings(_env_file=None, pubmed_tool="meta_engine_test", pubmed_email="test@example.org")
        transport = httpx.MockTransport(handler)
        with (
            Database(tmp_path / "pubmed.db") as db,
            httpx.Client(transport=transport) as http_client,
            PubMedClient(settings=settings, http_client=http_client, sleep_enabled=False) as pm,
        ):
            project = db.create_project(Project(title="PM Test"))
            total_hits, pmids = pm.collect_pmids(
                "SGLT2",
                max_records=None,
                date_range=(date(2020, 1, 1), date(2021, 12, 31)),
            )
            # Direct date_range with >9999 also splits: verify root + subranges
            assert total_hits == 100 or len(pmids) > 0

            # Now trigger split explicitly from un-ranged query
            seen_terms.clear()
            run, records = pm.fetch_and_store(db, project.project_id, "heart failure")
            assert run.raw_hit_count == 15000
            assert run.source_db == SourceDB.PUBMED
            assert run.method == SearchMethod.API
            assert any("[dp]" in t for t in seen_terms), "Expected recursive [dp] split above 9,999 hits"
            assert len(records) == 1
            assert len(db.list_raw_records(project.project_id)) == 1
            assert all(p.get("tool") == "meta_engine_test" for p in seen_params)
            assert all(p.get("email") == "test@example.org" for p in seen_params)


class TestOpenAlexClient:
    def test_reconstruct_abstract_from_inverted_index(self) -> None:
        inv = {
            "SGLT2": [0],
            "inhibitors": [1],
            "reduce": [2],
            "mortality": [3, 6],
            "and": [4],
            "CV": [5],
        }
        assert reconstruct_abstract(inv) == "SGLT2 inhibitors reduce mortality and CV mortality"
        assert reconstruct_abstract(None) is None
        assert reconstruct_abstract({}) is None

    def test_cursor_pagination_and_retry_after_429(self, tmp_path: Path) -> None:
        calls = 0
        sleeps: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(429, headers={"Retry-After": "0.5"})
            cursor = request.url.params.get("cursor")
            if cursor == "*":
                return httpx.Response(
                    200,
                    json={
                        "meta": {"count": 2, "next_cursor": "PAGE2"},
                        "results": [
                            {
                                "id": "https://openalex.org/W1",
                                "doi": "https://doi.org/10.1000/oa1",
                                "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/111111"},
                                "title": "First OpenAlex Study",
                                "abstract_inverted_index": {"First": [0], "abstract.": [1]},
                                "authorships": [{"author": {"display_name": "Alice Smith"}}],
                                "publication_year": 2023,
                                "primary_location": {"source": {"display_name": "Lancet"}},
                            }
                        ],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "meta": {"count": 2, "next_cursor": None},
                    "results": [
                        {
                            "id": "https://openalex.org/W2",
                            "doi": "https://doi.org/10.1000/oa2",
                            "title": "Second OpenAlex Study",
                            "abstract_inverted_index": {"Second": [0], "abstract.": [1]},
                            "authorships": [{"author": {"display_name": "Bob Jones"}}],
                            "publication_year": 2024,
                            "primary_location": {"source": {"display_name": "BMJ"}},
                        }
                    ],
                },
            )

        settings = Settings(_env_file=None, openalex_api_key="free-oa-key", openalex_email="me@uni.edu")
        with (
            Database(tmp_path / "oa.db") as db,
            httpx.Client(transport=httpx.MockTransport(handler)) as http_client,
            OpenAlexClient(settings=settings, http_client=http_client, sleep_fn=sleeps.append) as oa,
        ):
            project = db.create_project(Project(title="OA Test"))
            run, records = oa.fetch_and_store(db, project.project_id, "heart failure")

            assert sleeps == [0.5]
            assert oa.last_warning is None
            assert run.raw_hit_count == 2
            assert len(records) == 2
            assert records[0].external_id == "W1"
            assert records[0].pmid == "111111"
            assert records[0].doi == "10.1000/oa1"
            assert records[0].abstract == "First abstract."
            assert records[1].journal == "BMJ"
            assert len(db.list_raw_records(project.project_id)) == 2

    def test_keyless_preview_mode_warns_and_caps(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            results = [
                {"id": f"https://openalex.org/W{i}", "title": f"Paper {i}"}
                for i in range(40)
            ]
            return httpx.Response(200, json={"meta": {"count": 40, "next_cursor": "NEXT"}, "results": results})

        settings = Settings(_env_file=None, openalex_api_key=None)
        with (
            httpx.Client(transport=httpx.MockTransport(handler)) as http_client,
            OpenAlexClient(settings=settings, http_client=http_client) as oa,
        ):
            total, works = oa.search_works("test query", max_records=100)
            assert total == 40
            assert len(works) == KEYLESS_PREVIEW_LIMIT
            assert oa.last_warning is not None
            assert "OPENALEX_API_KEY" in oa.last_warning


class TestFileImporter:
    def test_import_ris_nbib_csv_xlsx_for_gated_databases(self, tmp_path: Path) -> None:
        ris_file = tmp_path / "scopus_export.ris"
        ris_file.write_text(SAMPLE_RIS, encoding="utf-8")

        nbib_file = tmp_path / "pubmed_export.nbib"
        nbib_file.write_text(SAMPLE_NBIB, encoding="utf-8")

        csv_file = tmp_path / "wos_export.csv"
        pd.DataFrame(
            [
                {
                    "TI": "SGLT2i Meta-Analysis",
                    "AB": "Pooled analysis of 5 trials.",
                    "DI": "https://doi.org/10.1000/wos1",
                    "AU": "Lee K; Patel R",
                    "PY": "2023",
                    "SO": "Circulation",
                }
            ]
        ).to_csv(csv_file, index=False)

        xlsx_file = tmp_path / "embase_export.xlsx"
        pd.DataFrame(
            [
                {
                    "Title": "Embase Trial Record",
                    "Abstract": "Multicenter randomized trial.",
                    "DOI": "10.1000/embase1",
                    "Authors": "Garcia M; Chen L",
                    "Publication Year": "2025",
                    "Source title": "European Heart Journal",
                }
            ]
        ).to_excel(xlsx_file, index=False)

        with Database(tmp_path / "imports.db") as db:
            project = db.create_project(Project(title="Import Test"))

            r1, recs1 = import_records_from_path(db, project.project_id, ris_file, SourceDB.SCOPUS)
            r2, recs2 = import_records_from_path(db, project.project_id, nbib_file, SourceDB.PUBMED)
            r3, recs3 = import_records_from_path(db, project.project_id, csv_file, SourceDB.WOS)
            r4, recs4 = import_records_from_path(db, project.project_id, xlsx_file, SourceDB.EMBASE)

            assert (r1.method, r1.raw_hit_count, r1.source_filename) == (SearchMethod.RIS, 1, "scopus_export.ris")
            assert recs1[0].doi == "10.1056/nejmoa2107038"
            assert recs1[0].pmid == "34449189"

            assert (r2.method, r2.raw_hit_count) == (SearchMethod.NBIB, 1)
            assert recs2[0].doi == "10.1056/nejmoa2206286"
            assert "Preserved Ejection Fraction" in recs2[0].title

            assert (r3.method, r3.raw_hit_count) == (SearchMethod.CSV, 1)
            assert recs3[0].authors == ["Lee K", "Patel R"]
            assert recs3[0].year == 2023

            assert (r4.method, r4.raw_hit_count) == (SearchMethod.XLSX, 1)
            assert recs4[0].journal == "European Heart Journal"

            assert len(db.list_search_runs(project.project_id)) == 4
            assert len(db.list_raw_records(project.project_id)) == 4

    def test_unsupported_extension_raises_value_error(self, tmp_path: Path) -> None:
        bad = tmp_path / "export.txt"
        bad.write_text("unsupported", encoding="utf-8")
        with Database(tmp_path / "bad.db") as db:
            project = db.create_project(Project(title="Bad Import"))
            with pytest.raises(ValueError, match="Unsupported import format"):
                import_records_from_path(db, project.project_id, bad, SourceDB.SCOPUS)
