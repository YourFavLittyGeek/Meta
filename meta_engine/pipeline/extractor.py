"""Schema-driven, quote-grounded, deterministically validated full-text extraction.

Uses Phase 1's versioned `extraction_runs` and append-only `extraction_value_versions`
infrastructure so AI reruns never overwrite, delete, or downgrade human-verified values.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import date
from enum import Enum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    WithJsonSchema,
    create_model,
)

from meta_engine.ai import loader as prompts
from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    ExtractedValue,
    ExtractionField,
    ExtractionRun,
    ExtractionValueVersion,
    FieldDataType,
    Project,
    ScreeningDecision,
    ScreeningStage,
    ScreeningVerdict,
    new_id,
    utc_now_iso,
)
from meta_engine.core.normalize import strip_code_fences
from meta_engine.pipeline.pdf_parser import ParsedDocument
from meta_engine.pipeline.planted import IS_DATA
from meta_engine.pipeline.symbols import find_as_called
from meta_engine.pipeline.screener import (
    PAPER_ENDS,
    GeminiBackend,
    OllamaBackend,
    ScreeningBackend,
    apply_human_override,
)

FIELDS_AT_ONCE = 10  # with the quotes, the answer for many more is cut off

_NOT_REPORTED_TOKENS = {"nr", "n.r.", "not reported", "not stated", "unreported", "unknown"}
# What an AI writes when it found nothing. "None" alone is left out: it can be the answer, as for funding
_SAYS_NOTHING = re.compile(
    r"(?:-|\u2013|\u2014|null|nr \(not reported\)|(?:it (?:is|was) |is |was )?not (?:explicitly |clearly )?(?:mentioned|specified|provided|available|given|described|found|reported|stated|indicated)"
    r"(?: (?:in|by) (?:the|this) (?:paper|text|study|article|document|abstract|authors))?|no (?:data|information)(?: (?:available|provided|reported|given))?)\.?"
)
_NOT_APPLICABLE_TOKENS = {"na", "n/a", "n.a.", "not applicable"}
_TRUE_TOKENS = {"true", "yes", "1", "y"}
_FALSE_TOKENS = {"false", "no", "0", "n"}


class ValueState(str, Enum):
    """Explicit semantic state distinguishing missing data from negative values."""

    PRESENT = "present"
    MISSING = "missing"
    NOT_REPORTED = "not_reported"
    NOT_APPLICABLE = "not_applicable"


class ValidationStatus(str, Enum):
    """Deterministic validation status for an extracted cell."""

    VALID = "valid"
    FLAGGED = "flagged"
    INVALID = "invalid"


def _all_required(schema: dict[str, Any]) -> None:
    # Models skip what is optional, and then a value is lost. An answer without them is still accepted.
    # The confidence is not asked for: nothing depends on it, and the AI would write it for every value.
    schema.get("properties", {}).pop("confidence", None)
    schema["required"] = list(schema.get("properties", {}))


def _as_text(value: Any) -> Any:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value) if isinstance(value, (int, float)) else value


# A number may come as 19 or as "19". An AI that must follow the schema leaves the value empty when only text is allowed
_Plain = Annotated[
    str | None, BeforeValidator(_as_text),
    WithJsonSchema({"anyOf": [{"type": "string"}, {"type": "number"}, {"type": "boolean"}, {"type": "null"}]}),
]


class GroundedFieldValue(BaseModel):
    """Per-cell quote-grounded extraction output returned by the LLM."""

    model_config = ConfigDict(extra="ignore", json_schema_extra=_all_required)

    # In this order, because the AI writes them one after the other: first it finds the evidence, then it takes the number from it
    source_quote: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    raw_value: _Plain = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class CellValidationResult(BaseModel):
    """Deterministic validation report for a single extracted cell."""

    field_id: str
    field_name: str
    value_state: ValueState
    validation_status: ValidationStatus
    raw_value: str | None = None
    normalized_value: str | None = None
    quote_verified: bool = False
    page_verified: bool = False
    value_in_quote: bool | None = None  # only for a number that has a quote
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    conflict_with_verified: bool = False


class ExtractionReportResult(BaseModel):
    """Outcome of a versioned `extract_report_data` execution."""

    extraction_run: ExtractionRun
    versions_created: list[ExtractionValueVersion] = Field(default_factory=list)
    effective_values: dict[str, ExtractionValueVersion] = Field(default_factory=dict)
    validations: dict[str, CellValidationResult] = Field(default_factory=dict)
    preserved_verified_fields: list[str] = Field(default_factory=list)
    conflicting_fields: list[str] = Field(default_factory=list)
    omitted_fields: list[str] = Field(default_factory=list)


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _safe_field_key(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", name.strip()).strip("_").lower()
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"field_{cleaned}"
    return cleaned


def classify_value_state(raw_value: str | None) -> ValueState:
    """Distinguish missing / not-reported / not-applicable from real (including negative/zero/false) values."""
    if raw_value is None:
        return ValueState.MISSING
    cleaned = raw_value.strip()
    if not cleaned:
        return ValueState.MISSING
    low = cleaned.lower()
    if low in _NOT_REPORTED_TOKENS or _SAYS_NOTHING.fullmatch(low):
        return ValueState.NOT_REPORTED
    if low in _NOT_APPLICABLE_TOKENS:
        return ValueState.NOT_APPLICABLE
    return ValueState.PRESENT


def find_exact_quote(page_text: str, selected: str) -> str | None:
    """Return the page's own wording for text copied from a PDF viewer.

    Viewers and the parser differ in spacing, line breaks and ligatures, so these are
    ignored when matching. Every other character has to match.
    """

    def compact(text: str) -> tuple[str, list[int]]:
        chars: list[str] = []
        origin: list[int] = []
        for i, ch in enumerate(text):
            for c in unicodedata.normalize("NFKC", ch):
                if not c.isspace() and c not in "\u00ad\u200b|":  # | is only between the cells of a table
                    chars.append(c)
                    origin.append(i)
        return "".join(chars), origin

    haystack, origin = compact(page_text)
    needle, _ = compact(selected)
    start = haystack.find(needle) if needle else -1
    if start < 0 and needle:  # a PDF viewer copies some signs under their wrong names
        start = find_as_called(haystack, needle)
    return page_text[origin[start] : origin[start + len(needle) - 1] + 1] if start >= 0 else None


def _table_row(quote: str, tables: list[str]) -> str | None:
    """The full row of a table that a shortened quote was taken from, such as "Age | 40.8" from "Age | 41.2 | 40.8".

    The quote has to hold the name of the row and one of its cells, and everything else in it has to be in that table.
    """
    def plain(text: str) -> str:
        return "".join(unicodedata.normalize("NFKC", text).split())

    parts = {plain(p) for p in re.split(r"[|\n]", quote)} - {""}
    found = set()
    for table in tables:
        rows = [(row, [plain(c) for c in row.split("|")]) for row in table.split("\n")]
        if parts <= {c for _, cells in rows for c in cells}:
            found |= {row.strip() for row, cells in rows if cells[0] and cells[0] in parts and any(c and c in parts for c in cells[1:])}
    return found.pop() if len(found) == 1 else None


def _locate_quote(cell: GroundedFieldValue, doc: ParsedDocument) -> GroundedFieldValue:
    """Use the paper's own wording when the quote differs only in spacing, and the page the quote is really on.

    The value is never touched. A quote that is not in the paper stays as it is and fails validation.
    """
    quote = (cell.source_quote or "").strip()
    if sum(ch.isalnum() for ch in quote) < 3:
        return cell
    exact = find_exact_quote(doc.page_text(cell.page_number) or "", quote) if cell.page_number else None
    if exact is not None:
        return cell.model_copy(update={"source_quote": exact})
    page = next((p for p in doc.pages if p.page_number == cell.page_number), None)
    if page and (row := _table_row(quote, page.tables)):
        return cell.model_copy(update={"source_quote": row})
    if sum(ch.isalnum() for ch in quote) < 20:
        return cell  # too short to say which page it came from
    found = [(p.page_number, text) for p in doc.pages if (text := find_exact_quote(doc.page_text(p.page_number) or "", quote)) is not None]
    return cell.model_copy(update={"page_number": found[0][0], "source_quote": found[0][1]}) if len(found) == 1 else cell


def numbers_in(text: str) -> set[float]:
    """Every number in a text, also with the other sign: a minus is often lost or written as a dash."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.replace("\u00b7", ".").replace("\u2212", "-"))
    found = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}
    found |= {float(f"0{n}") for n in re.findall(r"(?<![\d.])\.\d+", text)}  # p = .03
    return found | {-n for n in found}


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def _numbers_as_words(text: str) -> set[float]:
    """Forty-five patients: 45."""
    found: set[float] = set()
    for m in re.finditer(rf"\b(?:({'|'.join(_TENS)})(?:[- ]({'|'.join(_ONES[1:10])}))?|({'|'.join(_ONES)}))\b", text.lower()):
        found.add(float(_ONES.index(m[3]) if m[3] else 20 + 10 * _TENS.index(m[1]) + (_ONES.index(m[2]) if m[2] else 0)))
    return found


