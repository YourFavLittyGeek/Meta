"""Atomic JSON, CSV, XLSX, and SVG exports for Phase 7 meta-analysis outputs."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd

from meta_engine.analysis.models import MetaAnalysisResult
from meta_engine.analysis.plots import render_forest_plot_svg, render_funnel_plot_svg


def _atomic_write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_text(text, encoding="utf-8")
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


def _study_rows(result: MetaAnalysisResult) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for s in result.included_studies:
        rows.append(
            {
                "study_id": s.study_id,
                "label": s.label,
                "report_id": s.report_id or "",
                "human_verified": s.human_verified,
                "subgroup": s.subgroup or "",
                "risk_of_bias": s.risk_of_bias or "",
                "effect_measure": s.effect_measure.value,
                "estimate_analysis_scale": round(s.estimate, 6),
                "display_estimate": round(s.display_estimate, 6),
                "se": round(s.se, 6),
                "variance": round(s.variance, 6),
                "display_ci_lower": round(s.display_ci_lower, 6),
                "display_ci_upper": round(s.display_ci_upper, 6),
                "weight_fixed_pct": round(s.weight_fixed, 4),
                "weight_random_pct": round(s.weight_random, 4),
                "continuity_correction": s.continuity_correction_applied,
            }
        )
    return rows


def export_meta_json(result: MetaAnalysisResult, out_path: str | Path) -> Path:
    path = Path(out_path)
    return _atomic_write_text(path, json.dumps(result.model_dump(), indent=2, ensure_ascii=False))


def export_meta_csv(result: MetaAnalysisResult, out_path: str | Path) -> Path:
    path = Path(out_path)
    df = pd.DataFrame(_study_rows(result))
    return _atomic_write_text(path, df.to_csv(index=False))


def _safe(frame: pd.DataFrame) -> pd.DataFrame:
    """Text that starts like a formula would run as one in Excel: a quote in front keeps it text."""
    return frame.map(lambda v: f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "@", "\t", "\r") or isinstance(v, str) and v[:1] == "-" and not v[1:2].isdigit() else v)


def export_meta_excel(result: MetaAnalysisResult, out_path: str | Path) -> Path:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".xlsx")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with pd.ExcelWriter(tmp_path, engine="openpyxl") as writer:
            _safe(pd.DataFrame(_study_rows(result))).to_excel(writer, sheet_name="Studies", index=False)
            summary_rows = [
                {"model": "fixed", "estimator": result.pooled_fixed.estimator.value, "measure": result.config.effect_measure.value,
                 "estimate": result.pooled_fixed.display_estimate, "ci_lower": result.pooled_fixed.display_ci_lower,
                 "ci_upper": result.pooled_fixed.display_ci_upper,
                 "prediction_lower": result.pooled_fixed.display_pi_lower, "prediction_upper": result.pooled_fixed.display_pi_upper,
                 "p_value": result.pooled_fixed.p_value,
                 "q": result.pooled_fixed.heterogeneity.q, "tau2": result.pooled_fixed.heterogeneity.tau2,
                 "i2": result.pooled_fixed.heterogeneity.i2, "h2": result.pooled_fixed.heterogeneity.h2},
                {"model": "random", "estimator": result.pooled_random.estimator.value, "measure": result.config.effect_measure.value,
                 "estimate": result.pooled_random.display_estimate, "ci_lower": result.pooled_random.display_ci_lower,
                 "ci_upper": result.pooled_random.display_ci_upper,
                 "prediction_lower": result.pooled_random.display_pi_lower, "prediction_upper": result.pooled_random.display_pi_upper,
                 "p_value": result.pooled_random.p_value,
                 "q": result.pooled_random.heterogeneity.q, "tau2": result.pooled_random.heterogeneity.tau2,
                 "i2": result.pooled_random.heterogeneity.i2, "h2": result.pooled_random.heterogeneity.h2},
            ]
            pd.DataFrame(summary_rows).to_excel(writer, sheet_name="Pooled_Summary", index=False)
            if result.leave_one_out:
                _safe(pd.DataFrame([e.model_dump() for e in result.leave_one_out])).to_excel(writer, sheet_name="Leave_One_Out", index=False)
            if result.excluded_studies:
                _safe(pd.DataFrame([e.model_dump() for e in result.excluded_studies])).to_excel(writer, sheet_name="Excluded", index=False)
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


def export_analysis_bundle(result: MetaAnalysisResult, out_dir: str | Path) -> dict[str, str]:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    p_json = export_meta_json(result, target / "meta_analysis_report.json")
    p_csv = export_meta_csv(result, target / "meta_analysis_studies.csv")
    p_xlsx = export_meta_excel(result, target / "meta_analysis_workbook.xlsx")
    p_forest = _atomic_write_text(target / "forest_plot.svg", render_forest_plot_svg(result))
    p_funnel = _atomic_write_text(target / "funnel_plot.svg", render_funnel_plot_svg(result))
    return {
        "json": str(p_json),
        "csv": str(p_csv),
        "xlsx": str(p_xlsx),
        "forest_svg": str(p_forest),
        "funnel_svg": str(p_funnel),
    }
