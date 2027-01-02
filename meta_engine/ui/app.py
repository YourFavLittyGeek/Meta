"""Streamlit UI for meta_engine (thin view layer over Phases 1–5 services).

Shares the exact same backend services and validation rules as `meta_engine/cli.py`.
Contains zero direct SQL writes.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import streamlit as st
import streamlit.components.v1 as components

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
    Criteria,
    Criterion,
    ExtractionField,
    FieldDataType,
    PICO,
    Project,
    Report,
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
    render_prisma_svg,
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
from meta_engine.pipeline.fulltext import (
    add_standalone_pdf,
    add_study_pdf,
    decide,
    list_fulltext_items,
    record_retrieval,
    resolve_pdf_path,
)
from meta_engine.pipeline.pdf_parser import ParsedDocument, PDFProcessingError, parse_pdf
from meta_engine.analysis import (
    EffectMeasure,
    Estimator,
    MetaAnalysisConfig,
    OutcomeType,
    StudyInput,
    ZeroEventMethod,
    export_analysis_bundle,
    format_effect,
    list_analysis_history,
    render_forest_plot_svg,
    render_funnel_plot_svg,
    run_meta_analysis,
    save_analysis_result,
)
from meta_engine.analysis.dataset import (
    OPTIONAL_ROLES,
    OUTCOME_ROLES,
    build_study_inputs,
    create_outcome_fields,
    guess_field_map,
    list_standalone_reports,
)
from meta_engine.pipeline.screener import (
    derive_screening_state,
    get_screening_history,
    screen_abstracts,
    submit_adjudication,
)


def _parse_rules(text: str, kind: str) -> list[Criterion]:
    rules: list[Criterion] = []
    for line in text.splitlines():
        raw = line.strip()
        if not raw:
            continue
        if ":" in raw:
            code, desc = raw.split(":", 1)
            code, desc = code.strip(), desc.strip()
        else:
            prefix = "I" if kind == "include" else "E"
            code, desc = f"{prefix}{len(rules) + 1}", raw
        if code and desc:
            rules.append(Criterion(code=code, kind=kind, description=desc))  # type: ignore[arg-type]
    return rules


def _format_rules(rules: list[Criterion]) -> str:
    return "\n".join(f"{r.code}: {r.description}" for r in rules)


def _render_tab_protocol(db: Database) -> Project | None:
    st.header("1. Protocol Setup & Version History")
    projects = db.list_projects()
    options = ["+ Create New Project"] + [f"{p.title} ({p.project_id[:8]})" for p in projects]
    choice = st.selectbox("Select project", options, key="proj_selector")
    is_new = choice == "+ Create New Project"
    active = None if is_new else projects[options.index(choice) - 1]

    if active is not None:
        ov = get_project_overview(db, active.project_id)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Protocol Versions", ov["protocol_versions"])
        c2.metric("Search Runs (Incomplete)", f"{ov['search_runs']} ({ov['incomplete_search_runs']})")
        c3.metric("Raw Records / Reports", f"{ov['raw_records']} / {ov['reports']}")
        c4.metric("Canonical Studies", ov["canonical_studies"])

    current = PICO() if active is None else active.pico
    framework = st.radio(
        "Question type",
        list(FRAMEWORKS),
        index=list(FRAMEWORKS).index(current.framework),
        format_func=lambda v: f"{FRAMEWORKS[v]['name']}: {FRAMEWORKS[v]['about']}",
        key=f"framework_{active.project_id if active else 'new'}",
    )
    with st.form("protocol_form"):
        title = st.text_input("Project Title", value="" if is_new else active.title)  # type: ignore[union-attr]
        rq = st.text_area("Research Question", value="" if is_new else active.research_question, height=80)  # type: ignore[union-attr]
        col1, col2 = st.columns(2)
        elements: dict[str, str] = {}
        with col1:
            for e in FRAMEWORKS[framework]["elements"]:
                elements[e["field"]] = st.text_input(
                    f"{e['label']} ({e['letter']})", value=getattr(current, e["field"]),
                    help=None if e["field"] in FRAMEWORKS[framework]["searched"] else "Used for screening only. It is left out of the search because abstracts often omit it.",
                )
        with col2:
            sy = st.number_input("Start Year", min_value=1900, max_value=2100, value=2015 if is_new else (active.pico.start_year or 2015))  # type: ignore[union-attr]
            ey = st.number_input("End Year", min_value=1900, max_value=2100, value=2026 if is_new else (active.pico.end_year or 2026))  # type: ignore[union-attr]
        inc_txt = st.text_area(
            "Inclusion Rules (one per line: CODE: description)",
            value=("I1: Reports the number with the condition and the number assessed" if framework == "cocopop" else "I1: Randomized controlled trial") if is_new else _format_rules(active.criteria.inclusion),  # type: ignore[union-attr]
        )
        exc_txt = st.text_area(
            "Exclusion Rules (one per line: CODE: description)",
            value="E1: Non-human or preclinical study" if is_new else _format_rules(active.criteria.exclusion),  # type: ignore[union-attr]
        )
        note = st.text_input("Amendment Note", value="Initial protocol" if is_new else "Protocol amendment")
        submitted = st.form_submit_button("Save Protocol Version")

    if submitted:
        if not title.strip():
            st.error("Project title is required.")
        else:
            pico = current.model_copy(update={"framework": framework, **elements, "start_year": int(sy), "end_year": int(ey)})
            criteria = Criteria(inclusion=_parse_rules(inc_txt, "include"), exclusion=_parse_rules(exc_txt, "exclude"))
            if is_new:
                active, pv = create_project_with_protocol(db, title=title, research_question=rq, pico=pico, criteria=criteria, amendment_note=note)
                st.success(f"Created project '{active.title}' with Protocol v{pv.version_number}.")
            else:
                active, pv = update_project_protocol(db, active.project_id, research_question=rq, pico=pico, criteria=criteria, amendment_note=note)  # type: ignore[union-attr]
                st.success(f"Saved immutable Protocol v{pv.version_number}.")

    if active is not None:
        versions = db.list_protocol_versions(active.project_id)
        if versions:
            with st.expander("Immutable Protocol Version History"):
                st.dataframe(
                    [
                        {
                            "version": v.version_number,
                            "created_at": v.created_at,
                            "note": v.amendment_note,
                            "research_question": v.research_question,
                        }
                        for v in versions
                    ],
                    use_container_width=True,
                )
    return active


def _render_tab_search(db: Database, project: Project) -> None:
    st.header("2. Search, Import & Deduplication")
    settings = get_settings()
    active_map = settings.active_api_connectors()

    st.subheader("Query Construction & Validation")
    include_cv = st.checkbox("Explicitly include controlled vocabulary ([Mesh] / Emtree /exp)", value=False)
    for src in DATABASES:
        tr = build_query_translation(project.pico, src, include_controlled_vocab=include_cv)
        with st.expander(f"{src.value.upper()} — API {'ON' if active_map.get(src.value) else 'OFF (use file import)'}"):
            st.code(tr.translated_query or "(empty query)", language="text")
            if not tr.is_valid:
                st.error("; ".join(tr.errors))
            for w in tr.warnings:
                st.warning(w)

    st.subheader("Execute API Search")
    col1, col2, col3 = st.columns([2, 1, 1])
    src_choice = col1.selectbox("Database", [s.value for s in DATABASES], key="fetch_src")
    max_rec = col2.number_input("Max records", min_value=1, max_value=1000, value=25, key="fetch_max")
    if col3.button("Run Search", key="btn_run_search"):
        src = SourceDB(src_choice)
        tr = build_query_translation(project.pico, src, include_controlled_vocab=include_cv)
        if not tr.is_valid:
            st.error(f"Fix query syntax errors first: {'; '.join(tr.errors)}")
        else:
            try:
                with st.spinner(f"Fetching from {src.value}..."):
                    if src == SourceDB.PUBMED:
                        with PubMedClient(settings=settings) as pm:
                            run, recs = pm.fetch_and_store(db, project.project_id, tr.translated_query, max_records=int(max_rec))
                    elif src == SourceDB.OPENALEX:
                        with OpenAlexClient(settings=settings) as oa:
                            run, recs = oa.fetch_and_store(db, project.project_id, tr.translated_query, max_records=int(max_rec))
                    elif src == SourceDB.EUROPEPMC:
                        with EuropePMCClient(settings=settings) as ep:
                            run, recs = ep.fetch_and_store(db, project.project_id, tr.translated_query, max_records=int(max_rec))
                    elif src == SourceDB.SCOPUS:
                        with ScopusConnector(settings=settings) as conn:
                            run, recs = conn.fetch_and_store(db, project.project_id, tr.translated_query, max_records=int(max_rec))
                    elif src.value in EXTRA_CONNECTORS:
                        with EXTRA_CLIENTS[src](settings=settings) as conn:
                            run, recs = conn.fetch_and_store(db, project.project_id, tr.translated_query, max_records=int(max_rec))
                    elif src == SourceDB.WOS:
                        with WoSConnector(settings=settings) as conn:
                            run, recs = conn.fetch_and_store(db, project.project_id, tr.translated_query, max_records=int(max_rec))
                    else:
                        with EmbaseConnector(settings=settings) as conn:
                            run, recs = conn.fetch_and_store(db, project.project_id, tr.translated_query, max_records=int(max_rec))
                if run.status.value == "complete" and not run.is_partial:
                    st.success(f"COMPLETE: retrieved {len(recs)} / {run.raw_hit_count} records.")
                else:
                    st.warning(
                        f"Status={run.status.value.upper()} (is_partial={run.is_partial}): "
                        f"retrieved {run.retrieved_count} / {run.raw_hit_count}. "
                        f"{run.error_details or ''}"
                    )
            except ConnectorDisabledError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"Search failed: {exc}")

    st.subheader("Import Bibliographic File (.ris / .nbib / .csv / .xlsx)")
    imp_src = st.selectbox("Source Database", [s.value for s in SourceDB], key="imp_src")
    uploaded = st.file_uploader("Upload export file", type=["ris", "nbib", "csv", "xlsx"])
    if uploaded is not None and st.button("Import File"):
        suffix = Path(uploaded.name).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(uploaded.getvalue())
            tmp_path = Path(tmp.name)
        try:
            run, recs = import_records_from_path(db, project.project_id, tmp_path, imp_src)
            st.success(f"Imported {len(recs)} records from {uploaded.name} (run {run.run_id[:8]}).")
        finally:
            tmp_path.unlink(missing_ok=True)

    st.subheader("Search History & Completeness")
    runs = get_search_history(db, project.project_id)
    if runs:
        st.dataframe(
            [
                {
                    "run_id": r.run_id[:8],
                    "db": r.source_db.value,
                    "method": r.method.value,
                    "status": r.status.value,
                    "is_partial": r.is_partial,
                    "total_reported": r.raw_hit_count,
                    "retrieved": r.retrieved_count,
                    "imported": r.imported_count,
                    "error": r.error_details or "",
                }
                for r in runs
            ],
            use_container_width=True,
        )
    else:
        st.info("No search runs recorded yet.")

    st.subheader("Deduplication & Candidate Review")
    auto_fuzzy = st.checkbox("Auto-merge high-confidence fuzzy matches (>= 92%)", value=False)
    if st.button("Run Deterministic Deduplication"):
        summary = deduplicate_project(db, project.project_id, auto_merge_fuzzy=auto_fuzzy)
        st.success(
            f"Processed {summary.raw_processed} records → {summary.canonical_count} canonical studies "
            f"({summary.duplicates_removed} merged, {summary.ambiguous_candidates} left for human review)."
        )

    cands = find_duplicate_candidates(db, project.project_id)
    if cands:
        st.write(f"Candidate duplicate pairs: **{len(cands)}**")
        if len(cands) > 25:
            st.info(f"Showing first 25 of {len(cands)} candidate pairs.")
        for c in cands[:25]:
            with st.expander(f"[{c.status.upper()}] {c.match_method} ({c.similarity_score:.1f}%) — {c.evidence.get('title_a', '')[:60]}"):
                st.json(c.evidence)
                b1, b2, b3 = st.columns(3)
                if b1.button("Confirm Merge", key=f"cnf_{c.pair_key}"):
                    confirm_duplicate_pair(db, project.project_id, c.record_a_id, c.record_b_id, reason="GUI confirmed")
                    st.rerun()
                if b2.button("Reject Pair", key=f"rej_{c.pair_key}"):
                    reject_duplicate_pair(db, project.project_id, c.record_a_id, c.record_b_id, reason="GUI rejected")
                    st.rerun()
                if b3.button("Split Record B", key=f"spl_{c.pair_key}"):
                    split_record_from_report(db, project.project_id, c.record_b_id, reason="GUI split")
                    st.rerun()


def _render_tab_screen(db: Database, project: Project) -> None:
    st.header("3. Dual-Reviewer Screening & Adjudication")
    settings = get_settings()
    is_local = settings.llm_provider == "ollama"
    provider_label = f"LOCAL ({settings.llm_provider})" if is_local else f"CLOUD ({settings.llm_provider})"
    st.info(f"Configured LLM provider: **{provider_label}**. AI outputs are *proposals only* and never count as completed human screening.")

    consent = True if is_local else st.checkbox(
        "I explicitly authorize sending study abstracts to the configured external cloud LLM.",
        value=False,
        key="screen_cloud_consent",
    )
    if st.button("Run AI Screening Batch (Proposals Only)"):
        try:
            summary = screen_abstracts(db, project.project_id, settings=settings, cloud_consent_granted=consent, twice=settings.screen_twice)
            st.success(f"Screened {summary.studies_screened} studies ({summary.batches_completed} batches). Unresolved: {len(summary.unresolved_study_ids)}.")
        except CloudLLMConsentError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Screening failed: {exc}")

    # Reviewer management
    reviewers = db.list_reviewers(project.project_id)
    with st.expander("Manage Reviewers"):
        with st.form("add_reviewer"):
            rname = st.text_input("Reviewer Name")
            rrole = st.selectbox("Role", [r.value for r in ReviewerRole if r != ReviewerRole.AI_ASSISTANT])
            if st.form_submit_button("Add Reviewer") and rname.strip():
                db.create_reviewer(Reviewer(project_id=project.project_id, display_name=rname.strip(), role=ReviewerRole(rrole)))
                st.rerun()

    studies = db.list_canonical_studies(project.project_id)
    if not studies:
        st.info("No canonical studies yet. Run search/import and deduplication first.")
        return

    rows = []
    for s in studies:
        state = derive_screening_state(
            get_screening_history(db, project.project_id, study_id=s.study_id, stage=ScreeningStage.ABSTRACT)
        ).state
        rows.append({"study_id": s.study_id[:8], "title": s.title[:80], "screening_state": state.value, "status": s.status.value})
    st.dataframe(rows, use_container_width=True)

    human_reviewers = [r for r in reviewers if not r.is_ai]
    if human_reviewers:
        st.subheader("Record Human Decision / Adjudication")
        sel_study = st.selectbox("Study", studies, format_func=lambda s: f"{s.title[:70]} ({s.study_id[:8]})", key="scr_study")
        sel_rev = st.selectbox("Reviewer", human_reviewers, format_func=lambda r: f"{r.display_name} ({r.role.value})", key="scr_rev")
        verdict = st.selectbox("Decision", [v.value for v in ScreeningVerdict], key="scr_verdict")
        rule_code = st.text_input("Rule Code (required for exclusions)", key="scr_rule")
        rationale = st.text_input("Rationale", key="scr_rat")
        c1, c2 = st.columns(2)
        if c1.button("Submit Reviewer Decision"):
            try:
                decide(
                    db,
                    project.project_id,
                    sel_rev.reviewer_id,
                    ScreeningStage.ABSTRACT,
                    ScreeningVerdict(verdict),
                    sel_study.study_id,
                    rule_code=rule_code or None,
                    rationale=rationale,
                )
                st.toast("Decision saved. Submitting again replaces it.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        if c2.button("Submit Final Adjudication"):
            try:
                submit_adjudication(
                    db,
                    project.project_id,
                    sel_rev.reviewer_id,
                    ScreeningStage.ABSTRACT,
                    ScreeningVerdict(verdict),
                    study_id=sel_study.study_id,
                    rule_code=rule_code or None,
                    rationale=rationale,
                )
                st.success("Adjudication recorded.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def _show_svg(svg: str) -> None:
    """Show a chart at its own height, so long diagrams are not cut off."""
    height = re.search(r'<svg[^>]*\sheight="(\d+)', svg)
    components.html(svg, height=int(height.group(1)) + 20 if height else 620, scrolling=True)


@st.cache_data(show_spinner="Reading PDF...", max_entries=20)
def _parse_stored_pdf(path: str) -> ParsedDocument:
    """Stored PDFs never change (their name includes a content hash), so parsing once is enough."""
    return parse_pdf(path)


def _render_page_reader(doc: ParsedDocument, key: str) -> None:
    if doc.ocr_needed_pages:
        st.warning(f"Little or no text on page(s) {', '.join(map(str, doc.ocr_needed_pages))}. They may be scanned images, so check them in the PDF itself.")
    page = st.number_input("Page", min_value=1, max_value=max(1, doc.total_pages), value=1, key=f"page_{key}")
    st.text_area("Page text", doc.page_text(int(page)) or "(no text on this page)", height=320, key=f"text_{key}_{page}")


def _render_tab_fulltext(db: Database, project: Project) -> None:
    st.header("4. Full-Text Review")
    items = list_fulltext_items(db, project.project_id)
    if not items:
        st.info("No studies have passed abstract screening yet.")
        return

    st.dataframe(
        [
            {
                "study": i.study.title[:80],
                "year": i.study.year,
                "full text": i.retrieval.value.replace("_", " "),
                "pdf": "stored" if i.report and i.report.pdf_path else "",
                "decision": i.state.effective_decision.value if i.state.effective_decision else "",
            }
            for i in items
        ],
        use_container_width=True,
    )
    ids = [i.study.study_id for i in items]
    by_id = {i.study.study_id: i for i in items}
    chosen = st.selectbox("Study", ids, format_func=lambda sid: by_id[sid].study.title[:90], key="ft_study")
    item = by_id[chosen]
    st.caption(" | ".join(x for x in (item.study.journal, f"doi:{item.study.doi}" if item.study.doi else None, f"PMID {item.study.pmid}" if item.study.pmid else None) if x))

    left, right = st.columns(2)
    with left:
        st.subheader("Full text")
        upload = st.file_uploader("PDF", type=["pdf"], key=f"ft_pdf_{chosen}")
        if upload is not None and st.button("Save PDF", key="ft_save"):
            try:
                add_study_pdf(db, project.project_id, chosen, upload.getvalue())
                st.toast("PDF saved.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        if item.retrieval != RetrievalStatus.RETRIEVED:
            if st.button("I have it, without a PDF", key="ft_have"):
                record_retrieval(db, project.project_id, chosen, RetrievalStatus.RETRIEVED)
                st.rerun()
            reason = st.text_input("Reason it could not be retrieved", key=f"ft_reason_{chosen}")
            if st.button("Mark as not retrieved", key="ft_missing"):
                try:
                    record_retrieval(db, project.project_id, chosen, RetrievalStatus.NOT_RETRIEVED, reason=reason)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    with right:
        st.subheader("Decision")
        reviewers = [r for r in db.list_reviewers(project.project_id) if not r.is_ai]
        if not reviewers:
            st.info("Add yourself as a reviewer in the screening tab first.")
        elif item.retrieval != RetrievalStatus.RETRIEVED:
            st.info("Add the PDF, or mark the full text as retrieved, before deciding.")
        else:
            reviewer = st.selectbox("Reviewer", reviewers, format_func=lambda r: r.display_name, key="ft_rev")
            verdict = st.radio("Decision", ["include", "exclude", "uncertain"], horizontal=True, key="ft_verdict")
            rules = project.criteria.exclusion
            code = None
            if verdict == "exclude":
                if rules:
                    code = st.selectbox("Reason", [r.code for r in rules], format_func=lambda c: next(f"{r.code}: {r.description}" for r in rules if r.code == c), key="ft_code")
                else:
                    code = st.text_input("Reason", key="ft_code_text")
            note = st.text_input("Note (optional)", key=f"ft_note_{chosen}")
            if st.button("Save decision", key="ft_decide"):
                try:
                    decide(
                        db, project.project_id, reviewer.reviewer_id, ScreeningStage.FULLTEXT, ScreeningVerdict(verdict),
                        chosen, rule_code=code or None, rationale=note or None,
                    )
                    st.toast("Decision saved. Saving again replaces it.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    path = resolve_pdf_path(db, item.report) if item.report else None
    if path is not None:
        try:
            _render_page_reader(_parse_stored_pdf(str(path)), f"ft_{chosen}")
        except PDFProcessingError as exc:
            st.error(str(exc))
    elif item.report and item.report.pdf_path:
        st.error(f"The stored PDF is missing: {item.report.pdf_path}. Save it again.")


def _render_tab_extraction(db: Database, project: Project) -> None:
    st.header("5. Data Extraction")
    settings = get_settings()
    is_local = settings.llm_provider == "ollama"
    provider_label = f"LOCAL ({settings.llm_provider})" if is_local else f"CLOUD ({settings.llm_provider})"
    st.info(f"Configured LLM provider: **{provider_label}**. AI extractions are *proposals only* and never overwrite human-verified values.")

    fields = db.list_extraction_fields(project.project_id)
    with st.expander("Define Extraction Schema Field"):
        with st.form("add_field"):
            fname = st.text_input("Field Name")
            ftype = st.selectbox("Type", [t.value for t in FieldDataType])
            funit = st.text_input("Unit (optional, e.g. mmHg or iso_date)")
            fallowed = st.text_input("Allowed values (comma-separated, optional)")
            if st.form_submit_button("Add Field") and fname.strip():
                db.create_extraction_field(
                    ExtractionField(
                        project_id=project.project_id,
                        name=fname.strip(),
                        data_type=FieldDataType(ftype),
                        unit=funit.strip() or None,
                        allowed_values=[v.strip() for v in fallowed.split(",") if v.strip()],
                    )
                )
                st.rerun()

    with st.expander("Add the fields an outcome needs", expanded=not fields):
        o_name = st.text_input("Outcome", placeholder="Mortality at 12 months", key="tpl_outcome")
        o_type = st.selectbox("Type of result", list(OUTCOME_ROLES), format_func=lambda o: o.value.replace("_", " "), key="tpl_type")
        st.caption("Adds: " + "; ".join(label for label, _ in OUTCOME_ROLES[o_type].values()))
        if st.button("Add fields", key="tpl_add"):
            try:
                create_outcome_fields(db, project.project_id, o_name, o_type)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    with st.expander("Add a PDF that did not come from a search"):
        st.caption("For extraction-only work. These papers are not counted in PRISMA.")
        loose = st.file_uploader("PDF", type=["pdf"], key="loose_pdf")
        loose_title = st.text_input("Title", value=Path(loose.name).stem if loose else "", key=f"loose_title_{loose.name if loose else ''}")
        if loose is not None and st.button("Add paper", key="loose_add"):
            try:
                add_standalone_pdf(db, project.project_id, loose_title or loose.name, loose.getvalue())
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    if not fields:
        return
    papers: dict[str, tuple[str, Report]] = {}
    for item in list_fulltext_items(db, project.project_id):
        if item.report and item.report.pdf_path and item.state.effective_decision != ScreeningVerdict.EXCLUDE:
            papers[item.report.report_id] = (item.study.title, item.report)
    for rep in list_standalone_reports(db, project.project_id):
        papers[rep.report_id] = (f"{rep.title} (added directly)", rep)
    if not papers:
        st.info("Save a PDF in the Full Text tab first.")
        return

    report_id = st.selectbox("Paper", list(papers), format_func=lambda rid: papers[rid][0][:90], key="ext_paper")
    report = papers[report_id][1]
    path = resolve_pdf_path(db, report)
    if path is None:
        st.error(f"The stored PDF is missing: {report.pdf_path}. Save it again in the Full Text tab.")
        return
    try:
        parsed_doc = _parse_stored_pdf(str(path))
    except PDFProcessingError as exc:
        st.error(str(exc))
        return

    ext_consent = True if is_local else st.checkbox(
        "I explicitly authorize sending full-text PDF text to the configured external cloud LLM.",
        value=False,
        key="extract_cloud_consent",
    )
    if st.button("Propose values with AI", key="ext_ai"):
        try:
            with st.spinner("Extracting..."):
                res = extract_report_data(
                    db, project.project_id, report_id, parsed_doc, settings=settings, cloud_consent_granted=ext_consent
                )
            st.success(
                f"Proposed {len(res.versions_created)} values. {len(res.preserved_verified_fields)} verified values kept; "
                f"{len(res.conflicting_fields)} proposals disagree with them."
            )
        except Exception as exc:
            st.error(f"Extraction failed: {exc}")

    effective = {f.field_id: db.get_effective_extraction_value(project.project_id, f.field_id, report_id=report_id) for f in fields}
    st.dataframe(
        [
            {
                "field": f.name,
                "value": eff.raw_value if eff else None,
                "verified": bool(eff and eff.is_human_verified),
                "page": eff.page_number if eff else None,
                "quote": eff.source_quote if eff else None,
            }
            for f in fields
            for eff in [effective[f.field_id]]
        ],
        use_container_width=True,
    )

    left, right = st.columns(2)
    with left:
        _render_page_reader(parsed_doc, f"ext_{report_id}")
    with right:
        reviewers = [r for r in db.list_reviewers(project.project_id) if not r.is_ai]
        if not reviewers:
            st.info("Add yourself as a reviewer in the screening tab first.")
            return
        by_field = {f.field_id: f for f in fields}
        field_id = st.selectbox("Field", list(by_field), format_func=lambda fid: by_field[fid].name, key="ext_field")
        eff = effective[field_id]
        # The version in the key refreshes the boxes whenever the stored value changes
        key = f"{report_id}_{field_id}_{eff.version_id if eff else 'new'}"
        reviewer = st.selectbox("Checked by", reviewers, format_func=lambda r: r.display_name, key="ext_rev")
        value = st.text_input("Value", value=(eff.raw_value or "") if eff else "", key=f"v_{key}")
        quote = st.text_area("Exact quote from the paper", value=(eff.source_quote or "") if eff else "", key=f"q_{key}")
        start_page = eff.page_number if eff and eff.page_number else 1
        page = st.number_input("Page of the quote", min_value=1, max_value=max(parsed_doc.total_pages, start_page), value=start_page, key=f"p_{key}")
        if st.button("Verify value", key="ext_verify"):
            if not value.strip():
                st.error("Enter the value, or 'not reported'.")
                return
            try:
                record_human_verification(
                    db,
                    project.project_id,
                    field_id,
                    reviewer.reviewer_id,
                    report_id=report_id,
                    raw_value=value,
                    source_quote=quote or None,
                    page_number=int(page),
                    parsed_doc=parsed_doc,
                )
                st.toast(f"Verified {by_field[field_id].name}.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def _render_tab_export(db: Database, project: Project) -> None:
    st.header("6. PRISMA 2020 & Exports")
    counts = compute_prisma_counts(db, project.project_id)
    st.write(f"**Flow Status:** `{counts.flow_status}` | **Reconciles:** `{counts.reconciles}` | **Complete:** `{counts.is_complete}`")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Records Identified", counts.identified_total)
    c2.metric("Duplicates Removed", counts.duplicates_removed)
    c3.metric("Reports Assessed (FT)", counts.fulltext_assessed)
    c4.metric("Studies Included", counts.included_final)
    for w in counts.warnings:
        st.warning(w)
    svg = render_prisma_svg(counts, title=f"PRISMA 2020 — {project.title}")
    _show_svg(svg)

    if st.button("Generate Export Bundle"):
        out_dir = Path("data/exports") / project.project_id[:8]
        out_dir.mkdir(parents=True, exist_ok=True)
        export_prisma_json(counts, out_dir / "prisma_counts.json")
        export_prisma_svg(counts, out_dir / "prisma_flow.svg", title=f"PRISMA 2020 — {project.title}")
        export_analysis_csv(db, project.project_id, out_dir / "analysis_dataset.csv")
        export_analysis_excel(db, project.project_id, out_dir / "analysis_dataset.xlsx")
        export_provenance_workbook(db, project.project_id, out_dir / "provenance_audit_workbook.xlsx")
        st.success(f"Exported all files atomically to `{out_dir}`.")


def _render_tab_db(db: Database) -> None:
    st.header("8. Database Backup, Restore & Integrity")
    db_path = db.db_path
    if st.button("Run Integrity Check"):
        res = verify_db_integrity(db_path)
        if res["ok"]:
            st.success(f"Database OK (user_version={res['user_version']}, sha256={res['sha256'][:12]}...)")
        else:
            st.error(f"Integrity issues found: {res}")

    backup_out = st.text_input("Backup output path", value=str(db_path.parent / "backups" / "manual_backup.db"))
    if st.button("Create Verified Backup"):
        info = backup_project_db(db_path, backup_out)
        st.success(f"Backup created & verified: {info}")

    restore_src = st.text_input("Restore from backup path", value="")
    confirm_ow = st.checkbox("Confirm overwriting existing database (creates safety pre-restore backup)", value=False)
    if st.button("Restore Backup"):
        if not restore_src.strip():
            st.error("Enter a valid backup file path before restoring.")
        else:
            try:
                db.close()
                res = restore_project_db(restore_src, db_path, confirm_overwrite=confirm_ow)
                st.success(f"Restored successfully: {res}")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))


def _render_dataset_builder(db: Database, project: Project, outcome: str, outcome_type: OutcomeType) -> list[StudyInput] | None:
    fields = db.list_extraction_fields(project.project_id)
    names = {f.field_id: f.name for f in fields}
    guess = guess_field_map(fields, outcome, outcome_type)
    roles = {**OUTCOME_ROLES[outcome_type], **OPTIONAL_ROLES}
    mapping: dict[str, str] = {}
    cols = st.columns(3)
    for n, (role, (label, _)) in enumerate(roles.items()):
        options = [None, *names]
        picked = cols[n % 3].selectbox(
            label + (" (optional)" if role in OPTIONAL_ROLES else ""),
            options,
            index=options.index(guess.get(role)),
            format_func=lambda fid: names[fid] if fid else "Choose a field",
            key=f"map_{outcome}_{outcome_type.value}_{role}",
        )
        if picked:
            mapping[role] = picked
    loose = list_standalone_reports(db, project.project_id)
    include_loose = bool(loose) and st.checkbox(f"Include {len(loose)} paper(s) added directly, which are not in PRISMA", value=False)
    try:
        build = build_study_inputs(db, project.project_id, outcome, outcome_type, mapping, include_standalone=include_loose)
    except ValueError as exc:
        st.info(str(exc))
        return None
    for issue in build.issues:
        st.warning(issue)
    if not build.studies:
        st.info("No included studies yet. Include them in the Full Text tab first.")
        return None
    st.dataframe(
        [{"study": s.label, "verified": s.human_verified, **{lbl: getattr(s, role) for role, (lbl, _) in roles.items() if role in mapping}} for s in build.studies],
        use_container_width=True,
    )
    return build.studies


def _render_tab_meta_analysis(db: Database, project: Project) -> None:
    st.header("7. Statistical Meta-Analysis")
    from_values = st.radio(
        "Data", ["My extracted values", "Upload JSON"], horizontal=True, key="ma_source"
    ) == "My extracted values"
    col1, col2, col3, col4 = st.columns(4)
    # Fields made for an outcome are named "<outcome>: <label>", so the first one gives a useful default
    known = [f.name.rsplit(": ", 1)[0] for f in db.list_extraction_fields(project.project_id) if ": " in f.name]
    outcome_name = col1.text_input("Outcome Name", value=known[0] if known else "Primary Outcome")
    types = [o.value for o in OutcomeType]
    outcome_type = col2.selectbox(
        "Outcome Type", types, index=types.index("proportion") if project.pico.one_group else 0, key="ma_type"
    )
    valid_measures = {
        "binary": ["OR", "RR", "RD"],
        "continuous": ["MD", "SMD", "HEDGES_G"],
        "time_to_event": ["HR"],
        "proportion": ["PLOGIT", "PFT"],
        "single_mean": ["MEAN"],
    }[outcome_type]
    measure_names = {
        "PLOGIT": "Proportion (logit)",
        "PFT": "Proportion (Freeman-Tukey)",
        "MEAN": "Mean",
    }
    measure = col3.selectbox("Effect Measure", valid_measures, format_func=lambda m: measure_names.get(m, m))
    needed = {
        "binary": "events_treat, total_treat, events_ctrl, total_ctrl",
        "continuous": "mean_treat, sd_treat, n_treat, mean_ctrl, sd_ctrl, n_ctrl",
        "time_to_event": "hr with ci_lower_hr and ci_upper_hr, or log_hr with se_log_hr",
        "proportion": "events, total",
        "single_mean": "mean, sd, n",
    }[outcome_type]
    studies: list[StudyInput] | None = None
    if from_values:
        studies = _render_dataset_builder(db, project, outcome_name, OutcomeType(outcome_type))
    estimators = ["GLMM", "REML", "DL", "FE"] if measure == "PLOGIT" else ["REML", "DL", "FE"]
    estimator = col4.selectbox("Estimator", estimators)
    hksj = estimator in ("REML", "DL") and st.checkbox("Hartung-Knapp confidence interval (recommended for random effects)", value=True)
    zero_ev = st.selectbox("Zero-Event Method", [z.value for z in ZeroEventMethod])
    req_verified = st.checkbox("Require human-verified data only (recommended)", value=True)
    uploaded = None
    if not from_values:
        st.caption(f"Each row needs study_id, label, {needed}, and human_verified: true once you have checked it.")
        uploaded = st.file_uploader("Upload StudyInput JSON", type=["json"], key="ma_json_upload")

    state_key = f"last_ma_result_{project.project_id}"
    if (studies or uploaded is not None) and st.button("Run Meta-Analysis"):
        try:
            if uploaded is not None:
                studies = [StudyInput.model_validate(r) for r in json.loads(uploaded.getvalue().decode("utf-8"))]
            cfg = MetaAnalysisConfig(
                outcome_name=outcome_name,
                outcome_type=OutcomeType(outcome_type),
                effect_measure=EffectMeasure(measure),
                estimator=Estimator(estimator),
                ci_method="hksj" if hksj else "normal",
                zero_event_method=ZeroEventMethod(zero_ev),
                require_human_verified=req_verified,
            )
            result = run_meta_analysis(studies, cfg, project_id=project.project_id)
            save_analysis_result(db, project.project_id, result)
            st.session_state[state_key] = result
            st.success(f"Analysis {result.analysis_id[:8]} completed (k={result.k_included}/{result.k_eligible}).")
        except Exception as exc:
            st.error(str(exc))

    result = st.session_state.get(state_key)
    if result is not None:
        pr = result.pooled_random
        pf = result.pooled_fixed
        m1, m2, m3, m4 = st.columns(4)
        em = result.config.effect_measure
        m1.metric(f"Random ({pr.estimator.value})", format_effect(em, pr.display_estimate))
        m2.metric("95% CI", f"[{format_effect(em, pr.display_ci_lower)}, {format_effect(em, pr.display_ci_upper)}]")
        m3.metric("I² / tau²", f"{pr.heterogeneity.i2:.1f}% / {pr.heterogeneity.tau2:.4f}")
        m4.metric("Fixed", format_effect(em, pf.display_estimate))
        if pr.display_pi_lower is not None and pr.display_pi_upper is not None:
            st.write(
                f"**95% prediction interval:** {format_effect(em, pr.display_pi_lower)} to "
                f"{format_effect(em, pr.display_pi_upper)}, the range expected for the true value in a new setting."
            )

        for w in result.warnings:
            st.warning(w)
        for ex in result.excluded_studies:
            st.warning(f"Not in this analysis: {ex.label}. {ex.reason}")
        st.subheader("Forest Plot")
        _show_svg(render_forest_plot_svg(result))
        st.subheader("Funnel Plot")
        _show_svg(render_funnel_plot_svg(result))
        st.caption(result.publication_bias.note)
        for note in result.limitations:
            st.caption(note)
        if st.button("Export Analysis Bundle"):
            out_dir = Path("data/exports") / project.project_id[:8] / f"analysis_{result.analysis_id[:8]}"
            files = export_analysis_bundle(result, out_dir)
            st.success(f"Exported: {files}")

    hist = list_analysis_history(db, project.project_id)
    if hist:
        with st.expander("Saved Immutable Analysis History"):
            st.dataframe(
                [
                    {
                        "analysis_id": h.analysis_id[:8],
                        "created_at": h.created_at,
                        "outcome": h.config.outcome_name,
                        "measure": h.config.effect_measure.value,
                        "estimator": h.config.estimator.value,
                        "k_included": h.k_included,
                        "pooled_random": round(h.pooled_random.display_estimate, 4),
                        "i2": round(h.pooled_random.heterogeneity.i2, 1),
                    }
                    for h in hist
                ],
                use_container_width=True,
            )


def main() -> None:
    st.set_page_config(page_title="Murph — Systematic Review Engine", layout="wide")
    st.title("Murph — Local-First Systematic Review & Meta-Analysis")
    settings = get_settings()
    with Database(settings.db_path) as db:
        tabs = st.tabs([
            "1. Protocol",
            "2. Search & Dedup",
            "3. Screen & Adjudicate",
            "4. Full Text",
            "5. Extract",
            "6. PRISMA & Export",
            "7. Meta-Analysis",
            "8. DB & Backup",
        ])
        with tabs[0]:
            active = _render_tab_protocol(db)
        if active is None:
            for t in tabs[1:7]:
                with t:
                    st.info("Select or create a project in Tab 1 first.")
        else:
            with tabs[1]:
                _render_tab_search(db, active)
            with tabs[2]:
                _render_tab_screen(db, active)
            with tabs[3]:
                _render_tab_fulltext(db, active)
            with tabs[4]:
                _render_tab_extraction(db, active)
            with tabs[5]:
                _render_tab_export(db, active)
            with tabs[6]:
                _render_tab_meta_analysis(db, active)
        with tabs[7]:
            _render_tab_db(db)


if __name__ == "__main__":
    main()
