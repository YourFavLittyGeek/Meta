"""Phase 2 Verification Tests: State machine, dual-reviewer workflow, adjudication,
complete batch validation, bounded retries, resource cleanup, and cloud-LLM consent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
import pytest

from meta_engine.core.config import CloudLLMConsentError, Settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    Criteria,
    Criterion,
    PICO,
    Project,
    ReviewerRole,
    ScreeningEventSource,
    ScreeningStage,
    ScreeningVerdict,
    StudyStatus,
)
from meta_engine.pipeline.screener import (
    OllamaBackend,
    PermanentLLMError,
    ScreeningBatchPayload,
    ScreeningState,
    TransientLLMError,
    assign_reviewer,
    build_screening_backend,
    derive_screening_state,
    get_disagreements,
    get_reviewer_queue,
    get_screening_history,
    screen_abstracts,
    submit_adjudication,
    submit_human_screening_decision,
    validate_batch_response,
)


def _seed(db: Database, n: int = 3) -> tuple[Project, list[CanonicalStudy]]:
    p = db.create_project(
        Project(
            title="Phase 2 Screening Review",
            research_question="SGLT2i in HF",
            pico=PICO(population="HF", intervention="SGLT2i", comparison="placebo", outcome="mortality"),
            criteria=Criteria(
                inclusion=[Criterion(code="I1", kind="include", description="Human RCT")],
                exclusion=[
                    Criterion(code="E1", kind="exclude", description="Animal study"),
                    Criterion(code="E2", kind="exclude", description="No outcome"),
                ],
            ),
        )
    )
    studies = [
        db.upsert_canonical_study(
            CanonicalStudy(project_id=p.project_id, title=f"Study {i}", abstract=f"Abstract {i}")
        )
        for i in range(n)
    ]
    return p, studies


class _ScriptedBackend:
    def __init__(self, responses: list[object], *, is_cloud: bool = False) -> None:
        self.responses = list(responses)
        self.calls: list[list[str]] = []
        self.is_cloud = is_cloud

    def generate_json(self, prompt: str, schema) -> str:
        sids = re.findall(r"### STUDY_ID: (\S+)", prompt)
        self.calls.append(sids)
        if not self.responses:
            raise AssertionError("Unexpected extra LLM call")
        nxt = self.responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        if callable(nxt):
            return nxt(sids)
        return str(nxt)


class TestStateMachineAndDualReviewer:
    def test_pending_and_ai_exclude_overridden_by_human_survives_ai_rerun(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_override.db") as db:
            p, studies = _seed(db, 2)
            s0, s1 = studies
            rev_a = assign_reviewer(db, p.project_id, "Alice", ReviewerRole.REVIEWER_A)

            # Pending stays pending
            assert derive_screening_state([]).state == ScreeningState.PENDING
            assert derive_screening_state([]).effective_decision is None

            # AI proposes exclude on s0, include on s1
            b1 = _ScriptedBackend(
                [
                    json.dumps(
                        {
                            "decisions": [
                                {"study_id": s0.study_id, "checks": [{"part": "Population", "met": "no", "finding": "f"}], "decision": "exclude", "rule_code": "E1", "evidence_quote": s0.abstract, "rationale": "r0"},
                                {"study_id": s1.study_id, "decision": "include", "rule_code": "I1", "evidence_quote": "q1", "rationale": "r1"},
                            ]
                        }
                    )
                ]
            )
            # Re-read in UUID order to match prompt order
            res1 = screen_abstracts(db, p.project_id, backend=b1, batch_size=10)
            assert res1.is_complete is True
            assert derive_screening_state(get_screening_history(db, p.project_id, study_id=s0.study_id)).state == ScreeningState.AI_PROPOSED_EXCLUDE
            run = db.list_audit_events(p.project_id, entity_type="ai_run")[0].payload
            assert set(run["studies"]) == {s0.study_id, s1.study_id} and run["prompts"][0]["name"] == "screening"  # which words led to these suggestions

            # Human overrides s0 -> INCLUDE
            _, st_after = submit_human_screening_decision(
                db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE,
                study_id=s0.study_id, rule_code="I1", rationale="Actually human RCT",
            )
            assert st_after.state == ScreeningState.HUMAN_INCLUDE
            assert st_after.effective_decision == ScreeningVerdict.INCLUDE

            # AI rerun with rescreen=True MUST NOT touch s0 (human decided)
            b2 = _ScriptedBackend(
                [
                    lambda sids: json.dumps(
                        {"decisions": [{"study_id": sid, "decision": "exclude", "rule_code": "E2", "evidence_quote": "rerun", "rationale": "rerun"} for sid in sids]}
                    )
                ]
            )
            res2 = screen_abstracts(db, p.project_id, backend=b2, batch_size=10, rescreen=True)
            assert res2.skipped_human_decided == 1
            assert s0.study_id not in b2.calls[0]
            assert derive_screening_state(get_screening_history(db, p.project_id, study_id=s0.study_id)).state == ScreeningState.HUMAN_INCLUDE

    def test_dual_reviewer_agreement_disagreement_and_adjudication(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_dual.db") as db:
            p, studies = _seed(db, 3)
            s_agree, s_adj_inc, s_adj_exc = studies
            rev_a = assign_reviewer(db, p.project_id, "Alice", ReviewerRole.REVIEWER_A)
            rev_b = assign_reviewer(db, p.project_id, "Bob", ReviewerRole.REVIEWER_B)
            adj = assign_reviewer(db, p.project_id, "Carol", ReviewerRole.ADJUDICATOR)

            # Agree: both include
            submit_human_screening_decision(db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, study_id=s_agree.study_id, rule_code="I1")
            _, st_ag = submit_human_screening_decision(db, p.project_id, rev_b.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, study_id=s_agree.study_id, rule_code="I1")
            assert st_ag.state == ScreeningState.HUMAN_INCLUDE
            assert st_ag.has_disagreement is False

            # Disagree #1: A include, B exclude -> adjudicator includes
            submit_human_screening_decision(db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, study_id=s_adj_inc.study_id, rule_code="I1")
            _, st_d1 = submit_human_screening_decision(db, p.project_id, rev_b.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, study_id=s_adj_inc.study_id, rule_code="E1")
            assert st_d1.state == ScreeningState.DISAGREEMENT
            assert st_d1.effective_decision is None

            # Disagree #2: A include, B exclude -> adjudicator excludes
            submit_human_screening_decision(db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, study_id=s_adj_exc.study_id)
            submit_human_screening_decision(db, p.project_id, rev_b.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, study_id=s_adj_exc.study_id, rule_code="E2")

            # Disagreement queue contains both
            disagreements = get_disagreements(db, p.project_id, stage=ScreeningStage.ABSTRACT)
            assert {d.study_id for d in disagreements} == {s_adj_inc.study_id, s_adj_exc.study_id}

            # Reviewer A queue is empty; Reviewer B queue is empty
            assert get_reviewer_queue(db, p.project_id, rev_a.reviewer_id) == []
            assert get_reviewer_queue(db, p.project_id, rev_b.reviewer_id) == []

            # Non-adjudicator cannot adjudicate
            with pytest.raises(ValueError, match="not authorized to adjudicate"):
                submit_adjudication(db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, study_id=s_adj_inc.study_id)

            # Adjudicate both — BOTH original reviewer events remain preserved!
            _, st_f1 = submit_adjudication(db, p.project_id, adj.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, study_id=s_adj_inc.study_id, rationale="Consensus include")
            _, st_f2 = submit_adjudication(db, p.project_id, adj.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, study_id=s_adj_exc.study_id, rule_code="E2", rationale="Consensus exclude")
            assert st_f1.state == ScreeningState.ADJUDICATED_INCLUDE
            assert st_f2.state == ScreeningState.ADJUDICATED_EXCLUDE
            assert get_disagreements(db, p.project_id, stage=ScreeningStage.ABSTRACT) == []

            hist = get_screening_history(db, p.project_id, study_id=s_adj_inc.study_id)
            assert len(hist) == 3
            assert [e.source_type for e in hist] == [
                ScreeningEventSource.HUMAN_DECISION,
                ScreeningEventSource.HUMAN_DECISION,
                ScreeningEventSource.ADJUDICATION,
            ]

    def test_duplicate_submission_blocked_and_explicit_correction_preserved(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_corr.db") as db:
            p, studies = _seed(db, 1)
            s = studies[0]
            rev_a = assign_reviewer(db, p.project_id, "Alice", ReviewerRole.REVIEWER_A)
            ev1, _ = submit_human_screening_decision(db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, study_id=s.study_id)
            with pytest.raises(ValueError, match="already submitted"):
                submit_human_screening_decision(db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, study_id=s.study_id, rule_code="E1")

            ev2, st2 = submit_human_screening_decision(
                db, p.project_id, rev_a.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE,
                study_id=s.study_id, rule_code="E1", supersedes_event_id=ev1.event_id, rationale="Correction after closer read",
            )
            assert ev2.supersedes_event_id == ev1.event_id
            assert st2.state == ScreeningState.HUMAN_EXCLUDE
            assert len(get_screening_history(db, p.project_id, study_id=s.study_id)) == 2


class TestBatchValidationAndRetries:
    def test_detects_missing_unexpected_duplicate_invalid_rule_and_malformed_json(self) -> None:
        expected = {"s1", "s2", "s3", "s4"}
        raw = json.dumps(
            {
                "decisions": [
                    {"study_id": "s1", "decision": "include", "rule_code": "I1", "rationale": "ok"},
                    {"study_id": "s2", "decision": "include", "rule_code": "BAD_CODE", "rationale": "bad rule"},
                    {"study_id": "s3", "decision": "exclude", "rule_code": "E1", "evidence_quote": "q1"},
                    {"study_id": "s3", "decision": "include", "rule_code": "I1", "rationale": "dup"},
                    {"study_id": "stranger", "decision": "include", "rationale": "unexpected"},
                ]
            }
        )
        res = validate_batch_response(raw, expected, valid_inclusion_codes={"I1"}, valid_exclusion_codes={"E1"})
        assert res.is_complete is False
        assert list(res.valid_items.keys()) == ["s1"]
        assert res.missing_ids == ["s4"]
        assert res.unexpected_ids == ["stranger"]
        assert res.duplicate_ids == ["s3"]
        assert any(i["study_id"] == "s2" for i in res.invalid_items)

        # Empty / malformed / truncated JSON
        assert validate_batch_response("", {"s1"}).parse_error is not None
        assert validate_batch_response("{bad json", {"s1"}).parse_error is not None
        assert validate_batch_response('{"decisions": [{"study_id": "s1"', {"s1"}).parse_error is not None

        # Exclusion missing rule_code or quote/rationale
        missing_rule = json.dumps({"decisions": [{"study_id": "s1", "decision": "exclude", "evidence_quote": "q"}]})
        assert not validate_batch_response(missing_rule, {"s1"}, valid_exclusion_codes={"E1"}).is_complete
        missing_ev = json.dumps({"decisions": [{"study_id": "s1", "decision": "exclude", "rule_code": "E1"}]})
        assert not validate_batch_response(missing_ev, {"s1"}, valid_exclusion_codes={"E1"}).is_complete

    def test_partial_batch_retries_only_unresolved_ids(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_partial.db") as db:
            p, studies = _seed(db, 3)
            # First response returns only 1 of 3 items; second call must receive ONLY the 2 missing IDs
            def first_call(sids: list[str]) -> str:
                return json.dumps({"decisions": [{"study_id": sids[0], "decision": "include", "rule_code": "I1", "rationale": "ok"}]})

            def second_call(sids: list[str]) -> str:
                assert len(sids) == 2
                return json.dumps({"decisions": [{"study_id": sid, "decision": "uncertain", "rationale": "unclear"} for sid in sids]})

            backend = _ScriptedBackend([first_call, second_call])
            summary = screen_abstracts(db, p.project_id, backend=backend, batch_size=10, max_retries=2, backoff_seconds=0.0)
            assert summary.is_complete is True
            assert summary.newly_screened == 3
            assert len(backend.calls) == 2
            assert len(backend.calls[0]) == 3
            assert len(backend.calls[1]) == 2

    def test_retry_exhaustion_leaves_unresolved_pending_never_excluded(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_exhaust.db") as db:
            p, studies = _seed(db, 2)
            # Always omit second study
            backend = _ScriptedBackend(
                [
                    lambda sids: json.dumps({"decisions": [{"study_id": sids[0], "decision": "include", "rule_code": "I1", "rationale": "ok"}]}),
                    lambda sids: json.dumps({"decisions": []}),
                ]
            )
            summary = screen_abstracts(db, p.project_id, backend=backend, batch_size=10, max_retries=1, backoff_seconds=0.0)
            assert summary.is_complete is False
            assert summary.newly_screened == 1
            assert len(summary.unresolved_ids) == 1
            unresolved_study = db.get_canonical_study(summary.unresolved_ids[0])
            assert unresolved_study is not None and unresolved_study.status == StudyStatus.PENDING_SCREEN

    def test_transient_retries_and_permanent_fails_fast(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_retry.db") as db:
            p, studies = _seed(db, 1)
            sleeps: list[float] = []
            transient = _ScriptedBackend(
                [
                    TransientLLMError("429 rate limit"),
                    httpx.ReadTimeout("timed out"),
                    lambda sids: json.dumps({"decisions": [{"study_id": sids[0], "decision": "include", "rule_code": "I1", "rationale": "ok"}]}),
                ]
            )
            summary = screen_abstracts(db, p.project_id, backend=transient, max_retries=2, backoff_seconds=0.5, sleep_fn=sleeps.append)
            assert summary.is_complete is True
            assert sleeps == [0.5, 1.0]

        with Database(tmp_path / "p2_perm.db") as db:
            p, _ = _seed(db, 1)
            perm = _ScriptedBackend([PermanentLLMError("401 unauthorized")])
            with pytest.raises(PermanentLLMError, match="401"):
                screen_abstracts(db, p.project_id, backend=perm, max_retries=3, backoff_seconds=0.0)
            assert len(perm.calls) == 1

    def test_ollama_backend_close_releases_owned_client(self) -> None:
        settings = Settings(_env_file=None, llm_provider="ollama")
        backend = OllamaBackend(settings=settings)
        assert backend.client.is_closed is False
        backend.close()
        assert backend.client.is_closed is True


class TestCloudLLMConsent:
    def test_cloud_provider_blocked_without_consent(self, tmp_path: Path) -> None:
        settings = Settings(_env_file=None, llm_provider="gemini", allow_cloud_llm=False, gemini_api_key="fake-key")
        with pytest.raises(CloudLLMConsentError, match="explicit user authorization"):
            build_screening_backend(settings, cloud_consent_granted=False)

        with Database(tmp_path / "p2_consent.db") as db:
            p, _ = _seed(db, 1)
            cloud_mock = _ScriptedBackend([], is_cloud=True)
            with pytest.raises(CloudLLMConsentError):
                screen_abstracts(db, p.project_id, backend=cloud_mock, settings=settings, cloud_consent_granted=False)
            assert cloud_mock.calls == []  # ZERO cloud transmissions!

            # With explicit consent, proceeds cleanly
            cloud_ok = _ScriptedBackend(
                [lambda sids: json.dumps({"decisions": [{"study_id": sids[0], "decision": "include", "rule_code": "I1", "rationale": "ok"}]})],
                is_cloud=True,
            )
            res = screen_abstracts(db, p.project_id, backend=cloud_ok, settings=settings, cloud_consent_granted=True)
            assert res.is_complete is True

    def test_local_ollama_requires_no_cloud_consent(self) -> None:
        settings = Settings(_env_file=None, llm_provider="ollama", allow_cloud_llm=False)
        backend = build_screening_backend(settings, cloud_consent_granted=False)
        try:
            assert isinstance(backend, OllamaBackend)
            assert backend.is_cloud is False
        finally:
            backend.close()


class TestPhase2VerifierHardening:
    def test_cross_project_ownership_blocked_in_human_adjudication_and_override(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_xproj.db") as db:
            p1, studies1 = _seed(db, 1)
            p2, studies2 = _seed(db, 1)
            rev1 = assign_reviewer(db, p1.project_id, "Alice", ReviewerRole.REVIEWER_A)
            adj1 = assign_reviewer(db, p1.project_id, "Carol", ReviewerRole.ADJUDICATOR)
            ai2 = assign_reviewer(db, p2.project_id, "Bot2", ReviewerRole.AI_ASSISTANT, is_ai=True)

            with pytest.raises(ValueError, match="Cross-project violation"):
                submit_human_screening_decision(
                    db, p1.project_id, rev1.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE,
                    study_id=studies2[0].study_id,
                )
            with pytest.raises(ValueError, match="Cross-project violation"):
                submit_adjudication(
                    db, p1.project_id, adj1.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE,
                    study_id=studies2[0].study_id,
                )
            from meta_engine.pipeline.screener import apply_human_override
            with pytest.raises(ValueError, match="Cross-project violation"):
                apply_human_override(db, studies2[0].study_id, p1.project_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE)
            with pytest.raises(ValueError, match="Cross-project violation"):
                apply_human_override(db, studies1[0].study_id, p1.project_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, reviewer_id=ai2.reviewer_id)
            with pytest.raises(ValueError, match="not found"):
                get_disagreements(db, "missing-project")

    def test_anonymous_tab3_overrides_do_not_create_fake_disagreement(self, tmp_path: Path) -> None:
        from meta_engine.pipeline.screener import apply_human_override
        with Database(tmp_path / "p2_anon.db") as db:
            p, studies = _seed(db, 1)
            s = studies[0]
            apply_human_override(db, s.study_id, p.project_id, ScreeningStage.ABSTRACT, ScreeningVerdict.INCLUDE, human_rule_code="I1")
            apply_human_override(db, s.study_id, p.project_id, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, human_rule_code="E1")
            derived = derive_screening_state(get_screening_history(db, p.project_id, study_id=s.study_id))
            assert derived.state == ScreeningState.HUMAN_EXCLUDE
            assert derived.has_disagreement is False
            assert get_disagreements(db, p.project_id) == []

    def test_rule_code_kind_enforced_and_uncertain_adjudication_stays_in_queue(self, tmp_path: Path) -> None:
        # Exclude with inclusion rule code I1 MUST fail validation
        bad = json.dumps({"decisions": [{"study_id": "s1", "decision": "exclude", "rule_code": "I1", "evidence_quote": "q"}]})
        val = validate_batch_response(bad, {"s1"}, valid_inclusion_codes={"I1"}, valid_exclusion_codes={"E1"})
        assert val.is_complete is False
        assert any("Invalid exclusion rule_code" in i["error"] for i in val.invalid_items)

        # Include with whitespace-padded valid rule_code stores stripped code
        ok = json.dumps({"decisions": [{"study_id": "s1", "decision": "include", "rule_code": " I1 ", "rationale": "ok"}]})
        val_ok = validate_batch_response(ok, {"s1"}, valid_inclusion_codes={"I1"}, valid_exclusion_codes={"E1"})
        assert val_ok.valid_items["s1"].rule_code == "I1"

        with Database(tmp_path / "p2_adj_unc.db") as db:
            p, studies = _seed(db, 1)
            s = studies[0]
            adj = assign_reviewer(db, p.project_id, "Carol", ReviewerRole.ADJUDICATOR)
            with pytest.raises(ValueError, match="Invalid exclusion rule_code"):
                submit_adjudication(db, p.project_id, adj.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.EXCLUDE, study_id=s.study_id, rule_code="I1")
            _, st_unc = submit_adjudication(db, p.project_id, adj.reviewer_id, ScreeningStage.ABSTRACT, ScreeningVerdict.UNCERTAIN, study_id=s.study_id)
            assert st_unc.state == ScreeningState.ADJUDICATION_PENDING
            assert st_unc.has_disagreement is True
            assert len(get_disagreements(db, p.project_id)) == 1

    def test_non_loopback_ollama_url_requires_cloud_consent(self) -> None:
        remote = Settings(_env_file=None, llm_provider="ollama", ollama_base_url="https://ollama.remote.example.com", allow_cloud_llm=False)
        with pytest.raises(CloudLLMConsentError, match="explicit user authorization"):
            build_screening_backend(remote, cloud_consent_granted=False)

    def test_incomplete_batch_does_not_increment_batches_completed(self, tmp_path: Path) -> None:
        with Database(tmp_path / "p2_bcount.db") as db:
            p, _ = _seed(db, 2)
            backend = _ScriptedBackend([lambda sids: json.dumps({"decisions": []})])
            summary = screen_abstracts(db, p.project_id, backend=backend, batch_size=10, max_retries=0, backoff_seconds=0.0)
            assert summary.is_complete is False
            assert summary.batches_completed == 0
            assert len(summary.unresolved_ids) == 2



def test_an_exclusion_without_a_listed_reason_goes_to_the_reviewer(tmp_path: Path) -> None:
    from meta_engine.pipeline.screener import ScreeningResultItem

    assert {"checks", "rule_code", "evidence_quote", "rationale"} <= set(ScreeningResultItem.model_json_schema()["required"])
    with Database(tmp_path / "rule.db") as db:
        p, _ = _seed(db, 1)

        def answer(code):
            return lambda sids: json.dumps({"decisions": [{"study_id": sids[0], "decision": "exclude", "rule_code": code, "rationale": "A cohort."}]})

        backend = _ScriptedBackend([answer(None), answer("E77")])
        done = screen_abstracts(db, p.project_id, backend=backend, max_retries=4, backoff_seconds=0.0)
        assert done.is_complete and done.verdicts == {"uncertain": 1} and len(backend.calls) == 2
        event = db.list_screening_events(p.project_id)[-1]
        assert event.rule_code is None and event.rationale.startswith("Murph would exclude it") and event.rationale.endswith("A cohort.")
        assert validate_batch_response(answer("[E1]")(["s"]), {"s"}, valid_exclusion_codes={"E1"}).valid_items["s"].rule_code == "E1"
