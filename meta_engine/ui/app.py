"""Streamlit UI for meta_engine (decoupled from core business logic).

Run with:
    streamlit run meta_engine/ui/app.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from meta_engine.connectors.file_importer import import_records_from_path
from meta_engine.connectors.openalex import OpenAlexClient
from meta_engine.connectors.pubmed import PubMedClient
from meta_engine.connectors.query_builder import build_all_queries
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import (
    Criteria,
    Criterion,
    ExtractionField,
    FieldDataType,
    PICO,
    Project,
    ScreeningStage,
    ScreeningVerdict,
    SourceDB,
    StudyStatus,
)
from meta_engine.export.prisma import (
    compute_prisma_counts,
    render_prisma_svg,
)
from meta_engine.export.tabular import (
    build_analysis_dataframe,
    export_analysis_excel,
    export_provenance_workbook,
)
from meta_engine.pipeline.deduplicator import deduplicate_project
from meta_engine.pipeline.extractor import (
    extract_study_data,
    record_fulltext_decision,
    verify_extracted_value,
)
from meta_engine.pipeline.pdf_parser import parse_pdf
from meta_engine.pipeline.screener import apply_human_override, screen_abstracts


def _parse_rules(text: str, kind: str) -> list[Criterion]:
    rules: list[Criterion] = []
    prefix = "I" if kind == "include" else "E"
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        if ":" in stripped:
            code, desc = stripped.split(":", 1)
            rules.append(Criterion(code=code.strip(), kind=kind, description=desc.strip()))  # type: ignore[arg-type]
        else:
            rules.append(Criterion(code=f"{prefix}{idx}", kind=kind, description=stripped))  # type: ignore[arg-type]
    return rules


def _format_rules(rules: list[Criterion]) -> str:
    return "\n".join(f"{r.code}: {r.description}" for r in rules)


def _render_tab_protocol(db: Database) -> Project | None:
    st.subheader("1. Protocol Setup (PICO + Screening Rules)")
    projects = db.list_projects()

    col_sel, col_new = st.columns([2, 1])
    with col_new:
        new_title = st.text_input("New Project Title", placeholder="e.g., SGLT2i in Heart Failure")
        if st.button("Create Project", use_container_width=True) and new_title.strip():
            created = db.create_project(Project(title=new_title.strip()))
            st.session_state["active_project_id"] = created.project_id
            st.rerun()

    if not projects:
        st.info("Create a project to begin setting up your PICO protocol.")
        return None

    options = {p.project_id: f"{p.title} ({p.project_id[:6]})" for p in projects}
    default_id = st.session_state.get("active_project_id", projects[0].project_id)
    if default_id not in options:
        default_id = projects[0].project_id

    with col_sel:
        selected_id = st.selectbox(
            "Active Project",
            options=list(options.keys()),
            index=list(options.keys()).index(default_id),
            format_func=lambda pid: options[pid],
        )
    st.session_state["active_project_id"] = selected_id
    project = db.get_project(selected_id)
    if project is None:
        return None

    with st.form("protocol_form"):
        rq = st.text_area("Research Question", value=project.research_question)
        c1, c2 = st.columns(2)
        with c1:
            pop = st.text_input("Population (P)", value=project.pico.population)
            comp = st.text_input("Comparison (C)", value=project.pico.comparison)
            start_year = st.number_input(
                "Start Year (0 = none)", min_value=0, max_value=2100, value=project.pico.start_year or 0
            )
        with c2:
            interv = st.text_input("Intervention (I)", value=project.pico.intervention)
            outcome = st.text_input("Outcome (O)", value=project.pico.outcome)
            end_year = st.number_input(
                "End Year (0 = none)", min_value=0, max_value=2100, value=project.pico.end_year or 0
            )

        inc_text = st.text_area(
            "Inclusion Criteria (one per line, e.g. `I1: Randomized controlled trial`)",
            value=_format_rules(project.criteria.inclusion),
            height=110,
        )
        exc_text = st.text_area(
            "Exclusion Criteria (one per line, e.g. `E1: Animal or in-vitro study`)",
            value=_format_rules(project.criteria.exclusion),
            height=110,
        )

        if st.form_submit_button("Save Protocol"):
            updated_pico = PICO(
                population=pop.strip(),
                intervention=interv.strip(),
                comparison=comp.strip(),
                outcome=outcome.strip(),
                start_year=int(start_year) if start_year else None,
                end_year=int(end_year) if end_year else None,
            )
            updated_criteria = Criteria(
                inclusion=_parse_rules(inc_text, "include"),
                exclusion=_parse_rules(exc_text, "exclude"),
            )
            db.conn.execute(
                "UPDATE projects SET research_question=?, pico_json=?, criteria_json=? WHERE project_id=?",
                (rq.strip(), updated_pico.model_dump_json(), updated_criteria.model_dump_json(), project.project_id),
            )
            db.conn.commit()
            st.success("Protocol saved to SQLite.")
            st.rerun()

    return project


def _render_tab_search(db: Database, project: Project) -> None:
    st.subheader("2. Search Strings, Automated APIs & File Import")
    settings = get_settings()
    active_map = settings.active_api_connectors()

    st.markdown("#### Connector Status")
    status_cols = st.columns(len(active_map))
    for col, (name, is_on) in zip(status_cols, active_map.items()):
        badge = "ON" if is_on else "LOCKED (File Import ON)"
        col.metric(name.upper(), badge)

    st.markdown("#### Generated Boolean Queries (Always ON for all 5 databases)")
    queries = build_all_queries(project.pico)
    for src, q_str in queries.items():
        with st.expander(f"{src.value.upper()} Query", expanded=(src in (SourceDB.PUBMED, SourceDB.OPENALEX))):
            st.code(q_str or "(Add PICO terms in Tab 1 to generate query)", language="text")

    st.divider()
    col_api, col_file = st.columns(2)

    with col_api:
        st.markdown("#### Automated Fetch (Default-ON Free APIs)")
        max_records = st.number_input("Max Records per API Run", min_value=5, max_value=5000, value=25, step=5)
        if st.button("Fetch from PubMed", disabled=not active_map["pubmed"], use_container_width=True):
            try:
                with PubMedClient(settings=settings) as pm:
                    run, recs = pm.fetch_and_store(
                        db, project.project_id, queries[SourceDB.PUBMED], max_records=int(max_records)
                    )
                st.success(f"PubMed: fetched {len(recs)} records (total hits: {run.raw_hit_count}).")
            except Exception as exc:
                st.error(f"PubMed fetch failed: {exc}")

        if st.button("Fetch from OpenAlex", disabled=not active_map["openalex"], use_container_width=True):
            try:
                with OpenAlexClient(settings=settings) as oa:
                    run, recs = oa.fetch_and_store(
                        db, project.project_id, queries[SourceDB.OPENALEX], max_records=int(max_records)
                    )
                    if oa.last_warning:
                        st.warning(oa.last_warning)
                st.success(f"OpenAlex: fetched {len(recs)} records (total hits: {run.raw_hit_count}).")
            except Exception as exc:
                st.error(f"OpenAlex fetch failed: {exc}")

    with col_file:
        st.markdown("#### File Import (`.ris`, `.nbib`, `.csv`, `.xlsx`)")
        import_db = st.selectbox("Source Database", options=[db_e.value for db_e in SourceDB], index=2)
        uploaded = st.file_uploader("Upload Export File", type=["ris", "nbib", "csv", "xlsx"])
        if uploaded is not None and st.button("Import File", use_container_width=True):
            suffix = Path(uploaded.name).suffix
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(uploaded.getvalue())
                tmp_path = Path(tmp.name)
            try:
                run, recs = import_records_from_path(db, project.project_id, tmp_path, import_db)
                st.success(f"Imported {len(recs)} records from `{uploaded.name}` into {import_db.upper()}.")
            except Exception as exc:
                st.error(f"Import failed: {exc}")
            finally:
                tmp_path.unlink(missing_ok=True)

    st.divider()
    raw_count = len(db.list_raw_records(project.project_id))
    canon_count = len(db.list_canonical_studies(project.project_id))
    st.markdown(f"**Records in SQLite:** {raw_count} raw | {canon_count} canonical studies")
    if st.button("Run Multi-Pass Deduplication", type="primary"):
        summary = deduplicate_project(db, project.project_id)
        st.success(
            f"Processed {summary.raw_processed} new raw records -> "
            f"{summary.canonical_count} canonical studies ({summary.duplicates_removed} duplicates removed). "
            f"Breakdown: {summary.by_method}"
        )


def _render_tab_screen(db: Database, project: Project) -> None:
    st.subheader("3. Abstract Screening Queue (3-State High-Recall + Human Override)")
    settings = get_settings()

    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        st.caption(f"Provider: `{settings.llm_provider}`")
    with c2:
        batch_size = st.slider("Batch size (abstracts/call)", min_value=5, max_value=15, value=12)
    with c3:
        if st.button("Run Batched AI Screening", type="primary", use_container_width=True):
            prog = st.progress(0.0, text="Starting checkpointed screening...")
            try:
                def _cb(done: int, total: int, screened: int) -> None:
                    prog.progress(done / max(total, 1), text=f"Batch {done}/{total} ({screened} screened)")

                summary = screen_abstracts(
                    db,
                    project.project_id,
                    settings=settings,
                    batch_size=batch_size,
                    progress_callback=_cb,
                )
                st.success(
                    f"Screened {summary.newly_screened} new studies "
                    f"(skipped {summary.skipped_already_screened} already checkpointed). "
                    f"Verdicts: {summary.verdicts}"
                )
            except Exception as exc:
                st.error(f"Screening paused/failed (completed batches are checkpointed): {exc}")

    st.divider()
    verdict_filter = st.radio(
        "Filter Queue",
        options=["all", "uncertain", "include", "exclude", "unscreened"],
        horizontal=True,
    )

    studies = db.list_canonical_studies(project.project_id)
    decisions = {
        d.study_id: d for d in db.list_screening_decisions(project.project_id, stage=ScreeningStage.ABSTRACT)
    }

    shown = 0
    for study in studies:
        dec = decisions.get(study.study_id)
        effective = dec.effective_decision.value if (dec and dec.effective_decision) else "unscreened"
        if verdict_filter != "all" and effective != verdict_filter:
            continue
        shown += 1
        title_label = f"[{effective.upper()}] {study.title or '(Untitled)'} ({study.year or 'n.d.'})"
        with st.expander(title_label, expanded=(effective == "uncertain")):
            st.caption(f"Sources: {', '.join(study.sources)} | DOI: {study.doi or '—'} | PMID: {study.pmid or '—'}")
            st.write(study.abstract or "*No abstract available.*")

            if dec:
                st.info(
                    f"**AI Proposal:** `{dec.ai_decision.value if dec.ai_decision else 'none'}` "
                    f"| **Rule:** `{dec.ai_rule_code or '—'}`  \n"
                    f"**Verbatim Quote:** {dec.ai_evidence_quote or '—'}  \n"
                    f"**Rationale:** {dec.ai_rationale or '—'}"
                )
                if dec.human_decision:
                    st.success(
                        f"**Human Override Active:** `{dec.human_decision.value}` "
                        f"(Rule: `{dec.human_rule_code or '—'}`) — {dec.human_notes or ''}"
                    )

            note_key = f"note_{study.study_id}"
            code_key = f"code_{study.study_id}"
            nc, cc = st.columns([2, 1])
            notes = nc.text_input("Human notes", key=note_key, placeholder="Optional rationale")
            rule_code = cc.text_input("Rule code", key=code_key, placeholder="e.g., E1 / I1")

            b1, b2, b3 = st.columns(3)
            if b1.button("Include", key=f"inc_{study.study_id}", use_container_width=True):
                apply_human_override(
                    db, study.study_id, project.project_id, ScreeningStage.ABSTRACT,
                    ScreeningVerdict.INCLUDE, human_rule_code=rule_code or None, human_notes=notes or None,
                )
                st.rerun()
            if b2.button("Uncertain", key=f"unc_{study.study_id}", use_container_width=True):
                apply_human_override(
                    db, study.study_id, project.project_id, ScreeningStage.ABSTRACT,
                    ScreeningVerdict.UNCERTAIN, human_rule_code=rule_code or None, human_notes=notes or None,
                )
                st.rerun()
            if b3.button("Exclude", key=f"exc_{study.study_id}", use_container_width=True):
                apply_human_override(
                    db, study.study_id, project.project_id, ScreeningStage.ABSTRACT,
                    ScreeningVerdict.EXCLUDE, human_rule_code=rule_code or None, human_notes=notes or None,
                )
                st.rerun()

    if shown == 0:
        st.caption("No studies match the selected filter.")


def _render_tab_extraction(db: Database, project: Project) -> None:
    st.subheader("4. Full-Text PDF Parsing & Quote-Grounded Extraction")
    settings = get_settings()

    with st.expander("Manage Extraction Schema Fields", expanded=False):
        with st.form("add_field_form"):
            fc1, fc2, fc3 = st.columns([2, 1, 1])
            fname = fc1.text_input("Field Name", placeholder="e.g., hazard_ratio")
            ftype = fc2.selectbox("Data Type", options=[dt.value for dt in FieldDataType])
            funit = fc3.text_input("Unit (optional)", placeholder="e.g., mg/dL, HR")
            fdesc = st.text_input("Description", placeholder="What to extract from the PDF")
            fallowed = st.text_input("Allowed Values (comma-separated, optional)")
            if st.form_submit_button("Add Extraction Field") and fname.strip():
                allowed_list = [v.strip() for v in fallowed.split(",") if v.strip()] or None
                db.create_extraction_field(
                    ExtractionField(
                        project_id=project.project_id,
                        name=fname.strip(),
                        data_type=FieldDataType(ftype),
                        description=fdesc.strip(),
                        unit=funit.strip() or None,
                        allowed_values=allowed_list,
                    )
                )
                st.success(f"Added extraction field `{fname.strip()}`.")
                st.rerun()

        fields = db.list_extraction_fields(project.project_id)
        if fields:
            st.table(
                [
                    {"Name": f.name, "Type": f.data_type.value, "Unit": f.unit or "—", "Description": f.description}
                    for f in fields
                ]
            )
        else:
            st.caption("No extraction fields defined yet.")

    st.divider()
    eligible_statuses = {StudyStatus.NEEDS_FULLTEXT, StudyStatus.UNCERTAIN, StudyStatus.INCLUDED, StudyStatus.EXCLUDED_FULLTEXT}
    candidates = [s for s in db.list_canonical_studies(project.project_id) if s.status in eligible_statuses]
    if not candidates:
        st.info("No studies are ready for full-text review yet. Include or mark studies Uncertain in Tab 3.")
        return

    study_map = {s.study_id: s for s in candidates}
    selected_id = st.selectbox(
        "Select Study for Full-Text Review",
        options=list(study_map.keys()),
        format_func=lambda sid: f"[{study_map[sid].status.value.upper()}] {study_map[sid].title}",
    )
    study = study_map[selected_id]

    col_pdf, col_ft = st.columns([2, 1])
    with col_pdf:
        pdf_file = st.file_uploader("Upload Full-Text PDF", type=["pdf"], key=f"pdf_{study.study_id}")
        if pdf_file is not None and st.button("Save PDF & Run Extraction", type="primary"):
            pdf_dir = Path("data/pdfs") / project.project_id
            pdf_dir.mkdir(parents=True, exist_ok=True)
            pdf_path = pdf_dir / f"{study.study_id}.pdf"
            pdf_path.write_bytes(pdf_file.getvalue())
            db.update_study_pdf_path(study.study_id, str(pdf_path))
            try:
                parsed = parse_pdf(pdf_path)
                extracted = extract_study_data(db, project.project_id, study.study_id, parsed, settings=settings)
                st.success(f"Extracted {len(extracted)} quote-grounded fields from `{pdf_file.name}`.")
            except Exception as exc:
                st.error(f"PDF parsing / extraction failed: {exc}")

    with col_ft:
        st.markdown("#### Full-Text Screening Verdict")
        ft_rule = st.text_input("Rule Code (mandatory for Exclude)", key=f"ft_rule_{study.study_id}")
        ft_notes = st.text_input("Notes", key=f"ft_notes_{study.study_id}")
        fb1, fb2, fb3 = st.columns(3)
        if fb1.button("Include", key=f"ft_inc_{study.study_id}", use_container_width=True):
            record_fulltext_decision(db, study.study_id, project.project_id, ScreeningVerdict.INCLUDE, rule_code=ft_rule or None, notes=ft_notes or None)
            st.rerun()
        if fb2.button("Hold", key=f"ft_unc_{study.study_id}", use_container_width=True):
            record_fulltext_decision(db, study.study_id, project.project_id, ScreeningVerdict.UNCERTAIN, rule_code=ft_rule or None, notes=ft_notes or None)
            st.rerun()
        if fb3.button("Exclude", key=f"ft_exc_{study.study_id}", use_container_width=True):
            try:
                record_fulltext_decision(db, study.study_id, project.project_id, ScreeningVerdict.EXCLUDE, rule_code=ft_rule or None, notes=ft_notes or None)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    st.markdown("#### Extracted Values vs. Verbatim PDF Quotes")
    fields = db.list_extraction_fields(project.project_id)
    values_by_field = {v.field_id: v for v in db.list_extracted_values(study.study_id)}
    for f in fields:
        val = values_by_field.get(f.field_id)
        vc1, vc2, vc3 = st.columns([2, 3, 1])
        with vc1:
            edited = st.text_input(
                f"{f.name} ({f.data_type.value}{', ' + f.unit if f.unit else ''})",
                value=(val.raw_value if (val and val.raw_value is not None) else ""),
                key=f"val_{study.study_id}_{f.field_id}",
            )
        with vc2:
            if val:
                conf = f"{val.confidence:.2f}" if val.confidence is not None else "—"
                st.caption(f"Page {val.page_number or '—'} | Confidence: {conf}")
                st.write(val.source_quote or "*No quote recorded*")
            else:
                st.caption("Not extracted yet.")
        with vc3:
            is_verified = val.verified_by_human if val else False
            if st.button("Verified ✓" if is_verified else "Verify", key=f"ver_{study.study_id}_{f.field_id}", use_container_width=True):
                verify_extracted_value(db, study.study_id, f.field_id, raw_value=edited or None, verified_by_human=True)
                st.rerun()


def _render_tab_export(db: Database, project: Project) -> None:
    st.subheader("5. PRISMA 2020 Flow Diagram & Analysis-Ready Export")
    counts = compute_prisma_counts(db, project.project_id)

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Identified", counts.identified_total)
    m2.metric("Duplicates", counts.duplicates_removed)
    m3.metric("Screened", counts.screened)
    m4.metric("Full-Text Assessed", counts.fulltext_assessed)
    m5.metric("Included", counts.included_final)

    if counts.reconciles:
        st.success("PRISMA 2020 mathematical reconciliation PASSED.")
    else:
        st.error(f"Reconciliation errors: {counts.reconciliation_errors}")

    svg = render_prisma_svg(counts, title=f"PRISMA 2020 — {project.title}")
    components.html(svg, height=640, scrolling=True)

    st.divider()
    st.markdown("#### Download Deliverables")
    c1, c2, c3, c4, c5 = st.columns(5)

    with c1:
        st.download_button(
            "PRISMA JSON",
            data=counts.model_dump_json(indent=2),
            file_name="prisma_counts.json",
            mime="application/json",
            use_container_width=True,
        )
    with c2:
        st.download_button(
            "PRISMA SVG",
            data=svg,
            file_name="prisma_flow.svg",
            mime="image/svg+xml",
            use_container_width=True,
        )

    df = build_analysis_dataframe(db, project.project_id, include_only_included=True)
    with c3:
        st.download_button(
            "Analysis CSV",
            data=df.to_csv(index=False).encode("utf-8"),
            file_name="analysis_dataset.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with tempfile.TemporaryDirectory() as tmp_dir:
        analysis_xlsx = export_analysis_excel(
            db, project.project_id, Path(tmp_dir) / "analysis_dataset.xlsx", include_only_included=True
        )
        provenance_xlsx = export_provenance_workbook(
            db, project.project_id, Path(tmp_dir) / "provenance_audit_workbook.xlsx"
        )
        with c4:
            st.download_button(
                "Analysis Excel",
                data=analysis_xlsx.read_bytes(),
                file_name="analysis_dataset.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with c5:
            st.download_button(
                "Provenance Workbook",
                data=provenance_xlsx.read_bytes(),
                file_name="provenance_audit_workbook.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )


def main() -> None:
    st.set_page_config(page_title="meta_engine — PRISMA 2020 Meta-Analysis", layout="wide")
    st.title("meta_engine — Local-First PRISMA 2020 Meta-Analysis")

    settings = get_settings()
    with Database(settings.db_path) as db:
        tabs = st.tabs([
            "1. Protocol Setup",
            "2. Search & Import",
            "3. Abstract Screening",
            "4. Full-Text & Extraction",
            "5. PRISMA & Export",
        ])

        with tabs[0]:
            active_project = _render_tab_protocol(db)

        if active_project is None:
            for t in tabs[1:]:
                with t:
                    st.info("Select or create a project in Tab 1 first.")
            return

        with tabs[1]:
            _render_tab_search(db, active_project)
        with tabs[2]:
            _render_tab_screen(db, active_project)
        with tabs[3]:
            _render_tab_extraction(db, active_project)
        with tabs[4]:
            _render_tab_export(db, active_project)


if __name__ == "__main__":
    main()