def tidy_number(field: ExtractionField, raw: str | None, quote: str | None = None) -> str | None:
    """The plain number in an answer such as "\u22127.9", "58.3 years", "n = 45" or "1 234". Anything that could mean something else stays as it is.

    So "58.3 \u00b1 9.1", "<0.001" and "about 58" are still a problem for the reviewer, and a percentage never becomes a count.
    """
    if raw is None or field.data_type not in (FieldDataType.INTEGER, FieldDataType.FLOAT):
        return raw
    from meta_engine.pipeline.quote_checks import unit_of

    text = unicodedata.normalize("NFKC", raw).strip()
    text = re.sub(r"^[\u2212\u2013]\s*(?=[\d.])", "-", text).replace("\u00b7", ".")
    text = re.sub(r"^n\s*=\s*", "", text, flags=re.IGNORECASE)
    m = re.fullmatch(r"([+-]?\s?(?:\d{1,3}(?:[ \u2009\u202f]\d{3})+|[\d,]*\.?\d+))\s*(%|[^\W\d_/][^\d]{0,40})?", text)
    if not m:
        return raw
    number, rest = re.sub(r"[ \u2009\u202f]", "", m[1]), (m[2] or "").strip()
    if field.data_type == FieldDataType.INTEGER:
        if rest.startswith("%") or re.match(r"percent|per cent", rest, re.IGNORECASE):
            return raw
        number = re.sub(r"\.0+$", "", number)
    if rest and rest != "%":
        given, own = unit_of(rest), unit_of(field.unit or "")
        if re.search(r"\b(?:to|or|and|versus|vs)\b|[<>\u00b1()]", rest) or len(rest.split()) > 4 or (given and own and given[0] == own[0] and given[1] != own[1]):
            return raw
    if re.fullmatch(r"[+-]?\d+,\d{1,2}", number):  # 7,9 as many countries write it, only when the paper does
        if field.data_type == FieldDataType.INTEGER or number.lstrip("+-") not in (quote or ""):
            return raw
        number = number.replace(",", ".")
    return number


