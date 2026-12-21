"""Phase 5 tests: Paginated gated search connectors (mocked HTTP), query builder validation,
and deterministic/reviewable/reversible deduplication.

NOTE: Gated institutional connector tests use `httpx.MockTransport` because live
Scopus/WoS/Embase institutional API credentials are not available in this environment.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from meta_engine.connectors.gated.base import ProviderOutcomeStatus
from meta_engine.connectors.gated.embase import EmbaseConnector
from meta_engine.connectors.gated.scopus import ScopusConnector
from meta_engine.connectors.gated.wos import WoSConnector
from meta_engine.connectors.query_builder import (
    _split_terms,
    build_embase_query,
    build_pubmed_query,
    build_query_translation,
    translate_raw_query,
    validate_query_syntax,
)
from meta_engine.core.config import Settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    Criteria,
    PICO,
    Project,
    ProtocolVersion,
    RawRecord,
    Reviewer,
    ReviewerRole,
    SearchMethod,
    SearchRun,
    SearchRunStatus,
    SourceDB,
)
from meta_engine.pipeline.deduplicator import (
    confirm_duplicate_pair,
    deduplicate_project,
    find_duplicate_candidates,
    normalize_scopus_eid,
    normalize_wos_ut,
    reject_duplicate_pair,
    reverse_dedup_merge,
    split_record_from_report,
)


def _scopus_settings() -> Settings:
    return Settings(scopus_enabled=True, scopus_api_key="SECRET_SCOPUS_KEY")


def _wos_settings() -> Settings:
    return Settings(wos_enabled=True, wos_api_key="SECRET_WOS_KEY")


def _embase_settings() -> Settings:
    return Settings(embase_enabled=True, embase_api_key="SECRET_EMBASE_KEY")


def _make_project(db: Database, title: str = "Phase 5 Review") -> tuple[Project, ProtocolVersion]:
    proj = db.create_project(Project(title=title, research_question="Does X reduce Y?"))
    pv = db.create_protocol_version(
        project_id=proj.project_id,
        research_question=proj.research_question,
        pico=PICO(population="adults", intervention="drug X"),
        criteria=Criteria(),
    )
    return proj, pv


def _make_raw(
    db: Database,
    run_id: str,
    project_id: str,
    *,
    source_db: SourceDB,
    title: str,
    doi: str | None = None,
    pmid: str | None = None,
    external_id: str | None = None,
    authors: list[str] | None = None,
    year: int | None = 2024,
    journal: str | None = "J Test",
    raw_payload: dict[str, Any] | None = None,
) -> RawRecord:
    rec = RawRecord(
        run_id=run_id,
        project_id=project_id,
        source_db=source_db,
        external_id=external_id,
        doi=doi,
        pmid=pmid,
        title=title,
        authors=authors or ["Smith, John"],
        year=year,
        journal=journal,
        raw_payload=raw_payload or {},
    )
    db.insert_raw_records([rec])
    return rec


# ---------------------------------------------------------------------------
# Search pagination & completeness (mocked HTTP)
# ---------------------------------------------------------------------------


def test_scopus_multipage_pagination_and_provenance(tmp_path: Path) -> None:
    calls: list[dict[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(dict(req.url.params))
        start = int(req.url.params.get("start", "0"))
        dataset = [
            {"eid": f"2-s2.0-1000{i}", "dc:title": f"Scopus Paper {i}", "prism:doi": f"10.1000/s{i}", "prism:coverDate": "2024-01-01"}
            for i in range(5)
        ]
        page_entries = dataset[start : start + 2]
        return httpx.Response(
            200,
            headers={"x-els-reqid": f"req-scopus-{start}"},
            json={"search-results": {"opensearch:totalResults": "5", "entry": page_entries}},
        )

    db = Database(tmp_path / "p5.db")
    proj, pv = _make_project(db)
    with ScopusConnector(
        settings=_scopus_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep_enabled=False,
    ) as conn:
        run, records = conn.fetch_and_store(db, proj.project_id, 'TITLE-ABS-KEY("drug X")')

    assert len(calls) == 3
    assert len(records) == 5
    assert run.raw_hit_count == 5
    assert run.retrieved_count == 5
    assert run.imported_count == 5
    assert run.status == SearchRunStatus.COMPLETE
    assert run.is_partial is False
    assert run.protocol_version_id == pv.protocol_version_id
    assert run.pagination_state is not None
    assert run.pagination_state["pages_fetched"] == 3
    assert run.pagination_state["request_ids"] == ["req-scopus-0", "req-scopus-2", "req-scopus-4"]
    db.close()


def test_scopus_empty_result_sentinel() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"search-results": {"opensearch:totalResults": "0", "entry": [{"error": "Result set was empty"}]}},
        )

    with ScopusConnector(
        settings=_scopus_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep_enabled=False,
    ) as conn:
        res = conn.search_paginated("TITLE-ABS-KEY(nonexistent)")

    assert res.status == ProviderOutcomeStatus.COMPLETE
    assert res.is_complete is True
    assert res.total_reported == 0
    assert res.returned_count == 0
    assert res.items == []


def test_wos_multipage_pagination() -> None:
    pages_seen: list[int] = []

    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params["page"])
        pages_seen.append(page)
        all_hits = [
            {"uid": f"WOS:000000000{i}", "title": f"WoS Paper {i}", "identifiers": {"doi": f"10.2000/w{i}"}, "source": {"publishYear": 2023}}
            for i in range(5)
        ]
        chunk = all_hits[(page - 1) * 2 : page * 2]
        return httpx.Response(200, json={"metadata": {"total": 5}, "hits": chunk})

    with WoSConnector(
        settings=_wos_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep_enabled=False,
    ) as conn:
        res = conn.search_paginated('TS=("drug X")', page_size=2)

    assert pages_seen == [1, 2, 3]
    assert res.status == ProviderOutcomeStatus.COMPLETE
    assert res.is_complete is True
    assert res.total_reported == 5
    assert res.returned_count == 5


def test_embase_cursor_pagination_and_repeated_cursor_guard() -> None:
    cursors_seen: list[str | None] = []

    def good_handler(req: httpx.Request) -> httpx.Response:
        cur = req.url.params.get("cursor")
        cursors_seen.append(cur)
        if cur is None:
            return httpx.Response(
                200,
                json={
                    "search-results": {
                        "opensearch:totalResults": "4",
                        "cursor": {"@next": "c2"},
                        "entry": [
                            {"dc:identifier": "EMB:1", "dc:title": "Embase 1"},
                            {"dc:identifier": "EMB:2", "dc:title": "Embase 2"},
                        ],
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "search-results": {
                    "opensearch:totalResults": "4",
                    "entry": [
                        {"dc:identifier": "EMB:3", "dc:title": "Embase 3"},
                        {"dc:identifier": "EMB:4", "dc:title": "Embase 4"},
                    ],
                }
            },
        )

    with EmbaseConnector(
        settings=_embase_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(good_handler)),
        sleep_enabled=False,
    ) as conn:
        res = conn.search_paginated("'drug X':ti,ab,kw", page_size=2)

    assert cursors_seen == [None, "c2"]
    assert res.status == ProviderOutcomeStatus.COMPLETE
    assert res.is_complete is True
    assert res.returned_count == 4

    # Repeated cursor must stop safely and mark PARTIAL (never infinite loop)
    def loop_handler(req: httpx.Request) -> httpx.Response:
        cur = req.url.params.get("cursor")
        idx = 1 if cur is None else 2
        return httpx.Response(
            200,
            json={
                "search-results": {
                    "opensearch:totalResults": "100",
                    "cursor": {"@next": "SAME_CURSOR"},
                    "entry": [{"dc:identifier": f"EMB:{idx}", "dc:title": f"Loop {idx}"}],
                }
            },
        )

    with EmbaseConnector(
        settings=_embase_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(loop_handler)),
        sleep_enabled=False,
    ) as conn:
        loop_res = conn.search_paginated("'drug X':ti,ab,kw", page_size=1)

    assert loop_res.status == ProviderOutcomeStatus.PARTIAL
    assert loop_res.is_complete is False
    assert loop_res.pagination_state["stopped_reason"] == "repeated_cursor_detected"


def test_rate_limit_retry_auth_failure_and_partial_mid_pagination(tmp_path: Path) -> None:
    # 1. Transient 429 recovers on retry
    attempts = {"n": 0}

    def retry_handler(req: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(
            200,
            json={"search-results": {"opensearch:totalResults": "1", "entry": [{"eid": "2-s2.0-1", "dc:title": "Recovered"}]}},
        )

    with ScopusConnector(
        settings=_scopus_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(retry_handler)),
        sleep_enabled=False,
    ) as conn:
        res = conn.search_paginated("heart")
    assert res.status == ProviderOutcomeStatus.COMPLETE
    assert res.pagination_state["retries_total"] == 1

    # 2. 401 fails immediately as AUTH_FAILED without leaking API key
    auth_calls = {"n": 0}

    def auth_handler(req: httpx.Request) -> httpx.Response:
        auth_calls["n"] += 1
        return httpx.Response(401, text="Bad key SECRET_SCOPUS_KEY")

    with ScopusConnector(
        settings=_scopus_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(auth_handler)),
        max_retries=3,
        sleep_enabled=False,
    ) as conn:
        res_auth = conn.search_paginated("heart")
    assert auth_calls["n"] == 1
    assert res_auth.status == ProviderOutcomeStatus.AUTH_FAILED
    assert res_auth.is_complete is False
    assert "SECRET_SCOPUS_KEY" not in " ".join(res_auth.errors)

    # 3. 500 on page 2 after page 1 preserves partial records and marks PARTIAL
    def partial_handler(req: httpx.Request) -> httpx.Response:
        start = int(req.url.params.get("start", "0"))
        if start == 0:
            return httpx.Response(
                200,
                json={"search-results": {"opensearch:totalResults": "4", "entry": [{"eid": "2-s2.0-1", "dc:title": "P1"}, {"eid": "2-s2.0-2", "dc:title": "P2"}]}},
            )
        return httpx.Response(500, text="server error")

    db = Database(tmp_path / "partial.db")
    proj, _ = _make_project(db)
    with ScopusConnector(
        settings=_scopus_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(partial_handler)),
        max_retries=1,
        sleep_enabled=False,
    ) as conn:
        run, recs = conn.fetch_and_store(db, proj.project_id, "heart")

    assert len(recs) == 2
    assert run.status == SearchRunStatus.PARTIAL
    assert run.is_partial is True
    assert run.raw_hit_count == 4
    assert run.retrieved_count == 2
    assert run.imported_count == 2
    assert len(db.list_raw_records(proj.project_id)) == 2
    db.close()


# ---------------------------------------------------------------------------
# Query construction & syntax validation (D-19)
# ---------------------------------------------------------------------------


def test_query_builder_preserves_quotes_parens_and_validates_syntax() -> None:
    terms = _split_terms('"heart failure, chronic", (type 1 OR type 2) diabetes; stroke')
    assert terms == ["heart failure, chronic", "(type 1 OR type 2) diabetes", "stroke"]

    pico = PICO(population="Alzheimer's disease", intervention='drug "alpha"')
    embase_q = build_embase_query(pico, include_emtree=False)
    assert "Alzheimer\\'s disease" in embase_q
    pubmed_q = build_pubmed_query(pico, include_mesh=False)
    assert 'drug \\"alpha\\"' in pubmed_q

    assert validate_query_syntax('(a OR b) AND "c d"').is_valid is True
    assert validate_query_syntax("(a OR b").is_valid is False
    assert validate_query_syntax('"unterminated').is_valid is False
    assert validate_query_syntax("a AND ()").is_valid is False
    assert validate_query_syntax("OR diabetes").is_valid is False
    assert validate_query_syntax("diabetes AND").is_valid is False

    # Controlled vocabulary is explicit (off by default in build_query_translation)
    tr_plain = build_query_translation(PICO(population="asthma"), SourceDB.PUBMED)
    assert tr_plain.include_controlled_vocab is False
    assert "[Mesh]" not in tr_plain.translated_query

    tr_mesh = build_query_translation(PICO(population="asthma"), SourceDB.PUBMED, include_controlled_vocab=True)
    assert tr_mesh.include_controlled_vocab is True
    assert "[Mesh]" in tr_mesh.translated_query
    assert tr_mesh.warnings

    # Raw query preserves original text verbatim & flags provider syntax mismatch
    raw = translate_raw_query("asthma[Mesh] AND steroid[tiab]", SourceDB.SCOPUS)
    assert raw.translated_query == "asthma[Mesh] AND steroid[tiab]"
    assert any("PubMed field tag" in w for w in raw.warnings)


# ---------------------------------------------------------------------------
# Deduplication (D-08)
# ---------------------------------------------------------------------------


def test_dedup_identifier_matching_scopus_eid_and_wos_ut(tmp_path: Path) -> None:
    assert normalize_scopus_eid("2-S2.0-85012345678") == "2-s2.0-85012345678"
    assert normalize_wos_ut("000123456789") == "WOS:000123456789"
    assert normalize_wos_ut("wos:000123456789") == "WOS:000123456789"

    db = Database(tmp_path / "dedup_ids.db")
    proj, _ = _make_project(db)
    run = db.create_search_run(SearchRun(project_id=proj.project_id, source_db=SourceDB.SCOPUS, method=SearchMethod.RIS))

    _make_raw(db, run.run_id, proj.project_id, source_db=SourceDB.SCOPUS, title="Beta Blockers in Chronic Heart Failure", external_id="2-s2.0-850999", doi=None)
    _make_raw(db, run.run_id, proj.project_id, source_db=SourceDB.EMBASE, title="Beta Blockers in Chronic Heart Failure (Embase)", raw_payload={"eid": "2-S2.0-850999"}, doi=None)
    _make_raw(db, run.run_id, proj.project_id, source_db=SourceDB.WOS, title="Vitamin D Supplementation for Pediatric Asthma", external_id="WOS:000111222333", doi=None)
    _make_raw(db, run.run_id, proj.project_id, source_db=SourceDB.OPENALEX, title="Vitamin D Supplementation for Pediatric Asthma (OA)", raw_payload={"ut": "000111222333"}, doi=None)

    summary = deduplicate_project(db, proj.project_id)
    assert summary.raw_processed == 4
    assert summary.canonical_count == 2
    assert summary.duplicates_removed == 2
    assert summary.by_method["scopus_eid"] == 1
    assert summary.by_method["wos_ut"] == 1
    db.close()


def test_dedup_candidates_confirm_reject_split_and_cross_project(tmp_path: Path) -> None:
    db = Database(tmp_path / "dedup_review.db")
    proj, _ = _make_project(db)
    rev = db.create_reviewer(Reviewer(project_id=proj.project_id, display_name="Reviewer A", role=ReviewerRole.REVIEWER_A))
    run = db.create_search_run(SearchRun(project_id=proj.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API))

    r1 = _make_raw(
        db, run.run_id, proj.project_id,
        source_db=SourceDB.PUBMED,
        title="Effects of Exercise Therapy on Chronic Lower Back Pain",
        authors=["Doe, Jane"],
        year=2024,
    )
    r2 = _make_raw(
        db, run.run_id, proj.project_id,
        source_db=SourceDB.OPENALEX,
        title="Effect of Exercise Therapy on Chronic Lower Back Pain",
        authors=["Jane Doe"],
        year=2024,
    )

    # With auto_merge_fuzzy=False, ambiguous fuzzy pairs remain unresolved
    summary = deduplicate_project(db, proj.project_id, auto_merge_fuzzy=False)
    assert summary.canonical_count == 2
    assert summary.ambiguous_candidates == 1

    cands = find_duplicate_candidates(db, proj.project_id)
    assert len(cands) == 1
    assert cands[0].is_deterministic is False
    assert cands[0].status == "pending"
    assert cands[0].similarity_score >= 92.0

    # Human confirms merge -> single shared Report, both raw records preserved
    merged_report = confirm_duplicate_pair(db, proj.project_id, r1.raw_id, r2.raw_id, reviewer_id=rev.reviewer_id, reason="Same cohort")
    assert find_duplicate_candidates(db, proj.project_id)[0].status == "confirmed"
    assert len(db.list_raw_records(proj.project_id)) == 2

    # Reverse merge (split) -> r2 gets its own Report, old link deactivated, audit event recorded
    split_report = reverse_dedup_merge(db, proj.project_id, r2.raw_id, reviewer_id=rev.reviewer_id, reason="Actually separate trial")
    assert split_report.report_id != merged_report.report_id
    assert len(db.list_raw_records(proj.project_id)) == 2
    old_active = db.conn.execute(
        "SELECT COUNT(*) AS c FROM record_report_links WHERE raw_id = ? AND report_id = ? AND is_active = 1",
        (r2.raw_id, merged_report.report_id),
    ).fetchone()["c"]
    assert old_active == 0

    # Human reject
    reject_duplicate_pair(db, proj.project_id, r1.raw_id, r2.raw_id, reviewer_id=rev.reviewer_id, reason="Distinct samples")
    assert find_duplicate_candidates(db, proj.project_id)[0].status == "rejected"

    # Cross-project merge blocked
    other_proj, _ = _make_project(db, title="Other Review")
    other_run = db.create_search_run(SearchRun(project_id=other_proj.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API))
    r_other = _make_raw(db, other_run.run_id, other_proj.project_id, source_db=SourceDB.PUBMED, title="Other Paper")
    with pytest.raises(ValueError, match="Cross-project violation"):
        confirm_duplicate_pair(db, proj.project_id, r1.raw_id, r_other.raw_id)

    actions = [ev.action for ev in db.list_audit_events(proj.project_id) if ev.entity_type in ("dedup_candidate", "dedup_split")]
    assert "confirmed" in actions
    assert "reversed_merge" in actions
    assert "rejected" in actions
    db.close()


def test_phase5_verifier_fixes(tmp_path: Path) -> None:
    from meta_engine.core.normalize import extract_first_author_surname

    # 1. Capped max_records returns PARTIAL (never misleading COMPLETE); max_records=0 is PARTIAL; negative raises
    def cap_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"search-results": {"opensearch:totalResults": "100", "entry": [{"eid": "2-s2.0-1", "dc:title": "A"}, {"eid": "2-s2.0-2", "dc:title": "B"}]}},
        )

    with ScopusConnector(
        settings=_scopus_settings(),
        http_client=httpx.Client(transport=httpx.MockTransport(cap_handler)),
        sleep_enabled=False,
    ) as conn:
        capped = conn.search_paginated("heart", max_records=2)
        assert capped.status == ProviderOutcomeStatus.PARTIAL
        assert capped.is_complete is False
        zero = conn.search_paginated("heart", max_records=0)
        assert zero.status == ProviderOutcomeStatus.PARTIAL
        assert zero.is_complete is False
        with pytest.raises(ValueError):
            conn.search_paginated("heart", max_records=-1)

    # 2. Apostrophe splitting, parenthesized Boolean preservation, syntax validation
    assert _split_terms("Alzheimer's disease, Parkinson's disease") == ["Alzheimer's disease", "Parkinson's disease"]
    pm_q = build_pubmed_query(PICO(population="(type 1 OR type 2) diabetes"), include_mesh=False)
    assert '"(type 1 OR type 2) diabetes"' not in pm_q
    assert "(type 1 OR type 2) diabetes" in pm_q
    em_q = build_embase_query(PICO(population="(type 1 OR type 2) diabetes"), include_emtree=False)
    assert "'(type 1 OR type 2) diabetes'" not in em_q
    assert "(type 1 OR type 2) diabetes" in em_q

    assert validate_query_syntax("patients' outcomes").is_valid is True
    assert validate_query_syntax("a AND OR b").is_valid is False
    assert validate_query_syntax("(a AND) OR b").is_valid is False
    assert validate_query_syntax("a AND (OR) AND b").is_valid is False

    # 3. Strict WoS UT normalization & 2-letter surname extraction
    assert normalize_wos_ut("WOS:NA") is None
    assert normalize_wos_ut("WOS:0") is None
    assert normalize_wos_ut("PMC12345678") is None
    assert extract_first_author_surname(["Li J"]) == "li"
    assert extract_first_author_surname(["Wu J"]) == "wu"

    # 4. Conflicting DOIs block fuzzy auto-merge, and rejected pair is respected
    db = Database(tmp_path / "verify_dedup.db")
    proj, _ = _make_project(db)
    run = db.create_search_run(SearchRun(project_id=proj.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API))
    _make_raw(db, run.run_id, proj.project_id, source_db=SourceDB.PUBMED, title="Exercise Therapy for Chronic Back Pain", doi="10.1000/a1", authors=["Smith, John"], year=2024)
    _make_raw(db, run.run_id, proj.project_id, source_db=SourceDB.OPENALEX, title="Exercise Therapy for Chronic Back Pain", doi="10.1000/b2", authors=["Smith, John"], year=2024)
    s_doi = deduplicate_project(db, proj.project_id, auto_merge_fuzzy=True)
    assert s_doi.canonical_count == 2

    proj2, _ = _make_project(db, title="Rejected Pair Review")
    run2 = db.create_search_run(SearchRun(project_id=proj2.project_id, source_db=SourceDB.PUBMED, method=SearchMethod.API))
    ra = _make_raw(db, run2.run_id, proj2.project_id, source_db=SourceDB.PUBMED, title="Statin Therapy in Elderly Adults Cohort", authors=["Brown, Alice"], year=2024)
    rb = _make_raw(db, run2.run_id, proj2.project_id, source_db=SourceDB.OPENALEX, title="Statin Therapy in Elderly Adults Cohorts", authors=["Alice Brown"], year=2024)
    reject_duplicate_pair(db, proj2.project_id, ra.raw_id, rb.raw_id, reason="Different sites")
    s_rej = deduplicate_project(db, proj2.project_id, auto_merge_fuzzy=True)
    assert s_rej.canonical_count == 2
    db.close()
