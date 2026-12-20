"""Schema-driven, quote-grounded full-text data extraction & full-text screening."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, create_model

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    ExtractedValue,
    ExtractionField,
    Project,
    ScreeningDecision,
    ScreeningStage,
    ScreeningVerdict,
    StudyStatus,
    new_id,
    utc_now_iso,
)
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.pipeline.screener import (
    GeminiBackend,
    OllamaBackend,
    ScreeningBackend,
    apply_human_override,
)


class GroundedFieldValue(BaseModel):
    """Per-cell quote-grounded extraction output returned by the LLM."""

    model_config = ConfigDict(extra="ignore")

    raw_value: str | None = None
    source_quote: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


def _safe_field_key(name: str) -> str:
    """Normalize a user field name into a valid Python/JSON identifier."""
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", name.strip()).strip("_").lower()
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"field_{cleaned}"
    return cleaned


def compile_extraction_model(fields: list[ExtractionField]) -> tuple[type[BaseModel], dict[str, ExtractionField]]:
    """Dynamically compile user-defined ExtractionField rows into a runtime Pydantic model.

    Returns (dynamic_model_class, mapping_from_model_key_to_ExtractionField).
    """
    if not fields:
        raise ValueError("Cannot compile extraction model without at least one ExtractionField.")

    field_defs: dict[str, Any] = {}
    key_map: dict[str, ExtractionField] = {}
    used_keys: set[str] = set()

    for f in fields:
        base_key = _safe_field_key(f.name)
        key = base_key
        counter = 2
        while key in used_keys:
            key = f"{base_key}_{counter}"
            counter += 1
        used_keys.add(key)

        desc_parts = [f.description or f.name, f"type={f.data_type.value}"]
        if f.unit:
            desc_parts.append(f"unit={f.unit}")
        if f.allowed_values:
            desc_parts.append(f"allowed={f.allowed_values}")

        field_defs[key] = (
            GroundedFieldValue,
            Field(default_factory=GroundedFieldValue, description=" | ".join(desc_parts)),
        )
        key_map[key] = f

    model_cls = create_model("DynamicExtractionResult", **field_defs)
    return model_cls, key_map


def build_extraction_backend(settings: Settings | None = None) -> ScreeningBackend:
    """Instantiate the extraction LLM backend (defaults to `gemini-4-hydrogen`)."""
    cfg = settings or get_settings()
    if cfg.llm_provider == "ollama":
        return OllamaBackend(cfg, model=cfg.ollama_extraction_model)
    return GeminiBackend(cfg, model=cfg.gemini_extraction_model)


def build_extraction_prompt(
    project: Project,
    parsed_doc: ParsedDocument,
    fields: list[ExtractionField],
    key_map: dict[str, ExtractionField],
) -> str:
    """Build a quote-grounded extraction prompt referencing explicit `[[PAGE N]]` markers."""
    schema_lines = []
    for key, f in key_map.items():
        extras = [f"type={f.data_type.value}"]
        if f.unit:
            extras.append(f"unit={f.unit}")
        if f.allowed_values:
            extras.append(f"allowed_values={f.allowed_values}")
        schema_lines.append(f"- `{key}` ({f.name}): {f.description or '—'} [{', '.join(extras)}]")

    return (
        "You are an expert systematic-review data extractor.\n"
        f"Review Title: {project.title}\n\n"
        "Extract the requested fields strictly from the parsed full-text document below.\n"
        "RULES:\n"
        "1. Every extracted cell MUST include `raw_value`, a verbatim `source_quote`, "
        "exact `page_number` matching the `[[PAGE N]]` marker, and `confidence` (0.0 to 1.0).\n"
        "2. Do NOT fabricate values. If a field is not reported in the document, set `raw_value` to null "
        "and explain briefly in `source_quote` or leave null.\n"
        "3. Return ONLY valid JSON matching the requested schema.\n\n"
        "EXTRACTION SCHEMA:\n"
        + "\n".join(schema_lines)
        + "\n\nFULL-TEXT DOCUMENT:\n"
        + parsed_doc.full_markdown()
    )


def _strip_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def extract_study_data(
    db: Database,
    project_id: str,
    study_id: str,
    parsed_doc: ParsedDocument,
    *,
    backend: ScreeningBackend | None = None,
    settings: Settings | None = None,
) -> list[ExtractedValue]:
    """Run schema-driven quote-grounded extraction on a parsed PDF and persist to SQLite."""
    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")

    fields = db.list_extraction_fields(project_id)
    model_cls, key_map = compile_extraction_model(fields)
    llm = backend or build_extraction_backend(settings)

    prompt = build_extraction_prompt(project, parsed_doc, fields, key_map)
    raw_json = llm.generate_json(prompt, model_cls)
    parsed = model_cls.model_validate(json.loads(_strip_fences(raw_json)))

    saved_values: list[ExtractedValue] = []
    for key, field_def in key_map.items():
        cell: GroundedFieldValue = getattr(parsed, key)
        val = ExtractedValue(
            value_id=new_id(),
            study_id=study_id,
            field_id=field_def.field_id,
            raw_value=cell.raw_value,
            source_quote=cell.source_quote,
            page_number=cell.page_number,
            confidence=cell.confidence,
            verified_by_human=False,
        )
        db.upsert_extracted_value(val)
        saved_values.append(val)

    return saved_values


def verify_extracted_value(
    db: Database,
    study_id: str,
    field_id: str,
    *,
    raw_value: str | None = None,
    source_quote: str | None = None,
    page_number: int | None = None,
    confidence: float | None = None,
    verified_by_human: bool = True,
) -> ExtractedValue:
    """Update and mark an extracted cell as verified by a human reviewer."""
    existing = {v.field_id: v for v in db.list_extracted_values(study_id)}.get(field_id)
    updated = ExtractedValue(
        value_id=existing.value_id if existing else new_id(),
        study_id=study_id,
        field_id=field_id,
        raw_value=raw_value if raw_value is not None else (existing.raw_value if existing else None),
        source_quote=source_quote if source_quote is not None else (existing.source_quote if existing else None),
        page_number=page_number if page_number is not None else (existing.page_number if existing else None),
        confidence=confidence if confidence is not None else (existing.confidence if existing else None),
        verified_by_human=verified_by_human,
    )
    return db.upsert_extracted_value(updated)


def record_fulltext_decision(
    db: Database,
    study_id: str,
    project_id: str,
    decision: ScreeningVerdict,
    *,
    rule_code: str | None = None,
    notes: str | None = None,
) -> ScreeningDecision:
    """Record a full-text screening decision (stage='fulltext').

    PRISMA 2020 requires an explicit exclusion reason (`rule_code`) for every
    study excluded at full-text review.
    """
    if decision == ScreeningVerdict.EXCLUDE and not (rule_code and rule_code.strip()):
        raise ValueError(
            "PRISMA 2020 requires a mandatory exclusion reason (`rule_code`) "
            "for full-text exclusions."
        )
    return apply_human_override(
        db=db,
        study_id=study_id,
        project_id=project_id,
        stage=ScreeningStage.FULLTEXT,
        human_decision=decision,
        human_rule_code=rule_code.strip() if rule_code else None,
        human_notes=notes,
    )
