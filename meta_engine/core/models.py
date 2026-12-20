"""Pydantic v2 domain models for meta_engine."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, computed_field


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    """Generate a compact UUID4 hex identifier."""
    return uuid4().hex


class SourceDB(str, Enum):
    """Supported bibliographic databases."""

    PUBMED = "pubmed"
    OPENALEX = "openalex"
    SCOPUS = "scopus"
    WOS = "wos"
    EMBASE = "embase"


class SearchMethod(str, Enum):
    """How records were acquired into a search run."""

    API = "api"
    RIS = "ris"
    NBIB = "nbib"
    CSV = "csv"
    XLSX = "xlsx"


class StudyStatus(str, Enum):
    """Lifecycle status of a canonical study."""

    PENDING_SCREEN = "pending_screen"
    EXCLUDED_ABSTRACT = "excluded_abstract"
    NEEDS_FULLTEXT = "needs_fulltext"
    EXCLUDED_FULLTEXT = "excluded_fulltext"
    INCLUDED = "included"
    UNCERTAIN = "uncertain"


class ScreeningStage(str, Enum):
    """Screening phase identifier."""

    ABSTRACT = "abstract"
    FULLTEXT = "fulltext"


class ScreeningVerdict(str, Enum):
    """Three-state high-recall screening verdict."""

    INCLUDE = "include"
    EXCLUDE = "exclude"
    UNCERTAIN = "uncertain"


class FieldDataType(str, Enum):
    """Supported data types for dynamic extraction schemas."""

    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    CATEGORICAL = "categorical"
    LIST = "list"


class PICO(BaseModel):
    """Structured PICO protocol definition."""

    model_config = ConfigDict(extra="ignore")

    population: str = ""
    intervention: str = ""
    comparison: str = ""
    outcome: str = ""
    study_design: str = ""
    start_year: int | None = None
    end_year: int | None = None


class Criterion(BaseModel):
    """Explicit inclusion or exclusion criterion with a stable rule code."""

    model_config = ConfigDict(extra="ignore")

    code: str = Field(..., min_length=1, description="Short rule code, e.g. I1, E1")
    kind: Literal["include", "exclude"]
    description: str = Field(..., min_length=1)


class Criteria(BaseModel):
    """Protocol inclusion and exclusion rule sets."""

    model_config = ConfigDict(extra="ignore")

    inclusion: list[Criterion] = Field(default_factory=list)
    exclusion: list[Criterion] = Field(default_factory=list)


class Project(BaseModel):
    """Systematic review / meta-analysis project protocol."""

    model_config = ConfigDict(extra="ignore")

    project_id: str = Field(default_factory=new_id)
    title: str = Field(..., min_length=1)
    research_question: str = ""
    pico: PICO = Field(default_factory=PICO)
    criteria: Criteria = Field(default_factory=Criteria)
    created_at: str = Field(default_factory=utc_now_iso)


class SearchRun(BaseModel):
    """Provenance record for an API fetch or file import."""

    model_config = ConfigDict(extra="ignore")

    run_id: str = Field(default_factory=new_id)
    project_id: str
    source_db: SourceDB
    method: SearchMethod
    query_string: str | None = None
    source_filename: str | None = None
    raw_hit_count: int = Field(default=0, ge=0)
    executed_at: str = Field(default_factory=utc_now_iso)


class RawRecord(BaseModel):
    """Unmerged bibliographic record as retrieved from a source database or file."""

    model_config = ConfigDict(extra="ignore")

    raw_id: str = Field(default_factory=new_id)
    run_id: str
    project_id: str
    source_db: SourceDB
    external_id: str | None = None
    doi: str | None = None
    pmid: str | None = None
    title: str = ""
    abstract: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    journal: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class CanonicalStudy(BaseModel):
    """Deduplicated study tracked across screening, full-text review, and extraction."""

    model_config = ConfigDict(extra="ignore")

    study_id: str = Field(default_factory=new_id)
    project_id: str
    doi: str | None = None
    pmid: str | None = None
    openalex_id: str | None = None
    title: str = ""
    abstract: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    journal: str | None = None
    sources: list[str] = Field(default_factory=list)
    pdf_path: str | None = None
    status: StudyStatus = StudyStatus.PENDING_SCREEN


class DedupLogEntry(BaseModel):
    """Audit log entry linking a raw record to its canonical study."""

    model_config = ConfigDict(extra="ignore")

    id: int | None = None
    project_id: str
    raw_id: str
    canonical_study_id: str
    match_method: str
    similarity_score: float = Field(default=1.0, ge=0.0, le=100.0)


class ScreeningDecision(BaseModel):
    """Human-in-the-loop screening decision with AI proposal and human override."""

    model_config = ConfigDict(extra="ignore")

    decision_id: str = Field(default_factory=new_id)
    study_id: str
    project_id: str
    stage: ScreeningStage = ScreeningStage.ABSTRACT
    ai_decision: ScreeningVerdict | None = None
    ai_rule_code: str | None = None
    ai_evidence_quote: str | None = None
    ai_rationale: str | None = None
    human_decision: ScreeningVerdict | None = None
    human_rule_code: str | None = None
    human_notes: str | None = None
    decided_at: str = Field(default_factory=utc_now_iso)

    @computed_field
    @property
    def effective_decision(self) -> ScreeningVerdict | None:
        """Human overrides always take precedence over AI proposals."""
        return self.human_decision if self.human_decision is not None else self.ai_decision

    @computed_field
    @property
    def effective_rule_code(self) -> str | None:
        """Return the active rule code matching effective_decision."""
        if self.human_decision is not None:
            return self.human_rule_code
        return self.ai_rule_code


class ExtractionField(BaseModel):
    """User-defined column in the project's data extraction schema."""

    model_config = ConfigDict(extra="ignore")

    field_id: str = Field(default_factory=new_id)
    project_id: str
    name: str = Field(..., min_length=1)
    data_type: FieldDataType = FieldDataType.STRING
    description: str = ""
    unit: str | None = None
    allowed_values: list[str] | None = None


class ExtractedValue(BaseModel):
    """Quote-grounded extracted value for a single (study, field) cell."""

    model_config = ConfigDict(extra="ignore")

    value_id: str = Field(default_factory=new_id)
    study_id: str
    field_id: str
    raw_value: str | None = None
    source_quote: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    verified_by_human: bool = False