def validate_extracted_cell(
    field_def: ExtractionField,
    *,
    raw_value: str | None,
    source_quote: str | None,
    page_number: int | None,
    parsed_doc: ParsedDocument | None = None,
    required: bool = False,
    min_value: float | None = None,
    max_value: float | None = None,
) -> CellValidationResult:
    """Deterministically validate value type, range, enum, quote grounding, and page number.

    Never invents or silently corrects invalid values.
    """
    state = classify_value_state(raw_value)
    errors: list[str] = []
    warnings: list[str] = []
    normalized: str | None = None
    quote_verified = False
    page_verified = False

    if state != ValueState.PRESENT:
        if state == ValueState.MISSING and required:
            errors.append(f"Required field '{field_def.name}' is missing.")
        status = ValidationStatus.INVALID if errors else ValidationStatus.VALID
        return CellValidationResult(
            field_id=field_def.field_id,
            field_name=field_def.name,
            value_state=state,
            validation_status=status,
            raw_value=raw_value,
            normalized_value=None,
            quote_verified=False,
            page_verified=False,
            errors=errors,
            warnings=warnings,
        )

    assert raw_value is not None
    cleaned = raw_value.strip()
    if field_def.data_type in (FieldDataType.INTEGER, FieldDataType.FLOAT):
        cleaned = re.sub(r"^\u2212(?=[\d.])", "-", cleaned).replace("\u00b7", ".")  # as copied from a PDF

    # --- Type & range validation ---
    _INT_RE = re.compile(r"^[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)$")
    _FLOAT_RE = re.compile(r"^[+-]?(?:(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?$")
    _ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    dtype = field_def.data_type
    if dtype == FieldDataType.INTEGER:
        try:
            if not _INT_RE.fullmatch(cleaned):
                raise ValueError("not a valid integer")
            int_val = int(cleaned.replace(",", ""))
            if min_value is not None and int_val < min_value:
                errors.append(f"Field '{field_def.name}' value {int_val} is below minimum {min_value}.")
            if max_value is not None and int_val > max_value:
                errors.append(f"Field '{field_def.name}' value {int_val} exceeds maximum {max_value}.")
            normalized = str(int_val)
        except ValueError:
            errors.append(f"Field '{field_def.name}' expects integer, got '{cleaned}'.")
    elif dtype == FieldDataType.FLOAT:
        try:
            if not _FLOAT_RE.fullmatch(cleaned):
                raise ValueError("not a valid finite float")
            float_val = float(cleaned.replace(",", ""))
            if not math.isfinite(float_val):
                raise ValueError("non-finite float")
            if min_value is not None and float_val < min_value:
                errors.append(f"Field '{field_def.name}' value {float_val} is below minimum {min_value}.")
            if max_value is not None and float_val > max_value:
                errors.append(f"Field '{field_def.name}' value {float_val} exceeds maximum {max_value}.")
            normalized = str(float_val)
        except ValueError:
            errors.append(f"Field '{field_def.name}' expects finite float, got '{cleaned}'.")
    elif dtype == FieldDataType.BOOLEAN:
        low = cleaned.lower()
        if low in _TRUE_TOKENS:
            normalized = "true"
        elif low in _FALSE_TOKENS:
            normalized = "false"
        else:
            errors.append(f"Field '{field_def.name}' expects boolean, got '{cleaned}'.")
    elif dtype == FieldDataType.CATEGORICAL:
        if field_def.allowed_values:
            allowed_map = {v.strip().lower(): v.strip() for v in field_def.allowed_values}
            if cleaned.lower() not in allowed_map:
                errors.append(
                    f"Field '{field_def.name}' value '{cleaned}' is not in allowed_values {field_def.allowed_values}."
                )
            else:
                normalized = allowed_map[cleaned.lower()]
        else:
            normalized = cleaned
    elif dtype == FieldDataType.LIST:
        sep = ";" if ";" in cleaned else ","
        parts = [p.strip() for p in cleaned.split(sep) if p.strip()]
        if not parts:
            errors.append(f"Field '{field_def.name}' expects non-empty list, got '{cleaned}'.")
        else:
            normalized = json.dumps(parts, ensure_ascii=False)
    else:
        # STRING (also accept strict ISO date check if unit == 'iso_date')
        if field_def.unit and field_def.unit.lower() == "iso_date":
            try:
                if not _ISO_DATE_RE.fullmatch(cleaned):
                    raise ValueError("not YYYY-MM-DD")
                date.fromisoformat(cleaned)
                normalized = cleaned
            except ValueError:
                errors.append(f"Field '{field_def.name}' expects ISO date (YYYY-MM-DD), got '{cleaned}'.")
        else:
            normalized = cleaned

    # --- Source quote & page number validation against actual ParsedDocument ---
    if parsed_doc is not None:
        valid_pages = {p.page_number for p in parsed_doc.pages}
        if page_number is not None:
            if page_number in valid_pages:
                page_verified = True
            else:
                errors.append(
                    f"Field '{field_def.name}' references page_number={page_number}, "
                    f"which is not in document pages {sorted(valid_pages)}."
                )
        else:
            warnings.append(f"Field '{field_def.name}' is missing page_number.")

        if source_quote and source_quote.strip():
            needle = _normalize_ws(source_quote)
            alnum_count = sum(1 for ch in needle if ch.isalnum())
            if alnum_count < 3:
                errors.append(
                    f"Field '{field_def.name}' source_quote is too short to be verifiable evidence."
                )
            elif not re.search(r"[^\W\d_]{3,}", needle):
                errors.append(f"Field '{field_def.name}' source_quote has only numbers, so it does not show what they measure.")
            elif page_verified and page_number is not None:
                page_body = _normalize_ws(parsed_doc.page_text(page_number) or "")
                if needle in page_body:
                    quote_verified = True
                else:
                    found_pages = [
                        p.page_number
                        for p in parsed_doc.pages
                        if needle in _normalize_ws(parsed_doc.page_text(p.page_number) or "")
                    ]
                    if found_pages:
                        errors.append(
                            f"Field '{field_def.name}' quote not found on page {page_number}; found on page(s) {found_pages}."
                        )
                    else:
                        errors.append(
                            f"Field '{field_def.name}' source_quote not found anywhere in parsed document."
                        )
            else:
                found_pages = [
                    p.page_number
                    for p in parsed_doc.pages
                    if needle in _normalize_ws(parsed_doc.page_text(p.page_number) or "")
                ]
                if not found_pages:
                    errors.append(
                        f"Field '{field_def.name}' source_quote not found anywhere in parsed document."
                    )
        else:
            warnings.append(f"Field '{field_def.name}' is missing supporting source_quote.")
    else:
        if not (source_quote and source_quote.strip()):
            warnings.append(f"Field '{field_def.name}' is missing supporting source_quote.")

    # A warning and not an error: the paper can write a number as a word, and a person may confirm it
    value_in_quote: bool | None = None
    if dtype in (FieldDataType.INTEGER, FieldDataType.FLOAT) and normalized is not None and source_quote and source_quote.strip():
        number = float(normalized)
        spaced = re.sub(",", r"[ \\u00a0\\u2009\\u202f]", f"{abs(number):,g}")  # 1 234, where a space may also stand between two numbers
        value_in_quote = number in numbers_in(source_quote) | _numbers_as_words(source_quote) or bool("[" in spaced and re.search(rf"(?<!\d){spaced}(?!\d)", source_quote))
        if not value_in_quote:
            warnings.append(f"Field '{field_def.name}' value {cleaned} does not appear in the quote.")

    if errors:
        status = ValidationStatus.INVALID
    elif warnings:
        status = ValidationStatus.FLAGGED
    else:
        status = ValidationStatus.VALID

    return CellValidationResult(
        field_id=field_def.field_id,
        field_name=field_def.name,
        value_state=state,
        validation_status=status,
        raw_value=raw_value,
        normalized_value=normalized if not errors else None,
        quote_verified=quote_verified,
        page_verified=page_verified,
        value_in_quote=value_in_quote,
        errors=errors,
        warnings=warnings,
    )


