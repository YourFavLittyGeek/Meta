"""Every picture and table of a project in one place, one by one or as one ZIP file."""

from __future__ import annotations

import io
import re
import threading
import uuid
import zipfile
import zlib
from collections import OrderedDict
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from starlette.requests import Request
from starlette.responses import Response

from meta_engine.analysis import rob2
from meta_engine.analysis.appraisal import BIAS, CHECK_ANSWERS, TOOLS, TRUST, bias_states, check_ids, list_grades, list_risk_of_bias
from meta_engine.analysis.engine import list_analysis_history
from meta_engine.analysis.robust_plots import has_leave_one_out, has_sensitivity
from meta_engine.core.db import Database
from meta_engine.web import (
    accuracy,
    ai_statement,
    analysis,
    appraisal,
    checklists,
    dependencies,
    direction,
    double,
    draft,
    excluded_table,
    export,
    further,
    models,
    protocol_report,
    search_report,
    slides,
    study_table,
    summary,
    visual_summary,
)
from meta_engine.web.autopilot import _cell
from meta_engine.web.common import NotFound, file_name, require_project
from meta_engine.web.methods import METHODS, is_on

_PNG = b"\x89PNG\r\n\x1a\n"
_MOST_BYTES = 40_000_000
_MOST_PICTURES = 60

# The page draws the PNG files, because only a browser draws the letters well. They wait here in memory until they are saved
_pictures: OrderedDict[str, bytes] = OrderedDict()
_lock = threading.Lock()


def keep_picture(db: Database, request: Request, body: bytes) -> Any:
    if not body.startswith(_PNG) or len(body) > _MOST_BYTES:
        raise ValueError("This picture could not be saved.")
    key = uuid.uuid4().hex
    with _lock:
        _pictures[key] = body
        while len(_pictures) > _MOST_PICTURES or sum(map(len, _pictures.values())) > 4 * _MOST_BYTES:
            if len(_pictures) == 1:
                break
            _pictures.popitem(last=False)
    return {"id": key}


def _picture(key: str) -> bytes:
    with _lock:
        found = _pictures.get(key)
    if found is None:
        raise NotFound("This picture is no longer ready. Save it again.")
    return found


_DOTS = 500  # per inch: more than the 300 that journals ask of pictures, so a full page still has enough


def _tiff(png: bytes, dots: float = _DOTS) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(out, "TIFF", compression="tiff_lzw", dpi=(dots, dots))
    return out.getvalue()


def _jpg(png: bytes, dots: float = _DOTS) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(out, "JPEG", quality=95, subsampling=0, dpi=(dots, dots))
    return out.getvalue()


def _pdf(png: bytes, dots: float = _DOTS) -> bytes:
    """One page as large as the picture. The dots are packed without loss, because lines and letters look bad as JPEG."""
    from PIL import Image

    image = Image.open(io.BytesIO(png)).convert("RGB")
    w, h = (n * 72 / dots for n in image.size)
    data, draw = zlib.compress(image.tobytes(), 6), f"q {w:.3f} 0 0 {h:.3f} 0 0 cm /P Do Q".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w:.3f} {h:.3f}] /Contents 4 0 R /Resources << /XObject << /P 5 0 R >> >> >>".encode(),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(draw), draw),
        b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream" % (*image.size, len(data), data),
    ]
    out, places = bytearray(b"%PDF-1.4\n"), []
    for n, body in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in places)
    return bytes(out) + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start


def _png(png: bytes, dots: float = _DOTS) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(out, "PNG", dpi=(dots, dots))
    return out.getvalue()


_FORMATS: dict[str, tuple[str, Callable[..., bytes]]] = {"png": ("image/png", _png), "jpg": ("image/jpeg", _jpg), "tiff": ("image/tiff", _tiff), "pdf": ("application/pdf", _pdf)}


