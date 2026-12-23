"""Phase 6 tests: CLI end-to-end workflows, shared services, backup/restore, and UI guardrails."""

from __future__ import annotations

import json
import py_compile
from pathlib import Path

import pytest

from meta_engine import cli
from meta_engine.core.config import get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import Criteria, Criterion, PICO
from meta_engine.core.services import (
    backup_project_db,
    create_project_with_protocol,
    get_project_overview,
    restore_project_db,
    update_project_protocol,
    verify_db_integrity,
)


def _run_cli(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, dict | list | None]:
    code = cli.main(argv)
    captured = capsys.readouterr()
    out = captured.out.strip()
    if out:
        return code, json.loads(out)
    return code, None


def test_ui_compiles_and_contains_no_direct_sql_writes() -> None:
    app_path = Path(__file__).resolve().parents[1] / "meta_engine" / "ui" / "app.py"
    py_compile.compile(str(app_path), doraise=True)
    source = app_path.read_text(encoding="utf-8")
    assert "conn.execute" not in source
    assert "cloud_consent_granted=False" not in source
    assert "extract_cloud_consent" in source
    assert "record_human_verification(" in source


def test_shared_services_protocol_versioning_and_backup_restore(tmp_path: Path) -> None:
    db_path = tmp_path / "review.db"
    with Database(db_path) as db:
        proj, pv1 = create_project_with_protocol(
            db,
            title="Shared Service Review",
            research_question="Does X reduce Y?",
            pico=PICO(population="adults", intervention="drug X"),
            criteria=Criteria(inclusion=[Criterion(code="I1", kind="include", description="RCT")]),
        )
        assert pv1.version_number == 1

        updated, pv2 = update_project_protocol(
            db,
            proj.project_id,
            research_question="Does X reduce Y in older adults?",
            pico=PICO(population="older adults", intervention="drug X"),
            criteria=Criteria(inclusion=[Criterion(code="I1", kind="include", description="RCT")]),
            amendment_note="Narrowed population",
        )
        assert pv2.version_number == 2
        assert updated.pico.population == "older adults"
        assert len(db.list_protocol_versions(proj.project_id)) == 2

        ov = get_project_overview(db, proj.project_id)
        assert ov["protocol_versions"] == 2
        assert ov["latest_protocol_version"] == 2

    integrity = verify_db_integrity(db_path)
    assert integrity["ok"] is True

    backup_path = tmp_path / "backup.db"
    backup_project_db(db_path, backup_path)
    assert backup_path.exists()

    with pytest.raises(FileExistsError):
        restore_project_db(backup_path, db_path, confirm_overwrite=False)

    restored = restore_project_db(backup_path, db_path, confirm_overwrite=True)
    assert restored["safety_backup"] is not None
    assert Path(restored["safety_backup"]).exists()
    assert restored["target_integrity"]["ok"] is True