def compile_extraction_model(fields: list[ExtractionField]) -> tuple[type[BaseModel], dict[str, ExtractionField]]:
    """Dynamically compile user-defined ExtractionField rows into a runtime Pydantic model."""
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

    model_cls = create_model("DynamicExtractionResult", __config__=ConfigDict(json_schema_extra=_all_required), **field_defs)
    return model_cls, key_map


def build_extraction_backend(
    settings: Settings | None = None,
    *,
    cloud_consent_granted: bool = False,
) -> ScreeningBackend:
    """Instantiate the extraction LLM backend, enforcing explicit cloud-LLM consent."""
    cfg = settings or get_settings()
    cfg.require_cloud_llm_consent(cfg.llm_provider, consent_granted=cloud_consent_granted)
    if cfg.llm_provider == "ollama":
        return OllamaBackend(cfg, model=cfg.ollama_extraction_model)
    return GeminiBackend(cfg, model=cfg.gemini_extraction_model, cloud_consent_granted=cloud_consent_granted)


_MEANINGS = {
    "Events": "number of people who have {0}. A count, not a percentage", "Total": "number of people who were examined for {0}, with and without it",
    "Mean": "mean of {0}", "SD": "standard deviation of {0}, not the standard error", "N": "number of people in whom {0} was measured",
    "Hazard ratio": "hazard ratio for {0}", "HR 95% CI lower": "lower limit of its 95% interval", "HR 95% CI upper": "upper limit of its 95% interval",
}


def _meaning(name: str) -> str:
    """What the number of an outcome is, for fields that were made without a description."""
    outcome, _, label = name.rpartition(": ")
    label, _, arm = label.partition(", ")
    if not outcome or label not in _MEANINGS:
        return "—"
    return _MEANINGS[label].format(outcome) + (f", in the {arm} group" if arm else "")


