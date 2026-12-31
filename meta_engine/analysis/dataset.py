"""Build meta-analysis inputs from the project's extracted values."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from pydantic import ValidationError

from meta_engine.analysis.appraisal import list_risk_of_bias
from meta_engine.analysis.engine import contradiction
from meta_engine.analysis.models import OutcomeType, StudyInput
from meta_engine.core.db import Database
from meta_engine.core.models import (
    CanonicalStudy,
    ExtractionField,
    FieldDataType,
    Report,
    StudyStatus,
)
from meta_engine.core.normalize import extract_first_author_surname
from meta_engine.pipeline import trials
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
    OutcomeType.RATE: {"events": ("Events", _INT), "time": ("Person-years", _FLOAT)},
    OutcomeType.RATE_RATIO: {
        "events_treat": ("Events, treatment", _INT),
        "time_treat": ("Person-years, treatment", _FLOAT),
        "events_ctrl": ("Events, control", _INT),
        "time_ctrl": ("Person-years, control", _FLOAT),
    },
    OutcomeType.CORRELATION: {"r": ("Correlation", _FLOAT), "n": ("N", _INT)},
    OutcomeType.ACCURACY: {"tp": ("True positives", _INT), "fp": ("False positives", _INT), "fn": ("False negatives", _INT), "tn": ("True negatives", _INT)},
    OutcomeType.ADJUSTED: {"estimate": ("Estimate", _FLOAT)},
}
# Given with a result as the paper reports it: its 95% CI, or else its SE, and the people in the study for GRADE
GIVEN_ROLES: dict[OutcomeType, dict[str, tuple[str, FieldDataType]]] = {
    OutcomeType.ADJUSTED: {
        "ci_lower": ("Estimate 95% CI lower", _FLOAT), "ci_upper": ("Estimate 95% CI upper", _FLOAT),
        "se_estimate": ("Estimate SE (of the log, for a ratio)", _FLOAT), "n": ("People in the study", _INT),
    },
}
OPTIONAL_ROLES: dict[str, tuple[str, FieldDataType]] = {
    "subgroup": ("Subgroup", _TEXT),
    "risk_of_bias": ("Risk of bias", _TEXT),
}

_CLUSTER = {"cluster_size": ("People in each cluster", _FLOAT), "icc": ("Intracluster correlation", _FLOAT)}
# For trials that did not give each person one treatment
DESIGN_ROLES: dict[OutcomeType, dict[str, tuple[str, FieldDataType]]] = {
    OutcomeType.BINARY: _CLUSTER, OutcomeType.TIME_TO_EVENT: _CLUSTER, OutcomeType.CONTINUOUS: {**_CLUSTER, "pair_r": ("Correlation in a crossover trial", _FLOAT)},
}


def optional_roles(kind: OutcomeType) -> dict[str, tuple[str, FieldDataType]]:
    return {**OPTIONAL_ROLES, **DESIGN_ROLES.get(kind, {}), **GIVEN_ROLES.get(kind, {})}


LEFT_OUT = "-"  # in `choices`: do not use this paper


ARMS = "="  # in `choices`: "=combine" or "=split", for results that share people
MULTI_ARM = ("combine", "split")
COMBINED = "~combined"  # the end of the id of a row of combined arms, after the ids of their results
_SIDES = {OutcomeType.BINARY: (("events_treat", "total_treat"), ("events_ctrl", "total_ctrl")), OutcomeType.CONTINUOUS: (("mean_treat", "sd_treat", "n_treat"), ("mean_ctrl", "sd_ctrl", "n_ctrl"))}


def combine_means(groups: list[tuple[float, float, int]]) -> tuple[float, float, int]:
    """Two or more groups as one: the mean, SD and size of all their people together (Cochrane Handbook, table 6.5.a)."""
    mean, sd, n = groups[0]
    for m2, sd2, n2 in groups[1:]:
        total = n + n2
        sd = ((n - 1) * sd**2 + (n2 - 1) * sd2**2 + n * n2 / total * (mean - m2) ** 2) / (total - 1)
        sd, mean, n = sd**0.5, (n * mean + n2 * m2) / total, total
    return mean, sd, n


def _multi_arm(build: DatasetBuild, study_id: str, how: str, label: str, names: list[str], owner: dict[str, str], kind: OutcomeType) -> None:
    """Arms of one trial that are compared with the same group (Cochrane Handbook 23.3.4), so that nobody counts twice.

    combine: the other arms become one, against the shared group once. split: the shared group is divided among the comparisons.
    """
    rows = [s for s in build.studies if owner.get(s.study_id) == study_id]
    if len(rows) < 2:
        return
    treat, ctrl = _SIDES[kind]

    def refuse(why: str) -> None:
        build.issues.append(f"{label}: left out, because {why}")
        build.studies = [s for s in build.studies if owner.get(s.study_id) != study_id]

    if any(getattr(r, k) is None for r in rows for k in (*treat, *ctrl)):
        return refuse("a number of one of its arms is missing. Fill it in, then combine or split them.")
    same = lambda keys: all(all(getattr(r, k) == getattr(rows[0], k) for k in keys) for r in rows)  # noqa: E731
    if same(ctrl) and same(treat):
        return refuse("its results have the same numbers in both groups. Is one result in it twice?")
    if same(ctrl):
        mine, theirs = treat, ctrl  # the usual case: several treatments against one control
    elif same(treat):
        mine, theirs = ctrl, treat
    else:
        return refuse("its results share people, but neither group has the same numbers in all of them. Check the numbers, or choose one result.")
    for name in ("subgroup", "cluster_size", "icc", "pair_r"):
        if hasattr(rows[0], name) and len({getattr(r, name) for r in rows}) > 1:
            build.issues.append(f"{label}: its arms differ in {name.replace('_', ' ')}. The first arm's value is used.")
    where = build.studies.index(rows[0])
    build.studies = [s for s in build.studies if owner.get(s.study_id) != study_id]
    if how == "combine":
        if kind == OutcomeType.BINARY:
            merged = {mine[0]: sum(getattr(r, mine[0]) for r in rows), mine[1]: sum(getattr(r, mine[1]) for r in rows)}
        else:
            m, sd, n = combine_means([(getattr(r, mine[0]), getattr(r, mine[1]), getattr(r, mine[2])) for r in rows])
            merged = {mine[0]: m, mine[1]: sd, mine[2]: n}
        one = rows[0].model_copy(update={
            **merged, "study_id": "+".join(r.study_id for r in rows) + COMBINED, "label": f"{label}: {' + '.join(names)}",
            "human_verified": all(r.human_verified for r in rows), "extraction_version_ids": [v for r in rows for v in r.extraction_version_ids],
        })
        owner[one.study_id] = study_id
        build.studies.insert(where, one)
        build.issues.append(f"{label}: {' and '.join(names)} are combined into one group against the shared group, so it counts once, as the Cochrane Handbook (23.3.4) recommends.")
        return
    k = len(rows)
    size = theirs[-1]
    whole = getattr(rows[0], size)
    if whole < k * (2 if kind == OutcomeType.CONTINUOUS else 1):
        return refuse(f"its shared group of {whole} people is too small to split {k} ways. Combine the arms instead.")
    half_up = lambda v: int(v / k + 0.5)  # noqa: E731  (whole people, halves upward)
    part = max(2 if kind == OutcomeType.CONTINUOUS else 1, half_up(whole))
    for i, r in enumerate(rows):
        update: dict[str, object] = {size: part}
        if kind == OutcomeType.BINARY:
            update[theirs[0]] = min(part, half_up(getattr(r, theirs[0])))
        build.studies.insert(where + i, r.model_copy(update=update))
    build.issues.append(f"{label}: the shared group of {whole} people is split into {k} parts of about {part} (rounded to whole people), one for each comparison, so nobody counts twice. The comparisons still depend on each other, so the Cochrane Handbook (23.3.4) prefers combining, or a network analysis.")


@dataclass
class DatasetBuild:
    studies: list[StudyInput] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    papers: list[dict[str, object]] = field(default_factory=list)  # those with more than one result to choose from
    trials: list[dict[str, object]] = field(default_factory=list)  # papers about the same people, and which one is used
    ask: list[dict[str, object]] = field(default_factory=list)  # pairs that may be about the same people


def field_name(outcome: str, label: str) -> str:
    return f"{outcome.strip()}: {label}"


def create_outcome_fields(db: Database, project_id: str, outcome: str, outcome_type: OutcomeType, designs: bool = False) -> list[ExtractionField]:
    """Create the extraction fields an outcome needs, skipping any that exist. `designs`: also those of cluster and crossover trials."""
    if not outcome.strip():
        raise ValueError("Name the outcome first, for example 'Mortality at 12 months'.")
    existing = {f.name.lower() for f in db.list_extraction_fields(project_id)}
    created = []
    for label, dtype in [*OUTCOME_ROLES[outcome_type].values(), *GIVEN_ROLES.get(outcome_type, {}).values(), *(DESIGN_ROLES.get(outcome_type, {}).values() if designs else [])]:
        name = field_name(outcome, label)
        if name.lower() not in existing:
            created.append(db.create_extraction_field(ExtractionField(project_id=project_id, name=name, data_type=dtype)))
    return created


def guess_field_map(fields: list[ExtractionField], outcome: str, outcome_type: OutcomeType) -> dict[str, str]:
    """Match fields to roles by name: '<outcome>: <label>' first, then the bare label or role name."""
    by_name = {f.name.strip().lower(): f.field_id for f in fields}
    mapping = {}
    for role, (label, _) in {**OUTCOME_ROLES[outcome_type], **optional_roles(outcome_type)}.items():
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


def people(study: StudyInput) -> list[int]:
    if study.total_treat is not None and study.total_ctrl is not None:
        return [study.total_treat, study.total_ctrl]
    if study.tp is not None and study.fn is not None and study.fp is not None and study.tn is not None:
        return [study.tp + study.fn, study.fp + study.tn]
    if study.n_treat is not None and study.n_ctrl is not None:
        return [study.n_treat, study.n_ctrl]
    return [n for n in (study.total, study.n) if n is not None]


def _one_paper_for_each_trial(
    db: Database, project_id: str, build: DatasetBuild, labels: dict[str, str], owner: dict[str, str], required: list[str],
) -> None:
    for group in trials.linked(db, project_id):
        here = [i for i in labels if i in group]
        rows = {i: [s for s in build.studies if owner[s.study_id] == i] for i in here}
        found = [i for i in here if rows[i]]
        if len(here) < 2 or not found:
            continue

        def worth(i: str) -> tuple[bool, int]:  # complete and checked first, then most people
            return all(s.human_verified and all(getattr(s, r) is not None for r in required) for s in rows[i]), sum(sum(people(s)) for s in rows[i])

        used = max(found, key=worth)
        others = [i for i in here if i != used]
        build.studies = [s for s in build.studies if owner[s.study_id] not in others]
        # What is missing in a paper that is not used does not matter
        build.issues = [x for x in build.issues if not any(x.startswith(f"{labels[i]}:") for i in others)]
        build.trials.append({"used": used, "papers": [{"id": i, "label": labels[i]} for i in here]})
    sizes: dict[str, dict[str, object]] = {}
    for s in build.studies:
        entry = sizes.setdefault(owner[s.study_id], {"label": labels[owner[s.study_id]], "sizes": []})
        entry["sizes"] = [*entry["sizes"], *people(s)]  # type: ignore[misc]
    build.ask = trials.open_pairs(db, project_id, sizes)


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

    `choices` picks other results of a paper than the whole study, by study id, or leaves the paper out with "-".
    Two results of one paper are only pooled together when they are about different people, or those would count
    twice. For the same reason only one of the papers about one trial is used.
    """
    required = OUTCOME_ROLES[outcome_type]
    missing_roles = [required[r][0] for r in required if r not in field_map]
    if missing_roles:
        raise ValueError(f"Choose an extraction field for: {', '.join(missing_roles)}.")

    reports = db.map_study_reports(project_id)
    judged = list_risk_of_bias(db, project_id, outcome)
    sources: list[tuple[str, CanonicalStudy | Report, Report | None]] = [
        (s.study_id, s, reports.get(s.study_id)) for s in db.list_canonical_studies(project_id, StudyStatus.INCLUDED)
    ]
    if include_standalone:
        sources += [(r.report_id, r, r) for r in list_standalone_reports(db, project_id)]

    build = DatasetBuild()
    results = list_results(db, project_id)
    whole_values, result_values = db.map_effective_extraction_values(project_id), db.map_result_values(project_id)
    rows: list[tuple[str, str, Report | None, Result | None]] = []
    labels: dict[str, str] = {}
    owner: dict[str, str] = {}  # the paper of each row
    arms: dict[str, tuple[str, str, list[str]]] = {}  # multi-arm trials: how, the label, the names of the results
    for (study_id, _, report), label in zip(sources, _distinct([_label(src) for _, src, _ in sources])):
        available = {r.id: r for r in results.get(report.report_id, [])} if report else {}
        if available:
            build.papers.append({"id": study_id, "label": label, "results": [{"id": r.id, "name": r.name, "separate": r.separate} for r in available.values()]})
        labels[study_id] = label
        given = list(dict.fromkeys((choices or {}).get(study_id) or [""]))
        how = next((c.removeprefix(ARMS) for c in given if c.startswith(ARMS)), None)  # how arms that share people are used
        chosen = [c for c in given if not c.startswith(ARMS)] or [""]
        if chosen == [LEFT_OUT]:
            continue
        if any(c and c not in available for c in chosen):
            raise ValueError(f"{label}: a chosen result is not in the paper any more. Choose again.")
        shared = len(chosen) > 1 and not all(c and available[c].separate for c in chosen)
        if shared and how not in MULTI_ARM:
            raise ValueError(f"{label}: these results share people, who would count twice. Combine their arms, split the shared group, or choose one of them.")
        if shared and outcome_type not in (OutcomeType.BINARY, OutcomeType.CONTINUOUS):
            raise ValueError(f"{label}: arms that share people can be combined or split only for events or means. Choose one result.")
        if shared:
            arms[study_id] = (how, label, [available[c].name for c in chosen])  # type: ignore[assignment]
        rows += [(study_id, f"{label}: {available[c].name}" if c else label, report, available.get(c)) for c in chosen]
        if len(chosen) > 1 and not shared:
            build.issues.append(f"{label}: gives {len(chosen)} separate groups, each counted as a study.")
    for study_id, label, report, result in rows:
        owner[result.id if result else study_id] = study_id
        values: dict[str, object] = {}
        versions: list[str] = []
        absent: list[str] = []
        unverified: list[str] = []
        problems: list[str] = []
        for role, (role_label, dtype) in {**required, **optional_roles(outcome_type)}.items():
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
    for study_id, (how, label, names) in arms.items():
        _multi_arm(build, study_id, how, label, names, owner, outcome_type)
    _one_paper_for_each_trial(db, project_id, build, labels, owner, list(required))
    build.issues += [f"{s.label}: will be left out. {wrong}" for s in build.studies if (wrong := contradiction(s))]
    return build
