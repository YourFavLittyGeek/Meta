"""P0.1 DALIL-Native Canonical Document Model (isolated research prototype).

Separates five distinct status concepts:
1. parse_status: success | partial | failed
2. structural_completeness: full_text | abstract_only | notice | minimal | empty | unknown
3. publication_type: research_article | review | study_protocol | correction | erratum |
                     retraction | comment_or_letter | editorial | abstract | other_or_unknown
4. extraction_completeness: complete | partial | not_applicable | failed
5. human_verification_status: unverified | verified | disputed
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class DocumentFormat(str, Enum):
    JATS_XML = "jats_xml"
    HTML = "html"
    PDF = "pdf"
    SCANNED_PDF = "scanned_pdf"
    SUPPLEMENT = "supplement"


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


class AnchorKind(str, Enum):
    XML_XPATH = "xml_xpath"
    HTML_DOM = "html_dom"
    TABLE_CELL = "table_cell"
    FIGURE = "figure"
    EQUATION = "equation"
    REFERENCE = "reference"


@dataclass(frozen=True)
class EvidenceAnchor:
    source_sha256: str
    anchor_kind: AnchorKind
    xpath: str | None = None
    element_id: str | None = None
    dom_path: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    table_id: str | None = None
    table_row: int | None = None
    table_col: int | None = None


@dataclass
class Contributor:
    name: str
    role: str  # author | editor | translator | corporate_author | other | unclassified
    surname: str = ""
    given_names: str = ""
    is_corporate: bool = False
    raw_contrib_type: str | None = None
    parent_group_type: str | None = None
    classification_basis: str = ""
    affiliations: list[str] = field(default_factory=list)
    orcid: str | None = None
    anchor: EvidenceAnchor | None = None


@dataclass
class TableCell:
    text: str
    row: int
    col: int
    grid_col_start: int = 0
    grid_col_end: int = 0
    rowspan: int = 1
    colspan: int = 1
    is_header: bool = False
    anchor: EvidenceAnchor | None = None


@dataclass
class TableBlock:
    table_id: str
    label: str = ""
    caption: str = ""
    cells: list[TableCell] = field(default_factory=list)
    footnotes: list[str] = field(default_factory=list)
    row_count: int = 0
    col_count: int = 0
    has_merged_cells: bool = False
    anchor: EvidenceAnchor | None = None


@dataclass
class FigureBlock:
    figure_id: str
    label: str = ""
    caption: str = ""
    asset_ref: str = ""
    anchor: EvidenceAnchor | None = None


@dataclass
class EquationBlock:
    equation_id: str
    latex_or_text: str
    mathml_raw: str = ""
    is_display: bool = True
    anchor: EvidenceAnchor | None = None


@dataclass
class SectionNode:
    section_id: str
    title: str
    level: int
    paragraphs: list[dict[str, Any]] = field(default_factory=list)
    subsections: list[SectionNode] = field(default_factory=list)
    anchor: EvidenceAnchor | None = None


@dataclass
class SupplementLink:
    supplement_id: str
    label: str
    href: str
    caption: str = ""
    mime_type: str = ""
    anchor: EvidenceAnchor | None = None


@dataclass
class SourceProvenance:
    source_format: DocumentFormat
    source_sha256: str
    byte_size: int
    parser_name: str
    parser_version: str
    parser_config: dict[str, Any] = field(default_factory=dict)
    extracted_at_utc: str = ""
    source_version: str = ""


@dataclass
class CanonicalDocument:
    provenance: SourceProvenance
    parse_status: ParseStatus = ParseStatus.SUCCESS
    structural_completeness: StructuralCompleteness = StructuralCompleteness.UNKNOWN
    publication_type: PublicationType = PublicationType.OTHER_OR_UNKNOWN
    raw_article_type: str = ""
    classification_evidence: str = ""
    extraction_completeness: ExtractionCompleteness = ExtractionCompleteness.PARTIAL
    human_verification_status: HumanVerificationStatus = HumanVerificationStatus.UNVERIFIED
    title: str = ""
    title_anchor: EvidenceAnchor | None = None
    doi: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    journal: str | None = None
    pub_year: str | None = None
    authors: list[Contributor] = field(default_factory=list)
    editors: list[Contributor] = field(default_factory=list)
    other_contributors: list[Contributor] = field(default_factory=list)
    unclassified_contributors: list[Contributor] = field(default_factory=list)
    affiliations: dict[str, str] = field(default_factory=dict)
    abstract_sections: list[SectionNode] = field(default_factory=list)
    sections: list[SectionNode] = field(default_factory=list)
    tables: list[TableBlock] = field(default_factory=list)
    figures: list[FigureBlock] = field(default_factory=list)
    equations: list[EquationBlock] = field(default_factory=list)
    footnotes: list[dict[str, Any]] = field(default_factory=list)
    references: list[dict[str, Any]] = field(default_factory=list)
    funding_statements: list[str] = field(default_factory=list)
    coi_statements: list[str] = field(default_factory=list)
    ethics_statements: list[str] = field(default_factory=list)
    supplements: list[SupplementLink] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