def build_extraction_prompt(
    project: Project,
    parsed_doc: ParsedDocument,
    fields: list[ExtractionField],
    key_map: dict[str, ExtractionField],
    *,
    focus: str | None = None,
) -> str:
    """Build a quote-grounded extraction prompt referencing explicit `[[PAGE N]]` markers."""
    schema_lines = []
    for key, f in key_map.items():
        extras = [f"type={f.data_type.value}"]
        if f.unit:
            extras.append(f"unit={f.unit}")
        if f.allowed_values:
            extras.append(f"allowed_values={f.allowed_values}")
        schema_lines.append(f"- `{key}` ({f.name}): {f.description or _meaning(f.name)} [{', '.join(extras)}]")

    scope = (
        f"Take values ONLY for this group or time point: {json.dumps(focus)}. Use null when a value is given only for everyone or for another group.\n"
        if focus
        else "When a field names a group, take the value of that group only. For every other field take the value for the whole study, and use null if only separate groups are reported.\n"
    )
    # The paper comes first: an AI on this computer then reads it once, and not again for each group of fields
    return prompts.text(
        "extraction", title=project.title, paper=parsed_doc.full_markdown(), paper_ends=PAPER_ENDS, scope=scope, is_data=IS_DATA, fields="\n".join(schema_lines),
    )


def _in_groups(fields: list[ExtractionField]) -> list[list[ExtractionField]]:
    """Small enough for one answer. The numbers of one outcome stay together, because they belong to each other."""
    groups: list[list[ExtractionField]] = []
    families: dict[str, list[ExtractionField]] = {}
    for f in fields:
        families.setdefault(f.name.rpartition(": ")[0] or f.field_id, []).append(f)
    for family in families.values():
        if not groups or len(groups[-1]) + len(family) > FIELDS_AT_ONCE:
            groups.append([])
        groups[-1].extend(family)
    return groups


ONE_GROUP = "Only in this group: "  # in the description of a value that belongs to one group
_CLOSE_LOOK_CHARS = 14_000  # about 4,000 tokens, which a small AI still reads carefully
_PLAIN_WORDS = set("only this group number count percentage with from that were have mean value study time point each which before after start people".split())


def _best_parts(doc: ParsedDocument, fields: list[ExtractionField]) -> ParsedDocument:
    """The tables and pages that share most words with these fields, in the order of the paper."""
    wanted = {w for f in fields for w in re.findall(r"[a-z0-9]{3,}", f"{f.name} {f.description or ''} {_meaning(f.name)}".lower())} - _PLAIN_WORDS
    parts = [(p.page_number, True, t) for p in doc.pages for t in p.tables] + [(p.page_number, False, p.markdown) for p in doc.pages if p.markdown.strip()]
    words = [set(re.findall(r"[a-z0-9]{3,}", text.lower())) for _, _, text in parts]
    rarity = {w: 1 / n for w in wanted if (n := sum(w in s for s in words))}
    # A number is more often in a table, so tables count double
    ranked = sorted(range(len(parts)), key=lambda i: -(2 if parts[i][1] else 1) * sum(rarity[w] for w in words[i] & rarity.keys()))
    chosen: set[int] = set()
    room = _CLOSE_LOOK_CHARS
    for i in ranked:
        if len(parts[i][2]) <= room or not chosen:
            chosen.add(i)
            room -= len(parts[i][2])
    pages = []
    for p in doc.pages:
        mine = [parts[i] for i in sorted(chosen) if parts[i][0] == p.page_number]
        if mine:
            pages.append(p.model_copy(update={"tables": [t for _, table, t in mine if table], "markdown": "".join(t for _, table, t in mine if not table)}))
    return doc.model_copy(update={"pages": pages})


_REFERENCES = re.compile(r"^[^\w\n]{0,4}(?:\d{1,2}\.? )?(?:references|bibliography|literature cited)[^\w\n]{0,4}$", re.IGNORECASE | re.MULTILINE)
_A_REFERENCE = re.compile(r"\b(?:19|20)\d\d\b.*?\b(?:19|20)\d\d\b", re.DOTALL)
_AFTER_REFERENCES = re.compile(r"^[^\w\n]{0,4}(?:A(?:ppendix|PPENDIX)|S(?:upplement|UPPLEMENT|upporting [Ii]nformation)|(?:Figure|FIGURE|Table|TABLE)[sS]?\b|Fig\.)", re.MULTILINE)  # with a capital: a long title can go on in a new line with such a word


def _more_references(text: str) -> int | None:
    """Where the list goes on: at least four numbered entries one after the other, with the years of papers."""
    entries = list(re.finditer(r"^(\d{1,3})\.\s+[A-Z]", text, re.MULTILINE))
    for four in zip(entries, entries[1:], entries[2:], entries[3:]):
        e = four[0]
        if [int(x[1]) - int(e[1]) for x in four] == [0, 1, 2, 3] and len(re.findall(r"\b(?:19|20)\d\d\b", text[e.start() : four[3].start() + 300])) >= 4:
            return e.start()
    return None


