"""Tests for the headless meta-engine CLI."""

from __future__ import annotations

import json
from pathlib import Path

from meta_engine.cli import main


def test_cli_status_project_queries_import_dedup_export(tmp_path: Path, capsys) -> None:
    db_path = tmp_path / "cli.db"
    ris_file = tmp_path / "scopus.ris"
    ris_file.write_text(
        "TY  - JOUR\n"
        "TI  - CLI Test Study\n"
        "AU  - Smith, Jane\n"
        "PY  - 2024\n"
        "DO  - 10.1000/cli1\n"
        "ER  -\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "exports"

    # status
    assert main(["--db", str(db_path), "status"]) == 0
    status_out = json.loads(capsys.readouterr().out)
    assert status_out["active_api_connectors"]["pubmed"] is True
    assert status_out["active_api_connectors"]["scopus"] is False

    # project create
    assert main(
        [
            "--db", str(db_path),
            "project", "create",
            "--title", "CLI Review",
            "--p", "heart failure",
            "--i", "SGLT2i",
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    pid = created["project_id"]

    # queries
    assert main(["--db", str(db_path), "queries", "--project-id", pid]) == 0
    queries = json.loads(capsys.readouterr().out)
    assert set(queries.keys()) == {"pubmed", "openalex", "europepmc", "scopus", "wos", "embase", "central", "cinahl", "psycinfo", "lilacs", "scholar", "semantic", "arxiv", "crossref_search", "datacite"}
    assert "TITLE-ABS-KEY" in queries["scopus"]

    # import
    assert main(
        ["--db", str(db_path), "import", "--project-id", pid, "--source", "scopus", "--file", str(ris_file)]
    ) == 0
    imp = json.loads(capsys.readouterr().out)
    assert imp["imported"] == 1

    # dedup
    assert main(["--db", str(db_path), "dedup", "--project-id", pid]) == 0
    dedup = json.loads(capsys.readouterr().out)
    assert dedup["canonical_count"] == 1

    # export
    assert main(["--db", str(db_path), "export", "--project-id", pid, "--out-dir", str(out_dir)]) == 0
    exp = json.loads(capsys.readouterr().out)
    assert exp["reconciles"] is True
    assert Path(exp["prisma_json"]).exists()
    assert Path(exp["prisma_svg"]).exists()
    assert Path(exp["analysis_csv"]).exists()
    assert Path(exp["analysis_xlsx"]).exists()
    assert Path(exp["provenance_workbook"]).exists()
