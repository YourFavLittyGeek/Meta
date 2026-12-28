"""Every picture and table of a project, one by one and as one ZIP file."""

from __future__ import annotations

import io
import zipfile

import openpyxl
import pytest

from meta_engine.web import files
from tests.test_phase16_appraisal import web  # noqa: F401  (fixture)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
HEAD = {"Content-Type": "image/png"}


def _fill(client, base, study, me) -> None:
    rows = [{"label": f"S{i}", "events": e, "total": "100"} for i, e in enumerate(("12", "30", "8"))]
    for _ in range(2):  # the same outcome twice must give two files
        assert client.post(f"{base}/analysis", json={"outcome": "HTN / all", "type": "proportion", "measure": "PLOGIT", "rows": rows, "checked": True}).status_code == 200
    body = {"id": study, "tool": "rob2", "answers": ["low", "low", "high", "low", "low"], "overall": "high", "note": "=1+1", "reviewer_id": me}
    assert client.post(f"{base}/risk-of-bias", json=body).status_code == 200


def test_every_listed_file_can_be_saved_and_is_in_the_zip(web) -> None:  # noqa: F811
    client, base, _, _, study, me = web
    _fill(client, base, study, me)
    listed = client.get(f"{base}/files").json()
    names = [f["file"] for f in listed]
    assert len(set(names)) == len(names)
    assert {"forest-htn-all.svg", "forest-htn-all-2.svg", "funnel-htn-all.svg", "risk-of-bias-rob2.svg", "risk-of-bias.xlsx", "analysis-htn-all-2.xlsx"} <= set(names)
    pictures = [f for f in listed if f["kind"] == "picture"]
    ids = [client.post("/api/pictures", content=PNG + str(i).encode(), headers=HEAD).json()["id"] for i in range(len(pictures))]
    answer = client.get(f"{base}/files.zip?png={','.join(ids)}")
    assert answer.status_code == 200 and "attachment" in answer.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(answer.content)) as z:
        assert len(z.namelist()) == len(listed) + len(pictures)
        for f in listed:
            alone = client.get(f"{base}/{f['path']}")
            folder = ("Out of date or earlier/" if f["old"] else "") + ("Pictures/" if f["kind"] == "picture" else "Tables/")
            assert f["old"] == ("-2." in f["file"])  # the first of two equal runs
            inside = z.read(folder + f["file"])
            assert alone.status_code == 200 and inside
            if f["path"].startswith("analysis/"):
                assert "htn-all" in alone.headers["content-disposition"]
            if not f["file"].endswith(".xlsx"):  # a workbook holds the time it was made
                assert inside == alone.content
        for i, f in enumerate(pictures):
            assert z.read(("Out of date or earlier/" if f["old"] else "") + "Pictures/" + f["file"].replace(".svg", ".png")) == PNG + str(i).encode()
    assert client.get(f"{base}/files.zip?png={ids[0]}").status_code == 400
    assert client.get(f"{base}/files.zip?png={','.join(['gone'] * len(pictures))}").status_code == 404
    assert client.get("/api/projects/none/files").status_code == 404


def test_risk_of_bias_as_excel(web) -> None:  # noqa: F811
    client, base, _, _, study, me = web
    assert client.get(f"{base}/risk-of-bias.xlsx").status_code == 404
    _fill(client, base, study, me)
    sheet = openpyxl.load_workbook(io.BytesIO(client.get(f"{base}/risk-of-bias.xlsx").content)).active
    head, row = ([c.value for c in r] for r in sheet.iter_rows(max_row=2))
    assert head[-2:] == ["Overall", "Note"] and row[2:8] == ["Low", "Low", "High", "Low", "Low", "High"]
    assert row[-1] == "'=1+1"  # never a formula


def test_only_png_pictures_from_this_app_are_kept(web, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    client, *_ = web
    assert client.post("/api/pictures", content=b"<svg/>", headers=HEAD).status_code == 400
    assert client.post("/api/pictures", content=PNG, headers={"Content-Type": "text/plain"}).status_code == 403
    assert client.post("/api/pictures", content=PNG, headers=HEAD | {"Origin": "http://evil.example"}).status_code == 403
    monkeypatch.setattr(files, "_MOST_PICTURES", 2)
    first, *rest = [client.post("/api/pictures", content=PNG, headers=HEAD).json()["id"] for _ in range(3)]
    assert client.get(f"/api/pictures/{first}/x.png").status_code == 404
    saved = client.get(f"/api/pictures/{rest[1]}/Forest plot.png")
    assert saved.content == PNG and saved.headers["content-disposition"] == 'attachment; filename="forest-plot.png"'
