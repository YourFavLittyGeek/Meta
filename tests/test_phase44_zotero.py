"""Papers and PDFs from Zotero. A small server answers as Zotero 11 does, whose answers were looked at for this."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from meta_engine.connectors import zotero
from meta_engine.core.db import Database
from meta_engine.pipeline.fulltext import resolve_pdf_path
from tests.test_phase16_appraisal import web  # noqa: F401

FALLS, STROKE, HEART = "Statins and falls in older people: a randomised trial", "Aspirin for secondary prevention after stroke", "Exercise for heart failure in rural clinics"


def _pdf(*lines: str) -> bytes:
    text = " ".join(f"({x}) Tj T*" for x in [*lines, *["A made-up paper about a made-up treatment in adults."] * 9])
    stream = f"BT /F1 11 Tf 50 780 Td 14 TL {text} ET"
    objects = [
        "<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        f"<</Length {len(stream)}>>stream\n{stream}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, at = "%PDF-1.4\n", []
    for i, o in enumerate(objects, 1):
        at.append(len(out))
        out += f"{i} 0 obj{o} endobj\n"
    table = "".join(f"{a:010d} 00000 n \n" for a in at)
    return f"{out}xref\n0 6\n0000000000 65535 f \n{table}trailer<</Size 6/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF".encode()


def _item(key: str, kind: str, children: int = 0, **data):
    return {"key": key, "meta": {"numChildren": children}, "data": {"key": key, "itemType": kind, "dateAdded": f"2026-01-01T00:00:0{key[-1]}Z", **data}}


def _file(key: str, parent: str = "", mode: str = "imported_file"):
    return _item(key, "attachment", linkMode=mode, contentType="application/pdf", **({"parentItem": parent} if parent else {}))


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """`answers` maps a path to a list, a text or a code."""
    stored = tmp_path / "Zotero – 100%"
    stored.mkdir()
    for name, content in (("Supplement.pdf", _pdf("Supplement to", STROKE)), ("Ünal.pdf", _pdf(STROKE)), ("heart.pdf", _pdf(HEART)), ("broken.pdf", b"no pdf")):
        (stored / name).write_bytes(content)
    me, group = "users/0", "groups/77"
    answers = {
        f"{me}/groups": [{"id": 77, "data": {"id": 77, "name": "Team"}}],
        f"{me}/collections": [{"data": {"key": "TRIALS01", "name": "Trials", "parentCollection": "HEART001"}}, {"data": {"key": "HEART001", "name": "Heart", "parentCollection": False}}, {"data": {"key": "EMPTY001", "name": "Empty", "parentCollection": False}}],
        f"{group}/collections": [],
        f"{group}/items": [_item("GROUP001", "journalArticle", title="A paper of the team about sleep"), _file("GFILE001", "GROUP001")],
        f"{me}/collections/EMPTY001/items": [_file("ALONE001")],
        f"{me}/collections/HEART001/items": [
            _item("STROKE01", "journalArticle", 2, title=STROKE, DOI="https://doi.org/10.1000/ABC.1", extra="Citation Key: x\nPMID: 123", date="2019-05-02", publicationTitle="J Test", volume="3", issue="2",
                  creators=[{"creatorType": "author", "lastName": "Ünal", "firstName": "Ayşe"}, {"creatorType": "editor", "lastName": "Doe", "firstName": "Ed"}, {"creatorType": "author", "name": "STROKE Group"}], abstractNote="Made up."),
            _file("STFILE01", "STROKE01"), _file("STFILE02", "STROKE01"), _file("ALONE001"), _file("WEBLINK1", "STROKE01", "linked_url"),
            _item("REST0001", "journalArticle", title="Deleted", deleted=1), {"key": "NOTE0001", "data": {"key": "NOTE0001", "itemType": "note", "note": "x"}},
        ],
        f"{me}/collections/TRIALS01/items": [_item("FALLS001", "journalArticle", 1, title=FALLS), _file("FAFILE01", "FALLS001"), _item("EXERC001", "preprint", 1, title=HEART, repository="medRxiv")],
        f"{me}/items/EXERC001/children": [_file("EXFILE01", "EXERC001", "linked_file")],  # left out of the list above
    }
    where = {"STFILE01": "Supplement.pdf", "STFILE02": "Ünal.pdf", "EXFILE01": "heart.pdf", "FAFILE01": "gone.pdf", "GFILE001": "broken.pdf"}
    answers |= {f"{group if k[0] == 'G' else me}/items/{k}/file/view/url": (stored / name).as_uri() for k, name in where.items()}
    asked: list[tuple[str, str]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            asked.append((self.command, self.headers["User-Agent"]))
            found = answers.get(self.path.removeprefix("/api/"), 404)
            self.send_response(found if isinstance(found, int) else 200)
            self.end_headers()
            self.wfile.write((found if isinstance(found, str) else json.dumps(found)).encode())

        def log_message(self, *_: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(zotero, "ADDRESS", f"http://127.0.0.1:{server.server_port}")
    yield answers, asked
    server.shutdown()
    server.server_close()


def test_collections_are_listed_below_each_other(web, desk) -> None:  # noqa: F811
    found = web[0].get("/api/zotero").json()["collections"]
    assert [c["path"] for c in found] == ["My Library", "My Library › Empty", "My Library › Heart", "My Library › Heart › Trials", "Team"]
    assert found[3] == {"library": "users/0", "key": "TRIALS01", "path": "My Library › Heart › Trials"}


def test_papers_and_pdfs_come_in_once(web, desk) -> None:  # noqa: F811
    client, base, pid, path, *_ = web
    answers, asked = desk
    chosen = {"library": "users/0", "key": "HEART001"}
    got = client.post(f"{base}/zotero", json=chosen).json()
    assert (got["added"], got["already"], got["alone"]) == (3, 0, 1) and got["search"]["runs"][0]["file"] == "Zotero: My Library › Heart"
    with Database(path) as db:
        titles = {s.study_id: s for s in db.list_canonical_studies(pid)}
        stroke = next(s for s in titles.values() if s.title == STROKE)
        assert (stroke.doi, stroke.pmid, stroke.year, stroke.journal, stroke.authors) == ("10.1000/abc.1", "123", 2019, "J Test", ["Ünal, Ayşe", "STROKE Group"])
    states = {titles[p["id"]].title: client.post(f"{base}/zotero/pdf", json={"library": "users/0", **p}).json()["state"] for p in got["pdfs"]}
    assert states == {STROKE: "added", HEART: "added", FALLS: "missing"}
    with Database(path) as db:
        saved = resolve_pdf_path(db, db.map_study_reports(pid)[stroke.study_id])
        assert saved.read_bytes() == _pdf(STROKE)  # and not the supplement, which is older
        assert not [e for e in db.list_screening_events(pid)]

    again = client.post(f"{base}/zotero", json=chosen).json()
    assert (again["added"], again["already"]) == (0, 3) and len(again["search"]["runs"]) == 1 and again["search"]["records"] == 3
    assert [titles[p["id"]].title for p in again["pdfs"]] == [FALLS]
    assert client.post(f"{base}/zotero/pdf", json={"library": "users/0", "id": stroke.study_id, "files": ["STFILE01"]}).json() == {"state": "has"}
    assert {a[0] for a in asked} == {"GET"} and not any(a[1].startswith("Mozilla") for a in asked)  # only reads, and Zotero refuses browsers


def test_a_group_and_a_broken_file(web, desk) -> None:  # noqa: F811
    client, base, *_ = web
    got = client.post(f"{base}/zotero", json={"library": "groups/77", "key": ""}).json()
    assert got["added"] == 1
    assert client.post(f"{base}/zotero/pdf", json={"library": "groups/77", **got["pdfs"][0]}).status_code == 400
    assert client.post(f"{base}/zotero", json={"library": "groups/77", "key": ""}).json()["pdfs"] == got["pdfs"]  # nothing half-saved


def test_only_known_places_are_asked(web, desk) -> None:  # noqa: F811
    client, base, *_ = web
    study = client.post(f"{base}/zotero", json={"library": "users/0", "key": "TRIALS01"}).json()["pdfs"][0]["id"]
    for body in ({"library": "users/0/../x"}, {"library": 1}, {"library": "users/0", "key": "../../x"}, {"library": "users/0", "key": "NOTTHERE"}):
        assert client.post(f"{base}/zotero", json=body).status_code == 400
    for files in ([], ["../../../x"], "EXFILE01", ["EXFILE01"] * 21):
        assert client.post(f"{base}/zotero/pdf", json={"library": "users/0", "id": study, "files": files}).status_code == 400
    assert client.post(f"{base}/zotero/pdf", json={"library": "users/0", "id": "other", "files": ["EXFILE01"]}).status_code == 400
    desk[0]["users/0/items/EXFILE01/file/view/url"] = "file://server/share/x.pdf"  # another computer
    assert client.post(f"{base}/zotero/pdf", json={"library": "users/0", "id": study, "files": ["EXFILE01"]}).json() == {"state": "missing"}


def test_it_says_what_is_wrong(web, desk, monkeypatch) -> None:  # noqa: F811
    client, base, *_ = web
    empty = client.post(f"{base}/zotero", json={"library": "users/0", "key": "EMPTY001"})
    assert empty.status_code == 400 and "Retrieve Metadata" in empty.json()["error"]
    for code, text in ((403, "Allow other applications"), (404, "Zotero 7 or newer"), (500, "code 500")):
        desk[0]["users/0/groups"] = code
        assert text in client.get("/api/zotero").json()["error"]
    monkeypatch.setattr(zotero, "ADDRESS", "http://127.0.0.1:9")
    assert client.get("/api/zotero").json()["error"] == zotero.CLOSED
