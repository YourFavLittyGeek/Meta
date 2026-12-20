"""High-recall, batched Title & Abstract screening engine with SQLite checkpointing.

Supports:
- Gemini API Free Tier (`google-genai` SDK; default model `gemini-3.5-flash-lite`)
- Offline local Ollama (`LLM_PROVIDER=ollama`)
- Injectable LLM backend protocol for deterministic testing
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    Project,
    ScreeningDecision,
    ScreeningStage,
    ScreeningVerdict,
    StudyStatus,
    new_id,
    utc_now_iso,
)

DEFAULT_BATCH_SIZE = 12


class ScreeningResultItem(BaseModel):
    """Structured per-paper screening proposal returned by the LLM."""

    model_config = ConfigDict(extra="ignore")

    study_id: str
    decision: ScreeningVerdict
    rule_code: str | None = None
    evidence_quote: str | None = None
    rationale: str = ""


class ScreeningBatchPayload(BaseModel):
    """Structured JSON array wrapper for batched screening calls."""

    decisions: list[ScreeningResultItem] = Field(default_factory=list)


class ScreeningBackend(Protocol):
    """Provider-agnostic interface for structured JSON generation."""

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        """Return a JSON string conforming to `schema`."""
        ...


class GeminiBackend:
    """Google AI Studio Free Tier backend using the `google-genai` SDK."""

    def __init__(self, settings: Settings | None = None, *, model: str | None = None) -> None:
        self.settings = settings or get_settings()
        if not (self.settings.gemini_api_key and self.settings.gemini_api_key.strip()):
            raise ValueError(
                "GEMINI_API_KEY is missing. Add a free Google AI Studio key to .env "
                "or switch LLM_PROVIDER=ollama for offline screening."
            )
        from google import genai
        from google.genai import types

        self._types = types
        self.model = model or self.settings.gemini_screening_model
        self.client = genai.Client(api_key=self.settings.gemini_api_key.strip())

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=self._types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.0,
            ),
        )
        return response.text or ""


class OllamaBackend:
    """Local offline Ollama backend using the `/api/chat` JSON endpoint."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        model: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model = model or self.settings.ollama_screening_model
        self.base_url = self.settings.ollama_base_url.rstrip("/")
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=120.0)

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        schema_json = json.dumps(schema.model_json_schema())
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a systematic review screening assistant. "
                        f"Respond ONLY with valid JSON matching this schema: {schema_json}"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.0},
        }
        resp = self.client.post(f"{self.base_url}/api/chat", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return str((data.get("message") or {}).get("content") or "")


def build_screening_backend(settings: Settings | None = None) -> ScreeningBackend:
    """Instantiate the configured LLM backend (gemini or ollama)."""
    cfg = settings or get_settings()
    if cfg.llm_provider == "ollama":
        return OllamaBackend(cfg)
    return GeminiBackend(cfg)


def _strip_code_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_batch_response(raw_json: str, expected_study_ids: set[str]) -> list[ScreeningResultItem]:
    """Validate LLM output against ScreeningBatchPayload (or bare JSON array)."""
    cleaned = _strip_code_fences(raw_json)
    parsed: Any = json.loads(cleaned)
    if isinstance(parsed, list):
        payload = ScreeningBatchPayload(decisions=[ScreeningResultItem.model_validate(item) for item in parsed])
    else:
        payload = ScreeningBatchPayload.model_validate(parsed)

    results: list[ScreeningResultItem] = []
    seen: set[str] = set()
    for item in payload.decisions:
        if item.study_id in expected_study_ids and item.study_id not in seen:
            results.append(item)
            seen.add(item.study_id)
    return results


def build_screening_prompt(project: Project, batch: list[CanonicalStudy]) -> str:
    """Construct a high-recall, 3-state screening prompt for a batch of studies."""
    pico = project.pico
    inc_rules = "\n".join(f"  - [{c.code}] {c.description}" for c in project.criteria.inclusion) or "  - (none specified)"
    exc_rules = "\n".join(f"  - [{c.code}] {c.description}" for c in project.criteria.exclusion) or "  - (none specified)"

    papers_block = []
    for study in batch:
        abstract_text = study.abstract.strip() if study.abstract and study.abstract.strip() else "(MISSING ABSTRACT)"
        papers_block.append(
            f"### STUDY_ID: {study.study_id}\n"
            f"Title: {study.title}\n"
            f"Year: {study.year or 'unknown'}\n"
            f"Abstract: {abstract_text}\n"
        )

    return (
        "You are performing PRISMA 2020 Title & Abstract screening for a systematic review.\n\n"
        f"Review Title: {project.title}\n"
        f"Research Question: {project.research_question}\n\n"
        "PICO Protocol:\n"
        f"- Population: {pico.population or 'Any'}\n"
        f"- Intervention: {pico.intervention or 'Any'}\n"
        f"- Comparison: {pico.comparison or 'Any'}\n"
        f"- Outcome: {pico.outcome or 'Any'}\n\n"
        f"Inclusion Criteria:\n{inc_rules}\n\n"
        f"Exclusion Criteria:\n{exc_rules}\n\n"
        "STRICT RULES:\n"
        "1. Use 3-state classification ONLY: 'include', 'exclude', or 'uncertain'. NEVER force binary include/exclude.\n"
        "2. Bias heavily toward HIGH RECALL: if abstract is missing, ambiguous, or lacks enough detail to confidently exclude, return 'uncertain'.\n"
        "3. For every 'exclude', provide the exact `rule_code` from Exclusion Criteria and a verbatim `evidence_quote` copied from the title or abstract.\n"
        "4. For 'include' or 'uncertain', provide a short `rationale` and a relevant verbatim `evidence_quote` when available.\n"
        "5. Return a JSON object with a `decisions` array containing EXACTLY one entry per STUDY_ID below.\n\n"
        "PAPERS TO SCREEN:\n"
        + "\n".join(papers_block)
    )


def _status_for_verdict(verdict: ScreeningVerdict | None, stage: ScreeningStage) -> StudyStatus:
    if verdict is None:
        return StudyStatus.PENDING_SCREEN
    if stage == ScreeningStage.ABSTRACT:
        if verdict == ScreeningVerdict.INCLUDE:
            return StudyStatus.NEEDS_FULLTEXT
        if verdict == ScreeningVerdict.UNCERTAIN:
            return StudyStatus.UNCERTAIN
        return StudyStatus.EXCLUDED_ABSTRACT
    # Full-text stage
    if verdict == ScreeningVerdict.INCLUDE:
        return StudyStatus.INCLUDED
    if verdict == ScreeningVerdict.UNCERTAIN:
        return StudyStatus.NEEDS_FULLTEXT
    return StudyStatus.EXCLUDED_FULLTEXT


def apply_human_override(
    db: Database,
    study_id: str,
    project_id: str,
    stage: ScreeningStage,
    human_decision: ScreeningVerdict,
    *,
    human_rule_code: str | None = None,
    human_notes: str | None = None,
) -> ScreeningDecision:
    """Persist a human screening override and sync canonical study status."""
    decision = db.set_human_decision(
        study_id=study_id,
        project_id=project_id,
        stage=stage,
        human_decision=human_decision,
        human_rule_code=human_rule_code,
        human_notes=human_notes,
    )
    db.update_study_status(study_id, _status_for_verdict(decision.effective_decision, stage))
    return decision


@dataclass
class ScreeningSummary:
    """Summary of a batched screening run (supports checkpointed resumes)."""

    project_id: str
    total_candidates: int = 0
    skipped_already_screened: int = 0
    newly_screened: int = 0
    batches_completed: int = 0
    verdicts: dict[str, int] = field(default_factory=dict)


def screen_abstracts(
    db: Database,
    project_id: str,
    *,
    backend: ScreeningBackend | None = None,
    settings: Settings | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    rescreen: bool = False,
    progress_callback: Any = None,
) -> ScreeningSummary:
    """Run batched, checkpointed Title & Abstract screening for a project.

    Each batch is committed to SQLite immediately after parsing so an interrupted
    run can resume without re-spending tokens on already-screened papers.
    """
    if not (1 <= batch_size <= 25):
        raise ValueError(f"batch_size must be between 1 and 25 (recommended 10-15); got {batch_size}.")

    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")

    studies = db.list_canonical_studies(project_id)
    existing_decisions = {
        d.study_id: d
        for d in db.list_screening_decisions(project_id, stage=ScreeningStage.ABSTRACT)
    }

    pending: list[CanonicalStudy] = []
    skipped = 0
    for study in studies:
        existing = existing_decisions.get(study.study_id)
        if not rescreen and existing is not None and existing.ai_decision is not None:
            skipped += 1
            continue
        pending.append(study)

    summary = ScreeningSummary(
        project_id=project_id,
        total_candidates=len(studies),
        skipped_already_screened=skipped,
    )
    if not pending:
        return summary

    llm = backend or build_screening_backend(settings)
    total_batches = (len(pending) + batch_size - 1) // batch_size

    for batch_idx in range(total_batches):
        batch = pending[batch_idx * batch_size : (batch_idx + 1) * batch_size]
        expected_ids = {s.study_id for s in batch}
        prompt = build_screening_prompt(project, batch)
        raw_json = llm.generate_json(prompt, ScreeningBatchPayload)
        parsed_items = parse_batch_response(raw_json, expected_ids)

        # Checkpoint every item in this batch immediately to SQLite
        for item in parsed_items:
            saved = db.upsert_screening_decision(
                ScreeningDecision(
                    decision_id=new_id(),
                    study_id=item.study_id,
                    project_id=project_id,
                    stage=ScreeningStage.ABSTRACT,
                    ai_decision=item.decision,
                    ai_rule_code=item.rule_code,
                    ai_evidence_quote=item.evidence_quote,
                    ai_rationale=item.rationale,
                    decided_at=utc_now_iso(),
                )
            )
            effective = saved.effective_decision
            db.update_study_status(item.study_id, _status_for_verdict(effective, ScreeningStage.ABSTRACT))
            summary.newly_screened += 1
            if effective is not None:
                summary.verdicts[effective.value] = summary.verdicts.get(effective.value, 0) + 1

        summary.batches_completed += 1
        if progress_callback is not None:
            progress_callback(batch_idx + 1, total_batches, summary.newly_screened)

    return summary
