"""Stage 3 Verification Gate: Batched high-recall screener, checkpoint resume, overrides, and UI syntax."""

from __future__ import annotations

import json
import py_compile
import re
from pathlib import Path

import httpx
import pytest

from meta_engine.core.config import Settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    Criteria,
    Criterion,
    PICO,
    Project,
    ScreeningStage,
    ScreeningVerdict,
    StudyStatus,
)
from meta_engine.pipeline.screener import (
    OllamaBackend,
    ScreeningBatchPayload,
    apply_human_override,
    build_screening_prompt,
    parse_batch_response,
    screen_abstracts,
)


class FakeBatchBackend:
    """Deterministic mock LLM backend with optional fault injection on a given call index."""

    def __init__(self, *, fail_on_call: int | None = None) -> None:
        self.calls: list[list[str]] = []
        self.fail_on_call = fail_on_call
        self._call_count = 0

    def generate_json(self, prompt: str, schema) -> str:
        self._call_count += 1
        study_ids = re.findall(r"### STUDY_ID: (\S+)", prompt)
        self.calls.append(study_ids)

        if self.fail_on_call is not None and self._call_count == self.fail_on_call:
            raise RuntimeError("Simulated HTTP 429 rate-limit interruption")

        decisions = []
        for idx, sid in enumerate(study_ids):
            mod = idx % 3
            if mod == 0:
                decisions.append(
                    {
                        "study_id": sid,
                        "decision": "include",
                        "rule_code": "I1",
                        "evidence_quote": "randomized controlled trial",
                        "rationale": "Meets inclusion criteria.",
                    }
                )
            elif mod == 1:
                decisions.append(
                    {
                        "study_id": sid,
                        "decision": "exclude",
                        "rule_code": "E1",
                        "checks": [{"part": "Other reason", "met": "no", "finding": "Animals."}],
                        "evidence_quote": "Abstract text for study",
                        "rationale": "Preclinical animal study.",
                    }
                )
            else:
                decisions.append(
                    {
                        "study_id": sid,
                        "decision": "uncertain",
                        "rule_code": None,
                        "evidence_quote": "abstract truncated",
                        "rationale": "Insufficient detail; keep for full-text check.",
                    }
                )
        return json.dumps({"decisions": decisions})


def _seed_project_with_studies(db: Database, count: int = 15) -> tuple[Project, list[CanonicalStudy]]:
    project = db.create_project(
        Project(
            title="SGLT2i Screening Test",
            research_question="Do SGLT2i reduce heart failure hospitalization?",
            pico=PICO(
                population="Adults with heart failure",
                intervention="SGLT2 inhibitors",
                comparison="Placebo",
                outcome="Hospitalization",
            ),
            criteria=Criteria(
                inclusion=[Criterion(code="I1", kind="include", description="Human RCT")],
                exclusion=[Criterion(code="E1", kind="exclude", description="Animal or in-vitro")],
            ),
        )
    )
    studies = [
        db.upsert_canonical_study(
            CanonicalStudy(
                project_id=project.project_id,
                title=f"Study {i}",
                abstract=f"Abstract text for study {i} discussing randomized controlled trial.",
                year=2022,
                sources=["pubmed"],
            )
        )
        for i in range(count)
    ]
    return project, studies


