"""Exact PRISMA 2020 flow counts, mathematical reconciliation, JSON & SVG export."""

from __future__ import annotations

import html
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field

from meta_engine.core.db import Database
from meta_engine.core.models import ScreeningStage, ScreeningVerdict, StudyStatus


class PRISMAFlowCounts(BaseModel):
    """Mathematically reconciled PRISMA 2020 counts computed from SQLite."""

    project_id: str
    identified_total: int = 0
    identified_per_db: dict[str, int] = Field(default_factory=dict)
    duplicates_removed: int = 0
    screened: int = 0
    pending_abstract: int = 0
    excluded_abstract: int = 0
    fulltext_assessed: int = 0
    pending_fulltext: int = 0
    excluded_fulltext: int = 0
    excluded_fulltext_by_reason: dict[str, int] = Field(default_factory=dict)
    included_final: int = 0
    reconciles: bool = True
    reconciliation_errors: list[str] = Field(default_factory=list)


def compute_prisma_counts(db: Database, project_id: str) -> PRISMAFlowCounts:
    """Compute exact PRISMA 2020 flow counts and verify internal mathematical reconciliation."""
    raw_records = db.list_raw_records(project_id)
    canonicals = db.list_canonical_studies(project_id)
    dedup_entries = db.list_dedup_log(project_id)

    identified_per_db = dict(sorted(Counter(r.source_db.value for r in raw_records).items()))
    identified_total = len(raw_records)

    # Duplicates removed = raw records matched to an existing canonical study (non-primary)
    if dedup_entries:
        duplicates_removed = sum(1 for e in dedup_entries if e.match_method != "primary")
    else:
        duplicates_removed = max(0, identified_total - len(canonicals))

    screened = len(canonicals)

    abs_decisions = {
        d.study_id: d
        for d in db.list_screening_decisions(project_id, stage=ScreeningStage.ABSTRACT)
    }
    ft_decisions = {
        d.study_id: d
        for d in db.list_screening_decisions(project_id, stage=ScreeningStage.FULLTEXT)
    }

    excluded_abstract = 0
    pending_abstract = 0
    fulltext_pool: list[str] = []

    for study in canonicals:
        abs_dec = abs_decisions.get(study.study_id)
        if abs_dec and abs_dec.effective_decision == ScreeningVerdict.EXCLUDE:
            excluded_abstract += 1
        elif study.status == StudyStatus.EXCLUDED_ABSTRACT:
            excluded_abstract += 1
        elif (
            study.status == StudyStatus.PENDING_SCREEN
            and (abs_dec is None or abs_dec.effective_decision is None)
        ):
            pending_abstract += 1
            fulltext_pool.append(study.study_id)
        else:
            fulltext_pool.append(study.study_id)

    fulltext_assessed = len(fulltext_pool)
    excluded_reasons: Counter[str] = Counter()
    excluded_fulltext = 0
    included_final = 0
    pending_fulltext = 0

    study_map = {s.study_id: s for s in canonicals}
    for sid in fulltext_pool:
        ft_dec = ft_decisions.get(sid)
        study = study_map[sid]
        if (ft_dec and ft_dec.effective_decision == ScreeningVerdict.EXCLUDE) or (
            study.status == StudyStatus.EXCLUDED_FULLTEXT
        ):
            excluded_fulltext += 1
            reason = (
                (ft_dec.effective_rule_code if ft_dec else None)
                or "UNSPECIFIED"
            )
            excluded_reasons[reason] += 1
        elif (ft_dec and ft_dec.effective_decision == ScreeningVerdict.INCLUDE) or (
            study.status == StudyStatus.INCLUDED
        ):
            included_final += 1
        else:
            pending_fulltext += 1

    excluded_fulltext_by_reason = dict(sorted(excluded_reasons.items()))

    # Mathematical reconciliation checks
    errors: list[str] = []
    if identified_total != sum(identified_per_db.values()):
        errors.append("identified_total != sum(identified_per_db)")
    if identified_total - duplicates_removed != screened:
        errors.append(
            f"identified_total ({identified_total}) - duplicates_removed ({duplicates_removed}) "
            f"!= screened ({screened})"
        )
    if screened - excluded_abstract != fulltext_assessed:
        errors.append(
            f"screened ({screened}) - excluded_abstract ({excluded_abstract}) "
            f"!= fulltext_assessed ({fulltext_assessed})"
        )
    if fulltext_assessed - excluded_fulltext - pending_fulltext != included_final:
        errors.append(
            f"fulltext_assessed ({fulltext_assessed}) - excluded_fulltext ({excluded_fulltext}) "
            f"- pending_fulltext ({pending_fulltext}) != included_final ({included_final})"
        )
    if sum(excluded_fulltext_by_reason.values()) != excluded_fulltext:
        errors.append("sum(excluded_fulltext_by_reason) != excluded_fulltext")

    return PRISMAFlowCounts(
        project_id=project_id,
        identified_total=identified_total,
        identified_per_db=identified_per_db,
        duplicates_removed=duplicates_removed,
        screened=screened,
        pending_abstract=pending_abstract,
        excluded_abstract=excluded_abstract,
        fulltext_assessed=fulltext_assessed,
        pending_fulltext=pending_fulltext,
        excluded_fulltext=excluded_fulltext,
        excluded_fulltext_by_reason=excluded_fulltext_by_reason,
        included_final=included_final,
        reconciles=len(errors) == 0,
        reconciliation_errors=errors,
    )


