"""Pydantic v2 domain models for meta_engine."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from meta_engine.core.frameworks import FRAMEWORKS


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
    EUROPEPMC = "europepmc"
    LIBRARY = "library"  # a Zotero, EndNote or Mendeley library, which mixes databases
    CTGOV = "clinicaltrials"
    ICTRP = "ictrp"  # the WHO portal over most national registers. It has no free API, so its results come as a file
    # Searched on their own sites, so their results come as a file. Cochrane asks for CENTRAL; nursing, psychology and Latin American reviews for the others
    CENTRAL = "central"
    CINAHL = "cinahl"
    PSYCINFO = "psycinfo"
    LILACS = "lilacs"
    SCHOLAR = "scholar"
    # Off until they are turned on. The names differ from the settings for full texts, which have their own switches
    SEMANTIC = "semantic"
    ARXIV = "arxiv"
    CROSSREF = "crossref_search"
    DATACITE = "datacite"


# Registers of trials. PRISMA counts them apart from databases
REGISTERS = (SourceDB.CTGOV, SourceDB.ICTRP)
DATABASES = tuple(s for s in SourceDB if s != SourceDB.LIBRARY and s not in REGISTERS)
SOURCE_NAMES: dict[str, str] = {  # a SourceDB is also its text
    SourceDB.PUBMED: "PubMed", SourceDB.OPENALEX: "OpenAlex", SourceDB.SCOPUS: "Scopus", SourceDB.WOS: "Web of Science", SourceDB.EMBASE: "Embase",
    SourceDB.EUROPEPMC: "Europe PMC", SourceDB.LIBRARY: "Reference library", SourceDB.CTGOV: "ClinicalTrials.gov", SourceDB.ICTRP: "WHO ICTRP",
    SourceDB.CENTRAL: "Cochrane CENTRAL", SourceDB.CINAHL: "CINAHL", SourceDB.PSYCINFO: "APA PsycInfo", SourceDB.LILACS: "LILACS", SourceDB.SCHOLAR: "Google Scholar",
    SourceDB.SEMANTIC: "Semantic Scholar", SourceDB.ARXIV: "arXiv", SourceDB.CROSSREF: "Crossref", SourceDB.DATACITE: "DataCite",
}


class SearchMethod(str, Enum):
    """How records were acquired into a search run."""

    API = "api"
    RIS = "ris"
    NBIB = "nbib"
    CSV = "csv"
    XLSX = "xlsx"
    BIB = "bib"
    ENDNOTE = "endnote"
    CITATIONS = "citations"  # one paper that many of the others cite
    COPY = "copy"  # copied from another library in Murph


class StudyStatus(str, Enum):
    """Lifecycle status of a canonical study."""

    PENDING_SCREEN = "pending_screen"
    EXCLUDED_ABSTRACT = "excluded_abstract"
    NEEDS_FULLTEXT = "needs_fulltext"
    EXCLUDED_FULLTEXT = "excluded_fulltext"
    INCLUDED = "included"
    UNCERTAIN = "uncertain"
    MERGED_DUPLICATE = "merged_duplicate"  # kept for reversal; hidden from normal listings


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


class SearchRunStatus(str, Enum):
    """Execution completion state of a search run."""

    UNKNOWN = "unknown"  # Legacy v0 records whose completion state was never recorded
    RUNNING = "running"
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"


class RetrievalStatus(str, Enum):
    """Full-text retrieval status of a report."""

    NOT_SOUGHT = "not_sought"
    SOUGHT = "sought"
    RETRIEVED = "retrieved"
    NOT_RETRIEVED = "not_retrieved"


class ReviewerRole(str, Enum):
    """Role assigned to a reviewer identity."""

    REVIEWER_A = "reviewer_a"
    REVIEWER_B = "reviewer_b"
    ADJUDICATOR = "adjudicator"
    EXTRACTOR = "extractor"
    AI_ASSISTANT = "ai_assistant"
    ADMIN = "admin"


class ScreeningEventSource(str, Enum):
    """Origin of an immutable screening event."""

    AI_PROPOSAL = "ai_proposal"
    HUMAN_DECISION = "human_decision"
    ADJUDICATION = "adjudication"


class ReportStudyRelationship(str, Enum):
    """Scientific relationship between a publication report and a study."""

    PRIMARY = "primary"
    SECONDARY = "secondary"
    ERRATUM = "erratum"
    PROTOCOL = "protocol"
    SUPPLEMENT = "supplement"
    SUB_ANALYSIS = "sub_analysis"


class PICO(BaseModel):
    """Structured review question in one of the frameworks of `frameworks.py`, such as PICO, PICOT or CoCoPop."""

    model_config = ConfigDict(extra="ignore")

    framework: str = "pico"
    condition: str = ""
    context: str = ""
    population: str = ""
    intervention: str = ""
    comparison: str = ""
    outcome: str = ""
    time: str = ""
    study_design: str = ""
    research_type: str = ""
    start_year: int | None = None
    end_year: int | None = None

    @field_validator("framework")
    @classmethod
    def _known_framework(cls, value: str) -> str:
        if value not in FRAMEWORKS:
            raise ValueError(f"Unknown framework: {value}")
        return value

    @property
    def framework_name(self) -> str:
        return str(FRAMEWORKS[self.framework]["name"])

    @property
    def one_group(self) -> bool:
        """The question is about one group, not a comparison."""
        return bool(FRAMEWORKS[self.framework]["single"])

    def elements(self) -> list[tuple[str, str]]:
        """Labelled question elements for the chosen framework, in reading order."""
        return [(e["label"], getattr(self, e["field"])) for e in FRAMEWORKS[self.framework]["elements"]]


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
    # Phase 1 expanded provenance fields (nullable/unknown for legacy v0 rows)
    status: SearchRunStatus = SearchRunStatus.UNKNOWN
    retrieved_count: int | None = Field(default=None, ge=0)
    imported_count: int | None = Field(default=None, ge=0)
    pagination_state: dict[str, Any] | None = None
    error_details: str | None = None
    is_partial: bool | None = None
    protocol_version_id: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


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
    """Quote-grounded extracted value for a single (study, field) cell (legacy v0 model)."""

    model_config = ConfigDict(extra="ignore")

    value_id: str = Field(default_factory=new_id)
    study_id: str
    field_id: str
    raw_value: str | None = None
    source_quote: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    verified_by_human: bool = False


# ------------------------------------------------------------------------------
# Phase 1: Separated Research Entities, Protocol Versioning & Audit Provenance
# ------------------------------------------------------------------------------


class Reviewer(BaseModel):
    """Identity record for a human reviewer, adjudicator, extractor, or AI assistant."""

    model_config = ConfigDict(extra="ignore")

    reviewer_id: str = Field(default_factory=new_id)
    project_id: str
    display_name: str = Field(..., min_length=1)
    role: ReviewerRole = ReviewerRole.REVIEWER_A
    email: str | None = None
    is_ai: bool = False
    created_at: str = Field(default_factory=utc_now_iso)


class ProtocolVersion(BaseModel):
    """Immutable snapshot of a project's research protocol and rules."""

    model_config = ConfigDict(extra="ignore")

    protocol_version_id: str = Field(default_factory=new_id)
    project_id: str
    version_number: int = Field(..., ge=1)
    research_question: str = ""
    pico: PICO = Field(default_factory=PICO)
    criteria: Criteria = Field(default_factory=Criteria)
    search_config: dict[str, Any] = Field(default_factory=dict)
    author_reviewer_id: str | None = None
    amendment_note: str = ""
    created_at: str = Field(default_factory=utc_now_iso)


