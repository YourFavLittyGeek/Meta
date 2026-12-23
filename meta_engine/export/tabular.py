"""Analysis-ready CSV/Excel datasets (for R meta/metafor & Python) + Provenance Audit Workbook."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from meta_engine.core.db import Database
from meta_engine.core.models import StudyStatus
from meta_engine.export.prisma import compute_prisma_counts


def build_analysis_dataframe(
    db: Database,
    project_id: str,
    *,
    include_only_included: bool = True,
) -> pd.DataFrame:
    """Build a flat, tidy study-level DataFrame ready for R (`meta`/`metafor`) or Python."""
    fields = db.list_extraction_fields(project_id)
    studies = db.list_canonical_studies(project_id)
    if include_only_included:
        studies = [s for s in studies if s.status == StudyStatus.INCLUDED]

    reports = db.map_study_reports(project_id)
    rows: list[dict[str, Any]] = []
    for study in studies:
        report = reports.get(study.study_id)
        vals_by_field = {v.field_id: v for v in db.list_extracted_values(study.study_id)}
        row: dict[str, Any] = {
            "study_id": study.study_id,
            "title": study.title,
            "first_author": study.authors[0] if study.authors else None,
            "year": study.year,
            "journal": study.journal,
            "doi": study.doi,
            "pmid": study.pmid,
            "openalex_id": study.openalex_id,
            "sources": ";".join(study.sources),
            "status": study.status.value,
        }
        for f in fields:
            val = vals_by_field.get(f.field_id)
            row[f.name] = val.raw_value if val else None
            if report is not None:
                eff = db.get_effective_extraction_value(project_id, f.field_id, report_id=report.report_id)
                if eff is not None and eff.is_human_verified:
                    row[f.name] = eff.normalized_value if eff.normalized_value is not None else eff.raw_value
        rows.append(row)

    base_cols = [
        "study_id",
        "title",
        "first_author",
        "year",
        "journal",
        "doi",
        "pmid",
        "openalex_id",
        "sources",
        "status",
    ]
    all_cols = base_cols + [f.name for f in fields]
    return pd.DataFrame(rows, columns=all_cols)


def export_analysis_csv(
    db: Database,
    project_id: str,
    path: str | Path,
    *,
    include_only_included: bool = True,
) -> Path:
    """Export the flat, tidy analysis dataset to CSV."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = build_analysis_dataframe(db, project_id, include_only_included=include_only_included)
    df.to_csv(out, index=False, encoding="utf-8")
    return out