def get_picture(db: Database, request: Request, body: Any) -> Response:
    stem, _, ending = request.path_params["name"].rpartition(".")
    if ending not in _FORMATS:
        raise NotFound("There is no such file.")
    kind, turn = _FORMATS[ending]
    picture, width = _picture(request.path_params["key"]), request.query_params.get("mm")
    if width is None:
        made = picture if ending == "png" else turn(picture)
    elif width.isdigit() and 20 <= int(width) <= 500:  # printed this wide, so the file says how many dots make an inch
        made = turn(picture, int.from_bytes(picture[16:20], "big") / (int(width) / 25.4))
    else:
        raise ValueError("Choose a width from 20 to 500 mm.")
    return export._file(made, kind, f"{file_name(stem, 'picture')}.{ending}")


def list_files(db: Database, pid: str) -> list[dict[str, Any]]:
    """What can be saved now. `path` is below the address of the project, and `file` is its name once saved."""
    project = require_project(db, pid)
    found: list[dict[str, Any]] = []
    taken: set[str] = set()

    def add(kind: str, title: str, about: str, path: str, name: str, ending: str, old: bool = False) -> None:
        base, n = name, 2
        while f"{name}.{ending}" in taken:
            name, n = f"{base}-{n}", n + 1
        taken.add(f"{name}.{ending}")
        found.append({"kind": kind, "title": title, "about": about, "path": path, "file": f"{name}.{ending}", "old": old})

    if db.list_canonical_studies(pid):
        add("picture", "PRISMA flow diagram", "The counts so far: found, left out and included", "prisma.svg", "prisma", "svg")
    results = list_analysis_history(db, pid)
    old = dependencies.outdated(db, pid, results)
    # The same outcome in another measure or model is a result of its own, and not an earlier run
    same = {r.analysis_id: (r.config.outcome_name.strip().lower(), r.config.effect_measure, r.config.estimator, r.config.fixed_method) for r in results}
    latest = {same[r.analysis_id]: r.analysis_id for r in results}
    # The newest ones get the plain file names
    results = sorted(results, key=lambda r: latest[same[r.analysis_id]] != r.analysis_id)

    if results:
        add("picture", "Visual summary", "The review on one page: question, studies, people, main results and certainty. By fixed rules, without an AI", "visual-summary.svg", "visual-summary", "svg")

    def state(r: Any) -> str:
        return "Out of date. " if r.analysis_id in old else "An earlier run. " if latest[same[r.analysis_id]] != r.analysis_id else ""

    for r in results:
        about, name, at = f"{state(r)}{r.k_included} studies, {str(r.created_at)[:10]}", file_name(r.config.outcome_name, "outcome"), f"analysis/{r.analysis_id}"
        add("picture", f"Forest plot: {r.config.outcome_name}", about, f"{at}/forest.svg", f"forest-{name}", "svg", bool(state(r)))
        add("picture", f"Funnel plot: {r.config.outcome_name}", about, f"{at}/funnel.svg", f"funnel-{name}", "svg", bool(state(r)))
        if r.publication_bias.trim_and_fill_k0 and r.publication_bias.trim_and_fill_side:
            add("picture", f"Trim-and-fill: {r.config.outcome_name}", about, f"{at}/funnel-filled.svg", f"trim-and-fill-{name}", "svg", bool(state(r)))
        if has_leave_one_out(r):
            add("picture", f"Leave one out: {r.config.outcome_name}", about, f"{at}/leave-one-out.svg", f"leave-one-out-{name}", "svg", bool(state(r)))
        if has_sensitivity(r):
            add("picture", f"Sensitivity: {r.config.outcome_name}", about, f"{at}/sensitivity.svg", f"sensitivity-{name}", "svg", bool(state(r)))
        for plot in further.more(r) if is_on("plots") else []:
            add("picture", f"{plot['name']}: {r.config.outcome_name}", about, f"{at}/{plot['id']}.svg", f"{plot['id']}-{name}", "svg", bool(state(r)))
    tests, newest = accuracy.runs(db, pid), {r["id"] for r in accuracy.latest(db, pid)}
    stale = accuracy.outdated(db, pid, tests)
    tests = sorted(tests, key=lambda r: r["id"] not in newest)

    def aged(r: dict[str, Any]) -> str:
        return "Out of date. " if r["id"] in stale else "" if r["id"] in newest else "An earlier run. "

    for r in tests:
        about, name = f"{aged(r)}{len(r['result']['studies'])} studies, {str(r['date'])[:10]}", file_name(r["outcome"], "outcome")
        add("picture", f"Summary ROC plot: {r['outcome']}", about, f"accuracy/{r['id']}/sroc.svg", f"sroc-{name}", "svg", bool(aged(r)))
        add("picture", f"Forest plot: {r['outcome']}", about, f"accuracy/{r['id']}/forest.svg", f"forest-{name}", "svg", bool(aged(r)))
    modelled, last = models.runs(db, pid), {r["id"] for r in models.latest(db, pid)}
    modelled = sorted(modelled, key=lambda r: r["id"] not in last)
    for r in modelled:
        for key, (title, _) in r["pictures"].items():
            add("picture", f"{title}: {r['outcome']}", f"{'' if r['id'] in last else 'An earlier run. '}{r['studies']} studies, {r['date'][:10]}", f"models/{r['id']}/{key}.svg", f"{r['kind']}-{key}-{file_name(r['outcome'], 'outcome')}", "svg", r["id"] not in last)
    judged = list_risk_of_bias(db, pid)
    subjects = {appraisal._subject(p) for p in appraisal._papers(db, pid)}
    used = {v.tool for k, v in (*judged.items(), *list_risk_of_bias(db, pid, kind=TRUST).items()) if k in subjects}
    for tool in (t for t in TOOLS if t in used):
        add("picture", f"{'Risk of bias' if TOOLS[tool].kind == BIAS else 'Trustworthiness'}: {TOOLS[tool].name}", "Every study and question", f"risk-of-bias/{tool}.svg", f"risk-of-bias-{file_name(tool, 'tool')}", "svg")
        add("picture", f"{'Risk of bias' if TOOLS[tool].kind == BIAS else 'Trustworthiness'} summary: {TOOLS[tool].name}", "Share of studies with each judgement", f"risk-of-bias/{tool}.svg?look=summary", f"risk-of-bias-summary-{file_name(tool, 'tool')}", "svg")
    for outcome in dict.fromkeys(o for (_, o), state in bias_states(db, pid).items() if o and state.final):
        own = {v.tool for k, v in list_risk_of_bias(db, pid, outcome).items() if k in subjects}
        for tool in (t for t in TOOLS if t in own):
            add("picture", f"Risk of bias for {outcome}: {TOOLS[tool].name}", "Every study and question", f"risk-of-bias/{tool}.svg?outcome={quote(outcome, safe='')}", f"risk-of-bias-{file_name(tool, 'tool')}-{file_name(outcome, 'outcome')}", "svg")

    if results or db.list_canonical_studies(pid):
        add("table", "Draft of methods and results", "The numbers come from your saved analyses. No AI wrote it. Read it on its page first", "draft.docx", "draft-methods-results", "docx")
    if results or tests or modelled or db.list_canonical_studies(pid):
        add("table", "Slides", "A PowerPoint of the review: question, flow, studies, forest plots and certainty. The numbers come from your saved work, and no AI wrote it", "slides.pptx", f"slides-{file_name(project.title, 'project')}", "pptx")
    add("table", "Protocol", "In the order of PRISMA-P, with the plan for the analysis and texts for PROSPERO. Open parts are marked", "protocol.docx", "protocol", "docx")
    if db.list_search_runs(pid):
        add("table", "Search report", "Every search in full, with dates and counts, for the appendix (PRISMA-S)", "search-report.docx", "search-report", "docx")
    if any(s["both"] for s in double.stages(db, pid)):
        add("table", "Decisions of both reviewers", "Who decided what, how it was settled, and how far they agree (Cohen's kappa)", "reviewers.xlsx", "decisions-of-both-reviewers", "xlsx")
    if study_table.ready(db, pid):
        add("table", "Characteristics of included studies", "One row for each study, with the confirmed values, as a Word table", "included-studies.docx", "included-studies", "docx")
    if excluded_table.ready(db, pid):
        add("table", "Excluded full texts", "Each with its reason, as a Word table for the appendix. Cochrane and AMSTAR 2 ask for it", "excluded-studies.docx", "excluded-full-texts", "docx")
    if db.list_extraction_fields(pid):
        add("table", "Extracted values", "With the quote, page and status of each value", "extracted.xlsx", "extracted-data", "xlsx")
    for r in results:
        add("table", f"Analysis: {r.config.outcome_name}", f"{state(r)}Every study with its weight, and the pooled result. {str(r.created_at)[:10]}", f"analysis/{r.analysis_id}/analysis.xlsx", f"analysis-{file_name(r.config.outcome_name, 'outcome')}", "xlsx", bool(state(r)))
        add("table", f"R script: {r.config.outcome_name}", f"{state(r)}R calculates it again and shows its numbers beside Murph's. {str(r.created_at)[:10]}", f"analysis/{r.analysis_id}/analysis.R", f"analysis-{file_name(r.config.outcome_name, 'outcome')}", "R", bool(state(r)))
    for r in tests:
        add("table", f"Accuracy of a test: {r['outcome']}", f"{aged(r)}Every study, the pooled result and the model. {str(r['date'])[:10]}", f"accuracy/{r['id']}/accuracy.xlsx", f"accuracy-{file_name(r['outcome'], 'outcome')}", "xlsx", bool(aged(r)))
        add("table", f"R script: {r['outcome']}", f"{aged(r)}R calculates it again and shows its numbers beside Murph's. {str(r['date'])[:10]}", f"accuracy/{r['id']}/accuracy.R", f"accuracy-{file_name(r['outcome'], 'outcome')}", "R", bool(aged(r)))
    for r in modelled:
        name, note = f"{r['kind']}-{file_name(r['outcome'], 'outcome')}", "" if r["id"] in last else "An earlier run. "
        add("table", f"{METHODS[r['kind']][0]}: {r['outcome']}", f"{note}The result, its tables and every number. {r['date'][:10]}", f"models/{r['id']}/model.xlsx", name, "xlsx", bool(note))
        add("table", f"R script: {r['outcome']}", f"{note}R calculates it again and shows its numbers beside Murph's. {r['date'][:10]}", f"models/{r['id']}/model.R", name, "R", bool(note))
    if any(r.config.outcome_type.value in ("binary", "continuous", "adjusted", "time_to_event") and r.config.effect_measure.value != "ROM" for r in results):
        add("table", "RevMan 5 file", "The included studies and the newest analysis of each outcome, in the layout of RevMan 5. Open it in RevMan and check it before you rely on it", "review.rm5", f"review-{file_name(project.title, 'project')}", "rm5")
    if used:
        add("table", "Risk of bias", "The answer to every question, for each study", "risk-of-bias.xlsx", "risk-of-bias", "xlsx")
    rated = list_grades(db, pid)
    if any(r.analysis_id in rated for r in results):
        add("table", "Summary of findings", "Results with what they mean for 1,000 people and their certainty (GRADE), as a Word table", "summary.docx", "summary-of-findings", "docx")
        add("table", "Summary of findings, as Excel", "The same table, with the reasons in cells", "summary.xlsx", "summary-of-findings", "xlsx")
    if db.list_canonical_studies(pid):
        add("table", "PRISMA 2020 checklist", "Filled in with where each item stands, and what is left for you. Most journals ask for it", "prisma-checklist.docx", "prisma-2020-checklist", "docx")
        add("table", "AMSTAR 2 self-check", "How far a strict reader could trust this review. Read and answer it on its page first", "amstar-2.docx", "amstar-2-self-check", "docx")
        add("table", "Statement on the use of AI", "Which AI did what, when, and how it was checked, from the log of this project", "use-of-ai.docx", "use-of-ai", "docx")
    if db.list_extraction_fields(pid):
        add("table", "Extracted values for R, SPSS or Stata", "Only confirmed values, as CSV", "extracted.csv", "extracted-data-for-R", "csv")
    if db.list_canonical_studies(pid):
        add("table", "All papers with their decisions", "As CSV, which Excel opens", "citations/csv?set=all", f"papers-{file_name(project.title, 'project')}", "csv")
    return found


