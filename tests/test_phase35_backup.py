"""A project saved as one file comes back with the same rows and PDFs, or nothing changes."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from meta_engine.analysis.dataset import create_outcome_fields
from meta_engine.analysis.models import OutcomeType
from meta_engine.core import project_file
from meta_engine.core.db import Database
from meta_engine.pipeline.extractor import record_human_verification
from meta_engine.pipeline.fulltext import keep_pdf, resolve_pdf_path
from meta_engine.pipeline.ocr import saved_file
from meta_engine.pipeline.pdf_parser import parse_pdf
from meta_engine.web.server import create_app
from tests.test_phase9_review_flow import _seed, _study_of
from tests.test_phase4_pdf_extraction import _build_text_pdf_bytes


def _pdf(text: str) -> bytes:
    return _build_text_pdf_bytes([[text]])


def _app(folder: Path) -> TestClient:
    folder.mkdir(exist_ok=True)
    return TestClient(create_app(folder / "t.db"), base_url="http://127.0.0.1:8600")


@pytest.fixture
def made(tmp_path):
    """A project with papers, a decision, a value, a PDF that was replaced and the text of a scan."""
    client = _app(tmp_path / "a")
    db, pid, raw, reviewer = _seed(tmp_path / "a" / "t.db")
    db.rename_project(pid, "Zinc & colds für alle")
    study = _study_of(db, pid, raw["a"])
    keep_pdf(db, pid, study, _pdf("first"))
    report = keep_pdf(db, pid, study, _pdf("0 of 100 died"))
    saved_file(tmp_path / "a" / report.pdf_path).write_text('{"1": "read before"}', "utf-8")
    _, other, *_ = _seed(tmp_path / "a" / "t.db")
    assert client.post(f"/api/projects/{pid}/decisions", json={"study_id": study, "stage": "abstract", "decision": "include", "reviewer_id": reviewer}).status_code == 200
    create_outcome_fields(db, pid, "Death", OutcomeType.BINARY)
    field = db.list_extraction_fields(pid)[0]
    record_human_verification(db, pid, field.field_id, reviewer, report_id=report.report_id, raw_value="0", source_quote="0 of 100 died", page_number=1, parsed_doc=parse_pdf(resolve_pdf_path(db, report)))
    db.close()
    return client, pid, tmp_path


def _hashes(folder: Path, pid: str, without_last: int = 0) -> tuple[dict, dict]:
    with Database(folder / "t.db") as db:
        rows = {t: project_file._read(db.conn, t, pid)[1] for t in project_file._tables(db.conn)}
    if without_last:
        rows["audit_events"] = rows["audit_events"][:-without_last]
    return {t: project_file._digest([], r) for t, r in rows.items()}, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (folder / "pdfs" / pid).iterdir()}


def _send(client: TestClient, content: bytes) -> dict:
    return client.post("/api/backups", content=content, headers={"Content-Type": "application/octet-stream"})


def test_it_comes_back_the_same_on_another_computer(made) -> None:
    client, pid, tmp = made
    saved = client.get(f"/api/projects/{pid}/backup.dalil")
    assert saved.status_code == 200 and "zinc-colds-" in saved.headers["content-disposition"] and not list((tmp / "a" / "backups").iterdir())
    there = _app(tmp / "b")
    about = _send(there, saved.content).json()
    assert (about["title"], about["papers"], about["decisions"], about["pdfs"], about["missing"], about["here"]) == ("Zinc & colds für alle", 3, 1, 2, 0, None)
    assert there.get("/api/projects").json() == []  # nothing happens before the answer
    assert there.post(f"/api/backups/{about['id']}", json={}).json() == {"id": pid, "kept": None}
    assert _hashes(tmp / "b", pid, 1) == _hashes(tmp / "a", pid) and len(_hashes(tmp / "b", pid)[1]) == 3
    assert [p["title"] for p in there.get("/api/projects").json()] == ["Zinc & colds für alle"] and there.get(f"/api/projects/{pid}").status_code == 200
    assert not list((tmp / "b" / "backups").iterdir())


def test_replacing_keeps_the_present_one_first(made) -> None:
    client, pid, tmp = made
    saved, before = client.get(f"/api/projects/{pid}/backup.dalil").content, _hashes(tmp / "a", pid)
    client.post(f"/api/projects/{pid}/state", json={"action": "rename", "name": "Changed later"})
    with Database(tmp / "a" / "t.db") as db:
        db.rename_project(pid, "Changed later")
    now = _hashes(tmp / "a", pid)
    about = _send(client, saved).json()
    assert about["here"]["title"] == "Changed later"
    assert client.post(f"/api/backups/{about['id']}", json={}).status_code == 400 and _hashes(tmp / "a", pid) == now
    done = client.post(f"/api/backups/{about['id']}", json={"replace": True}).json()
    assert _hashes(tmp / "a", pid, 1) == before and Path(done["kept"]).is_file()
    back = _send(client, Path(done["kept"]).read_bytes()).json()
    client.post(f"/api/backups/{back['id']}", json={"replace": True})
    assert _hashes(tmp / "a", pid, 1) == now
    with Database(tmp / "a" / "t.db") as db:
        assert len(db.list_projects()) == 2 and db.integrity_check() == "ok" and not db.foreign_key_check()
        with pytest.raises(Exception, match="append-only"):
            db.conn.execute("DELETE FROM audit_events")


def _change(content: bytes, tmp: Path, change) -> bytes:
    """The same file with other parts. Checksums are made right again, as a person with bad intentions would."""
    (tmp / "x").write_bytes(content)
    with zipfile.ZipFile(tmp / "x") as z:
        parts = {n: z.read(n) for n in z.namelist()}
    about = json.loads(parts.pop("backup.json"))
    rows = {t: [json.loads(line) for line in parts[f"rows/{t}.jsonl"].splitlines()] for t in about["tables"]}
    change(about, rows, parts)
    for t, r in rows.items():
        parts[f"rows/{t}.jsonl"] = b"".join(json.dumps(x, ensure_ascii=False).encode() + b"\n" for x in r)
        if t in about["tables"]:
            about["tables"][t] = {"rows": len(r) - 1, "sha256": project_file._digest(r[0], r[1:])}
    with zipfile.ZipFile(tmp / "y", "w") as z:
        for n, b in parts.items():
            z.writestr(n, b)
        z.writestr("backup.json", json.dumps(about))
    return (tmp / "y").read_bytes()


def _set(table: str, column: str, value):
    def change(about, rows, parts):
        for r in rows[table][1:]:
            r[rows[table][0].index(column)] = value
    return change


def _path_out(about, rows, parts):
    about["files"]["../../evil.pdf"] = hashlib.sha256(b"x").hexdigest()
    parts["../../evil.pdf"] = b"x"


@pytest.mark.parametrize("change", [
    _set("reports", "pdf_path", "/etc/passwd"), _set("reports", "pdf_path", "../../secret.pdf"), _set("reports", "project_id", "someone-else"), _set("canonical_studies", "authors_json", "not json"),
    _set("reports", "report_id", None), _path_out, lambda a, r, p: a.update(project_id="../../x"), lambda a, r, p: a.update(schema=99), lambda a, r, p: a.update(format=99),
    lambda a, r, p: r["screening_events"][1].__setitem__(r["screening_events"][0].index("study_id"), "nobody"), lambda a, r, p: r["projects"].pop(), lambda a, r, p: r["projects"][0].__setitem__(0, 'x"; DROP TABLE projects; --'),
])
def test_a_file_with_bad_content_changes_nothing(made, change) -> None:
    client, pid, tmp = made
    bad = _change(client.get(f"/api/projects/{pid}/backup.dalil").content, tmp, change)
    there = _app(tmp / "b")
    seen = _send(there, bad)
    if seen.status_code == 200:
        seen = there.post(f"/api/backups/{seen.json()['id']}", json={})
    assert seen.status_code == 400 and "DALIL" in seen.json()["error"]
    assert there.get("/api/projects").json() == [] and not list((tmp / "b").glob("pdfs/*")) and not list(tmp.rglob("evil.pdf"))


def test_damaged_and_foreign_files_are_refused(made) -> None:
    client, pid, tmp = made
    good = client.get(f"/api/projects/{pid}/backup.dalil").content
    middle = len(good) // 2
    for bad in (b"", b"hello", good[:middle], good[:middle] + bytes([good[middle] ^ 255]) + good[middle + 1:]):
        assert _send(client, bad).status_code == 400
    assert client.post("/api/backups", content=good, headers={"Content-Type": "text/plain"}).status_code == 403
    assert client.post("/api/backups/" + "0" * 32, json={}).status_code == 404 and not list((tmp / "a" / "backups").glob("waiting-*"))


def test_a_missing_pdf_does_not_stop_the_backup(made) -> None:
    client, pid, tmp = made
    for f in (tmp / "a" / "pdfs" / pid).glob("*.pdf"):
        f.unlink()
    about = _send(_app(tmp / "b"), client.get(f"/api/projects/{pid}/backup.dalil").content).json()
    assert (about["pdfs"], about["missing"]) == (0, 1)