def export_analysis_excel(
    db: Database,
    project_id: str,
    path: str | Path,
    *,
    include_only_included: bool = True,
) -> Path:
    """Export the flat, tidy analysis dataset to Excel (.xlsx)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = build_analysis_dataframe(db, project_id, include_only_included=include_only_included)
    df.to_excel(out, index=False, sheet_name="Analysis_Dataset")
    return out


def export_provenance_workbook(
    db: Database,
    project_id: str,
    path: str | Path,
) -> Path:
    """Export a multi-sheet PRISMA 2020 Provenance & Audit Workbook (.xlsx).

    Sheets:
      1. PRISMA_Summary
      2. Search_Log
      3. Dedup_Log
      4. Screening_Audit
      5. Extraction_Audit
      6. Analysis_Dataset
    """
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    counts = compute_prisma_counts(db, project_id)
    prisma_rows = [
        {"metric": "identified_total", "value": counts.identified_total},
        {"metric": "duplicates_removed", "value": counts.duplicates_removed},
        {"metric": "screened", "value": counts.screened},
        {"metric": "pending_abstract", "value": counts.pending_abstract},
        {"metric": "excluded_abstract", "value": counts.excluded_abstract},
        {"metric": "fulltext_assessed", "value": counts.fulltext_assessed},
        {"metric": "pending_fulltext", "value": counts.pending_fulltext},
        {"metric": "excluded_fulltext", "value": counts.excluded_fulltext},
        {"metric": "included_final", "value": counts.included_final},
        {"metric": "reconciles", "value": counts.reconciles},
        {"metric": "reconciliation_errors", "value": "; ".join(counts.reconciliation_errors)},
    ]
    for db_name, n in counts.identified_per_db.items():
        prisma_rows.append({"metric": f"identified_{db_name}", "value": n})
    for reason, n in counts.excluded_fulltext_by_reason.items():
        prisma_rows.append({"metric": f"excluded_fulltext_reason_{reason}", "value": n})
    df_prisma = pd.DataFrame(prisma_rows)

    runs = db.list_search_runs(project_id)
    df_search = pd.DataFrame(
        [
            {
                "run_id": r.run_id,
                "source_db": r.source_db.value,
                "method": r.method.value,
                "query_string": r.query_string,
                "source_filename": r.source_filename,
                "raw_hit_count": r.raw_hit_count,
                "executed_at": r.executed_at,
            }
            for r in runs
        ],
        columns=["run_id", "source_db", "method", "query_string", "source_filename", "raw_hit_count", "executed_at"],
    )

    dedup_log = db.list_dedup_log(project_id)
    df_dedup = pd.DataFrame(
        [
            {
                "id": e.id,
                "raw_id": e.raw_id,
                "canonical_study_id": e.canonical_study_id,
                "match_method": e.match_method,
                "similarity_score": e.similarity_score,
            }
            for e in dedup_log
        ],
        columns=["id", "raw_id", "canonical_study_id", "match_method", "similarity_score"],
    )

    decisions = db.list_screening_decisions(project_id)
    df_screen = pd.DataFrame(
        [
            {
                "decision_id": d.decision_id,
                "study_id": d.study_id,
                "stage": d.stage.value,
                "ai_decision": d.ai_decision.value if d.ai_decision else None,
                "ai_rule_code": d.ai_rule_code,
                "ai_evidence_quote": d.ai_evidence_quote,
                "ai_rationale": d.ai_rationale,
                "human_decision": d.human_decision.value if d.human_decision else None,
                "human_rule_code": d.human_rule_code,
                "human_notes": d.human_notes,
                "effective_decision": d.effective_decision.value if d.effective_decision else None,
                "effective_rule_code": d.effective_rule_code,
                "decided_at": d.decided_at,
            }
            for d in decisions
        ],
        columns=[
            "decision_id",
            "study_id",
            "stage",
            "ai_decision",
            "ai_rule_code",
            "ai_evidence_quote",
            "ai_rationale",
            "human_decision",
            "human_rule_code",
            "human_notes",
            "effective_decision",
            "effective_rule_code",
            "decided_at",
        ],
    )

    fields = {f.field_id: f for f in db.list_extraction_fields(project_id)}
    studies = db.list_canonical_studies(project_id)
    ext_rows: list[dict[str, Any]] = []
    for study in studies:
        for val in db.list_extracted_values(study.study_id):
            f = fields.get(val.field_id)
            ext_rows.append(
                {
                    "study_id": study.study_id,
                    "title": study.title,
                    "field_name": f.name if f else val.field_id,
                    "data_type": f.data_type.value if f else None,
                    "unit": f.unit if f else None,
                    "raw_value": val.raw_value,
                    "source_quote": val.source_quote,
                    "page_number": val.page_number,
                    "confidence": val.confidence,
                    "verified_by_human": val.verified_by_human,
                }
            )
    df_extract = pd.DataFrame(
        ext_rows,
        columns=[
            "study_id",
            "title",
            "field_name",
            "data_type",
            "unit",
            "raw_value",
            "source_quote",
            "page_number",
            "confidence",
            "verified_by_human",
        ],
    )

    df_analysis = build_analysis_dataframe(db, project_id, include_only_included=True)

    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        df_prisma.to_excel(writer, sheet_name="PRISMA_Summary", index=False)
        df_search.to_excel(writer, sheet_name="Search_Log", index=False)
        df_dedup.to_excel(writer, sheet_name="Dedup_Log", index=False)
        df_screen.to_excel(writer, sheet_name="Screening_Audit", index=False)
        df_extract.to_excel(writer, sheet_name="Extraction_Audit", index=False)
        df_analysis.to_excel(writer, sheet_name="Analysis_Dataset", index=False)

    return out