def get_files(db: Database, request: Request, body: Any) -> Any:
    return list_files(db, request.path_params["pid"])


def get_revman(db: Database, request: Request, body: Any) -> Response:
    """A RevMan 5 file: the included studies with their reference, and the newest analysis of each outcome."""
    from meta_engine.web import revman

    project = require_project(db, request.path_params["pid"])
    newest: dict[str, Any] = {}
    for r in list_analysis_history(db, project.project_id):  # newest first
        if r.config.outcome_type.value in ("binary", "continuous", "adjusted", "time_to_event") and r.config.effect_measure.value != "ROM":  # RevMan has no ratio of means
            newest.setdefault(r.config.outcome_name.strip().lower(), r)
    if not newest:
        raise ValueError("Save an analysis first.")
    studies = {s.study_id: s for s in db.list_canonical_studies(project.project_id)}
    refs = {
        e.label: {"title": s.title, "authors": ", ".join(s.authors), "journal": s.journal or "", "year": str(s.year or ""), "doi": s.doi or ""}
        for r in newest.values() for e in r.included_studies if (s := studies.get(e.study_id))
    }
    body_ = revman.write(project.title, list(newest.values()), refs, {r.analysis_id: direction.better(db, project.project_id, r) for r in newest.values()})
    name = file_name(project.title, "project")
    return Response(body_, media_type="application/xml", headers={"Content-Disposition": f'attachment; filename="review-{name}.rm5"'})