class Study(BaseModel):
    """Underlying research investigation, cohort, or clinical trial."""

    model_config = ConfigDict(extra="ignore")

    study_id: str = Field(default_factory=new_id)
    project_id: str
    label: str = ""
    registration_id: str | None = None
    primary_year: int | None = None
    notes: str = ""
    status: StudyStatus = StudyStatus.PENDING_SCREEN
    created_at: str = Field(default_factory=utc_now_iso)


class Report(BaseModel):
    """Individual publication, article, preprint, or document describing research."""

    model_config = ConfigDict(extra="ignore")

    report_id: str = Field(default_factory=new_id)
    project_id: str
    doi: str | None = None
    pmid: str | None = None
    openalex_id: str | None = None
    title: str = ""
    abstract: str | None = None
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    journal: str | None = None
    report_type: str = "journal_article"
    pdf_path: str | None = None
    retrieval_status: RetrievalStatus = RetrievalStatus.NOT_SOUGHT
    retrieval_reason: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)


class RecordReportLink(BaseModel):
    """Explicit relationship linking a bibliographic raw record to a report."""

    model_config = ConfigDict(extra="ignore")

    link_id: str = Field(default_factory=new_id)
    project_id: str
    raw_id: str
    report_id: str
    match_method: str = "primary"
    similarity_score: float = Field(default=100.0, ge=0.0, le=100.0)
    is_active: bool = True
    created_at: str = Field(default_factory=utc_now_iso)