def test_cli_end_to_end_workflow_and_exit_codes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "cli.db"
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("ALLOW_CLOUD_LLM", "false")
    monkeypatch.setenv("SCOPUS_ENABLED", "false")
    get_settings.cache_clear()

    # 1. status
    code, status = _run_cli(capsys, ["--db", str(db_path), "status"])
    assert code == 0
    assert status["active_api_connectors"]["scopus"] is False  # type: ignore[index]

    # 2. project create / list / inspect
    code, created = _run_cli(
        capsys,
        ["--db", str(db_path), "project", "create", "--title", "CLI Review", "--rq", "Test RQ", "--p", "adults", "--i", "exercise"],
    )
    assert code == 0
    pid = created["project_id"]  # type: ignore[index]

    code, plist = _run_cli(capsys, ["--db", str(db_path), "project", "list"])
    assert code == 0
    assert len(plist) == 1  # type: ignore[arg-type]

    code, insp = _run_cli(capsys, ["--db", str(db_path), "project", "inspect", "--project-id", pid])
    assert code == 0
    assert insp["protocol_versions"] == 1  # type: ignore[index]

    # 3. missing project returns exit code 2
    with pytest.raises(SystemExit) as exc:
        cli.main(["--db", str(db_path), "project", "inspect", "--project-id", "nonexistent"])
    assert exc.value.code == 2
    capsys.readouterr()

    # 4. protocol amend / versions
    code, amended = _run_cli(
        capsys,
        ["--db", str(db_path), "protocol", "amend", "--project-id", pid, "--p", "older adults", "--note", "v2 update"],
    )
    assert code == 0
    assert amended["protocol_version"]["version_number"] == 2  # type: ignore[index]

    code, vers = _run_cli(capsys, ["--db", str(db_path), "protocol", "versions", "--project-id", pid])
    assert code == 0
    assert len(vers) == 2  # type: ignore[arg-type]

    # 5. queries (explicit controlled vocab off by default)
    code, qs = _run_cli(capsys, ["--db", str(db_path), "queries", "--project-id", pid, "--detailed"])
    assert code == 0
    assert "[Mesh]" not in qs["pubmed"]["translated_query"]  # type: ignore[index]

    code, qs_cv = _run_cli(capsys, ["--db", str(db_path), "queries", "--project-id", pid, "--detailed", "--include-controlled-vocab"])
    assert code == 0
    assert "[Mesh]" in qs_cv["pubmed"]["translated_query"]  # type: ignore[index]

    # 6. gated connector returns exit code 3
    code, _ = _run_cli(capsys, ["--db", str(db_path), "fetch", "--project-id", pid, "--source", "scopus"])
    assert code == 3
    capsys.readouterr()

    # 7. import real RIS file -> searches -> dedup review -> screen status
    ris_file = tmp_path / "sample.ris"
    ris_file.write_text(
        "TY  - JOUR\nTI  - Exercise Therapy for Chronic Back Pain\nAU  - Doe, Jane\nPY  - 2024\nER  - \n"
        "TY  - JOUR\nTI  - Exercise Therapy for Chronic Back Pains\nAU  - Jane Doe\nPY  - 2024\nER  - \n",
        encoding="utf-8",
    )
    code, imp = _run_cli(capsys, ["--db", str(db_path), "import", "--project-id", pid, "--source", "pubmed", "--file", str(ris_file)])
    assert code == 0
    assert imp["imported"] == 2  # type: ignore[index]

    code, runs = _run_cli(capsys, ["--db", str(db_path), "searches", "--project-id", pid])
    assert code == 0
    assert len(runs) == 1  # type: ignore[arg-type]

    code, d_res = _run_cli(capsys, ["--db", str(db_path), "dedup", "run", "--project-id", pid, "--review-only"])
    assert code == 0
    assert d_res["canonical_count"] == 2  # type: ignore[index]

    code, cands = _run_cli(capsys, ["--db", str(db_path), "dedup", "candidates", "--project-id", pid])
    assert code == 0
    assert len(cands) == 1  # type: ignore[arg-type]

    code, scr_stat = _run_cli(capsys, ["--db", str(db_path), "screen", "status", "--project-id", pid])
    assert code == 0
    assert len(scr_stat) == 2  # type: ignore[arg-type]

    # 8. cloud screening without consent returns exit code 3
    code, _ = _run_cli(capsys, ["--db", str(db_path), "screen", "run", "--project-id", pid])
    assert code == 3
    capsys.readouterr()

    # 9. prisma + export + db backup/restore/integrity
    out_dir = tmp_path / "exports"
    code, exp = _run_cli(capsys, ["--db", str(db_path), "export", "--project-id", pid, "--out-dir", str(out_dir)])
    assert code == 0
    assert Path(exp["prisma_json"]).exists()  # type: ignore[index]
    assert Path(exp["prisma_svg"]).exists()  # type: ignore[index]

    bk = tmp_path / "cli_bk.db"
    code, _ = _run_cli(capsys, ["--db", str(db_path), "db", "backup", "--out", str(bk)])
    assert code == 0
    code, integ = _run_cli(capsys, ["--db", str(db_path), "db", "integrity"])
    assert code == 0
    assert integ["ok"] is True  # type: ignore[index]
    code, _ = _run_cli(capsys, ["--db", str(db_path), "db", "restore", "--from", str(bk), "--to", str(db_path)])
    assert code == 2
    code, _ = _run_cli(capsys, ["--db", str(db_path), "db", "restore", "--from", str(bk), "--to", str(db_path), "--yes"])
    assert code == 0

    # 10. reviewer add/list + screen decide + extract verify/history
    code, rev = _run_cli(capsys, ["--db", str(db_path), "reviewer", "add", "--project-id", pid, "--name", "Dr. A", "--role", "reviewer_a"])
    assert code == 0
    rev_id = rev["reviewer_id"]  # type: ignore[index]
    code, revs = _run_cli(capsys, ["--db", str(db_path), "reviewer", "list", "--project-id", pid])
    assert code == 0
    assert any(r["display_name"] == "Dr. A" and not r["is_ai"] for r in revs)  # type: ignore[union-attr]

    study_id = scr_stat[0]["study_id"]  # type: ignore[index]
    code, dec = _run_cli(
        capsys,
        ["--db", str(db_path), "screen", "decide", "--project-id", pid, "--study-id", study_id, "--reviewer-id", rev_id, "--decision", "include", "--rationale", "Meets PICO"],
    )
    assert code == 0
    assert dec["event"]["decision"] == "include"  # type: ignore[index]

    from meta_engine.core.models import ExtractionField, FieldDataType, Report
    with Database(db_path) as db_tmp:
        rep = db_tmp.create_report(Report(project_id=pid, title="Sample Report"))
        fld = db_tmp.create_extraction_field(ExtractionField(project_id=pid, name="sample_size", data_type=FieldDataType.INTEGER))
        rep_id, fld_id = rep.report_id, fld.field_id

    code, ver_out = _run_cli(
        capsys,
        ["--db", str(db_path), "extract", "verify", "--project-id", pid, "--report-id", rep_id, "--field-id", fld_id, "--reviewer-id", rev_id, "--value", "120", "--quote", "n=120 patients", "--page", "1"],
    )
    assert code == 0
    assert ver_out["version"]["is_human_verified"] is True  # type: ignore[index]

    code, hist = _run_cli(capsys, ["--db", str(db_path), "extract", "history", "--project-id", pid, "--report-id", rep_id, "--field-id", fld_id])
    assert code == 0
    assert len(hist) == 1  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="must not be empty"):
        restore_project_db("", db_path, confirm_overwrite=True)

    get_settings.cache_clear()