def get_rob_table(db: Database, request: Request, body: Any) -> Response:
    """One sheet for each tool, because every tool asks its own questions."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    pid = request.path_params["pid"]
    require_project(db, pid)
    titles = {appraisal._subject(p): p for p in appraisal._papers(db, pid)}
    states = [(k, v) for kind in (BIAS, TRUST) for k, v in bias_states(db, pid, kind).items() if k[0] in titles]
    found = [(titles[subject], outcome or "All outcomes", state.final) for (subject, outcome), state in states if state.final]
    if not found:
        raise NotFound("No study has been judged yet.")
    place = {k: n for n, k in enumerate(titles)}
    found.sort(key=lambda f: place[appraisal._subject(f[0])])
    book = Workbook()
    book.remove(book.active)

    def sheet_of(name: str, heads: list[str], wide: tuple[int, ...]) -> Any:
        sheet = book.create_sheet(re.sub(r"[\[\]:*?/\\]", " ", name)[:31])
        sheet.append(heads)
        for n in range(1, len(heads) + 1):
            sheet.column_dimensions[get_column_letter(n)].width = 48 if n in wide else 8 if n == 2 else 22
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.freeze_panes = "B2"
        return sheet

    for tool in (t for t in TOOLS.values() if any(j.tool == t.id for *_, j in found)):
        several = any(outcome != "All outcomes" for _, outcome, j in found if j.tool == tool.id)
        heads = ["Study", "Year", *(["Outcome"] if several else []), *tool.items, "Overall", "Note"]
        sheet = sheet_of(tool.name, heads, (1, len(heads)))
        for paper, outcome, j in found:
            if j.tool == tool.id:
                sheet.append([_cell(paper["title"]), paper["year"], *([_cell(outcome)] if several else []), *(a.capitalize() for a in j.answers), j.overall.capitalize(), _cell(j.note)])
    if answered := [f for f in found if f[2].signals and f[2].tool == "rob2"]:
        questions = [q for q in rob2.QUESTIONS if any(q in j.signals for *_, j in answered)]
        sheet = sheet_of("RoB 2 questions", ["Study", "Year", "Outcome", "Effect that is judged", *(" ".join(rob2.QUESTIONS[q]) for q in questions)], (1,))
        for paper, outcome, j in answered:
            sheet.append([_cell(paper["title"]), paper["year"], _cell(outcome), rob2.EFFECTS[j.effect], *(rob2.ANSWERS.get(j.signals.get(q, "")) for q in questions)])
    if answered := [f for f in found if f[2].signals and f[2].tool != "rob2"]:
        checks = check_ids(TOOLS["inspect_sr"])
        sheet = sheet_of("INSPECT-SR checks", ["Study", "Year", *(" ".join(c) for c in checks.values())], (1,))
        for paper, _, j in answered:
            sheet.append([_cell(paper["title"]), paper["year"], *(CHECK_ANSWERS.get(j.signals.get(q, "")) for q in checks)])
    if any(state.pair for _, state in states):
        names = {r.reviewer_id: r.display_name for r in db.list_reviewers(pid)}
        sheet = sheet_of("Both assessors", ["Study", "Year", "Outcome", "Assessor", "Tool", "Overall", "Parts", "Note"], (1, 7, 8))
        for (subject, outcome), state in sorted(states, key=lambda s: place[s[0][0]]):
            for who, j in state.pair.items():
                tool = TOOLS[j.tool]
                sheet.append([
                    _cell(titles[subject]["title"]), titles[subject]["year"], _cell(outcome or "All outcomes"), _cell(names.get(who, "A reviewer")), tool.name, j.overall.capitalize(),
                    "; ".join(f"{item}: {a}" for item, a in zip(tool.items, j.answers)), _cell(j.note),
                ])
    out = io.BytesIO()
    book.save(out)
    return export._file(out.getvalue(), analysis._XLSX, "risk-of-bias.xlsx")


def _content(db: Database, request: Request, path: str) -> bytes:
    """The same bytes as from the button of that file."""
    from meta_engine.web import citations

    pid = request.path_params["pid"]
    parts, query = path.partition("?")[0].split("/"), path.partition("?")[2]

    def ask(handler: Any, query: bytes = b"", **params: str) -> bytes:
        return bytes(handler(db, Request({"type": "http", "path_params": {"pid": pid, **params}, "query_string": query, "headers": []}), None).body)

    if parts[0] == "analysis":
        return ask(analysis.get_result_file, aid=parts[1], name=parts[2])
    if parts[0] == "accuracy":
        return ask(accuracy.get_file, aid=parts[1], name=parts[2])
    if parts[0] == "models":
        return ask(models.get_file, aid=parts[1], name=parts[2])
    if parts[0] == "risk-of-bias":
        return ask(appraisal.get_rob_figure, query.encode(), tool=parts[1].removesuffix(".svg"))
    if parts[0] == "citations":
        return ask(citations.get_file, b"set=all", format="csv")
    return ask({
        "prisma.svg": analysis.get_prisma, "visual-summary.svg": visual_summary.get_file, "extracted.xlsx": export.get_workbook, "extracted.csv": export.get_statistics_file,
        "search-report.docx": search_report.get_report, "draft.docx": draft.get_document, "slides.pptx": slides.get_file, "protocol.docx": protocol_report.get_report, "included-studies.docx": study_table.get_table, "reviewers.xlsx": double.get_table, "excluded-studies.docx": excluded_table.get_table,
        "review.rm5": get_revman, "prisma-checklist.docx": checklists.get_prisma_file, "amstar-2.docx": checklists.get_amstar_file, "use-of-ai.docx": ai_statement.get_file, "risk-of-bias.xlsx": get_rob_table, "summary.xlsx": summary.get_summary_file, "summary.docx": summary.get_document,
    }[parts[0]])


def get_zip(db: Database, request: Request, body: Any) -> Response:
    """`png` names the drawn pictures, in the order of the list. Without it the ZIP has only the SVG files."""
    project = require_project(db, request.path_params["pid"])
    files = list_files(db, project.project_id)
    drawn = [k for k in request.query_params.get("png", "").split(",") if k]
    pictures = [f for f in files if f["kind"] == "picture"]
    if drawn and len(drawn) != len(pictures):
        raise ValueError("The files of this project changed. Open this page again.")

    def folder(f: dict[str, Any]) -> str:
        kind = "Pictures" if f["kind"] == "picture" else "Tables"
        return f"Out of date or earlier/{kind}" if f["old"] else kind

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.writestr(f"{folder(f)}/{f['file']}", _content(db, request, f["path"]))
        for key, f in zip(drawn, pictures):
            z.writestr(f"{folder(f)}/{f['file'].removesuffix('.svg')}.png", _picture(key))
    return export._file(out.getvalue(), "application/zip", f"{file_name(project.title, 'project')}-files.zip")