class ReportStudyLink(BaseModel):
    """Explicit M:N relationship linking a publication report to an underlying study."""

    model_config = ConfigDict(extra="ignore")

    link_id: str = Field(default_factory=new_id)
    project_id: str
    report_id: str
    study_id: str
    relationship: ReportStudyRelationship = ReportStudyRelationship.PRIMARY
    is_active: bool = True
    created_at: str = Field(default_factory=utc_now_iso)


class ScreeningEvent(BaseModel):
    """Append-only screening decision or adjudication event (never overwrites history)."""

    model_config = ConfigDict(extra="ignore")

    event_id: str = Field(default_factory=new_id)
    project_id: str
    report_id: str | None = None
    study_id: str | None = None  # legacy canonical_studies.study_id
    research_study_id: str | None = None  # v1 studies.study_id
    stage: ScreeningStage = ScreeningStage.ABSTRACT
    source_type: ScreeningEventSource
    reviewer_id: str | None = None
    protocol_version_id: str | None = None
    decision: ScreeningVerdict
    rule_code: str | None = None
    evidence_quote: str | None = None
    rationale: str | None = None
    supersedes_event_id: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)


class ExtractionRun(BaseModel):
    """Provenance record for a versioned automated or manual extraction pass."""

    model_config = ConfigDict(extra="ignore")

    extraction_run_id: str = Field(default_factory=new_id)
    project_id: str
    report_id: str | None = None
    research_study_id: str | None = None
    provider: str
    model_name: str
    model_version: str | None = None
    parser_name: str
    parser_version: str | None = None
    protocol_version_id: str | None = None
    status: str = "completed"
    started_at: str = Field(default_factory=utc_now_iso)
    completed_at: str | None = None


class ExtractionValueVersion(BaseModel):
    """Append-only versioned extracted value retaining full provenance and verification."""

    model_config = ConfigDict(extra="ignore")

    version_id: str = Field(default_factory=new_id)
    project_id: str
    extraction_run_id: str | None = None
    research_study_id: str | None = None
    report_id: str | None = None
    field_id: str
    version_number: int = Field(..., ge=1)
    raw_value: str | None = None
    normalized_value: str | None = None
    source_quote: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    is_human_verified: bool = False
    verified_by_reviewer_id: str | None = None
    verified_at: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)


class AuditEvent(BaseModel):
    """Immutable append-only application/database audit event."""

    model_config = ConfigDict(extra="ignore")

    event_id: int | None = None
    project_id: str | None = None
    actor_reviewer_id: str | None = None
    entity_type: str
    entity_id: str
    action: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)

