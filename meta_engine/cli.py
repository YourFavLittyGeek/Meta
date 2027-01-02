"""Headless CLI for meta_engine (completely decoupled from Streamlit UI).

Shares the exact same underlying services and engines as `meta_engine/ui/app.py`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from meta_engine.connectors.file_importer import import_records_from_path
from meta_engine.connectors.gated import EmbaseConnector, ScopusConnector, WoSConnector
from meta_engine.connectors.europepmc import EuropePMCClient
from meta_engine.connectors.more_sources import EXTRA_CLIENTS
from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import build_query_translation
from meta_engine.core.config import EXTRA_CONNECTORS, CloudLLMConsentError, ConnectorDisabledError, get_settings
from meta_engine.core.db import Database
from meta_engine.core.frameworks import FRAMEWORKS
from meta_engine.core.models import (
    DATABASES,
    PICO,
    Project,
    RetrievalStatus,
    Reviewer,
    ReviewerRole,
    ScreeningStage,
    ScreeningVerdict,
    SourceDB,
)
from meta_engine.core.services import (
    backup_project_db,
    create_project_with_protocol,
    get_project_overview,
    get_search_history,
    restore_project_db,
    update_project_protocol,
    verify_db_integrity,
)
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
from meta_engine.pipeline.deduplicator import (
    confirm_duplicate_pair,
    deduplicate_project,
    find_duplicate_candidates,
    reject_duplicate_pair,
    split_record_from_report,
)
from meta_engine.pipeline.extractor import (
    extract_report_data,
    record_human_verification,
)
from meta_engine.pipeline.fulltext import add_study_pdf, record_retrieval
from meta_engine.pipeline.pdf_parser import PDFProcessingError, inspect_pdf, parse_pdf
from meta_engine.analysis import (
    EffectMeasure,
    Estimator,
    MetaAnalysisConfig,
    OutcomeType,
    StudyInput,
    ZeroEventMethod,
    export_analysis_bundle,
    list_analysis_history,
    reproduce_analysis,
    run_meta_analysis,
    save_analysis_result,
)
from meta_engine.analysis.dataset import build_study_inputs, guess_field_map
from meta_engine.pipeline.screener import (
    derive_screening_state,
    get_screening_history,
    screen_abstracts,
    submit_adjudication,
    submit_human_screening_decision,
)


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _require_project(db: Database, project_id: str) -> Project:
    project = db.get_project(project_id)
    if project is None:
        print(json.dumps({"error": f"Project '{project_id}' not found."}), file=sys.stderr)
        raise SystemExit(2)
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

    # app
    app_p = sub.add_parser("app", help="Open the new browser app (extraction workspace).")
    app_p.add_argument("--port", type=int, default=8600)
    app_p.add_argument("--no-browser", action="store_true", help="Do not open a browser window.")

    # status
    sub.add_parser("status", help="Show LLM provider, cloud consent default, and API connector status.")

    # project
    proj = sub.add_parser("project", help="Create, list, or inspect projects.")
    proj_sub = proj.add_subparsers(dest="project_cmd", required=True)
    proj_sub.add_parser("list", help="List all projects.")
    p_inspect = proj_sub.add_parser("inspect", help="Inspect live counts and provenance overview for a project.")
    p_inspect.add_argument("--project-id", required=True)
    p_create = proj_sub.add_parser("create", help="Create a new review project with initial protocol version.")
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--rq", default="", help="Research question.")
    p_create.add_argument("--p", default="", help="Population terms.")
    p_create.add_argument("--i", default="", help="Intervention terms.")
    p_create.add_argument("--c", default="", help="Comparison terms.")
    p_create.add_argument("--o", default="", help="Outcome terms.")
    p_create.add_argument("--framework", choices=list(FRAMEWORKS), default="pico", help="cocopop: prevalence questions.")
    p_create.add_argument("--condition", default="", help="Condition (cocopop).")
    p_create.add_argument("--context", default="", help="Context, e.g. country or setting (cocopop).")
    p_create.add_argument("--start-year", type=int, default=None)
    p_create.add_argument("--end-year", type=int, default=None)

    # protocol
    proto = sub.add_parser("protocol", help="Inspect or amend immutable protocol versions.")
    proto_sub = proto.add_subparsers(dest="protocol_cmd", required=True)
    pr_show = proto_sub.add_parser("show", help="Show current project protocol.")
    pr_show.add_argument("--project-id", required=True)
    pr_vers = proto_sub.add_parser("versions", help="List all immutable protocol versions.")
    pr_vers.add_argument("--project-id", required=True)
    pr_amend = proto_sub.add_parser("amend", help="Create a new immutable protocol version.")
    pr_amend.add_argument("--project-id", required=True)
    pr_amend.add_argument("--rq", default=None)
    pr_amend.add_argument("--p", default=None)
    pr_amend.add_argument("--i", default=None)
    pr_amend.add_argument("--c", default=None)
    pr_amend.add_argument("--o", default=None)
    pr_amend.add_argument("--condition", default=None)
    pr_amend.add_argument("--context", default=None)
    pr_amend.add_argument("--note", default="Protocol amendment via CLI")

    # queries
    p_q = sub.add_parser("queries", help="Generate and validate database-specific Boolean queries.")
    p_q.add_argument("--project-id", required=True)
    p_q.add_argument("--include-controlled-vocab", action="store_true", help="Explicitly add [Mesh]/Emtree tags.")
    p_q.add_argument("--detailed", action="store_true", help="Emit full QueryTranslation JSON with diagnostics.")

    # fetch
    p_fetch = sub.add_parser("fetch", help="Fetch records from configured API connectors.")
    p_fetch.add_argument("--project-id", required=True)
    p_fetch.add_argument("--source", choices=[s.value for s in DATABASES], required=True)
    p_fetch.add_argument("--query", default=None, help="Override generated Boolean query.")
    p_fetch.add_argument("--max-records", type=int, default=25)

    # searches
    p_sr = sub.add_parser("searches", help="Show search history, completeness status, and errors.")
    p_sr.add_argument("--project-id", required=True)

    # import
    p_imp = sub.add_parser("import", help="Import .ris/.nbib/.csv/.xlsx records into SQLite.")
    p_imp.add_argument("--project-id", required=True)
    p_imp.add_argument("--source", choices=[s.value for s in SourceDB], required=True)
    p_imp.add_argument("--file", required=True)

    # dedup (supports both legacy `dedup --project-id ...` and subcommands)
    p_dedup = sub.add_parser("dedup", help="Run deduplication or review/confirm/reject/split candidate pairs.")
    p_dedup.add_argument("--project-id", dest="legacy_project_id", default=None)
    p_dedup.add_argument("--threshold", dest="legacy_threshold", type=float, default=92.0)
    dedup_sub = p_dedup.add_subparsers(dest="dedup_cmd")
    d_run = dedup_sub.add_parser("run", help="Run deterministic multi-pass deduplication.")
    d_run.add_argument("--project-id", required=True)
    d_run.add_argument("--threshold", type=float, default=92.0)
    d_run.add_argument("--review-only", action="store_true", help="Leave fuzzy matches unresolved for human review.")
    d_cand = dedup_sub.add_parser("candidates", help="List duplicate candidate pairs with evidence.")
    d_cand.add_argument("--project-id", required=True)
    d_cand.add_argument("--review-threshold", type=float, default=80.0)
    d_conf = dedup_sub.add_parser("confirm", help="Human-confirm and merge a duplicate pair.")
    d_conf.add_argument("--project-id", required=True)
    d_conf.add_argument("--record-a", required=True)
    d_conf.add_argument("--record-b", required=True)
    d_conf.add_argument("--reviewer-id", default=None)
    d_conf.add_argument("--reason", default="")
    d_rej = dedup_sub.add_parser("reject", help="Human-reject a candidate duplicate pair.")
    d_rej.add_argument("--project-id", required=True)
    d_rej.add_argument("--record-a", required=True)
    d_rej.add_argument("--record-b", required=True)
    d_rej.add_argument("--reviewer-id", default=None)
    d_rej.add_argument("--reason", default="")
    d_spl = dedup_sub.add_parser("split", help="Reversibly split a merged raw record into its own Report.")
    d_spl.add_argument("--project-id", required=True)
    d_spl.add_argument("--raw-id", required=True)
    d_spl.add_argument("--reviewer-id", default=None)
    d_spl.add_argument("--reason", default="Manual split via CLI")

    # reviewer
    p_rev = sub.add_parser("reviewer", help="List or create human reviewer identities.")
    rev_sub = p_rev.add_subparsers(dest="reviewer_cmd", required=True)
    r_list = rev_sub.add_parser("list", help="List reviewers in a project.")
    r_list.add_argument("--project-id", required=True)
    r_add = rev_sub.add_parser("add", help="Create a human reviewer.")
    r_add.add_argument("--project-id", required=True)
    r_add.add_argument("--name", required=True)
    r_add.add_argument("--role", choices=[r.value for r in ReviewerRole if r != ReviewerRole.AI_ASSISTANT], default=ReviewerRole.REVIEWER_A.value)

    # screen
    p_scr = sub.add_parser("screen", help="Run AI abstract screening, inspect status, decide, or adjudicate.")
    scr_sub = p_scr.add_subparsers(dest="screen_cmd")
    s_run = scr_sub.add_parser("run", help="Run batched checkpointed AI abstract screening.")
    s_run.add_argument("--project-id", required=True)
    s_run.add_argument("--batch-size", type=int, default=12)
    s_run.add_argument("--rescreen", action="store_true")
    s_run.add_argument("--allow-cloud", action="store_true", help="Explicitly consent to cloud LLM transmission.")
    s_stat = scr_sub.add_parser("status", help="Show live screening states per canonical study.")
    s_stat.add_argument("--project-id", required=True)
    s_stat.add_argument("--stage", choices=[st.value for st in ScreeningStage], default=ScreeningStage.ABSTRACT.value)
    s_dec = scr_sub.add_parser("decide", help="Record an independent human screening decision.")
    s_dec.add_argument("--project-id", required=True)
    s_dec.add_argument("--study-id", required=True)
    s_dec.add_argument("--reviewer-id", required=True)
    s_dec.add_argument("--decision", choices=[v.value for v in ScreeningVerdict], required=True)
    s_dec.add_argument("--stage", choices=[st.value for st in ScreeningStage], default=ScreeningStage.ABSTRACT.value)
    s_dec.add_argument("--rule-code", default=None)
    s_dec.add_argument("--rationale", default="")
    s_ft = scr_sub.add_parser("fulltext", help="Attach a PDF or record retrieval for a study that passed abstract screening.")
    s_ft.add_argument("--project-id", required=True)
    s_ft.add_argument("--study-id", required=True)
    ft_what = s_ft.add_mutually_exclusive_group(required=True)
    ft_what.add_argument("--file", help="PDF to store with the study (marks it retrieved).")
    ft_what.add_argument("--retrieved", action="store_true", help="Full text obtained, without storing a PDF.")
    ft_what.add_argument("--not-retrieved", metavar="REASON", help="Full text could not be obtained.")
    s_adj = scr_sub.add_parser("adjudicate", help="Record an adjudicator decision for a study.")
    s_adj.add_argument("--project-id", required=True)
    s_adj.add_argument("--study-id", required=True)
    s_adj.add_argument("--reviewer-id", required=True)
    s_adj.add_argument("--decision", choices=[v.value for v in ScreeningVerdict], required=True)
    s_adj.add_argument("--stage", choices=[st.value for st in ScreeningStage], default=ScreeningStage.ABSTRACT.value)
    s_adj.add_argument("--rule-code", default=None)
    s_adj.add_argument("--rationale", default="")

    # pdf
    p_pdf = sub.add_parser("pdf", help="Inspect or parse a PDF with page-level provenance and OCR detection.")
    pdf_sub = p_pdf.add_subparsers(dest="pdf_cmd", required=True)
    pf_insp = pdf_sub.add_parser("inspect", help="Classify PDF (text/scanned/mixed/corrupt/encrypted).")
    pf_insp.add_argument("--file", required=True)
    pf_insp.add_argument("--password", default=None)
    pf_parse = pdf_sub.add_parser("parse", help="Parse PDF text and page metadata.")
    pf_parse.add_argument("--file", required=True)

    # extract
    p_ext = sub.add_parser("extract", help="Run structured extraction, verify values, or view version history.")
    ext_sub = p_ext.add_subparsers(dest="extract_cmd", required=True)
    ex_run = ext_sub.add_parser("run", help="Run versioned AI extraction on a Report PDF.")
    ex_run.add_argument("--project-id", required=True)
    ex_run.add_argument("--report-id", required=True)
    ex_run.add_argument("--file", required=True)
    ex_run.add_argument("--allow-cloud", action="store_true", help="Explicitly consent to cloud LLM transmission.")
    ex_ver = ext_sub.add_parser("verify", help="Record a human-verified extraction value.")
    ex_ver.add_argument("--project-id", required=True)
    ex_ver.add_argument("--report-id", required=True)
    ex_ver.add_argument("--field-id", required=True)
    ex_ver.add_argument("--reviewer-id", required=True)
    ex_ver.add_argument("--value", required=True)
    ex_ver.add_argument("--quote", default=None)
    ex_ver.add_argument("--page", type=int, default=None)
    ex_ver.add_argument("--file", default=None, help="Optional PDF path for quote/page verification.")
    ex_hist = ext_sub.add_parser("history", help="List version history for a Report extraction field.")
    ex_hist.add_argument("--project-id", required=True)
    ex_hist.add_argument("--report-id", required=True)
    ex_hist.add_argument("--field-id", required=True)

    # prisma
    p_prisma = sub.add_parser("prisma", help="Compute event-based PRISMA 2020 counts and optional JSON/SVG.")
    p_prisma.add_argument("--project-id", required=True)
    p_prisma.add_argument("--json", dest="json_out", default=None)
    p_prisma.add_argument("--svg", dest="svg_out", default=None)

    # export
    p_exp = sub.add_parser("export", help="Export CSV, Excel, Provenance Workbook, JSON, and SVG.")
    p_exp.add_argument("--project-id", required=True)
    p_exp.add_argument("--out-dir", default="data/exports")
    p_exp.add_argument("--include-all", action="store_true", help="Include non-final studies in CSV/XLSX.")

    # analyze (Phase 7 meta-analysis)
    p_an = sub.add_parser("analyze", help="Run, inspect, reproduce, and export statistical meta-analyses.")
    an_sub = p_an.add_subparsers(dest="analyze_cmd", required=True)
    a_run = an_sub.add_parser("run", help="Run a validated meta-analysis from a JSON study-input file.")
    a_run.add_argument("--project-id", required=True)
    a_src = a_run.add_mutually_exclusive_group(required=True)
    a_src.add_argument("--input", help="JSON file containing list of StudyInput records.")
    a_src.add_argument("--from-extraction", action="store_true", help="Use included studies' extracted values; fields are matched by '<outcome name>: <label>'.")
    a_run.add_argument("--outcome-name", default="Primary Outcome")
    a_run.add_argument("--outcome-type", choices=[o.value for o in OutcomeType], required=True)
    a_run.add_argument("--measure", choices=[m.value for m in EffectMeasure], required=True)
    a_run.add_argument("--estimator", choices=[e.value for e in Estimator], default=None, help="Default: GLMM for PLOGIT, REML otherwise.")
    a_run.add_argument("--ci-method", choices=["normal", "hksj"], default="normal", help="hksj: Hartung-Knapp interval (REML or DL only).")
    a_run.add_argument("--zero-event", choices=[z.value for z in ZeroEventMethod], default=ZeroEventMethod.EXCLUDE.value)
    a_run.add_argument("--allow-unverified", action="store_true", help="Include unverified rows (sensitivity analysis).")
    a_run.add_argument("--out-dir", default=None, help="Optional directory to export JSON/CSV/XLSX/SVG bundle.")
    a_hist = an_sub.add_parser("history", help="List saved immutable meta-analysis runs for a project.")
    a_hist.add_argument("--project-id", required=True)
    a_rep = an_sub.add_parser("reproduce", help="Reproduce a saved analysis from its immutable input snapshot.")
    a_rep.add_argument("--project-id", required=True)
    a_rep.add_argument("--analysis-id", required=True)

    # db (backup / restore / integrity)
    p_db = sub.add_parser("db", help="Database backup, restore, and integrity verification.")
    db_sub = p_db.add_subparsers(dest="db_cmd", required=True)
    db_int = db_sub.add_parser("integrity", help="Run SQLite integrity_check, FK check, and schema version check.")
    db_int.add_argument("--path", default=None)
    db_bk = db_sub.add_parser("backup", help="Create a verified SQLite backup.")
    db_bk.add_argument("--out", required=True)
    db_res = db_sub.add_parser("restore", help="Restore a verified SQLite backup (requires --yes to overwrite).")
    db_res.add_argument("--from", dest="backup_file", required=True)
    db_res.add_argument("--to", dest="target_file", default=None)
    db_res.add_argument("--yes", action="store_true", help="Confirm overwriting existing target database.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    db_path = args.db or str(settings.db_path)

    if args.command == "app":
        from meta_engine.web.server import serve

        serve(db_path, args.port, open_browser=not args.no_browser)
        return 0

    if args.command == "status":
        _print_json(
            {
                "db_path": db_path,
                "llm_provider": settings.llm_provider,
                "allow_cloud_llm_default": settings.allow_cloud_llm,
                "gemini_screening_model": settings.gemini_screening_model,
                "gemini_extraction_model": settings.gemini_extraction_model,
                "active_api_connectors": settings.active_api_connectors(),
            }
        )
        return 0

    if args.command == "pdf":
        try:
            if args.pdf_cmd == "inspect":
                _print_json(inspect_pdf(args.file, password=args.password))
                return 0
            doc = parse_pdf(args.file)
            _print_json(doc.model_dump(exclude={"pages"}))
            return 0
        except (FileNotFoundError, PDFProcessingError) as exc:
            print(json.dumps({"error": str(exc)}), file=sys.stderr)
            return 2

    if args.command == "db":
        try:
            if args.db_cmd == "integrity":
                res = verify_db_integrity(args.path or db_path)
                _print_json(res)
                return 0 if res["ok"] else 1
            if args.db_cmd == "backup":
                _print_json(backup_project_db(db_path, args.out))
                return 0
            if args.db_cmd == "restore":
                res = restore_project_db(args.backup_file, args.target_file or db_path, confirm_overwrite=args.yes)
                _print_json(res)
                return 0 if res["target_integrity"]["ok"] else 1
        except (FileNotFoundError, FileExistsError, RuntimeError) as exc:
            print(json.dumps({"error": str(exc)}), file=sys.stderr)
            return 2

    with Database(db_path) as db:
        if args.command == "project":
            if args.project_cmd == "list":
                _print_json([p.model_dump() for p in db.list_projects()])
                return 0
            if args.project_cmd == "inspect":
                _require_project(db, args.project_id)
                _print_json(get_project_overview(db, args.project_id))
                return 0
            project, pv = create_project_with_protocol(
                db,
                title=args.title,
                research_question=args.rq,
                pico=PICO(
                    framework=args.framework,
                    condition=args.condition,
                    context=args.context,
                    population=args.p,
                    intervention=args.i,
                    comparison=args.c,
                    outcome=args.o,
                    start_year=args.start_year,
                    end_year=args.end_year,
                ),
            )
            out = project.model_dump()
            out["protocol_version_id"] = pv.protocol_version_id
            out["protocol_version_number"] = pv.version_number
            _print_json(out)
            return 0

        if args.command == "protocol":
            project = _require_project(db, args.project_id)
            if args.protocol_cmd == "show":
                _print_json({"pico": project.pico.model_dump(), "criteria": project.criteria.model_dump(), "research_question": project.research_question})
                return 0
            if args.protocol_cmd == "versions":
                _print_json([pv.model_dump() for pv in db.list_protocol_versions(project.project_id)])
                return 0
            new_pico = project.pico.model_copy(
                update={
                    k: v
                    for k, v in {
                        "population": args.p,
                        "intervention": args.i,
                        "comparison": args.c,
                        "outcome": args.o,
                        "condition": args.condition,
                        "context": args.context,
                    }.items()
                    if v is not None
                }
            )
            updated, pv = update_project_protocol(
                db,
                project.project_id,
                research_question=args.rq if args.rq is not None else project.research_question,
                pico=new_pico,
                criteria=project.criteria,
                amendment_note=args.note,
            )
            _print_json({"project_id": updated.project_id, "protocol_version": pv.model_dump()})
            return 0

        if args.command == "queries":
            project = _require_project(db, args.project_id)
            if args.detailed:
                out_detailed = {
                    db_name.value: build_query_translation(
                        project.pico,
                        db_name,
                        include_controlled_vocab=args.include_controlled_vocab,
                    ).model_dump()
                    for db_name in DATABASES
                }
                _print_json(out_detailed)
            else:
                out_plain = {
                    db_name.value: build_query_translation(
                        project.pico,
                        db_name,
                        include_controlled_vocab=args.include_controlled_vocab,
                    ).translated_query
                    for db_name in DATABASES
                }
                _print_json(out_plain)
            return 0

        if args.command == "searches":
            _require_project(db, args.project_id)
            runs = get_search_history(db, args.project_id)
            _print_json([r.model_dump() for r in runs])
            return 0

        if args.command == "fetch":
            project = _require_project(db, args.project_id)
            src = SourceDB(args.source)
            translation = build_query_translation(project.pico, src)
            query = args.query or translation.translated_query
            try:
                if src == SourceDB.PUBMED:
                    with PubMedClient(settings=settings) as pm:
                        run, recs = pm.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                elif src == SourceDB.OPENALEX:
                    with OpenAlexClient(settings=settings) as oa:
                        run, recs = oa.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                elif src == SourceDB.EUROPEPMC:
                    with EuropePMCClient(settings=settings) as ep:
                        run, recs = ep.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                elif src == SourceDB.SCOPUS:
                    with ScopusConnector(settings=settings) as conn:
                        run, recs = conn.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                elif src.value in EXTRA_CONNECTORS:
                    with EXTRA_CLIENTS[src](settings=settings) as conn:
                        run, recs = conn.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                elif src == SourceDB.WOS:
                    with WoSConnector(settings=settings) as conn:
                        run, recs = conn.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                else:
                    with EmbaseConnector(settings=settings) as conn:
                        run, recs = conn.fetch_and_store(db, project.project_id, query, max_records=args.max_records)
                _print_json(
                    {
                        "run_id": run.run_id,
                        "source": src.value,
                        "status": run.status.value,
                        "is_partial": run.is_partial,
                        "raw_hit_count": run.raw_hit_count,
                        "retrieved_count": run.retrieved_count if run.retrieved_count is not None else len(recs),
                        "imported_count": len(recs),
                        "error_details": run.error_details,
                    }
                )
                return 0 if (run.status.value == "complete" and not run.is_partial) else 1
            except ConnectorDisabledError as exc:
                print(json.dumps({"error": str(exc), "status": "not_configured"}), file=sys.stderr)
                return 3

        if args.command == "import":
            _require_project(db, args.project_id)
            run, recs = import_records_from_path(db, args.project_id, Path(args.file), args.source)
            _print_json({"run_id": run.run_id, "source": run.source_db.value, "method": run.method.value, "imported": len(recs)})
            return 0

        if args.command == "reviewer":
            _require_project(db, args.project_id)
            if args.reviewer_cmd == "list":
                _print_json([r.model_dump() for r in db.list_reviewers(args.project_id)])
                return 0
            rev = db.create_reviewer(Reviewer(project_id=args.project_id, display_name=args.name.strip(), role=ReviewerRole(args.role)))
            _print_json(rev.model_dump())
            return 0

        if args.command == "extract":
            _require_project(db, args.project_id)
            try:
                if args.extract_cmd == "history":
                    hist = db.list_extraction_value_history(args.project_id, args.field_id, report_id=args.report_id)
                    _print_json([v.model_dump() for v in hist])
                    return 0
                if args.extract_cmd == "run":
                    doc = parse_pdf(args.file)
                    res = extract_report_data(
                        db,
                        args.project_id,
                        args.report_id,
                        doc,
                        settings=settings,
                        cloud_consent_granted=args.allow_cloud,
                    )
                    _print_json(res.model_dump())
                    return 0
                parsed_doc = parse_pdf(args.file) if args.file else None
                ver, val = record_human_verification(
                    db,
                    args.project_id,
                    args.field_id,
                    args.reviewer_id,
                    report_id=args.report_id,
                    raw_value=args.value,
                    source_quote=args.quote,
                    page_number=args.page,
                    parsed_doc=parsed_doc,
                )
                _print_json({"version": ver.model_dump(), "validation": val.model_dump()})
                return 0
            except CloudLLMConsentError as exc:
                print(json.dumps({"error": str(exc)}), file=sys.stderr)
                return 3
            except (FileNotFoundError, PDFProcessingError, ValueError) as exc:
                print(json.dumps({"error": str(exc)}), file=sys.stderr)
                return 2

        if args.command == "dedup":
            if not args.dedup_cmd:
                if args.legacy_project_id:
                    _require_project(db, args.legacy_project_id)
                    summary = deduplicate_project(db, args.legacy_project_id, title_threshold=args.legacy_threshold)
                    _print_json(summary.__dict__)
                    return 0
                print(json.dumps({"error": "Specify a dedup subcommand: run, candidates, confirm, reject, or split."}), file=sys.stderr)
                return 2
            _require_project(db, args.project_id)
            if args.dedup_cmd == "run":
                summary = deduplicate_project(
                    db,
                    args.project_id,
                    title_threshold=args.threshold,
                    auto_merge_fuzzy=not args.review_only,
                )
                _print_json(summary.__dict__)
                return 0
            if args.dedup_cmd == "candidates":
                cands = find_duplicate_candidates(db, args.project_id, review_threshold=args.review_threshold)
                _print_json([c.model_dump() for c in cands])
                return 0
            try:
                if args.dedup_cmd == "confirm":
                    rep = confirm_duplicate_pair(db, args.project_id, args.record_a, args.record_b, reviewer_id=args.reviewer_id, reason=args.reason)
                    _print_json({"merged_report_id": rep.report_id})
                    return 0
                if args.dedup_cmd == "reject":
                    pk = reject_duplicate_pair(db, args.project_id, args.record_a, args.record_b, reviewer_id=args.reviewer_id, reason=args.reason)
                    _print_json({"rejected_pair_key": pk})
                    return 0
                rep = split_record_from_report(db, args.project_id, args.raw_id, reviewer_id=args.reviewer_id, reason=args.reason)
                _print_json({"new_report_id": rep.report_id})
                return 0
            except ValueError as exc:
                print(json.dumps({"error": str(exc)}), file=sys.stderr)
                return 2

        if args.command == "screen":
            if not args.screen_cmd:
                print(json.dumps({"error": "Specify a screen subcommand: run, status, decide, or adjudicate."}), file=sys.stderr)
                return 2
            _require_project(db, args.project_id)
            if args.screen_cmd == "run":
                try:
                    summary = screen_abstracts(
                        db,
                        args.project_id,
                        settings=settings,
                        batch_size=args.batch_size,
                        rescreen=args.rescreen,
                        twice=settings.screen_twice,
                        cloud_consent_granted=args.allow_cloud,
                    )
                    _print_json(summary.__dict__)
                    return 0
                except CloudLLMConsentError as exc:
                    print(json.dumps({"error": str(exc)}), file=sys.stderr)
                    return 3
            if args.screen_cmd == "status":
                st = ScreeningStage(args.stage)
                studies = db.list_canonical_studies(args.project_id)
                _print_json(
                    [
                        {
                            "study_id": s.study_id,
                            "title": s.title,
                            "state": derive_screening_state(
                                get_screening_history(db, args.project_id, study_id=s.study_id, stage=st)
                            ).state.value,
                        }
                        for s in studies
                    ]
                )
                return 0
            try:
                if args.screen_cmd == "fulltext":
                    if args.file:
                        rep = add_study_pdf(db, args.project_id, args.study_id, Path(args.file).read_bytes())
                    elif args.retrieved:
                        rep = record_retrieval(db, args.project_id, args.study_id, RetrievalStatus.RETRIEVED)
                    else:
                        rep = record_retrieval(db, args.project_id, args.study_id, RetrievalStatus.NOT_RETRIEVED, reason=args.not_retrieved)
                    _print_json({"report_id": rep.report_id, "retrieval_status": rep.retrieval_status.value, "pdf_path": rep.pdf_path})
                    return 0
                if args.screen_cmd == "decide":
                    ev, dstate = submit_human_screening_decision(
                        db,
                        args.project_id,
                        args.reviewer_id,
                        ScreeningStage(args.stage),
                        ScreeningVerdict(args.decision),
                        study_id=args.study_id,
                        rule_code=args.rule_code,
                        rationale=args.rationale,
                    )
                    _print_json({"event": ev.model_dump(), "state": dstate.state.value})
                    return 0
                ev, dstate = submit_adjudication(
                    db,
                    args.project_id,
                    args.reviewer_id,
                    ScreeningStage(args.stage),
                    ScreeningVerdict(args.decision),
                    study_id=args.study_id,
                    rule_code=args.rule_code,
                    rationale=args.rationale,
                )
                _print_json({"event": ev.model_dump(), "state": dstate.state.value})
                return 0
            except (FileNotFoundError, ValueError) as exc:
                print(json.dumps({"error": str(exc)}), file=sys.stderr)
                return 2

        if args.command == "prisma":
            project = _require_project(db, args.project_id)
            counts = compute_prisma_counts(db, project.project_id)
            if args.json_out:
                export_prisma_json(counts, args.json_out)
            if args.svg_out:
                export_prisma_svg(counts, args.svg_out, title=f"PRISMA 2020 — {project.title}")
            _print_json(counts.model_dump())
            return 0

        if args.command == "analyze":
            _require_project(db, args.project_id)
            try:
                if args.analyze_cmd == "history":
                    hist = list_analysis_history(db, args.project_id)
                    _print_json([{"analysis_id": h.analysis_id, "created_at": h.created_at, "outcome": h.config.outcome_name, "measure": h.config.effect_measure.value, "estimator": h.config.estimator.value, "k_included": h.k_included} for h in hist])
                    return 0
                if args.analyze_cmd == "reproduce":
                    hist_map = {h.analysis_id: h for h in list_analysis_history(db, args.project_id)}
                    prev = hist_map.get(args.analysis_id)
                    if prev is None:
                        print(json.dumps({"error": f"Analysis '{args.analysis_id}' not found."}), file=sys.stderr)
                        return 2
                    re_res = reproduce_analysis(prev)
                    _print_json(re_res.model_dump())
                    return 0
                if args.from_extraction:
                    o_type = OutcomeType(args.outcome_type)
                    field_map = guess_field_map(db.list_extraction_fields(args.project_id), args.outcome_name, o_type)
                    build = build_study_inputs(db, args.project_id, args.outcome_name, o_type, field_map)
                    for issue in build.issues:
                        print(issue, file=sys.stderr)
                    studies = build.studies
                else:
                    raw_rows = json.loads(Path(args.input).read_text(encoding="utf-8"))
                    studies = [StudyInput.model_validate(row) for row in raw_rows]
                cfg = MetaAnalysisConfig(
                    outcome_name=args.outcome_name,
                    outcome_type=OutcomeType(args.outcome_type),
                    effect_measure=EffectMeasure(args.measure),
                    **({"estimator": Estimator(args.estimator)} if args.estimator else {}),
                    zero_event_method=ZeroEventMethod(args.zero_event),
                    ci_method=args.ci_method,
                    require_human_verified=not args.allow_unverified,
                )
                result = run_meta_analysis(studies, cfg, project_id=args.project_id)
                save_analysis_result(db, args.project_id, result)
                payload = result.model_dump()
                if args.out_dir:
                    payload["exported_files"] = export_analysis_bundle(result, args.out_dir)
                _print_json(payload)
                return 0
            except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
                print(json.dumps({"error": str(exc)}), file=sys.stderr)
                return 2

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