def _without_references(doc: ParsedDocument) -> ParsedDocument:
    """The paper without its list of references: about a sixth of the text, and its numbers belong to other papers.

    Only what stands after the heading goes, up to an appendix, table or figure. Tables stay. When in doubt nothing is cut.
    """
    total, before, start = sum(len(p.markdown) for p in doc.pages), 0, None
    for i, p in enumerate(doc.pages):
        for m in _REFERENCES.finditer(p.markdown):
            following = p.markdown[m.end():] + "\n" + (doc.pages[i + 1].markdown if i + 1 < len(doc.pages) else "")
            if before + m.start() > 0.4 * total and _A_REFERENCE.search(following[:900]):
                start = (i, m.start(), m.end())
        before += len(p.markdown)
    if start is None:
        return doc
    pages, cutting = list(doc.pages[: start[0]]), True
    for i in range(start[0], len(doc.pages)):
        page = doc.pages[i]
        head, rest = (page.markdown[: start[1]], page.markdown[start[2]:]) if i == start[0] else ("", page.markdown)
        if not cutting and (more := _more_references(rest)) is not None:  # a table stood between two parts of the list
            head, rest, cutting = head + rest[:more], rest[more:], True
        if cutting and (end := _AFTER_REFERENCES.search(rest)):
            cutting, rest = False, rest[end.start():]
        pages.append(page.model_copy(update={"markdown": head + ("" if cutting else rest)}))
    return doc.model_copy(update={"pages": pages})


def ask_for_fields(
    llm: ScreeningBackend, project: Project, doc: ParsedDocument, fields: list[ExtractionField], *, focus: str | None = None
) -> dict[str, GroundedFieldValue]:
    """The AI's answer by field id. A field that is missing here got no answer.

    A small AI overlooks numbers in a long paper. What it did not find is asked again with only the parts that fit.
    For the value of one group it starts with those parts: in the whole paper it often takes the number of all the people.
    """
    doc = _without_references(doc)
    if len(doc.full_markdown()) <= 1.5 * _CLOSE_LOOK_CHARS:
        return _ask(llm, project, doc, fields, focus)

    def closely(some: list[ExtractionField]) -> dict[str, GroundedFieldValue]:
        answers: dict[str, GroundedFieldValue] = {}
        for group in _in_groups(some):
            answers |= _ask(llm, project, _best_parts(doc, group), group, focus)
        return {k: v for k, v in answers.items() if classify_value_state(v.raw_value) == ValueState.PRESENT}

    of_group = [f for f in fields if ONE_GROUP in (f.description or "")] if any(p.tables for p in doc.pages) else []
    found = closely(of_group)
    if rest := [f for f in fields if f.field_id not in found]:
        found |= _ask(llm, project, doc, rest, focus)
        found |= closely([f for f in rest if f not in of_group and f.field_id in found and classify_value_state(found[f.field_id].raw_value) != ValueState.PRESENT])
    return found


