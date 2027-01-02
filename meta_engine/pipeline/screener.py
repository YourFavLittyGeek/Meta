"""Phase 2 Screening Engine: state machine, dual-reviewer workflow, adjudication,
complete batch validation, bounded retries, resource cleanup, and cloud-LLM consent.

Reuses Phase 1 append-only `screening_events`, `reviewers`, `protocol_versions`,
and `audit_events` tables while keeping legacy `screening_decisions` synchronized.
"""

from __future__ import annotations

import json
import logging
import re
import socket
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from meta_engine.ai import loader as prompts
from meta_engine.core.config import CloudLLMConsentError, Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    Project,
    Reviewer,
    ReviewerRole,
    ScreeningDecision,
    ScreeningEvent,
    ScreeningEventSource,
    ScreeningStage,
    ScreeningVerdict,
    StudyStatus,
    new_id,
    utc_now_iso,
)
from meta_engine.core.network import is_local_address
from meta_engine.core.normalize import strip_code_fences
from meta_engine.pipeline import judge
from meta_engine.pipeline.planted import IS_DATA, planted_orders

DEFAULT_BATCH_SIZE = 12
LOCAL_BATCH_SIZE = 4  # the reasons of more papers do not fit in one answer


class ScreeningState(str, Enum):
    """Explicit derived screening lifecycle states."""

    PENDING = "pending"
    AI_PROPOSED_INCLUDE = "ai_proposed_include"
    AI_PROPOSED_EXCLUDE = "ai_proposed_exclude"
    UNCERTAIN = "uncertain"
    HUMAN_INCLUDE = "human_include"
    HUMAN_EXCLUDE = "human_exclude"
    DISAGREEMENT = "disagreement"
    ADJUDICATION_PENDING = "adjudication_pending"
    ADJUDICATED_INCLUDE = "adjudicated_include"
    ADJUDICATED_EXCLUDE = "adjudicated_exclude"


class TransientLLMError(RuntimeError):
    """Retryable LLM provider or transport failure (timeout, 429, 5xx)."""


class PermanentLLMError(RuntimeError):
    """Non-retryable LLM error (auth, missing key, consent denied, invalid model)."""


logger = logging.getLogger(__name__)

OLLAMA_ANSWER_TOKENS = 4096
OLLAMA_MAX_CONTEXT = 65_536
OLLAMA_SMALLER_CONTEXT = {"qwen3:14b": 40_960}  # models that cannot read as much as that
PAPER_ENDS = "END OF THE DOCUMENT. Extract the requested fields strictly from it.\n"  # up to here, all questions about a paper are the same
# Spaces and line breaks around the values are a quarter of an answer, and a model on this computer writes slowly
ON_ONE_LINE = 'Write the JSON on one line, with no spaces or line breaks between its parts, like {"a":[{"b":"some text","c":1}]}.'
_OLLAMA_STAYS = 240.0  # seconds; Ollama forgets a model that was not used for 5 minutes
_in_memory: dict[tuple[str, str], tuple[int, float]] = {}  # (address, model): the context it was loaded with, and when it was last used


class ScreeningCheck(BaseModel):
    """What the abstract shows about one part of the question or the study design."""

    model_config = ConfigDict(extra="ignore")

    part: str
    met: Literal["yes", "no", "unclear"]
    sure: Literal["clear", "hint"] = "clear"
    finding: str


def _checks_required(schema: dict[str, Any]) -> None:
    # Models skip what is optional. An answer without them is still accepted.
    schema["required"] = [*schema.get("required", []), "checks", "evidence_quote", "rationale", "rule_code", "question"]


class ScreeningResultItem(BaseModel):
    """Structured per-paper screening proposal returned by the LLM."""

    model_config = ConfigDict(extra="ignore", json_schema_extra=_checks_required)

    study_id: str
    checks: list[ScreeningCheck] = Field(default_factory=list)  # before the decision, so that it follows from them
    decision: ScreeningVerdict
    evidence_quote: str | None = None
    rationale: str = ""
    rule_code: str | None = None  # after the rationale, so that it follows from it
    question: str = ""  # what would settle a paper that is left open


class ScreeningBatchPayload(BaseModel):
    """Structured JSON array wrapper for batched screening calls."""

    decisions: list[ScreeningResultItem] = Field(default_factory=list)


class SecondReading(BaseModel):
    """What a second reading says about a paper that the first one would exclude."""

    model_config = ConfigDict(extra="ignore")

    study_id: str
    reason: str = ""  # before the verdict, so that it follows from it
    verdict: Literal["keep", "unsure", "exclude"]


class SecondReadingBatch(BaseModel):
    readings: list[SecondReading]


class ScreeningBackend(Protocol):
    """Provider-agnostic interface for structured JSON generation."""

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        """Return a JSON string conforming to `schema`."""
        ...


class GeminiBackend:
    """Google AI Studio Free Tier backend (CLOUD provider — requires explicit consent)."""

    is_cloud = True

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        model: str | None = None,
        cloud_consent_granted: bool = False,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.require_cloud_llm_consent("gemini", consent_granted=cloud_consent_granted)
        if not (self.settings.gemini_api_key and self.settings.gemini_api_key.strip()):
            raise PermanentLLMError(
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

    def close(self) -> None:
        close_fn = getattr(self.client, "close", None)
        if callable(close_fn):
            close_fn()

    def __enter__(self) -> GeminiBackend:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


class OllamaBackend:
    """Local offline Ollama backend using the `/api/chat` JSON endpoint."""

    is_cloud = False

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
        self._socket: Any = None
        self._read_first: tuple[int, float] = (0, 0.0)  # the paper that Ollama has read, and when it was last used
        # A model on this computer can need minutes for a long paper, and loads from disk first
        self.client = http_client or httpx.Client(
            timeout=max(self.settings.llm_timeout_seconds, 900.0), trust_env=not is_local_address(self.base_url)
        )

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        json_schema = schema.model_json_schema()
        schema_json = json.dumps(json_schema, separators=(",", ":"))
        # Ollama silently cuts off text beyond its context, which would hide part of a paper. Counts high on purpose.
        needed = (len(prompt) + len(schema_json)) // 3 + OLLAMA_ANSWER_TOKENS
        limit = OLLAMA_SMALLER_CONTEXT.get(self.model, OLLAMA_MAX_CONTEXT)
        if needed > limit:
            raise PermanentLLMError("This text is too long for the AI model on this computer.")
        # Another context makes Ollama load the model again and forget the paper it has just read
        context, used = _in_memory.get((self.base_url, self.model), (0, 0.0))
        if time.monotonic() - used > _OLLAMA_STAYS:
            context = 0
        context = max(context, 8192)
        while context < needed:
            context *= 2
        context = min(context, limit)
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a systematic review assistant. Respond ONLY with valid JSON."},
                # The schema differs for each question, so it comes last. Ollama reads again everything after the first difference.
                {"role": "user", "content": f"{prompt}\n\nThe JSON must match this schema: {schema_json}\n{ON_ONE_LINE}"},
            ],
            "format": json_schema,
            "stream": False,
            "think": False,
            "options": {"temperature": 0.0, "num_ctx": context, "num_predict": OLLAMA_ANSWER_TOKENS},
        }
        self._read_paper(payload, prompt)
        resp = self.client.post(f"{self.base_url}/api/chat", json=payload, extensions={"trace": self._trace})
        resp.raise_for_status()
        data = resp.json()
        _in_memory[self.base_url, self.model] = (context, time.monotonic())
        return str((data.get("message") or {}).get("content") or "")

    def model_version(self) -> str | None:
        """The digest of the model's files. The name alone can mean other files after an update."""
        try:
            response = self.client.get(f"{self.base_url}/api/tags", timeout=5.0)
            response.raise_for_status()
            digests = {str(m["name"]): str(m["digest"]) for m in response.json().get("models") or []}
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.info("Ollama did not tell the version of the model: %s", exc)
            return None
        return digests.get(self.model) or digests.get(f"{self.model}:latest")

    def _read_paper(self, payload: dict[str, Any], prompt: str) -> None:
        """Let Ollama read only the paper first. It remembers a text up to where a request ended, not up to where two differ.

        Without this it reads the paper again for the second question on a Mac, and elsewhere when a question is long.
        """
        paper, marker, _ = prompt.partition(PAPER_ENDS)
        if not marker or len(paper) < 6000:
            return
        known, used = self._read_first
        if known != hash(paper) or time.monotonic() - used > _OLLAMA_STAYS:
            try:
                # The text as the model gets it, with the marks that this model needs around it
                shown = self.client.post(f"{self.base_url}/api/chat", json={**payload, "_debug_render_only": True}, extensions={"trace": self._trace})
                shown.raise_for_status()
                text, marker, _ = str((shown.json().get("_debug_info") or {}).get("rendered_template") or "").partition(PAPER_ENDS)
                if not marker:
                    return
                self.client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": self.model, "prompt": text + marker, "raw": True, "stream": False, "options": {**payload["options"], "num_predict": 1}},
                    extensions={"trace": self._trace},
                ).raise_for_status()
            except (httpx.HTTPStatusError, ValueError, AttributeError) as exc:  # only slower without it
                logger.info("Ollama did not read the paper first: %s", exc)
                return
        self._read_first = (hash(paper), time.monotonic())

    def _trace(self, event: str, info: dict[str, Any]) -> None:
        if event == "connection.connect_tcp.complete":
            self._socket = info["return_value"].get_extra_info("socket")

    def cancel(self) -> None:
        """Hang up from another thread. Ollama then stops working on the answer instead of keeping the computer busy."""
        if self._socket is not None:
            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # already closed

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> OllamaBackend:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