class TestScreener:
    def test_batch_15_abstracts_and_prompt_guardrails(self, tmp_path: Path) -> None:
        with Database(tmp_path / "screen15.db") as db:
            project, studies = _seed_project_with_studies(db, 15)
            prompt = build_screening_prompt(project, studies[:2])
            assert "3-state" in prompt
            assert "HIGH RECALL" in prompt
            assert "[I1]" in prompt
            assert "[E1]" in prompt

            backend = FakeBatchBackend()
            summary = screen_abstracts(db, project.project_id, backend=backend, batch_size=10)

            assert len(backend.calls) == 2
            assert len(backend.calls[0]) == 10
            assert len(backend.calls[1]) == 5
            assert summary.newly_screened == 15
            assert summary.batches_completed == 2
            assert summary.skipped_already_screened == 0
            assert sum(summary.verdicts.values()) == 15

            decisions = db.list_screening_decisions(project.project_id, stage=ScreeningStage.ABSTRACT)
            assert len(decisions) == 15
            assert all(d.ai_decision in (ScreeningVerdict.INCLUDE, ScreeningVerdict.EXCLUDE, ScreeningVerdict.UNCERTAIN) for d in decisions)

    def test_sqlite_checkpoint_resume_after_interruption(self, tmp_path: Path) -> None:
        with Database(tmp_path / "resume.db") as db:
            project, _ = _seed_project_with_studies(db, 15)

            # First run fails on batch 2 after batch 1 (10 papers) is committed (retries exhausted)
            failing_backend = FakeBatchBackend(fail_on_call=2)
            with pytest.raises(RuntimeError, match="Simulated HTTP 429"):
                screen_abstracts(db, project.project_id, backend=failing_backend, batch_size=10, max_retries=0)

            checkpointed = db.list_screening_decisions(project.project_id, stage=ScreeningStage.ABSTRACT)
            assert len(checkpointed) == 10
            first_batch_ids = set(failing_backend.calls[0])

            # Resume run must skip the 10 already-checkpointed papers and ONLY send the remaining 5
            healthy_backend = FakeBatchBackend()
            resumed = screen_abstracts(db, project.project_id, backend=healthy_backend, batch_size=10)
            assert resumed.skipped_already_screened == 10
            assert resumed.newly_screened == 5
            assert resumed.batches_completed == 1
            assert len(healthy_backend.calls) == 1
            assert set(healthy_backend.calls[0]).isdisjoint(first_batch_ids)
            assert len(db.list_screening_decisions(project.project_id, stage=ScreeningStage.ABSTRACT)) == 15

    def test_human_override_updates_decision_and_status(self, tmp_path: Path) -> None:
        with Database(tmp_path / "override_s3.db") as db:
            project, studies = _seed_project_with_studies(db, 3)
            screen_abstracts(db, project.project_id, backend=FakeBatchBackend(), batch_size=10)

            # Pick whichever study AI excluded (list_canonical_studies orders by UUID)
            all_decs = db.list_screening_decisions(project.project_id, stage=ScreeningStage.ABSTRACT)
            before = next(d for d in all_decs if d.ai_decision == ScreeningVerdict.EXCLUDE)
            excluded_study_id = before.study_id
            assert db.get_canonical_study(excluded_study_id).status == StudyStatus.EXCLUDED_ABSTRACT  # type: ignore[union-attr]

            # Human overrides to INCLUDE
            after = apply_human_override(
                db,
                excluded_study_id,
                project.project_id,
                ScreeningStage.ABSTRACT,
                ScreeningVerdict.INCLUDE,
                human_rule_code="I1",
                human_notes="Human confirmed human RCT.",
            )
            assert after.effective_decision == ScreeningVerdict.INCLUDE
            assert after.human_decision == ScreeningVerdict.INCLUDE
            assert after.ai_decision == ScreeningVerdict.EXCLUDE
            assert db.get_canonical_study(excluded_study_id).status == StudyStatus.NEEDS_FULLTEXT  # type: ignore[union-attr]

    def test_parse_bare_array_and_markdown_fences(self) -> None:
        raw = """```json
        [{"study_id": "s1", "decision": "uncertain", "rule_code": null, "evidence_quote": "q", "rationale": "r"}]
        ```"""
        items = parse_batch_response(raw, {"s1"})
        assert len(items) == 1
        assert items[0].decision == ScreeningVerdict.UNCERTAIN

    def test_ollama_backend_contract(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            assert body["format"]["type"] == "object"  # the answer must follow the schema
            assert body["options"]["num_ctx"] >= 8192  # otherwise long papers are cut off without a warning
            assert request.url.path == "/api/chat"
            return httpx.Response(
                200,
                json={"message": {"content": json.dumps({"decisions": []})}},
            )

        settings = Settings(_env_file=None, llm_provider="ollama", ollama_screening_model="llama3.1")
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            backend = OllamaBackend(settings=settings, http_client=client)
            out = backend.generate_json("test", ScreeningBatchPayload)
            assert json.loads(out) == {"decisions": []}

    def test_streamlit_ui_compiles_cleanly(self) -> None:
        ui_path = Path(__file__).resolve().parent.parent / "meta_engine" / "ui" / "app.py"
        py_compile.compile(str(ui_path), doraise=True)
