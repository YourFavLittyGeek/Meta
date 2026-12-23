"""DALIL-owned canonical scientific document representation (Pydantic v2).

Markdown is strictly an export/display format — never the canonical representation.
Separates parse status, structural completeness, publication type, extraction completeness,
anchor resolution state, and human verification status.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid4().hex


class DocumentFormat(str, Enum):
    JATS_XML = "jats_xml"
    HTML = "html"
    PDF = "pdf"
    SCANNED_PDF = "scanned_pdf"
    SUPPLEMENT = "supplement"
    UNKNOWN = "unknown"


class ParseStatus(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class StructuralCompleteness(str, Enum):
    FULL_TEXT = "full_text"
    ABSTRACT_ONLY = "abstract_only"
    NOTICE = "notice"
    MINIMAL = "minimal"
    EMPTY = "empty"
    UNKNOWN = "unknown"


class PublicationType(str, Enum):
    RESEARCH_ARTICLE = "research_article"
    REVIEW = "review"
    STUDY_PROTOCOL = "study_protocol"
    CORRECTION = "correction"
    ERRATUM = "erratum"
    RETRACTION = "retraction"
    COMMENT_OR_LETTER = "comment_or_letter"
    EDITORIAL = "editorial"
    ABSTRACT = "abstract"
    OTHER_OR_UNKNOWN = "other_or_unknown"


class ExtractionCompleteness(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    NOT_APPLICABLE = "not_applicable"
    FAILED = "failed"


class HumanVerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    DISPUTED = "disputed"


class DocumentStatus(str, Enum):
    """User-facing document lifecycle status (never invents percentages or confidence)."""

    INGESTED = "ingested"
    STRUCTURALLY_PARSED = "structurally_parsed"
    PARTIALLY_EXTRACTED = "partially_extracted"
    EXTRACTION_COMPLETE = "extraction_complete"
    REQUIRES_HUMAN_VERIFICATION = "requires_human_verification"
    VERIFICATION_FAILED = "verification_failed"


class IngestionLifecycleState(str, Enum):
    """Explicit recoverable lifecycle state for an ingestion run."""

    REGISTERED = "registered"
    PROCESSING = "processing"
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"


class AnchorKind(str, Enum):
    XML_XPATH = "xml_xpath"
    HTML_DOM = "html_dom"
    PDF_PAGE = "pdf_page"
    TABLE_CELL = "table_cell"
    FIGURE = "figure"
    EQUATION = "equation"
    REFERENCE = "reference"
    SUPPLEMENT_REF = "supplement_ref"


class AnchorResolutionState(str, Enum):
    """Explicit anchor resolution outcomes — hash match alone is NEVER 'verified'."""

    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    AMBIGUOUS = "ambiguous"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"


class EvidenceAnchor(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    source_sha256: str
    source_document_id: str | None = None
    source_version: str = ""
    parser_name: str = ""
    parser_version: str = ""
    extraction_run_id: str | None = None
    anchor_kind: AnchorKind
    xpath: str | None = None
    element_id: str | None = None
    dom_path: str | None = None
    byte_start: int | None = Field(default=None, ge=0)
    byte_end: int | None = Field(default=None, ge=0)
    page_number: int | None = Field(default=None, ge=1)
    bbox: tuple[float, float, float, float] | None = None
    table_id: str | None = None
    table_row: int | None = Field(default=None, ge=1)
    table_col: int | None = Field(default=None, ge=1)
    source_text: str | None = None


class AnchorVerificationResult(BaseModel):
    state: AnchorResolutionState
    reason: str
    anchor: EvidenceAnchor
    resolved_text: str | None = None
    match_count: int = 0


class SourceDocument(BaseModel):
    model_config = ConfigDict(extra="ignore")

    source_document_id: str = Field(default_factory=new_id)
    project_id: str
    report_id: str | None = None
    parent_source_id: str | None = None
    format: DocumentFormat
    mime_type: str = ""
    acquisition_method: str = "upload"
    source_url: str | None = None
    licence: str | None = None
    licence_version: str | None = None
    source_version: str = ""
    document_version: int = Field(default=1, ge=1)
    relative_path: str
    sha256: str
    byte_size: int = Field(ge=0)
    acquired_at: str = Field(default_factory=utc_now_iso)


class Contributor(BaseModel):
    name: str
    role: str  # author | editor | translator | corporate_author | collaborator | other | unclassified
    surname: str = ""
    given_names: str = ""
    is_corporate: bool = False
    raw_contrib_type: str | None = None
    parent_group_type: str | None = None
    classification_basis: str = ""
    affiliations: list[str] = Field(default_factory=list)
    orcid: str | None = None
    anchor: EvidenceAnchor | None = None


class TableCell(BaseModel):
    cell_id: str = Field(default_factory=new_id)
    text: str
    row: int = Field(ge=1)
    col: int = Field(ge=1)
    grid_col_start: int = Field(default=1, ge=1)
    grid_col_end: int = Field(default=1, ge=1)
    rowspan: int = Field(default=1, ge=1)
    colspan: int = Field(default=1, ge=1)
    is_header: bool = False
    anchor: EvidenceAnchor | None = None


class TableBlock(BaseModel):
    table_id: str
    label: str = ""
    caption: str = ""
    cells: list[TableCell] = Field(default_factory=list)
    footnotes: list[str] = Field(default_factory=list)
    row_count: int = 0
    col_count: int = 0
    has_merged_cells: bool = False
    anchor: EvidenceAnchor | None = None


class FigureBlock(BaseModel):
    figure_id: str
    label: str = ""
    caption: str = ""
    asset_ref: str = ""
    anchor: EvidenceAnchor | None = None


class EquationBlock(BaseModel):
    equation_id: str
    latex_or_text: str
    mathml_raw: str = ""
    is_display: bool = True
    anchor: EvidenceAnchor | None = None


class SectionBlock(BaseModel):
    block_type: str  # paragraph | list | boxed_text | quote | definition_list | statement | ... | table_ref (PDF)
    text: str = ""
    items: list[str] = Field(default_factory=list)
    ref_id: str | None = None
    anchor: EvidenceAnchor | None = None


class SectionNode(BaseModel):
    section_id: str
    title: str
    level: int = Field(ge=1)
    kind: str = ""  # e.g. ack, app, notes, or the abstract type; empty for an ordinary section
    blocks: list[SectionBlock] = Field(default_factory=list)
    subsections: list[SectionNode] = Field(default_factory=list)
    anchor: EvidenceAnchor | None = None


class SupplementLink(BaseModel):
    supplement_id: str
    label: str = ""
    href: str = ""
    caption: str = ""
    mime_type: str = ""
    linked_source_document_id: str | None = None
    anchor: EvidenceAnchor | None = None


class RetainedUnknownElement(BaseModel):
    tag: str
    xpath: str | None = None
    attrs: dict[str, str] = Field(default_factory=dict)
    text: str = ""
    raw_fragment: str = ""


class DocumentRelationship(BaseModel):
    relation_type: str  # correction_of | erratum_for | retraction_of | supplement_of | protocol_for
    target_id: str = ""
    id_type: str = ""
    label: str = ""


class CanonicalDocument(BaseModel):
    """DALIL-owned canonical scientific document (schema v1.1)."""

    model_config = ConfigDict(extra="ignore")

    schema_version: str = "1.1"
    canonical_id: str = Field(default_factory=new_id)
    source_document_id: str | None = None
    extraction_run_id: str | None = None
    source_format: DocumentFormat
    source_sha256: str
    byte_size: int = Field(ge=0)
    source_version: str = ""
    parser_name: str
    parser_version: str
    parser_config: dict[str, Any] = Field(default_factory=dict)
    extracted_at_utc: str = Field(default_factory=utc_now_iso)

    parse_status: ParseStatus = ParseStatus.SUCCESS
    structural_completeness: StructuralCompleteness = StructuralCompleteness.UNKNOWN
    publication_type: PublicationType = PublicationType.OTHER_OR_UNKNOWN
    raw_article_type: str = ""
    classification_evidence: str = ""
    extraction_completeness: ExtractionCompleteness = ExtractionCompleteness.PARTIAL
    human_verification_status: HumanVerificationStatus = HumanVerificationStatus.UNVERIFIED
    document_status: DocumentStatus = DocumentStatus.STRUCTURALLY_PARSED

    title: str = ""
    title_anchor: EvidenceAnchor | None = None
    doi: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    journal: str | None = None
    pub_year: str | None = None
    licence: str | None = None
    licence_version: str | None = None

    authors: list[Contributor] = Field(default_factory=list)
    editors: list[Contributor] = Field(default_factory=list)
    other_contributors: list[Contributor] = Field(default_factory=list)
    unclassified_contributors: list[Contributor] = Field(default_factory=list)
    affiliations: dict[str, str] = Field(default_factory=dict)

    abstract_sections: list[SectionNode] = Field(default_factory=list)
    sections: list[SectionNode] = Field(default_factory=list)
    back_sections: list[SectionNode] = Field(default_factory=list)  # acknowledgements, declarations, appendices
    tables: list[TableBlock] = Field(default_factory=list)
    figures: list[FigureBlock] = Field(default_factory=list)
    equations: list[EquationBlock] = Field(default_factory=list)
    footnotes: list[dict[str, Any]] = Field(default_factory=list)
    references: list[dict[str, Any]] = Field(default_factory=list)
    funding_statements: list[str] = Field(default_factory=list)
    coi_statements: list[str] = Field(default_factory=list)
    ethics_statements: list[str] = Field(default_factory=list)
    supplements: list[SupplementLink] = Field(default_factory=list)
    relationships: list[DocumentRelationship] = Field(default_factory=list)
    unknown_elements: list[RetainedUnknownElement] = Field(default_factory=list)
    ocr_status: str | None = None
    ocr_needed_pages: list[int] = Field(default_factory=list)
    # Searched for but not recognized. Never evidence that the publication lacks the item.
    not_located: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)

    def to_markdown_view(self) -> str:
        """Derived display/LLM-context Markdown ONLY — never canonical storage."""
        parts: list[str] = []
        if self.title:
            parts.append(f"# {self.title}")
        for sec in self.abstract_sections:
            parts.append(f"## Abstract: {sec.title}" if sec.title else "## Abstract")
            for b in sec.blocks:
                if b.text:
                    parts.append(b.text)

        def add(sec: SectionNode) -> None:
            if sec.title:
                parts.append(f"{'#' * min(sec.level + 1, 6)} {sec.title}")
            for b in sec.blocks:
                if b.block_type == "list":
                    parts.extend(f"- {item}" for item in b.items)
                elif b.text:
                    parts.append(b.text)
            for sub in sec.subsections:
                add(sub)

        for sec in [*self.sections, *self.back_sections]:
            add(sec)
        for tbl in self.tables:
            parts.append(f"[TABLE {tbl.table_id}] {tbl.label} {tbl.caption}".strip())
        return "\n\n".join(parts)
