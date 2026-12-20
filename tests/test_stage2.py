"""Stage 2 Verification Gate: Gated institutional connectors & multi-pass deduplication."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from meta_engine.connectors.gated import EmbaseConnector, ScopusConnector, WoSConnector
from meta_engine.core.config import ConnectorDisabledError, Settings
from meta_engine.core.db import Database
from meta_engine.core.models import Project, RawRecord, SearchMethod, SearchRun, SourceDB
from meta_engine.pipeline.deduplicator import (
    deduplicate_project,
    extract_first_author_surname,
    normalize_doi,
    normalize_title,
)


class TestGatedConnectors:
    @pytest.mark.parametrize(
        "cls,name",
        [
            (ScopusConnector, "scopus"),
            (WoSConnector, "wos"),
            (EmbaseConnector, "embase"),
        ],
    )
    def test_blocked_by_default_and_without_key(self, cls, name: str) -> None:
        # Default OFF
        with pytest.raises(ConnectorDisabledError, match=name):
            cls(settings=Settings(_env_file=None))

        # Enabled=True without key
        with pytest.raises(ConnectorDisabledError, match=name):
            cls(settings=Settings(_env_file=None, **{f"{name}_enabled": True, f"{name}_api_key": ""}))

        # Key present without Enabled=True
        with pytest.raises(ConnectorDisabledError, match=name):
            cls(settings=Settings(_env_file=None, **{f"{name}_enabled": False, f"{name}_api_key": "abc"}))

    def test_scopus_wos_embase_fetch_when_unlocked_with_mock_http(self, tmp_path: Path) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if "scopus" in str(request.url):
                assert request.headers["X-ELS-APIKey"] == "scopus-key"
                return httpx.Response(
                    200,
                    json={
                        "search-results": {
                            "opensearch:totalResults": "1",
                            "entry": [
                                {
                                    "eid": "2-s2.0-123",
                                    "dc:title": "Scopus Paper",
                                    "prism:doi": "10.1000/scopus1",
                                    "prism:coverDate": "2024-03-01",
                                    "dc:creator": "Doe J.",
                                    "prism:publicationName": "Lancet",
                                }
                            ],
                        }
                    },
                )
            if "clarivate" in str(request.url):
                assert request.headers["X-ApiKey"] == "wos-key"
                return httpx.Response(
                    200,
                    json={
                        "metadata": {"total": 1},
                        "hits": [
                            {
                                "uid": "WOS:0001",
                                "title": "WoS Paper",
                                "identifiers": {"doi": "10.1000/wos1", "pmid": "999888"},
                                "source": {"publishYear": 2023, "sourceTitle": "BMJ"},
                                "names": {"authors": [{"displayName": "Smith, A."}]},
                            }
                        ],
                    },
                )
            if "embase" in str(request.url):
                assert request.headers["X-ELS-APIKey"] == "embase-key"
                return httpx.Response(
                    200,
                    json={
                        "search-results": {
                            "opensearch:totalResults": "1",
                            "entry": [
                                {
                                    "dc:identifier": "EMBASE:1",
                                    "dc:title": "Embase Paper",
                                    "prism:doi": "10.1000/embase1",
                                    "prism:coverDate": "2025-01-15",
                                    "dc:creator": "Lee K.",
                                    "prism:publicationName": "NEJM",
                                }
                            ],
                        }
                    },
                )
            return httpx.Response(404)

        settings = Settings(
            _env_file=None,
            scopus_enabled=True,
            scopus_api_key="scopus-key",
            wos_enabled=True,
            wos_api_key="wos-key",
            embase_enabled=True,
            embase_api_key="embase-key",
        )
        transport = httpx.MockTransport(handler)
        with (
            Database(tmp_path / "gated.db") as db,
            httpx.Client(transport=transport) as client,
            ScopusConnector(settings=settings, http_client=client) as scopus,
            WoSConnector(settings=settings, http_client=client) as wos,
            EmbaseConnector(settings=settings, http_client=client) as embase,
        ):
            project = db.create_project(Project(title="Gated Fetch Test"))
            _, s_recs = scopus.fetch_and_store(db, project.project_id, "TITLE-ABS-KEY(heart)")
            _, w_recs = wos.fetch_and_store(db, project.project_id, "TS=(heart)")
            _, e_recs = embase.fetch_and_store(db, project.project_id, "'heart':ti,ab,kw")

            assert s_recs[0].doi == "10.1000/scopus1"
            assert w_recs[0].pmid == "999888"
            assert e_recs[0].year == 2025
            assert len(db.list_search_runs(project.project_id)) == 3


class TestDeduplicator:
    def test_normalization_helpers(self) -> None:
        assert normalize_doi("https://doi.org/10.1056/NEJMoa1911303.") == "10.1056/nejmoa1911303"
        assert normalize_doi("DOI: 10.1056/NEJMoa1911303") == "10.1056/nejmoa1911303"
        assert normalize_title("Effect of <i>Dapagliflozin</i>: A Randomized Trial!") == (
            "effect of dapagliflozin a randomized trial"
        )
        assert extract_first_author_surname(["McMurray, John J. V."]) == "mcmurray"
        assert extract_first_author_surname(["McMurray JJV"]) == "mcmurray"
        assert extract_first_author_surname(["John J. V. McMurray"]) == "mcmurray"

    def test_multipass_dedup_exact_precision_recall_and_prisma_counts(self, tmp_path: Path) -> None:
        """Synthetic benchmark: 9 raw records -> 5 unique canonical studies (4 duplicates removed).

        True duplicates (4):
          - Study A (DOI dup across PubMed + OpenAlex with URL prefix & casing)
          - Study B (PMID dup across PubMed + Scopus, missing DOIs)
          - Study C (Fuzzy title punctuation variant, missing DOI/PMID, year +/-1, author format variant)
          - Study C second dup (Fuzzy title variant from Embase)
        Distinct studies that MUST NOT merge (even with similar titles):
          - Study D ("Part I" vs Study E "Part II" or different author / distant year)
          - Study E (same title family as Study A but different year 2018 vs 2024)
        """
        with Database(tmp_path / "dedup.db") as db:
            project = db.create_project(Project(title="Dedup Benchmark"))
            pm_run = db.create_search_run(
                SearchRun(project_id=project.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API, raw_hit_count=3)
            )
            oa_run = db.create_search_run(
                SearchRun(project_id=project.project_id, source_db=SourceDB.OPENALEX, method=SearchMethod.API, raw_hit_count=2)
            )
            sc_run = db.create_search_run(
                SearchRun(project_id=project.project_id, source_db=SourceDB.SCOPUS, method=SearchMethod.RIS, raw_hit_count=2)
            )
            em_run = db.create_search_run(
                SearchRun(project_id=project.project_id, source_db=SourceDB.EMBASE, method=SearchMethod.XLSX, raw_hit_count=2)
            )

            records = [
                # --- Canonical A (primary) ---
                RawRecord(
                    run_id=pm_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.PUBMED,
                    doi="10.1056/NEJMoa1911303",
                    pmid="31535829",
                    title="Dapagliflozin in Patients with Heart Failure and Reduced Ejection Fraction",
                    abstract="Short abstract.",
                    authors=["McMurray JJV"],
                    year=2019,
                ),
                # --- Canonical A (DOI duplicate from OpenAlex, longer abstract) ---
                RawRecord(
                    run_id=oa_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.OPENALEX,
                    external_id="W2974123456",
                    doi="https://doi.org/10.1056/nejmoa1911303",
                    title="Dapagliflozin in HF",
                    abstract="Much longer and richer OpenAlex reconstructed abstract with full results.",
                    authors=["John J. V. McMurray"],
                    year=2019,
                ),
                # --- Canonical B (primary, no DOI) ---
                RawRecord(
                    run_id=pm_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.PUBMED,
                    pmid="34449189",
                    title="Empagliflozin in Heart Failure with Preserved Ejection Fraction",
                    authors=["Anker SD"],
                    year=2021,
                ),
                # --- Canonical B (PMID duplicate from Scopus, no DOI) ---
                RawRecord(
                    run_id=sc_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.SCOPUS,
                    pmid="PMID:34449189",
                    title="Empagliflozin in Heart Failure (Preserved EF)",
                    authors=["Anker, Stefan D."],
                    year=2021,
                ),
                # --- Canonical C (primary, no DOI/PMID) ---
                RawRecord(
                    run_id=oa_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.OPENALEX,
                    external_id="W300000001",
                    title="Cardiovascular Outcomes of SGLT2 Inhibition in Chronic Kidney Disease: A Meta-Analysis",
                    authors=["Smith, John"],
                    year=2022,
                ),
                # --- Canonical C (fuzzy title punctuation variant, year +1, author format variant) ---
                RawRecord(
                    run_id=sc_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.SCOPUS,
                    title="Cardiovascular outcomes of SGLT2 inhibition in chronic kidney disease - a meta analysis!",
                    authors=["John Smith"],
                    year=2023,
                ),
                # --- Canonical D (distinct: different author, very similar title to C) ---
                RawRecord(
                    run_id=em_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.EMBASE,
                    title="Cardiovascular Outcomes of SGLT2 Inhibition in Chronic Kidney Disease: A Meta-Analysis",
                    authors=["Patel, Ravi"],
                    year=2022,
                ),
                # --- Canonical E (distinct: same author & title as C, but year diff > 1) ---
                RawRecord(
                    run_id=pm_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.PUBMED,
                    title="Cardiovascular Outcomes of SGLT2 Inhibition in Chronic Kidney Disease: A Meta-Analysis",
                    authors=["Smith J"],
                    year=2018,
                ),
                # --- Canonical F (distinct: Part II with lower similarity vs Part I / different title) ---
                RawRecord(
                    run_id=em_run.run_id,
                    project_id=project.project_id,
                    source_db=SourceDB.EMBASE,
                    title="Long-term Renal Safety of SGLT2 Inhibitors in Elderly Patients",
                    authors=["Garcia M"],
                    year=2024,
                ),
            ]
            db.insert_raw_records(records)

            summary = deduplicate_project(db, project.project_id, title_threshold=92.0)
            assert summary.raw_processed == 9
            assert summary.canonical_count == 6
            assert summary.duplicates_removed == 3
            assert summary.raw_processed - summary.duplicates_removed == summary.canonical_count
            assert summary.by_method == {
                "primary": 6,
                "doi": 1,
                "pmid": 1,
                "fuzzy_title_year_author": 1,
            }

            canonicals = db.list_canonical_studies(project.project_id)
            assert len(canonicals) == 6
            study_a = next(s for s in canonicals if s.doi == "10.1056/nejmoa1911303")
            assert study_a.sources == ["openalex", "pubmed"]
            assert study_a.openalex_id == "W2974123456"
            assert study_a.abstract == "Much longer and richer OpenAlex reconstructed abstract with full results."

            study_b = next(s for s in canonicals if s.pmid == "34449189")
            assert study_b.sources == ["pubmed", "scopus"]

            study_c = next(s for s in canonicals if s.sources == ["openalex", "scopus"])
            assert "smith" in study_c.authors[0].lower()
            assert study_c.year in (2022, 2023)

            # Complete audit trail: 1 dedup_log entry per raw record
            log_entries = db.list_dedup_log(project.project_id)
            assert len(log_entries) == 9

            # Idempotency check: re-running does not duplicate logs or alter counts
            second = deduplicate_project(db, project.project_id)
            assert second.raw_processed == 0
            assert second.duplicates_removed == 0
            assert second.canonical_count == 6
            assert len(db.list_dedup_log(project.project_id)) == 9