def build_screening_backend(
    settings: Settings | None = None,
    *,
    cloud_consent_granted: bool = False,
) -> ScreeningBackend:
    """Instantiate the configured LLM backend, enforcing explicit consent for external hosts."""
    cfg = settings or get_settings()
    cfg.require_cloud_llm_consent(cfg.llm_provider, consent_granted=cloud_consent_granted)
    if cfg.llm_provider == "ollama":
        return OllamaBackend(cfg)
    return GeminiBackend(cfg, cloud_consent_granted=cloud_consent_granted)


def _is_transient_error(exc: Exception) -> bool:
    """Classify provider/transport exceptions into transient (retryable) vs permanent."""
    if isinstance(exc, (CloudLLMConsentError, PermanentLLMError, ValueError, TypeError)):
        return False
    if isinstance(exc, TransientLLMError):
        return True
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError, TimeoutError, ConnectionError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code in (429, 500, 502, 503, 504)
    msg = str(exc).lower()
    if any(tok in msg for tok in ("401", "403", "unauthorized", "invalid api key", "not found", "404")):
        return False
    return any(tok in msg for tok in ("429", "rate limit", "timeout", "timed out", "temporarily unavailable", "503", "502", "504", "500"))


def _call_with_retries(
    backend: ScreeningBackend,
    prompt: str,
    schema: type[BaseModel],
    *,
    max_retries: int,
    backoff_seconds: float,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> str:
    attempt = 0
    while True:
        try:
            return backend.generate_json(prompt, schema)
        except Exception as exc:
            if not _is_transient_error(exc) or attempt >= max_retries:
                raise
            delay = backoff_seconds * (2**attempt)
            if delay > 0:
                sleep_fn(delay)
            attempt += 1


# ------------------------------------------------------------------------------
# Complete LLM Batch-Response Validation
# ------------------------------------------------------------------------------


@dataclass
class BatchValidationResult:
    """Exhaustive validation outcome for a single LLM screening batch."""

    valid_items: dict[str, ScreeningResultItem] = field(default_factory=dict)
    missing_ids: list[str] = field(default_factory=list)
    unexpected_ids: list[str] = field(default_factory=list)
    duplicate_ids: list[str] = field(default_factory=list)
    invalid_items: list[dict[str, Any]] = field(default_factory=list)
    without_rule: dict[str, ScreeningResultItem] = field(default_factory=dict)  # invalid only because of the rule_code
    parse_error: str | None = None

    @property
    def is_complete(self) -> bool:
        return (
            self.parse_error is None
            and not self.missing_ids
            and not self.duplicate_ids
            and not self.invalid_items
        )

    @property
    def unresolved_ids(self) -> list[str]:
        invalid_ids = [
            str(entry["study_id"])
            for entry in self.invalid_items
            if entry.get("study_id")
        ]
        ordered: list[str] = []
        seen: set[str] = set()
        for sid in self.missing_ids + self.duplicate_ids + invalid_ids:
            if sid not in seen:
                seen.add(sid)
                ordered.append(sid)
        return ordered


def _active_rule_codes(project: Project) -> tuple[set[str], set[str]]:
    inc = {c.code.strip() for c in project.criteria.inclusion if c.code.strip()}
    exc = {c.code.strip() for c in project.criteria.exclusion if c.code.strip()}
    return inc, exc


def validate_batch_response(
    raw_json: str,
    expected_study_ids: set[str],
    *,
    valid_inclusion_codes: set[str] | None = None,
    valid_exclusion_codes: set[str] | None = None,
    names: dict[str, str] | None = None,
) -> BatchValidationResult:
    """Strictly validate an LLM screening batch response without discarding defects.

    Detects: empty/malformed/truncated JSON, missing IDs, unexpected IDs,
    duplicate IDs, invalid decision values, unknown rule codes, and missing
    required rule_code/evidence_quote on exclusions.
    `names`: the study ID for each short name that the AI was given.
    """
    result = BatchValidationResult()
    if not raw_json or not raw_json.strip():
        result.parse_error = "Empty LLM response"
        result.missing_ids = sorted(expected_study_ids)
        return result

    cleaned = strip_code_fences(raw_json)
    try:
        parsed: Any = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        result.parse_error = f"Malformed or truncated JSON: {exc}"
        result.missing_ids = sorted(expected_study_ids)
        return result

    raw_list: Any
    if isinstance(parsed, list):
        raw_list = parsed
    elif isinstance(parsed, dict) and isinstance(parsed.get("decisions"), list):
        raw_list = parsed["decisions"]
    else:
        result.parse_error = "Response must be a JSON object with a 'decisions' array or a bare JSON array."
        result.missing_ids = sorted(expected_study_ids)
        return result

    all_valid_codes: set[str] | None = None
    if valid_inclusion_codes is not None or valid_exclusion_codes is not None:
        all_valid_codes = (valid_inclusion_codes or set()) | (valid_exclusion_codes or set())

    counts: dict[str, int] = {}
    candidate_items: list[dict[str, Any]] = []
    for entry in raw_list:
        if not isinstance(entry, dict):
            result.invalid_items.append({"study_id": None, "error": "Decision entry is not a JSON object"})
            continue
        sid = entry.get("study_id")
        if isinstance(sid, str) and sid.strip():
            sid = sid.strip()
            entry["study_id"] = sid = (names or {}).get(sid, sid)
            counts[sid] = counts.get(sid, 0) + 1
            if sid not in expected_study_ids:
                if sid not in result.unexpected_ids:
                    result.unexpected_ids.append(sid)
                continue
        candidate_items.append(entry)

    # Duplicate IDs are ambiguous and MUST be retried instead of silently picking one
    for sid, cnt in sorted(counts.items()):
        if sid in expected_study_ids and cnt > 1:
            result.duplicate_ids.append(sid)

    dup_set = set(result.duplicate_ids)
    for entry in candidate_items:
        raw_sid = entry.get("study_id")
        sid = raw_sid.strip() if isinstance(raw_sid, str) else None
        if sid in dup_set:
            continue
        try:
            item = ScreeningResultItem.model_validate(entry)
        except ValidationError as exc:
            result.invalid_items.append({"study_id": sid, "error": str(exc.errors()[0]["msg"])})
            continue

        if item.study_id not in expected_study_ids:
            continue

        # Validate rule codes & kind when active protocol defines them
        stripped_code = item.rule_code.strip(" []") or None if item.rule_code else None  # the prompt shows them as [E1]
        result.without_rule[item.study_id] = item
        if stripped_code is not None:
            if item.decision == ScreeningVerdict.EXCLUDE and valid_exclusion_codes and stripped_code not in valid_exclusion_codes:
                result.invalid_items.append(
                    {
                        "study_id": item.study_id,
                        "error": f"Invalid exclusion rule_code '{stripped_code}'; expected one of {sorted(valid_exclusion_codes)}",
                    }
                )
                continue
            if item.decision == ScreeningVerdict.INCLUDE and valid_inclusion_codes and stripped_code not in valid_inclusion_codes:
                result.invalid_items.append(
                    {
                        "study_id": item.study_id,
                        "error": f"Invalid inclusion rule_code '{stripped_code}'; expected one of {sorted(valid_inclusion_codes)}",
                    }
                )
                continue
            if all_valid_codes and stripped_code not in all_valid_codes:
                result.invalid_items.append(
                    {
                        "study_id": item.study_id,
                        "error": f"Unknown rule_code '{stripped_code}'; expected one of {sorted(all_valid_codes)}",
                    }
                )
                continue

        if not (item.decision == ScreeningVerdict.EXCLUDE and valid_exclusion_codes and stripped_code is None):
            del result.without_rule[item.study_id]

        # Exclusions require rule_code (when exclusion codes exist) and non-empty rationale or quote
        if item.decision == ScreeningVerdict.EXCLUDE:
            if valid_exclusion_codes and stripped_code is None:
                result.invalid_items.append(
                    {"study_id": item.study_id, "error": "Exclusion decision missing required rule_code"}
                )
                continue
            if not (item.evidence_quote and item.evidence_quote.strip()) and not (item.rationale and item.rationale.strip()):
                result.invalid_items.append(
                    {"study_id": item.study_id, "error": "Exclusion decision missing evidence_quote/rationale"}
                )
                continue

        result.valid_items[item.study_id] = item.model_copy(update={"rule_code": stripped_code})

    accounted = set(result.valid_items.keys()) | dup_set | {
        str(e["study_id"]) for e in result.invalid_items if e.get("study_id")
    }
    result.missing_ids = sorted(expected_study_ids - accounted)
    return result


def parse_batch_response(raw_json: str, expected_study_ids: set[str]) -> list[ScreeningResultItem]:
    """Backwards-compatible wrapper returning valid items from validate_batch_response."""
    validation = validate_batch_response(raw_json, expected_study_ids)
    if validation.parse_error:
        raise ValueError(validation.parse_error)
    return [validation.valid_items[sid] for sid in validation.valid_items]


# ------------------------------------------------------------------------------
# Screening State Machine (derived strictly from append-only screening_events)
# ------------------------------------------------------------------------------


@dataclass
class DerivedScreeningState:
    """Current screening status derived deterministically from event history."""

    state: ScreeningState
    effective_decision: ScreeningVerdict | None
    effective_rule_code: str | None
    ai_event: ScreeningEvent | None = None
    human_events_by_reviewer: dict[str, ScreeningEvent] = field(default_factory=dict)
    adjudication_event: ScreeningEvent | None = None
    has_disagreement: bool = False


@dataclass
class DisagreementRecord:
    """Item whose independent human reviewers disagree and requires adjudication."""

    project_id: str
    stage: ScreeningStage
    study_id: str | None
    report_id: str | None
    reviewer_decisions: dict[str, ScreeningEvent]
    derived_state: DerivedScreeningState


def derive_screening_state(events: list[ScreeningEvent]) -> DerivedScreeningState:
    """Derive current screening state from ordered append-only ScreeningEvent history."""
    if not events:
        return DerivedScreeningState(
            state=ScreeningState.PENDING,
            effective_decision=None,
            effective_rule_code=None,
        )

    latest_ai: ScreeningEvent | None = None
    human_by_reviewer: dict[str, ScreeningEvent] = {}
    latest_adj: ScreeningEvent | None = None

    for ev in events:
        if ev.source_type == ScreeningEventSource.AI_PROPOSAL:
            latest_ai = ev
        elif ev.source_type == ScreeningEventSource.HUMAN_DECISION:
            key = ev.reviewer_id if ev.reviewer_id is not None else "anon:legacy"
            human_by_reviewer[key] = ev
        elif ev.source_type == ScreeningEventSource.ADJUDICATION:
            latest_adj = ev

    # 1. Adjudication takes final precedence while preserving all original events.
    if latest_adj is not None:
        if latest_adj.decision == ScreeningVerdict.INCLUDE:
            st = ScreeningState.ADJUDICATED_INCLUDE
            needs_adj = False
        elif latest_adj.decision == ScreeningVerdict.EXCLUDE:
            st = ScreeningState.ADJUDICATED_EXCLUDE
            needs_adj = False
        else:
            st = ScreeningState.ADJUDICATION_PENDING
            needs_adj = True
        return DerivedScreeningState(
            state=st,
            effective_decision=latest_adj.decision,
            effective_rule_code=latest_adj.rule_code,
            ai_event=latest_ai,
            human_events_by_reviewer=human_by_reviewer,
            adjudication_event=latest_adj,
            has_disagreement=needs_adj,
        )

    # 2. Human decisions always supersede AI proposals.
    if human_by_reviewer:
        verdicts = {ev.decision for ev in human_by_reviewer.values()}
        if len(verdicts) > 1:
            return DerivedScreeningState(
                state=ScreeningState.DISAGREEMENT,
                effective_decision=None,  # Must be adjudicated — never coerce disagreement
                effective_rule_code=None,
                ai_event=latest_ai,
                human_events_by_reviewer=human_by_reviewer,
                has_disagreement=True,
            )
        agreed_verdict = next(iter(verdicts))
        latest_human = list(human_by_reviewer.values())[-1]
        if agreed_verdict == ScreeningVerdict.INCLUDE:
            st = ScreeningState.HUMAN_INCLUDE
        elif agreed_verdict == ScreeningVerdict.EXCLUDE:
            st = ScreeningState.HUMAN_EXCLUDE
        else:
            st = ScreeningState.UNCERTAIN
        return DerivedScreeningState(
            state=st,
            effective_decision=agreed_verdict,
            effective_rule_code=latest_human.rule_code,
            ai_event=latest_ai,
            human_events_by_reviewer=human_by_reviewer,
            has_disagreement=False,
        )

    # 3. AI proposal only when no human decision exists.
    if latest_ai is not None:
        if latest_ai.decision == ScreeningVerdict.INCLUDE:
            st = ScreeningState.AI_PROPOSED_INCLUDE
        elif latest_ai.decision == ScreeningVerdict.EXCLUDE:
            st = ScreeningState.AI_PROPOSED_EXCLUDE
        else:
            st = ScreeningState.UNCERTAIN
        return DerivedScreeningState(
            state=st,
            effective_decision=latest_ai.decision,
            effective_rule_code=latest_ai.rule_code,
            ai_event=latest_ai,
        )

    return DerivedScreeningState(
        state=ScreeningState.PENDING,
        effective_decision=None,
        effective_rule_code=None,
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
    if verdict == ScreeningVerdict.INCLUDE:
        return StudyStatus.INCLUDED
    if verdict == ScreeningVerdict.UNCERTAIN:
        return StudyStatus.NEEDS_FULLTEXT
    return StudyStatus.EXCLUDED_FULLTEXT


def _require_reviewer(
    db: Database,
    project_id: str,
    reviewer_id: str,
    *,
    disallow_ai: bool = True,
) -> Reviewer:
    reviewer = db.get_reviewer(reviewer_id)
    if reviewer is None:
        raise ValueError(f"Reviewer '{reviewer_id}' not found.")
    if reviewer.project_id != project_id:
        raise ValueError(f"Cross-project violation: reviewer '{reviewer_id}' does not belong to project '{project_id}'.")
    if disallow_ai and reviewer.is_ai:
        raise ValueError(f"Reviewer '{reviewer_id}' is an AI assistant and cannot submit human decisions.")
    return reviewer


def _get_or_create_ai_reviewer(db: Database, project_id: str, display_name: str = "AI Screener") -> Reviewer:
    for rev in db.list_reviewers(project_id):
        if rev.is_ai:
            return rev
    return db.create_reviewer(
        Reviewer(
            project_id=project_id,
            display_name=display_name,
            role=ReviewerRole.AI_ASSISTANT,
            is_ai=True,
        )
    )


# ------------------------------------------------------------------------------
# Human Dual-Reviewer Workflow & Adjudication Service API
# ------------------------------------------------------------------------------


def assign_reviewer(
    db: Database,
    project_id: str,
    display_name: str,
    role: ReviewerRole,
    *,
    email: str | None = None,
    is_ai: bool = False,
) -> Reviewer:
    """Create and assign a reviewer identity to a project."""
    if db.get_project(project_id) is None:
        raise ValueError(f"Project '{project_id}' not found.")
    return db.create_reviewer(
        Reviewer(
            project_id=project_id,
            display_name=display_name,
            role=role,
            email=email,
            is_ai=is_ai,
        )
    )


def _validate_item_ownership(
    db: Database,
    project_id: str,
    *,
    study_id: str | None = None,
    report_id: str | None = None,
    research_study_id: str | None = None,
    protocol_version_id: str | None = None,
) -> None:
    if study_id is not None:
        cs = db.get_canonical_study(study_id)
        if cs is None or cs.project_id != project_id:
            raise ValueError(f"Cross-project violation: canonical study '{study_id}' does not belong to project '{project_id}'.")
    if report_id is not None:
        rep = db.get_report(report_id)
        if rep is None or rep.project_id != project_id:
            raise ValueError(f"Cross-project violation: report '{report_id}' does not belong to project '{project_id}'.")
    if research_study_id is not None:
        st = db.get_study(research_study_id)
        if st is None or st.project_id != project_id:
            raise ValueError(f"Cross-project violation: study '{research_study_id}' does not belong to project '{project_id}'.")
    if protocol_version_id is not None:
        pvs = {pv.protocol_version_id for pv in db.list_protocol_versions(project_id)}
        if protocol_version_id not in pvs:
            raise ValueError(
                f"Cross-project violation: protocol_version '{protocol_version_id}' does not belong to project '{project_id}'."
            )


def _validate_rule_code_for_decision(
    project: Project,
    stage: ScreeningStage,
    decision: ScreeningVerdict,
    rule_code: str | None,
) -> str | None:
    stripped = rule_code.strip() if rule_code and rule_code.strip() else None
    inc_codes, exc_codes = _active_rule_codes(project)
    all_codes = inc_codes | exc_codes
    if stage == ScreeningStage.FULLTEXT and decision == ScreeningVerdict.EXCLUDE and stripped is None:
        raise ValueError("PRISMA 2020 requires a rule_code for full-text exclusions.")
    if stripped is not None:
        if decision == ScreeningVerdict.EXCLUDE and exc_codes and stripped not in exc_codes:
            raise ValueError(f"Invalid exclusion rule_code '{stripped}'. Expected one of {sorted(exc_codes)}.")
        if decision == ScreeningVerdict.INCLUDE and inc_codes and stripped not in inc_codes:
            raise ValueError(f"Invalid inclusion rule_code '{stripped}'. Expected one of {sorted(inc_codes)}.")
        if all_codes and stripped not in all_codes:
            raise ValueError(f"Invalid rule_code '{stripped}'. Expected one of {sorted(all_codes)}.")
    return stripped


def submit_human_screening_decision(
    db: Database,
    project_id: str,
    reviewer_id: str,
    stage: ScreeningStage,
    decision: ScreeningVerdict,
    *,
    study_id: str | None = None,
    report_id: str | None = None,
    research_study_id: str | None = None,
    rule_code: str | None = None,
    evidence_quote: str | None = None,
    rationale: str | None = None,
    supersedes_event_id: str | None = None,
    protocol_version_id: str | None = None,
) -> tuple[ScreeningEvent, DerivedScreeningState]:
    """Record an independent human screening decision without overwriting other reviewers."""
    if study_id is None and report_id is None and research_study_id is None:
        raise ValueError("One of study_id, report_id, or research_study_id must be provided.")
    _require_reviewer(db, project_id, reviewer_id, disallow_ai=True)

    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")
    _validate_item_ownership(
        db, project_id,
        study_id=study_id, report_id=report_id,
        research_study_id=research_study_id, protocol_version_id=protocol_version_id,
    )
    normalized_code = _validate_rule_code_for_decision(project, stage, decision, rule_code)

    if (double := db.double_screening(project_id)) and reviewer_id not in double["reviewers"]:
        names = " and ".join(r.display_name for i in double["reviewers"] if (r := db.get_reviewer(i)))
        raise ValueError(f"In this project {names} decide independently. Choose one of these names first.")
    existing = db.list_screening_events(project_id, stage=stage, report_id=report_id, study_id=study_id, include_waiting=True)
    prior_by_me = [
        ev for ev in existing
        if ev.source_type == ScreeningEventSource.HUMAN_DECISION and ev.reviewer_id == reviewer_id
    ]
    if prior_by_me and supersedes_event_id is None:
        raise ValueError(
            f"Reviewer '{reviewer_id}' has already submitted a decision for this item at stage '{stage.value}'. "
            "Pass supersedes_event_id to record an explicit correction while preserving history."
        )
    if supersedes_event_id is not None:
        valid_prev = {ev.event_id for ev in prior_by_me}
        if supersedes_event_id not in valid_prev:
            raise ValueError(
                f"supersedes_event_id '{supersedes_event_id}' does not match a prior event by reviewer '{reviewer_id}'."
            )

    pv = db.get_latest_protocol_version(project_id)
    active_pv_id = protocol_version_id or (pv.protocol_version_id if pv else None)

    event = db.append_screening_event(
        ScreeningEvent(
            project_id=project_id,
            report_id=report_id,
            study_id=study_id,
            research_study_id=research_study_id,
            stage=stage,
            source_type=ScreeningEventSource.HUMAN_DECISION,
            reviewer_id=reviewer_id,
            protocol_version_id=active_pv_id,
            decision=decision,
            rule_code=normalized_code,
            evidence_quote=evidence_quote,
            rationale=rationale,
            supersedes_event_id=supersedes_event_id,
        )
    )
    updated_events = db.list_screening_events(project_id, stage=stage, report_id=report_id, study_id=study_id)
    derived = derive_screening_state(updated_events)

    # Sync legacy screening_decisions / status when operating on canonical_studies
    if study_id is not None and reviewer_id in derived.human_events_by_reviewer:  # else it waits for the second reviewer
        if derived.has_disagreement:
            db.update_study_status(study_id, StudyStatus.UNCERTAIN if stage == ScreeningStage.ABSTRACT else StudyStatus.NEEDS_FULLTEXT)
        elif derived.effective_decision is not None and derived.adjudication_event is None:
            db.set_human_decision(
                study_id=study_id,
                project_id=project_id,
                stage=stage,
                human_decision=derived.effective_decision,
                human_rule_code=derived.effective_rule_code,
                human_notes=rationale,
            )
            db.update_study_status(study_id, _status_for_verdict(derived.effective_decision, stage))

    return event, derived


def submit_adjudication(
    db: Database,
    project_id: str,
    adjudicator_reviewer_id: str,
    stage: ScreeningStage,
    decision: ScreeningVerdict,
    *,
    study_id: str | None = None,
    report_id: str | None = None,
    research_study_id: str | None = None,
    rule_code: str | None = None,
    rationale: str | None = None,
    protocol_version_id: str | None = None,
    any_reviewer: bool = False,
) -> tuple[ScreeningEvent, DerivedScreeningState]:
    """Record an adjudication decision while preserving both original reviewer events.

    `any_reviewer`: the reviewers settle it among themselves, so nobody needs the role of adjudicator.
    """
    if study_id is None and report_id is None and research_study_id is None:
        raise ValueError("One of study_id, report_id, or research_study_id must be provided.")
    reviewer = _require_reviewer(db, project_id, adjudicator_reviewer_id, disallow_ai=True)
    if not any_reviewer and reviewer.role not in (ReviewerRole.ADJUDICATOR, ReviewerRole.ADMIN):
        raise ValueError(
            f"Reviewer '{reviewer.display_name}' (role={reviewer.role.value}) is not authorized to adjudicate. "
            "Assign role 'adjudicator' or 'admin'."
        )
    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")
    _validate_item_ownership(
        db, project_id,
        study_id=study_id, report_id=report_id,
        research_study_id=research_study_id, protocol_version_id=protocol_version_id,
    )
    normalized_code = _validate_rule_code_for_decision(project, stage, decision, rule_code)

    pv = db.get_latest_protocol_version(project_id)
    active_pv_id = protocol_version_id or (pv.protocol_version_id if pv else None)

    event = db.append_screening_event(
        ScreeningEvent(
            project_id=project_id,
            report_id=report_id,
            study_id=study_id,
            research_study_id=research_study_id,
            stage=stage,
            source_type=ScreeningEventSource.ADJUDICATION,
            reviewer_id=adjudicator_reviewer_id,
            protocol_version_id=active_pv_id,
            decision=decision,
            rule_code=normalized_code,
            rationale=rationale,
        )
    )
    updated_events = db.list_screening_events(project_id, stage=stage, report_id=report_id, study_id=study_id)
    derived = derive_screening_state(updated_events)

    if study_id is not None:
        db.set_human_decision(
            study_id=study_id,
            project_id=project_id,
            stage=stage,
            human_decision=decision,
            human_rule_code=normalized_code,
            human_notes=rationale,
        )
        db.update_study_status(study_id, _status_for_verdict(decision, stage))

    return event, derived


def get_reviewer_queue(
    db: Database,
    project_id: str,
    reviewer_id: str,
    *,
    stage: ScreeningStage = ScreeningStage.ABSTRACT,
) -> list[CanonicalStudy]:
    """Return canonical studies awaiting a decision from the specified reviewer."""
    _require_reviewer(db, project_id, reviewer_id, disallow_ai=True)
    studies = db.list_canonical_studies(project_id)
    events = db.list_screening_events(project_id, stage=stage, include_waiting=True)
    by_study: dict[str, list[ScreeningEvent]] = {}
    for ev in events:
        if ev.study_id:
            by_study.setdefault(ev.study_id, []).append(ev)

    queue: list[CanonicalStudy] = []
    for study in studies:
        ev_list = by_study.get(study.study_id, [])
        derived = derive_screening_state(ev_list)
        if derived.adjudication_event is not None:
            continue
        if reviewer_id in derived.human_events_by_reviewer:
            continue
        queue.append(study)
    return queue


def get_disagreements(
    db: Database,
    project_id: str,
    *,
    stage: ScreeningStage = ScreeningStage.ABSTRACT,
) -> list[DisagreementRecord]:
    """Return all items currently in disagreement or awaiting adjudication."""
    if db.get_project(project_id) is None:
        raise ValueError(f"Project '{project_id}' not found.")
    events = db.list_screening_events(project_id, stage=stage)
    grouped: dict[tuple[str | None, str | None], list[ScreeningEvent]] = {}
    for ev in events:
        grouped.setdefault((ev.study_id, ev.report_id), []).append(ev)

    disagreements: list[DisagreementRecord] = []
    for (study_id, report_id), ev_list in grouped.items():
        derived = derive_screening_state(ev_list)
        if derived.has_disagreement:
            disagreements.append(
                DisagreementRecord(
                    project_id=project_id,
                    stage=stage,
                    study_id=study_id,
                    report_id=report_id,
                    reviewer_decisions=derived.human_events_by_reviewer,
                    derived_state=derived,
                )
            )
    return disagreements


def get_screening_history(
    db: Database,
    project_id: str,
    *,
    stage: ScreeningStage | None = None,
    study_id: str | None = None,
    report_id: str | None = None,
) -> list[ScreeningEvent]:
    """Return ordered immutable screening history for a project or specific item."""
    return db.list_screening_events(project_id, stage=stage, study_id=study_id, report_id=report_id)


# ------------------------------------------------------------------------------
# Prompt Builder & Legacy Human Override Wrapper
# ------------------------------------------------------------------------------


def _short_names(ids: list[str]) -> dict[str, str]:
    """The study ID for the shortest start of it, from 6 characters, that no other paper in this request has."""
    length = next((n for n in range(6, 32) if len({i[:n] for i in ids}) == len(ids)), 32)
    return {i[:length]: i for i in ids}


def _no_headings(text: str) -> str:
    """An abstract cannot pass for the start of another paper."""
    return re.sub(r"#{2,}|STUDY_ID", " ", text)


def paper_block(study: CanonicalStudy) -> str:
    abstract = (study.abstract or "").strip() or "(MISSING ABSTRACT)"
    return f"### STUDY_ID: {study.study_id}\nTitle: {_no_headings(study.title)}\nYear: {study.year or 'unknown'}\nAbstract: {_no_headings(abstract)}\n"


def build_screening_prompt(project: Project, batch: list[CanonicalStudy], examples: str = "", levels: dict[str, str] | None = None) -> str:
    """Construct a high-recall, 3-state screening prompt for a batch of studies. `examples`: what the reviewer corrected before."""
    pico = project.pico
    levels = levels or judge.usual_levels(project)

    def mark(key: str) -> str:
        return f" [{'nice to have' if levels[key] == judge.NICE else levels[key]}]" if key in levels else ""

    inc_rules = "\n".join(f"  - [{c.code}] {c.description}{mark(c.code)}" for c in project.criteria.inclusion) or "  - (none specified)"
    exc_rules = "\n".join(f"  - [{c.code}] {c.description}{mark(c.code)}" for c in project.criteria.exclusion) or "  - (none specified)"

    parts = [name for name, value in pico.elements() if value] + ["Study design"]
    return prompts.text(
        "screening", title=project.title, question=project.research_question, framework=pico.framework_name,
        elements="".join(f"- {name}: {value or 'Any'}{mark(name)}\n" for name, value in pico.elements()), include=inc_rules, exclude=exc_rules,
        parts=", ".join(parts), is_data=IS_DATA, examples=examples, papers="\n".join(paper_block(s) for s in batch),
    )


def apply_human_override(
    db: Database,
    study_id: str,
    project_id: str,
    stage: ScreeningStage,
    human_decision: ScreeningVerdict,
    *,
    human_rule_code: str | None = None,
    human_notes: str | None = None,
    reviewer_id: str | None = None,
) -> ScreeningDecision:
    """Persist a human screening override (legacy table + append-only screening_events)."""
    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")
    _validate_item_ownership(db, project_id, study_id=study_id)
    if reviewer_id is not None:
        _require_reviewer(db, project_id, reviewer_id, disallow_ai=True)
    normalized_code = _validate_rule_code_for_decision(project, stage, human_decision, human_rule_code)

    pv = db.get_latest_protocol_version(project_id)
    with db.transaction():
        db.append_screening_event(
            ScreeningEvent(
                project_id=project_id,
                study_id=study_id,
                stage=stage,
                source_type=ScreeningEventSource.HUMAN_DECISION,
                reviewer_id=reviewer_id,
                protocol_version_id=pv.protocol_version_id if pv else None,
                decision=human_decision,
                rule_code=normalized_code,
                rationale=human_notes,
            )
        )
        decision = db.set_human_decision(
            study_id=study_id,
            project_id=project_id,
            stage=stage,
            human_decision=human_decision,
            human_rule_code=normalized_code,
            human_notes=human_notes,
        )
        db.update_study_status(study_id, _status_for_verdict(decision.effective_decision, stage))
    return decision


# ------------------------------------------------------------------------------
# Batched Checkpointed AI Screening with Per-ID Retry
# ------------------------------------------------------------------------------


_OUTCOME_RULE = re.compile(r"\boutcomes?\b|\bendpoints?\b|\bdata\b|\breport(s|ed|ing)?\b", re.IGNORECASE)


def _long_words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 3}


_COMPARE_RULE = re.compile(r"\bcompar|\bcontrol|\bplacebo", re.IGNORECASE)
# Titles that settle it without an abstract
_TITLE_TELLS = re.compile(r"\b(rats?|mice|mouse|murine|rabbits?|pigs?|piglets?|dogs?|canine|zebrafish|in vitro|cell lines?|erratum|corrigendum|retraction|editorial|letter to the editor|case report|protocol for)\b", re.IGNORECASE)
_MET = {"yes": "met", "no": "not met", "unclear": "unclear"}


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


SETTLE = "To settle: "  # begins the line with the question that is still open


def open_question(rationale: str | None) -> str:
    return next((line.removeprefix(SETTLE) for line in (rationale or "").splitlines() if line.startswith(SETTLE)), "")


def settle_proposal(item: ScreeningResultItem, study: CanonicalStudy, *, unlisted: bool = False, rule: str = "", outcome: str = "", levels: dict[str, str] | None = None) -> ScreeningResultItem:
    """Hold a proposal to the paper and to itself, and write its reasons as text, one line for each part.

    `unlisted`: its rule_code is missing or is not in the protocol, even after a retry.
    `rule` is the text of the reason it gives, and `outcome` the outcome in the protocol. `levels`: how much each criterion counts, see `judge.py`.
    The opinion of the AI stays as it is, or it becomes a question for the reviewer. No rule turns it into an exclusion.
    """
    chosen = {k.lower(): v for k, v in (levels or {}).items()}

    def level(part: str) -> str:
        name = part.strip().lower()  # the study design and other reasons have no level of their own
        return chosen.get(name) or judge.usual({"kind": "part", "name": name, "text": ""})

    quote = item.evidence_quote.strip() if item.evidence_quote else ""
    if quote and _plain(quote) not in _plain(f"{study.title} {study.abstract or ''}"):
        quote = judge.near_quote(f"{study.title}\n\n{study.abstract or ''}", quote) or ""  # not in the paper, so it is no evidence
    decision, why = item.decision, item.rationale.strip()
    if unlisted and decision == ScreeningVerdict.EXCLUDE:
        decision = ScreeningVerdict.UNCERTAIN
        why = f"Murph would exclude it, but could not link it to one of your reasons to exclude, so please look at this one yourself. {why}".strip()
    against = [c.part.strip() for c in item.checks if c.met == "no"]
    # A missing outcome alone is no reason to exclude, unless one of the reviewer's own rules says so
    about_outcome = bool(_OUTCOME_RULE.search(rule)) or bool(_long_words(rule) & _long_words(outcome))
    if decision == ScreeningVerdict.EXCLUDE and against and all(p.lower().startswith("outcome") for p in against) and not about_outcome:
        decision = ScreeningVerdict.UNCERTAIN
        why = f"Murph would exclude it only because of the outcome, but the reason it chose is about something else, so please look at this one yourself. {why}".strip()
    # It is held back by what clearly does not fit, unless that is only nice to have
    against = [c.part.strip() for c in item.checks if c.met == "no" and level(c.part) != judge.NICE and (c.sure == "clear" or level(c.part) == judge.MUST)]
    if decision == ScreeningVerdict.INCLUDE and against:
        decision = ScreeningVerdict.UNCERTAIN
        why = f"The checks disagree with including it ({', '.join(against).lower()} not met), so please look at this one yourself. {why}".strip()
    # Leaving out a paper by mistake cannot be seen later, so an exclusion has to be proven
    if decision == ScreeningVerdict.EXCLUDE:
        no = [c for c in item.checks if c.met == "no"]
        clear = [c for c in no if c.sure == "clear"]
        about = bool(_COMPARE_RULE.search(rule))
        heavy = [c for c in clear if level(c.part) == judge.MUST or (about_outcome and c.part.strip().lower().startswith("outcome")) or (about and c.part.strip().lower().startswith("compar"))]
        doubt = (
            "there is no abstract, and a title alone is too little" if not (study.abstract or "").strip() and not (quote and _TITLE_TELLS.search(study.title))
            else "it could not show a sentence of the paper that proves it" if not quote
            else "its own checks found no part that is clearly wrong" if not clear
            else f"only the {' and the '.join(c.part.strip().lower() for c in clear)} speaks against it, which is not a must for you" if not heavy
            else "you did not mark this reason as a must" if chosen.get((item.rule_code or "").lower(), judge.MUST) != judge.MUST
            else ""
        )
        if doubt:
            decision = ScreeningVerdict.UNCERTAIN
            why = f"Murph would exclude it, but {doubt}, so please look at this one yourself. {why}".strip()
    planted = planted_orders(f"{study.title}\n{study.abstract or ''}")
    if planted:
        decision = ScreeningVerdict.UNCERTAIN
        why = f"This abstract contains text that gives orders to an AI, so please judge it yourself. {why}".strip()
    # One open part is settled in the full text. The study design is judged, but is not one of the parts of the question.
    parts = [c for c in item.checks if not c.part.strip().lower().startswith(("study design", "other reason"))]
    unclear = [c.part.strip().lower() for c in parts if c.met == "unclear"]
    needed = [p for p in unclear if level(p) == judge.MUST]
    if item.decision == ScreeningVerdict.UNCERTAIN and not planted and not against and (study.abstract or "").strip() and len(unclear) == 1 and not needed and len(parts) - 1 >= 2:
        decision = ScreeningVerdict.INCLUDE
        why = f"Everything fits except the {unclear[0]}, which the abstract leaves open. Check it in the full text. {why}".strip()
    elif item.decision == ScreeningVerdict.INCLUDE and len(needed) >= 2 and decision == ScreeningVerdict.INCLUDE:
        decision = ScreeningVerdict.UNCERTAIN
        why = f"The abstract leaves {len(needed)} parts open that are a must ({', '.join(needed)}), so please look at this one yourself. {why}".strip()
    lines = [f"{' '.join(c.part.split())}: {_MET[c.met]}. {' '.join(c.finding.split())}{' (only a hint)' if c.sure == 'hint' and c.met != 'unclear' else ''}" for c in item.checks if c.finding.strip()]
    question = " ".join(item.question.split())[:200]
    if decision == ScreeningVerdict.EXCLUDE or (decision == ScreeningVerdict.INCLUDE and not unclear) or not re.search(r"\w", question):
        question = ""
    if not question and decision == ScreeningVerdict.UNCERTAIN:
        question = (
            "Who was studied, and what was done? There is no abstract, so look in the paper itself." if not (study.abstract or "").strip()
            else f"Does this reason to exclude really apply: {rule.rstrip('.')}?" if item.decision == ScreeningVerdict.EXCLUDE and rule
            else f"What does the paper say about the {' and the '.join(unclear)}?" if unclear else ""
        )
    asked = [f"{SETTLE}{question}"] if question else []
    return item.model_copy(update={
        "decision": decision, "evidence_quote": quote or None, "rationale": "\n".join([*lines, " ".join(why.split()), *asked]).strip(),
        "rule_code": item.rule_code if decision == item.decision and not unlisted else None,
    })


def read_again(llm: ScreeningBackend, project: Project, first: list[tuple[ScreeningResultItem, CanonicalStudy]], *, max_retries: int, backoff_seconds: float, sleep_fn: Callable[[float], None]) -> list[ScreeningResultItem]:
    """A second reading looks for what speaks for the papers that the first one would exclude. Only when both agree is an exclusion suggested."""
    names = {sid: name for name, sid in _short_names([s.study_id for _, s in first]).items()}
    rules = {c.code: c.description for c in project.criteria.exclusion}
    said: dict[str, SecondReading] = {}
    for _ in range(2):  # one more try for papers that got no usable answer
        left = [(i, s) for i, s in first if s.study_id not in said]
        if not left:
            break
        papers = [
            f"{paper_block(s).replace(s.study_id, names[s.study_id], 1)}First reader: exclude, because: {rules.get(i.rule_code or '', i.rule_code or 'no reason given')}\n" for i, s in left
        ]
        prompt = prompts.text(
            "second_reading", question=project.research_question, elements="".join(f"- {n}: {v or 'Any'}\n" for n, v in project.pico.elements()),
            include="\n".join(f"  - {c.description}" for c in project.criteria.inclusion) or "  - (none specified)", is_data=IS_DATA, papers="\n".join(papers),
        )
        raw = _call_with_retries(llm, prompt, SecondReadingBatch, max_retries=max_retries, backoff_seconds=backoff_seconds, sleep_fn=sleep_fn)
        try:
            answers = SecondReadingBatch.model_validate(json.loads(strip_code_fences(raw))).readings
        except ValueError:
            continue
        for _item, s in left:
            mine = [a for a in answers if a.study_id.strip() in (names[s.study_id], s.study_id)]
            if len(mine) == 1:
                said[s.study_id] = mine[0]
    out = []
    for item, study in first:
        second = said.get(study.study_id)
        if second and second.verdict == "exclude":
            out.append(item.model_copy(update={"rationale": f"{item.rationale} A second reading also found no reason to keep it."}))
            continue
        reason = " ".join(second.reason.split())[:400] if second else ""
        told = f"Two readings disagree, so please look at this one yourself. The first would exclude it. The second says: {reason or 'it may fit'}" if second else "Murph would exclude it, but a second reading gave no usable answer, so please look at this one yourself."
        rule = rules.get(item.rule_code or "", "")
        asked = f"\n{SETTLE}Does this reason to exclude really apply: {rule.rstrip('.')}?" if rule else ""
        out.append(item.model_copy(update={"decision": ScreeningVerdict.UNCERTAIN, "rule_code": None, "rationale": f"{item.rationale}\n{told}{asked}"}))
    return out


@dataclass
class ScreeningSummary:
    """Summary of a batched screening run (supports checkpointed resumes & partial tracking)."""

    project_id: str
    total_candidates: int = 0
    skipped_already_screened: int = 0
    skipped_human_decided: int = 0
    newly_screened: int = 0
    batches_completed: int = 0
    verdicts: dict[str, int] = field(default_factory=dict)
    unresolved_ids: list[str] = field(default_factory=list)
    unexpected_ids: list[str] = field(default_factory=list)
    duplicate_ids: list[str] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)

    @property
    def is_complete(self) -> bool:
        return not self.unresolved_ids and not self.failures