def export_prisma_json(counts: PRISMAFlowCounts, path: str | Path) -> Path:
    """Write PRISMAFlowCounts as formatted JSON."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(counts.model_dump_json(indent=2), encoding="utf-8")
    return out


def render_prisma_svg(counts: PRISMAFlowCounts, *, title: str = "PRISMA 2020 Flow Diagram") -> str:
    """Render a clean, self-contained SVG PRISMA 2020 flow diagram."""
    db_lines = [f"{k.upper()}: n = {v}" for k, v in counts.identified_per_db.items()] or ["No records yet"]
    reason_lines = [
        f"{k}: n = {v}" for k, v in counts.excluded_fulltext_by_reason.items()
    ] or ["None excluded"]

    def _tspans(lines: list[str], x: int, start_y: int, dy: int = 18) -> str:
        return "".join(
            f'<tspan x="{x}" y="{start_y + i * dy}">{html.escape(line)}</tspan>'
            for i, line in enumerate(lines)
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 620" width="820" height="620" font-family="Arial, sans-serif">
  <rect x="0" y="0" width="820" height="620" fill="#ffffff"/>
  <text x="410" y="34" text-anchor="middle" font-size="20" font-weight="bold" fill="#1e293b">{html.escape(title)}</text>

  <!-- Stage Labels -->
  <rect x="20" y="70" width="44" height="120" rx="6" fill="#dbeafe" stroke="#2563eb" stroke-width="1.5"/>
  <text x="42" y="130" text-anchor="middle" font-size="13" font-weight="bold" fill="#1e3a8a" transform="rotate(-90 42 130)">Identification</text>

  <rect x="20" y="230" width="44" height="220" rx="6" fill="#e0f2fe" stroke="#0284c7" stroke-width="1.5"/>
  <text x="42" y="340" text-anchor="middle" font-size="13" font-weight="bold" fill="#0c4a6e" transform="rotate(-90 42 340)">Screening</text>

  <rect x="20" y="490" width="44" height="90" rx="6" fill="#dcfce7" stroke="#16a34a" stroke-width="1.5"/>
  <text x="42" y="535" text-anchor="middle" font-size="13" font-weight="bold" fill="#14532d" transform="rotate(-90 42 535)">Included</text>

  <!-- Identification Box -->
  <rect x="90" y="70" width="320" height="120" rx="8" fill="#f8fafc" stroke="#334155" stroke-width="1.5"/>
  <text x="106" y="96" font-size="13" font-weight="bold" fill="#0f172a">Records identified (n = {counts.identified_total})</text>
  <text font-size="12" fill="#334155">{_tspans(db_lines[:5], 106, 118, 16)}</text>

  <!-- Duplicates Removed Box -->
  <rect x="470" y="88" width="310" height="84" rx="8" fill="#fff7ed" stroke="#c2410c" stroke-width="1.5"/>
  <text x="486" y="116" font-size="13" font-weight="bold" fill="#7c2d12">Records removed before screening:</text>
  <text x="486" y="140" font-size="12" fill="#7c2d12">Duplicate records removed (n = {counts.duplicates_removed})</text>

  <!-- Screened Box -->
  <rect x="90" y="230" width="320" height="84" rx="8" fill="#f8fafc" stroke="#334155" stroke-width="1.5"/>
  <text x="106" y="260" font-size="13" font-weight="bold" fill="#0f172a">Records screened</text>
  <text x="106" y="284" font-size="13" fill="#334155">(n = {counts.screened})</text>

  <!-- Excluded Abstract Box -->
  <rect x="470" y="230" width="310" height="84" rx="8" fill="#fef2f2" stroke="#b91c1c" stroke-width="1.5"/>
  <text x="486" y="260" font-size="13" font-weight="bold" fill="#7f1d1d">Records excluded (title/abstract)</text>
  <text x="486" y="284" font-size="13" fill="#7f1d1d">(n = {counts.excluded_abstract})</text>

  <!-- Full-Text Assessed Box -->
  <rect x="90" y="356" width="320" height="94" rx="8" fill="#f8fafc" stroke="#334155" stroke-width="1.5"/>
  <text x="106" y="388" font-size="13" font-weight="bold" fill="#0f172a">Reports assessed for eligibility</text>
  <text x="106" y="412" font-size="13" fill="#334155">(n = {counts.fulltext_assessed})</text>
  <text x="106" y="432" font-size="11" fill="#64748b">Pending full-text: n = {counts.pending_fulltext}</text>

  <!-- Excluded Full-Text Box -->
  <rect x="470" y="346" width="310" height="114" rx="8" fill="#fef2f2" stroke="#b91c1c" stroke-width="1.5"/>
  <text x="486" y="372" font-size="13" font-weight="bold" fill="#7f1d1d">Reports excluded (n = {counts.excluded_fulltext})</text>
  <text font-size="12" fill="#7f1d1d">{_tspans(reason_lines[:4], 486, 394, 16)}</text>

  <!-- Included Box -->
  <rect x="90" y="490" width="320" height="90" rx="8" fill="#f0fdf4" stroke="#15803d" stroke-width="2"/>
  <text x="106" y="524" font-size="14" font-weight="bold" fill="#14532d">Studies included in review</text>
  <text x="106" y="550" font-size="14" font-weight="bold" fill="#15803d">(n = {counts.included_final})</text>

  <!-- Arrows -->
  <defs>
    <marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
      <path d="M0,0 L0,6 L9,3 z" fill="#334155"/>
    </marker>
  </defs>
  <line x1="410" y1="130" x2="466" y2="130" stroke="#334155" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="250" y1="190" x2="250" y2="226" stroke="#334155" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="410" y1="272" x2="466" y2="272" stroke="#334155" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="250" y1="314" x2="250" y2="352" stroke="#334155" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="410" y1="403" x2="466" y2="403" stroke="#334155" stroke-width="1.5" marker-end="url(#arrow)"/>
  <line x1="250" y1="450" x2="250" y2="486" stroke="#334155" stroke-width="1.5" marker-end="url(#arrow)"/>
</svg>
'''


def export_prisma_svg(
    counts: PRISMAFlowCounts,
    path: str | Path,
    *,
    title: str = "PRISMA 2020 Flow Diagram",
) -> Path:
    """Write the PRISMA 2020 flow diagram SVG file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_prisma_svg(counts, title=title), encoding="utf-8")
    return out