def _ask(llm: ScreeningBackend, project: Project, doc: ParsedDocument, fields: list[ExtractionField], focus: str | None) -> dict[str, GroundedFieldValue]:
    found: dict[str, GroundedFieldValue] = {}
    waiting = _in_groups(fields)
    while waiting:
        group = waiting.pop(0)
        model, keys = compile_extraction_model(group)
        try:
            answer = json.loads(strip_code_fences(llm.generate_json(build_extraction_prompt(project, doc, group, keys, focus=focus), model)), parse_float=str)  # 24.80 stays 24.80
        except json.JSONDecodeError:
            if len(group) == 1:
                raise
            waiting[:0] = [group[: len(group) // 2], group[len(group) // 2 :]]  # it was cut off, so ask for less
            continue
        if not isinstance(answer, dict):
            raise ValueError("Extraction response must be a JSON object.")
        found |= {f.field_id: GroundedFieldValue.model_validate(answer[key]) for key, f in keys.items() if answer.get(key) is not None}
    return found


def extract_report_data(
    db: Database,
    project_id: str,
    report_id: str,
    parsed_doc: ParsedDocument,
    *,
    research_study_id: str | None = None,
    focus: str | None = None,
    only: set[str] | None = None,
    backend: ScreeningBackend | None = None,
    settings: Settings | None = None,
    cloud_consent_granted: bool = False,
) -> ExtractionReportResult:
    """Run non-destructive, versioned, deterministically validated extraction on a Report.

    - Records full run provenance in `extraction_runs`.
    - Appends new AI proposals to `extraction_value_versions` (never overwrites/deletes history).
    - Preserves any existing human-verified value as the effective value and flags conflicts.
    - Never erases existing values when an AI output omits a field.
    """
    cfg = settings or get_settings()
    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")
    report = db.get_report(report_id)
    if report is None or report.project_id != project_id:
        raise ValueError(f"Cross-project violation: report '{report_id}' does not belong to project '{project_id}'.")
    if research_study_id is not None:
        st = db.get_study(research_study_id)
        if st is None or st.project_id != project_id:
            raise ValueError(f"Cross-project violation: study '{research_study_id}' does not belong to project '{project_id}'.")

    fields = [f for f in db.list_extraction_fields(project_id) if only is None or f.field_id in only]
    if not fields:
        raise ValueError("There is nothing to extract.")
    pv = db.get_latest_protocol_version(project_id)

    owns_backend = backend is None
    if backend is not None and getattr(backend, "is_cloud", False):
        cfg.require_cloud_llm_consent("cloud", consent_granted=cloud_consent_granted)

    llm: ScreeningBackend | None = backend
    try:
        if llm is None:
            llm = build_extraction_backend(cfg, cloud_consent_granted=cloud_consent_granted)

        provider = "ollama" if isinstance(llm, OllamaBackend) else ("gemini" if isinstance(llm, GeminiBackend) else "custom")
        model_name = getattr(llm, "model", None) or (
            cfg.ollama_extraction_model if provider == "ollama" else (cfg.gemini_extraction_model if provider == "gemini" else "unknown")
        )

        run = db.create_extraction_run(
            ExtractionRun(
                project_id=project_id,
                report_id=report_id,
                research_study_id=research_study_id,
                provider=provider,
                model_name=str(model_name),
                model_version=llm.model_version() if isinstance(llm, OllamaBackend) else None,
                parser_name=parsed_doc.parser_name,
                parser_version=parsed_doc.parser_version,
                protocol_version_id=pv.protocol_version_id if pv else None,
                status="running",
            )
        )
        db.append_audit_event(
            project_id=project_id, entity_type="ai_run", entity_id=run.extraction_run_id, action="extraction",
            payload={"provider": provider, "model": run.model_name, "model_version": run.model_version, "app": prompts.app_version(), "prompts": prompts.prompts_used("extraction")},
        )

        try:
            answers = ask_for_fields(llm, project, parsed_doc, fields, focus=focus)

            versions_created: list[ExtractionValueVersion] = []
            effective_values: dict[str, ExtractionValueVersion] = {}
            validations: dict[str, CellValidationResult] = {}
            preserved_verified: list[str] = []
            conflicting: list[str] = []
            omitted: list[str] = []

            for field_def in fields:
                existing_eff = db.get_effective_extraction_value(
                    project_id, field_def.field_id, report_id=report_id, research_study_id=research_study_id
                )
                if field_def.field_id not in answers:
                    # Missing AI output MUST NOT erase any existing value
                    omitted.append(field_def.name)
                    if existing_eff is not None:
                        effective_values[field_def.name] = existing_eff
                        if existing_eff.is_human_verified:
                            preserved_verified.append(field_def.name)
                    continue

                cell = _locate_quote(answers[field_def.field_id], parsed_doc)
                cell = cell.model_copy(update={"raw_value": tidy_number(field_def, cell.raw_value, cell.source_quote)})
                val_res = validate_extracted_cell(
                    field_def,
                    raw_value=cell.raw_value,
                    source_quote=cell.source_quote,
                    page_number=cell.page_number,
                    parsed_doc=parsed_doc,
                )

                # Skip creating a blank version when AI returned empty/missing and an existing value exists
                if val_res.value_state == ValueState.MISSING and existing_eff is not None:
                    omitted.append(field_def.name)
                    effective_values[field_def.name] = existing_eff
                    if existing_eff.is_human_verified:
                        preserved_verified.append(field_def.name)
                    validations[field_def.name] = val_res
                    continue

                new_ver = db.append_extraction_value_version(
                    project_id=project_id,
                    field_id=field_def.field_id,
                    report_id=report_id,
                    research_study_id=research_study_id,
                    extraction_run_id=run.extraction_run_id,
                    raw_value=cell.raw_value,
                    normalized_value=val_res.normalized_value,
                    source_quote=cell.source_quote,
                    page_number=cell.page_number,
                    confidence=cell.confidence,
                    is_human_verified=False,
                )
                versions_created.append(new_ver)

                if existing_eff is not None and existing_eff.is_human_verified:
                    preserved_verified.append(field_def.name)
                    new_cmp = (val_res.normalized_value if val_res.normalized_value is not None else (cell.raw_value or "")).strip()
                    old_cmp = (existing_eff.normalized_value if existing_eff.normalized_value is not None else (existing_eff.raw_value or "")).strip()
                    if new_cmp != old_cmp:
                        val_res.conflict_with_verified = True
                        conflicting.append(field_def.name)
                        db.append_audit_event(
                            project_id=project_id,
                            entity_type="extraction_conflict",
                            entity_id=new_ver.version_id,
                            action="ai_conflicts_with_human_verified",
                            payload={
                                "field_name": field_def.name,
                                "verified_version_id": existing_eff.version_id,
                                "verified_value": existing_eff.raw_value,
                                "ai_value": cell.raw_value,
                                "validation_status": val_res.validation_status.value,
                            },
                        )
                    effective_values[field_def.name] = existing_eff
                else:
                    effective_values[field_def.name] = new_ver

                validations[field_def.name] = val_res

            completed_at = utc_now_iso()
            db.conn.execute(
                "UPDATE extraction_runs SET status = ?, completed_at = ? WHERE extraction_run_id = ?",
                ("completed", completed_at, run.extraction_run_id),
            )
            db._maybe_commit()
            run = run.model_copy(update={"status": "completed", "completed_at": completed_at})
        except Exception:
            failed_at = utc_now_iso()
            db.conn.execute(
                "UPDATE extraction_runs SET status = ?, completed_at = ? WHERE extraction_run_id = ?",
                ("failed", failed_at, run.extraction_run_id),
            )
            db._maybe_commit()
            raise

        return ExtractionReportResult(
            extraction_run=run,
            versions_created=versions_created,
            effective_values=effective_values,
            validations=validations,
            preserved_verified_fields=preserved_verified,
            conflicting_fields=conflicting,
            omitted_fields=omitted,
        )
    finally:
        if owns_backend and llm is not None:
            close_fn = getattr(llm, "close", None)
            if callable(close_fn):
                close_fn()


def check_human_value(
    db: Database,
    project_id: str,
    field_id: str,
    reviewer_id: str,
    *,
    raw_value: str | None = None,
    source_quote: str | None = None,
    page_number: int | None = None,
    parsed_doc: ParsedDocument | None = None,
) -> CellValidationResult:
    """The rules for a value that a person confirms. Nothing is saved.

    A reported value always needs a source quote and page number. When `parsed_doc` is
    supplied they are also checked against the document itself.
    """
    reviewer = db.get_reviewer(reviewer_id)
    if reviewer is None or reviewer.project_id != project_id:
        raise ValueError(f"Cross-project violation: reviewer '{reviewer_id}' does not belong to project '{project_id}'.")
    if reviewer.is_ai:
        raise ValueError("AI reviewers cannot verify extracted values.")

    fields = {f.field_id: f for f in db.list_extraction_fields(project_id)}
    field_def = fields.get(field_id)
    if field_def is None:
        raise ValueError(f"ExtractionField '{field_id}' not found in project '{project_id}'.")

    val_res = validate_extracted_cell(
        field_def,
        raw_value=raw_value,
        source_quote=source_quote,
        page_number=page_number,
        parsed_doc=parsed_doc,
    )
    if val_res.validation_status == ValidationStatus.INVALID:
        raise ValueError(
            f"Cannot verify invalid value for '{field_def.name}': {'; '.join(val_res.errors)}"
        )
    if val_res.value_state == ValueState.PRESENT:
        quote_chars = sum(1 for ch in (source_quote or "") if ch.isalnum())
        if quote_chars < 3 or page_number is None:
            raise ValueError(
                f"Cannot verify ungrounded value for '{field_def.name}': "
                "both a source_quote and a page_number are required."
            )
    if parsed_doc is not None and val_res.value_state == ValueState.PRESENT:
        if not val_res.quote_verified or not val_res.page_verified:
            raise ValueError(
                f"Cannot verify ungrounded value for '{field_def.name}': "
                "both a verified source_quote and a valid page_number are required."
            )

    return val_res


def record_human_verification(
    db: Database,
    project_id: str,
    field_id: str,
    reviewer_id: str,
    *,
    report_id: str | None = None,
    research_study_id: str | None = None,
    raw_value: str | None = None,
    source_quote: str | None = None,
    page_number: int | None = None,
    parsed_doc: ParsedDocument | None = None,
) -> tuple[ExtractionValueVersion, CellValidationResult]:
    """Append a human-verified extraction version after deterministic validation."""
    val_res = check_human_value(
        db, project_id, field_id, reviewer_id, raw_value=raw_value, source_quote=source_quote, page_number=page_number, parsed_doc=parsed_doc
    )
    ver = db.append_extraction_value_version(
        project_id=project_id,
        field_id=field_id,
        report_id=report_id,
        research_study_id=research_study_id,
        raw_value=raw_value,
        normalized_value=val_res.normalized_value,
        source_quote=source_quote,
        page_number=page_number,
        confidence=1.0,
        is_human_verified=True,
        verified_by_reviewer_id=reviewer_id,
    )
    return ver, val_res


def extract_study_data(
    db: Database,
    project_id: str,
    study_id: str,
    parsed_doc: ParsedDocument,
    *,
    backend: ScreeningBackend | None = None,
    settings: Settings | None = None,
    cloud_consent_granted: bool = False,
) -> list[ExtractedValue]:
    """Legacy-compatible extraction over `canonical_studies` protecting human-verified rows."""
    cfg = settings or get_settings()
    project = db.get_project(project_id)
    if project is None:
        raise ValueError(f"Project '{project_id}' not found.")
    canonical_study = db.get_canonical_study(study_id)
    if canonical_study is None or canonical_study.project_id != project_id:
        raise ValueError(f"Cross-project violation: study '{study_id}' does not belong to project '{project_id}'.")

    fields = db.list_extraction_fields(project_id)
    model_cls, key_map = compile_extraction_model(fields)

    owns_backend = backend is None
    if backend is not None and getattr(backend, "is_cloud", False):
        cfg.require_cloud_llm_consent("cloud", consent_granted=cloud_consent_granted)

    llm: ScreeningBackend | None = backend
    try:
        if llm is None:
            llm = build_extraction_backend(cfg, cloud_consent_granted=cloud_consent_granted)

        prompt = build_extraction_prompt(project, parsed_doc, fields, key_map)
        raw_json = llm.generate_json(prompt, model_cls)
        parsed = model_cls.model_validate(json.loads(strip_code_fences(raw_json)))

        existing_map = {v.field_id: v for v in db.list_extracted_values(study_id)}
        saved_values: list[ExtractedValue] = []
        for key, field_def in key_map.items():
            cell: GroundedFieldValue = getattr(parsed, key)
            if (cell.raw_value is None or not cell.raw_value.strip()) and field_def.field_id in existing_map:
                saved_values.append(existing_map[field_def.field_id])
                continue
            # Legacy upsert_extracted_value protects verified_by_human=1 rows & returns actual stored row
            stored = db.upsert_extracted_value(
                ExtractedValue(
                    value_id=new_id(),
                    study_id=study_id,
                    field_id=field_def.field_id,
                    raw_value=cell.raw_value,
                    source_quote=cell.source_quote,
                    page_number=cell.page_number,
                    confidence=cell.confidence,
                    verified_by_human=False,
                )
            )
            saved_values.append(stored)
        return saved_values
    finally:
        if owns_backend and llm is not None:
            close_fn = getattr(llm, "close", None)
            if callable(close_fn):
                close_fn()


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
    """Update and mark a legacy extracted cell as verified by a human reviewer."""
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
    """Record a full-text screening decision (stage='fulltext')."""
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
