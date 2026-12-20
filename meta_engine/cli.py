"""Headless CLI for meta_engine (completely decoupled from Streamlit UI).

Usage:
    meta-engine status
    meta-engine project create --title "My Review" --p "heart failure" --i "SGLT2i"
    meta-engine queries --project-id <id>
    meta-engine fetch --project-id <id> --source pubmed --max-records 25
    meta-engine import --project-id <id> --source scopus --file export.ris
    meta-engine dedup --project-id <id>
    meta-engine screen --project-id <id> --batch-size 12
    meta-engine prisma --project-id <id> --json prisma.json --svg prisma.svg
    meta-engine export --project-id <id> --out-dir exports/
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from meta_engine.connectors.file_importer import import_records_from_path
from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import build_all_queries, build_query
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import PICO, Project, SourceDB
from meta_engine.export.prisma import (
    compute_prisma_counts,
    export_prisma_json,
    export_prisma_svg,
)
from meta_engine.export.tabular import (
    export_analysis_csv,
    export_analysis_excel,
    export_provenance_workbook,
)
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.screener import screen_abstracts


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _require_project(db: Database, project_id: str) -> Project:
    project = db.get_project(project_id)
    if project is None:
        raise SystemExit(f"Error: project '{project_id}' not found.")
    return project


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meta-engine",
        description="Local-first, PRISMA 2020-compliant meta-analysis CLI.",
    )
    parser.add_argument(
        "--db",
        type=str,
        default=None,
        help="Override SQLite database path (defaults to DB_PATH / data/meta_engine.db).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # status
    sub.add_parser("status", help="Show LLM provider and API connector gating status.")

    # project
    proj = sub.add_parser("project", help="Create or list projects.")
    proj_sub = proj.add_subparsers(dest="project_cmd", required=True)
    proj_sub.add_parser("list", help="List all projects.")
    p_create = proj_sub.add_parser("create", help="Create a new review project.")
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--rq", default="", help="Research question.")
    p_create.add_argument("--p", default="", help="Population terms.")
    p_create.add_argument("--i", default="", help="Intervention terms.")
    p_create.add_argument("--c", default="", help="Comparison terms.")
    p_create.add_argument("--o", default="", help="Outcome terms.")
    p_create.add_argument("--start-year", type=int, default=None)
    p_create.add_argument("--end-year", type=int, default=None)

    # queries
    p_q = sub.add_parser("queries", help="Generate Boolean queries for all 5 databases.")
    p_q.add_argument("--project-id", required=True)

    # fetch
    p_fetch = sub.add_parser("fetch", help="Fetch records from default-ON free APIs.")
    p_fetch.add_argument("--project-id", required=True)
    p_fetch.add_argument("--source", choices=["pubmed", "openalex"], required=True)
    p_fetch.add_argument("--query", default=None, help="Override generated Boolean query.")
    p_fetch.add_argument("--max-records", type=int, default=25)

    # import
    p_imp = sub.add_parser("import", help="Import .ris/.nbib/.csv/.xlsx records into SQLite.")
    p_imp.add_argument("--project-id", required=True)
    p_imp.add_argument("--source", choices=[s.value for s in SourceDB], required=True)
    p_imp.add_argument("--file", required=True)

    # dedup
    p_dedup = sub.add_parser("dedup", help="Run multi-pass deduplication.")
    p_dedup.add_argument("--project-id", required=True)
    p_dedup.add_argument("--threshold", type=float, default=92.0)

    # screen
    p_scr = sub.add_parser("screen", help="Run batched checkpointed abstract screening.")
    p_scr.add_argument("--project-id", required=True)
    p_scr.add_argument("--batch-size", type=int, default=12)
    p_scr.add_argument("--rescreen", action="store_true")

    # prisma
    p_prisma = sub.add_parser("prisma", help="Compute PRISMA 2020 counts and optional JSON/SVG.")
    p_prisma.add_argument("--project-id", required=True)
    p_prisma.add_argument("--json", dest="json_out", default=None)
    p_prisma.add_argument("--svg", dest="svg_out", default=None)

    # export
    p_exp = sub.add_parser("export", help="Export CSV, Excel, Provenance Workbook, JSON, and SVG.")
    p_exp.add_argument("--project-id", required=True)
    p_exp.add_argument("--out-dir", default="data/exports")
    p_exp.add_argument("--include-all", action="store_true", help="Include non-final studies in CSV/XLSX.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    db_path = args.db or str(settings.db_path)

    if args.command == "status":
        _print_json(
            {
                "db_path": db_path,
                "llm_provider": settings.llm_provider,
                "gemini_screening_model": settings.gemini_screening_model,
                "gemini_extraction_model": settings.gemini_extraction_model,
                "active_api_connectors": settings.active_api_connectors(),
            }
        )
        return 0

    with Database(db_path) as db:
        if args.command == "project":
            if args.project_cmd == "list":
                _print_json([p.model_dump() for p in db.list_projects()])
                return 0
            project = Project(
                title=args.title,
                research_question=args.rq,
                pico=PICO(
                    population=args.p,
                    intervention=args.i,
                    comparison=args.c,
                    outcome=args.o,
                    start_year=args.start_year,
                    end_year=args.end_year,
                ),
            )
            db.create_project(project)
            _print_json(project.model_dump())
            return 0

        if args.command == "queries":
            project = _require_project(db, args.project_id)
            queries = build_all_queries(project.pico)
            _print_json({k.value: v for k, v in queries.items()})
            return 0

        if args.command == "fetch":
            project = _require_project(db, args.project_id)
            src = SourceDB(args.source)
            query = args.query or build_query(project.pico, src)
            if src == SourceDB.PUBMED:
                with PubMedClient(settings=settings) as pm:
                    run, recs = pm.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                _print_json({"run_id": run.run_id, "source": "pubmed", "total_hits": run.raw_hit_count, "fetched": len(recs)})
            else:
                with OpenAlexClient(settings=settings) as oa:
                    run, recs = oa.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                    warning = oa.last_warning
                _print_json({"run_id": run.run_id, "source": "openalex", "total_hits": run.raw_hit_count, "fetched": len(recs), "warning": warning})
            return 0

        if args.command == "import":
            _require_project(db, args.project_id)
            run, recs = import_records_from_path(db, args.project_id, Path(args.file), args.source)
            _print_json({"run_id": run.run_id, "source": run.source_db.value, "method": run.method.value, "imported": len(recs)})
            return 0

        if args.command == "dedup":
            _require_project(db, args.project_id)
            summary = deduplicate_project(db, args.project_id, title_threshold=args.threshold)
            _print_json(summary.__dict__)
            return 0

        if args.command == "screen":
            _require_project(db, args.project_id)
            summary = screen_abstracts(
                db,
                args.project_id,
                settings=settings,
                batch_size=args.batch_size,
                rescreen=args.rescreen,
            )
            _print_json(summary.__dict__)
            return 0

        if args.command == "prisma":
            project = _require_project(db, args.project_id)
            counts = compute_prisma_counts(db, project.project_id)
            if args.json_out:
                export_prisma_json(counts, args.json_out)
            if args.svg_out:
                export_prisma_svg(counts, args.svg_out, title=f"PRISMA 2020 — {project.title}")
            _print_json(counts.model_dump())
            return 0

        if args.command == "export":
            project = _require_project(db, args.project_id)
            out_dir = Path(args.out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            only_inc = not args.include_all
            counts = compute_prisma_counts(db, project.project_id)
            p_json = export_prisma_json(counts, out_dir / "prisma_counts.json")
            p_svg = export_prisma_svg(counts, out_dir / "prisma_flow.svg", title=f"PRISMA 2020 — {project.title}")
            p_csv = export_analysis_csv(db, project.project_id, out_dir / "analysis_dataset.csv", include_only_included=only_inc)
            p_xlsx = export_analysis_excel(db, project.project_id, out_dir / "analysis_dataset.xlsx", include_only_included=only_inc)
            p_wb = export_provenance_workbook(db, project.project_id, out_dir / "provenance_audit_workbook.xlsx")
            _print_json(
                {
                    "prisma_json": str(p_json),
                    "prisma_svg": str(p_svg),
                    "analysis_csv": str(p_csv),
                    "analysis_xlsx": str(p_xlsx),
                    "provenance_workbook": str(p_wb),
                    "reconciles": counts.reconciles,
                }
            )
            return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
