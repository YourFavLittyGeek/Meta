"""Build meta-analysis inputs from the project's extracted values."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from pydantic import ValidationError

from meta_engine.analysis.models import OutcomeType, StudyInput
from meta_engine.analysis.engine import contradiction
from meta_engine.core.db import Database
from meta_engine.analysis.appraisal import list_risk_of_bias
from meta_engine.core.models import CanonicalStudy, ExtractionField, FieldDataType, Report, StudyStatus
from meta_engine.core.normalize import extract_first_author_surname
from meta_engine.pipeline.results import Result, list_results

_INT, _FLOAT, _TEXT = FieldDataType.INTEGER, FieldDataType.FLOAT, FieldDataType.STRING

# StudyInput attribute -> (label, data type)
OUTCOME_ROLES: dict[OutcomeType, dict[str, tuple[str, FieldDataType]]] = {
    OutcomeType.PROPORTION: {"events": ("Events", _INT), "total": ("Total", _INT)},
    OutcomeType.SINGLE_MEAN: {"mean": ("Mean", _FLOAT), "sd": ("SD", _FLOAT), "n": ("N", _INT)},
    OutcomeType.BINARY: {
        "events_treat": ("Events, treatment", _INT),
        "total_treat": ("Total, treatment", _INT),
        "events_ctrl": ("Events, control", _INT),
        "total_ctrl": ("Total, control", _INT),
    },
    OutcomeType.CONTINUOUS: {
        "mean_treat": ("Mean, treatment", _FLOAT),
        "sd_treat": ("SD, treatment", _FLOAT),
        "n_treat": ("N, treatment", _INT),
        "mean_ctrl": ("Mean, control", _FLOAT),
        "sd_ctrl": ("SD, control", _FLOAT),
        "n_ctrl": ("N, control", _INT),
    },
    OutcomeType.TIME_TO_EVENT: {
        "hr": ("Hazard ratio", _FLOAT),
        "ci_lower_hr": ("HR 95% CI lower", _FLOAT),
        "ci_upper_hr": ("HR 95% CI upper", _FLOAT),
    },
}
OPTIONAL_ROLES: dict[str, tuple[str, FieldDataType]] = {
    "subgroup": ("Subgroup", _TEXT),
    "risk_of_bias": ("Risk of bias", _TEXT),
}


@dataclass
class DatasetBuild:
    studies: list[StudyInput] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    papers: list[dict[str, object]] = field(default_factory=list)  # those with more than one result to choose from


def field_name(outcome: str, label: str) -> str:
    return f"{outcome.strip()}: {label}"


def create_outcome_fields(db: Database, project_id: str, outcome: str, outcome_type: OutcomeType) -> list[ExtractionField]:
    """Create the extraction fields an outcome needs, skipping any that exist."""
    if not outcome.strip():
        raise ValueError("Name the outcome first, for example 'Mortality at 12 months'.")
    existing = {f.name.lower() for f in db.list_extraction_fields(project_id)}
    created = []
    for label, dtype in OUTCOME_ROLES[outcome_type].values():
        name = field_name(outcome, label)
        if name.lower() not in existing:
            created.append(db.create_extraction_field(ExtractionField(project_id=project_id, name=name, data_type=dtype)))
    return created


def guess_field_map(fields: list[ExtractionField], outcome: str, outcome_type: OutcomeType) -> dict[str, str]:
    """Match fields to roles by name: '<outcome>: <label>' first, then the bare label or role name."""
    by_name = {f.name.strip().lower(): f.field_id for f in fields}
    mapping = {}
    for role, (label, _) in {**OUTCOME_ROLES[outcome_type], **OPTIONAL_ROLES}.items():
        for candidate in (field_name(outcome, label), label, role):
            if candidate.lower() in by_name:
                mapping[role] = by_name[candidate.lower()]
                break
    return mapping


def _label(source: CanonicalStudy | Report) -> str:
    surname = extract_first_author_surname(source.authors) if source.authors else None
    if not surname:
        return source.title[:60] or "Untitled"
    return f"{surname.title()} {source.year or 'n.d.'}"


def _distinct(labels: list[str]) -> list[str]:
    """Smith 2020, Smith 2020 -> Smith 2020a, Smith 2020b."""
    totals, seen, out = Counter(labels), Counter(), []
    for label in labels:
        out.append(f"{label}{_suffix(seen[label])}" if totals[label] > 1 else label)
        seen[label] += 1
    return out


def _suffix(index: int) -> str:
    return chr(ord("a") + index) if index < 26 else f"-{index + 1}"


def list_standalone_reports(db: Database, project_id: str) -> list[Report]:
    """Papers added directly as PDFs, outside any search."""
    linked = {r.report_id for r in db.map_study_reports(project_id).values()}
    return [r for r in db.list_reports(project_id) if r.report_id not in linked and r.pdf_path and not db.get_records_for_report(r.report_id, active_only=False)]


def build_study_inputs(
    db: Database,
    project_id: str,
    outcome: str,
    outcome_type: OutcomeType,
    field_map: dict[str, str],
    *,
    include_standalone: bool = False,
    choices: dict[str, list[str]] | None = None,
) -> DatasetBuild:
    """One row per included study. Unverified or incomplete rows are kept but flagged, so nothing drops silently.

    `choices` picks other results of a paper than the whole study, by study id. Two results of one
    paper are only pooled together when they are about different people, or those would count twice.
    """
    required = OUTCOME_ROLES[outcome_type]
    missing_roles = [required[r][0] for r in required if r not in field_map]
    if missing_roles:
        raise ValueError(f"Choose an extraction field for: {', '.join(missing_roles)}.")

    reports = db.map_study_reports(project_id)
    judged = list_risk_of_bias(db, project_id)
    sources: list[tuple[str, CanonicalStudy | Report, Report | None]] = [
        (s.study_id, s, reports.get(s.study_id)) for s in db.list_canonical_studies(project_id, StudyStatus.INCLUDED)
    ]
    if include_standalone:
        sources += [(r.report_id, r, r) for r in list_standalone_reports(db, project_id)]

    build = DatasetBuild()
    results = list_results(db, project_id)
    whole_values, result_values = db.map_effective_extraction_values(project_id), db.map_result_values(project_id)
    rows: list[tuple[str, str, Report | None, Result | None]] = []
    for (study_id, _, report), label in zip(sources, _distinct([_label(src) for _, src, _ in sources])):
        available = {r.id: r for r in results.get(report.report_id, [])} if report else {}
        if available:
            build.papers.append({"id": study_id, "label": label, "results": [{"id": r.id, "name": r.name, "separate": r.separate} for r in available.values()]})
        chosen = list(dict.fromkeys((choices or {}).get(study_id) or [""]))
        if any(c and c not in available for c in chosen):
            raise ValueError(f"{label}: a chosen result is not in the paper any more. Choose again.")
        if len(chosen) > 1 and not all(c and available[c].separate for c in chosen):
            raise ValueError(f"{label}: these results share people, who would count twice. Choose one of them.")
        rows += [(study_id, f"{label}: {available[c].name}" if c else label, report, available.get(c)) for c in chosen]
        if len(chosen) > 1:
            build.issues.append(f"{label}: gives {len(chosen)} separate groups, each counted as a study.")
    for study_id, label, report, result in rows:
        values: dict[str, object] = {}
        versions: list[str] = []
        absent: list[str] = []
        unverified: list[str] = []
        problems: list[str] = []
        for role, (role_label, dtype) in {**required, **OPTIONAL_ROLES}.items():
            if role not in field_map:
                continue
            value = (
                (result_values.get((result.id, field_map[role])) if result else whole_values.get((report.report_id, field_map[role])))
                if report
                else None
            )
            if value is None or value.normalized_value is None:
                if role in required:
                    absent.append(role_label)
                continue
            versions.append(value.version_id)
            if not value.is_human_verified:
                unverified.append(role_label)
            try:
                number = value.normalized_value if dtype == _TEXT else float(value.normalized_value)
                if dtype == _INT:
                    if not float(number).is_integer():
                        raise ValueError
                    number = int(number)
                values[role] = number
            except ValueError:
                problems.append(f"{role_label} is '{value.raw_value}', which is not a {'whole ' if dtype == _INT else ''}number")
        if study_id in judged:  # the full assessment counts over a word typed during extraction
            values["risk_of_bias"] = judged[study_id].overall
        if absent:
            build.issues.append(f"{label}: no value for {', '.join(absent)}.")
        if unverified:
            build.issues.append(f"{label}: not verified yet: {', '.join(unverified)}.")
        if problems:
            build.issues.append(f"{label}: left out because {'; '.join(problems)}.")
            continue
        try:
            build.studies.append(
                StudyInput(
                    study_id=result.id if result else study_id,
                    label=label,
                    report_id=report.report_id if report else None,
                    extraction_version_ids=versions,
                    human_verified=bool(versions) and not unverified,
                    outcome_name=outcome,
                    **values,  # type: ignore[arg-type]
                )
            )
        except ValidationError as exc:
            build.issues.append(f"{label}: left out because {exc.errors()[0]['msg'].removeprefix('Value error, ')}")
    build.issues += [f"{s.label}: will be left out. {wrong}" for s in build.studies if (wrong := contradiction(s))]
    return build