def _checkpoint_ai_item(
    db: Database,
    project_id: str,
    item: ScreeningResultItem,
    *,
    ai_reviewer_id: str,
    protocol_version_id: str | None,
) -> ScreeningVerdict | None:
    """Atomically append AI proposal event and sync legacy table WITHOUT overwriting human decisions."""
    with db.transaction():
        db.append_screening_event(
            ScreeningEvent(
                project_id=project_id,
                study_id=item.study_id,
                stage=ScreeningStage.ABSTRACT,
                source_type=ScreeningEventSource.AI_PROPOSAL,
                reviewer_id=ai_reviewer_id,
                protocol_version_id=protocol_version_id,
                decision=item.decision,
                rule_code=item.rule_code,
                evidence_quote=item.evidence_quote,
                rationale=item.rationale,
            )
        )
        db.upsert_screening_decision(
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
        events = db.list_screening_events(project_id, stage=ScreeningStage.ABSTRACT, study_id=item.study_id)
        derived = derive_screening_state(events)
        # Never overwrite status if a human decision arrived during the in-flight LLM call
        if derived.has_disagreement:
            db.update_study_status(item.study_id, StudyStatus.UNCERTAIN)
        elif not derived.human_events_by_reviewer and derived.adjudication_event is None:
            db.update_study_status(item.study_id, _status_for_verdict(derived.effective_decision, ScreeningStage.ABSTRACT))
        return derived.effective_decision


def screen_abstracts(
    db: Database,
    project_id: str,
    *,
    backend: ScreeningBackend | None = None,
    settings: Settings | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    rescreen: bool = False,
    limit: int | None = None,
    only: set[str] | None = None,
    cloud_consent_granted: bool = False,
    max_retries: int | None = None,
    backoff_seconds: float | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    progress_callback: Any = None,
    twice: bool = False,
    examples: str = "",
) -> ScreeningSummary:
    """Run batched, checkpointed Title & Abstract screening with full validation & retry.

    - Enforces explicit cloud-LLM consent before invoking cloud providers.
    - Never overwrites human decisions or adjudications.
    - Retries transient failures and ONLY unresolved IDs on partial batches.
    - Leaves unresolved items pending (never converts missing items to exclude).
    - `twice`: what would be excluded is read a second time. `examples`: earlier corrections, see `web/screen_help.py`.
    """
    if not (1 <= batch_size <= 25):
        raise ValueError(f"batch_size must be between 1 and 25 (recommended 10-15); got {batch_size}.")

    cfg = settings or get_settings()
    retries = cfg.llm_max_retries if max_retries is None else max_retries
    backoff = cfg.llm_retry_backoff_seconds if backoff_seconds is None else backoff_seconds

    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")

    studies = db.list_canonical_studies(project_id)
    study_by_id = {s.study_id: s for s in studies}
    existing_decisions = {
        d.study_id: d
        for d in db.list_screening_decisions(project_id, stage=ScreeningStage.ABSTRACT)
    }
    existing_events = db.list_screening_events(project_id, stage=ScreeningStage.ABSTRACT)
    events_by_study: dict[str, list[ScreeningEvent]] = {}
    for ev in existing_events:
        if ev.study_id:
            events_by_study.setdefault(ev.study_id, []).append(ev)

    pending: list[CanonicalStudy] = []
    skipped = 0
    skipped_human = 0
    for study in studies:
        legacy = existing_decisions.get(study.study_id)
        derived = derive_screening_state(events_by_study.get(study.study_id, []))
        has_human = (
            bool(derived.human_events_by_reviewer)
            or derived.adjudication_event is not None
            or (legacy is not None and legacy.human_decision is not None)
        )
        if has_human:
            skipped_human += 1
            continue
        has_ai = derived.ai_event is not None or (legacy is not None and legacy.ai_decision is not None)
        if not rescreen and has_ai:
            skipped += 1
            continue
        pending.append(study)
    pending = [s for s in pending if only is None or s.study_id in only][:limit]

    summary = ScreeningSummary(
        project_id=project_id,
        total_candidates=len(studies),
        skipped_already_screened=skipped,
        skipped_human_decided=skipped_human,
    )
    if not pending:
        return summary

    # Consent check before instantiating/calling any cloud provider
    owns_backend = backend is None
    if backend is not None and getattr(backend, "is_cloud", False):
        cfg.require_cloud_llm_consent("cloud", consent_granted=cloud_consent_granted)

    llm: ScreeningBackend | None = backend
    try:
        ai_reviewer = _get_or_create_ai_reviewer(db, project_id)
        pv = db.get_latest_protocol_version(project_id)
        pv_id = pv.protocol_version_id if pv else None
        inc_codes, exc_codes = _active_rule_codes(project)
        rules = {c.code: c.description for c in project.criteria.exclusion}
        levels = judge.levels(db, project)

        if llm is None:
            llm = build_screening_backend(cfg, cloud_consent_granted=cloud_consent_granted)

        if isinstance(llm, OllamaBackend):
            batch_size = min(batch_size, LOCAL_BATCH_SIZE)
        total_batches = (len(pending) + batch_size - 1) // batch_size
        provider = "ollama" if isinstance(llm, OllamaBackend) else "gemini" if isinstance(llm, GeminiBackend) else "custom"
        made_by = {
            "provider": provider, "model": str(getattr(llm, "model", "unknown")), "model_version": llm.model_version() if isinstance(llm, OllamaBackend) else None,
            "app": prompts.app_version(), "prompts": prompts.prompts_used("screening", *(["second_reading"] if twice else [])),
        }
        for batch_idx in range(total_batches):
            batch = pending[batch_idx * batch_size : (batch_idx + 1) * batch_size]
            remaining_ids = [s.study_id for s in batch]
            # The AI writes the ID of each paper again, and all 32 characters only cost time
            names = _short_names([s.study_id for s in batch])
            attempt = 0
            batch_ok = False
            wrong = ""

            while remaining_ids:
                sub_batch = [study_by_id[sid] for sid in remaining_ids]
                expected_ids = set(remaining_ids)
                prompt = build_screening_prompt(project, sub_batch, examples, levels) + wrong
                for name, sid in names.items():
                    prompt = prompt.replace(f"### STUDY_ID: {sid}\n", f"### STUDY_ID: {name}\n")
                raw_json = _call_with_retries(
                    llm,
                    prompt,
                    ScreeningBatchPayload,
                    max_retries=retries,
                    backoff_seconds=backoff,
                    sleep_fn=sleep_fn,
                )
                val = validate_batch_response(
                    raw_json,
                    expected_ids,
                    valid_inclusion_codes=inc_codes or None,
                    valid_exclusion_codes=exc_codes or None,
                    names=names,
                )

                # After one more try, a judgement without a listed reason goes to the reviewer and is not lost
                rescued = val.without_rule if attempt >= min(1, retries) else {}
                val.invalid_items = [e for e in val.invalid_items if e.get("study_id") not in rescued]

                # Checkpoint all valid items atomically
                settled = [
                    settle_proposal(item, study_by_id[sid], unlisted=sid in rescued, rule=rules.get(item.rule_code or "", ""), outcome=project.pico.outcome, levels=levels)
                    for sid, item in (val.valid_items | rescued).items()
                ]
                out = [i for i in settled if i.decision == ScreeningVerdict.EXCLUDE]
                if twice and out:
                    checked = read_again(llm, project, [(i, study_by_id[i.study_id]) for i in out], max_retries=retries, backoff_seconds=backoff, sleep_fn=sleep_fn)
                    settled = [next((c for c in checked if c.study_id == i.study_id), i) for i in settled]
                for item in settled:
                    effective = _checkpoint_ai_item(
                        db, project_id, item, ai_reviewer_id=ai_reviewer.reviewer_id, protocol_version_id=pv_id
                    )
                    summary.newly_screened += 1
                    if effective is not None:
                        summary.verdicts[effective.value] = summary.verdicts.get(effective.value, 0) + 1

                if done := [*val.valid_items, *rescued]:
                    db.append_audit_event(project_id=project_id, entity_type="ai_run", entity_id=done[0], action="screening", payload=made_by | {"studies": done})

                for uid in val.unexpected_ids:
                    if uid not in summary.unexpected_ids:
                        summary.unexpected_ids.append(uid)
                for did in val.duplicate_ids:
                    if did not in summary.duplicate_ids:
                        summary.duplicate_ids.append(did)

                if val.is_complete:
                    remaining_ids = []
                    batch_ok = True
                    break

                unresolved = val.unresolved_ids
                if not unresolved or attempt >= retries:
                    for sid in unresolved:
                        if sid not in summary.unresolved_ids:
                            summary.unresolved_ids.append(sid)
                    failure_record = {
                        "batch_index": batch_idx,
                        "unresolved_ids": unresolved,
                        "parse_error": val.parse_error,
                        "invalid_items": val.invalid_items,
                        "duplicate_ids": val.duplicate_ids,
                    }
                    summary.failures.append(failure_record)
                    db.append_audit_event(
                        project_id=project_id,
                        actor_reviewer_id=ai_reviewer.reviewer_id,
                        entity_type="screening_batch",
                        entity_id=f"batch_{batch_idx}",
                        action="incomplete",
                        payload=failure_record,
                    )
                    remaining_ids = []
                    break

                # Retry ONLY the unresolved IDs
                remaining_ids = unresolved
                errors = sorted({str(e["error"]) for e in val.invalid_items})
                wrong = "\nYour last answer was not accepted: " + "; ".join(errors) + "\n" if errors else ""
                attempt += 1

            if batch_ok:
                summary.batches_completed += 1
            if progress_callback is not None:
                progress_callback(batch_idx + 1, total_batches, summary.newly_screened)
    finally:
        if owns_backend and llm is not None:
            close_fn = getattr(llm, "close", None)
            if callable(close_fn):
                close_fn()

    return summary
