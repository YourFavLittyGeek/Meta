"""How the search was done, as a Word file for the appendix of the review. Its order follows PRISMA-S.

It only tells what Murph recorded. What it cannot know, such as a second person who checked the search, is left for the reviewer.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence
from typing import Any
from xml.sax.saxutils import escape

from starlette.requests import Request
from starlette.responses import Response

from meta_engine import __version__
from meta_engine.core.db import Database
from meta_engine.core.models import REGISTERS, SearchMethod, SourceDB
from meta_engine.export.prisma import compute_prisma_counts
from meta_engine.web import search_again
from meta_engine.web.common import file_name, require_project

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_NAMES = {
    SourceDB.PUBMED: ("PubMed", "NCBI E-utilities"), SourceDB.OPENALEX: ("OpenAlex", "OpenAlex API"), SourceDB.EUROPEPMC: ("Europe PMC", "Europe PMC REST API"),
    SourceDB.SCOPUS: ("Scopus", "Elsevier API"), SourceDB.WOS: ("Web of Science", "Clarivate API"), SourceDB.EMBASE: ("Embase", "Elsevier API"),
    SourceDB.CTGOV: ("ClinicalTrials.gov", "ClinicalTrials.gov API"), SourceDB.ICTRP: ("WHO ICTRP", "the search portal of the WHO"),
    SourceDB.CENTRAL: ("Cochrane Central Register of Controlled Trials (CENTRAL)", "the Cochrane Library"), SourceDB.CINAHL: ("CINAHL", "EBSCOhost"),
    SourceDB.PSYCINFO: ("APA PsycInfo", "EBSCOhost or Ovid"), SourceDB.LILACS: ("LILACS", "the BVS portal"), SourceDB.SCHOLAR: ("Google Scholar", "Google Scholar"),
    SourceDB.SEMANTIC: ("Semantic Scholar", "Semantic Scholar API, bulk search"), SourceDB.ARXIV: ("arXiv", "arXiv API"), SourceDB.DATACITE: ("DataCite", "DataCite REST API"),
    SourceDB.CROSSREF: ("Crossref", "Crossref REST API, which sorts by how well a record fits, so that only the first records were taken"),
}
# Where a database that is searched on its own site is reached, when that is not a site of its own name
_SITES = {SourceDB.CENTRAL: "the Cochrane Library", SourceDB.CINAHL: "EBSCOhost", SourceDB.PSYCINFO: "EBSCOhost or Ovid", SourceDB.LILACS: "the BVS portal (bvsalud.org)",
          SourceDB.SCHOLAR: "Google Scholar, through Publish or Perish or My library"}
_BLANK = "[to be filled in]"


def _lines(db: Database, pid: str) -> list[tuple[str, str]]:
    """(style, text). The styles are Title, Heading1, Heading2, Normal and Code."""
    project = require_project(db, pid)
    pico = project.pico
    runs, saved = db.list_search_runs(pid), {}
    for record in db.list_raw_records(pid):
        saved[record.run_id] = saved.get(record.run_id, 0) + 1
    again = search_again.known(db, pid)
    out = [("Title", "Search report"), ("Normal", project.title), ("Normal", f"Made with Murph {__version__}. The items follow PRISMA-S. Complete the parts marked {_BLANK}.")]

    out.append(("Heading1", "Sources and full searches"))
    searches = [r for r in runs if r.method == SearchMethod.API]
    for r in searches:
        name, platform = _NAMES.get(r.source_db, (r.source_db.value, ""))
        got = saved.get(r.run_id, 0)
        out += [("Heading2", name), ("Normal", f"Platform: {platform}. Date: {str(r.executed_at)[:10]}. Records found: {r.raw_hit_count:,}. Records saved: {got:,}.")]
        had = again.get(r.run_id)
        if had:
            out.append(("Normal", f"This repeats the search of {had['before'][:10]}. {had['known']:,} of the records were in the project already and were not saved again."))
        if got + (had["known"] if had else 0) < r.raw_hit_count or r.is_partial:
            out.append(("Normal", "This search is incomplete: not every record that was found was saved."))
        out += [("Normal", "The search, exactly as it was run:"), ("Code", r.query_string or "not recorded")]
    files = [r for r in runs if r.method not in (SearchMethod.API, SearchMethod.CITATIONS)]
    for r in files:
        name = _NAMES.get(r.source_db, ("Reference library", ""))[0]
        site = _SITES.get(r.source_db) or (f"the website of {name}" if r.source_db != SourceDB.LIBRARY else "a reference manager")
        searched = (r.started_at or "")[:10] if r.query_string or r.source_filename else ""
        out += [
            ("Heading2", f"{name}, imported file"),
            ("Normal", f"Platform: {site}. Date of the search: {searched or _BLANK}. File: {r.source_filename or 'not recorded'}. Records: {saved.get(r.run_id, 0):,}."),
        ]
        out += [("Normal", "The search, exactly as it was run:"), ("Code", r.query_string)] if r.query_string else [("Normal", f"The search, exactly as it was run: {_BLANK}")]
    if not searches and not files:
        out.append(("Normal", "No database has been searched yet."))
    if cited := [r for r in runs if r.method == SearchMethod.CITATIONS]:
        out += [("Heading2", "Citation searching"), ("Normal", f"Through OpenAlex, last on {max(str(r.executed_at) for r in cited)[:10]}. Records: {sum(saved.get(r.run_id, 0) for r in cited):,}.")]
        out += [("Normal", f"{str(r.executed_at)[:10]}. {r.query_string}: {saved.get(r.run_id, 0):,}.") for r in cited]
    out += [("Heading2", "Other sources"), ("Normal", f"{'Websites' if any(r.source_db in REGISTERS for r in runs) else 'Study registries, websites,'} and contact with authors: {_BLANK}")]

    out.append(("Heading1", "Limits"))
    if pico.start_year or pico.end_year:
        out.append(("Normal", f"Years in the protocol: {pico.start_year or 'any'} to {pico.end_year or 'any'}. A limit applies to a search only if it is in its text above."))
    else:
        out.append(("Normal", "The protocol sets no limit on years. Limits on language or type of publication apply only if they are in the text of a search above."))

    out.append(("Heading1", "How the search was made and checked"))
    if looked := [e for e in db.list_audit_events(pid, entity_type="search_words") if e.payload["names"]]:
        headings = sorted({n["heading"] for e in looked for n in e.payload["names"].values() if n})
        out.append(("Normal", f"Murph looked up other names for the terms of the protocol in MeSH on {looked[-1].payload['date']}. Headings found: {', '.join(headings) or 'none'}. The reviewer could change every search before it was run."))
    known = db.list_audit_events(pid, entity_type="known_papers")
    if known and known[-1].payload["papers"]:
        papers = known[-1].payload["papers"]
        out.append(("Normal", f"The search was tested with {len(papers)} known {'paper' if len(papers) == 1 else 'papers'}: {'; '.join(p['title'] or p['text'] for p in papers)}."))
    out.append(("Normal", f"Peer review of the search, for example with the PRESS checklist: {_BLANK}"))

    counts = compute_prisma_counts(db, pid)
    out += [
        ("Heading1", "Records and duplicates"),
        ("Normal", f"Records found and saved: {counts.identified_total:,}. Duplicates removed: {counts.duplicates_removed:,}. Records screened or to be screened: {counts.records_remaining_for_screening:,}."),
        ("Normal", "Records with the same DOI, PubMed number or other database number were joined automatically. Records with similar titles were joined only when a reviewer confirmed it."),
    ]
    return out


def _docx(lines: Sequence[tuple[str, Any]], wide: bool = False) -> bytes:
    """A small Word file, so that no further library is needed. The style Table takes rows of cells, the first with the headings."""
    word = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    clean = lambda t: escape("".join(c for c in t if c in "\t" or ord(c) >= 32))  # noqa: E731
    page = (16838, 11906) if wide else (11906, 16838)

    def paragraph(style: str, text: str, bold: bool = False) -> str:
        look = "<w:rPr><w:b/></w:rPr>" if bold else ""
        return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>' + "<w:r><w:br/></w:r>".join(f'<w:r>{look}<w:t xml:space="preserve">{clean(t)}</w:t></w:r>' for t in text.split("\n")) + "</w:p>"

    def table(rows: list[list[Any]]) -> str:
        # Wide enough for what stands in them: a number needs less room than a sentence
        need = [min(48, max(9, *(len(line) for row in rows for line in str(row[i] or "").split("\n")))) for i in range(len(rows[0]))]
        widths = [(page[0] - 2600) * n // sum(need) for n in need]
        edges = "".join(f'<w:{e} w:val="single" w:sz="4" w:space="0" w:color="999999"/>' for e in ("top", "left", "bottom", "right", "insideH", "insideV"))
        made = "".join(
            "<w:tr><w:trPr><w:cantSplit/>" + ("" if n else "<w:tblHeader/>") + "</w:trPr>"
            + "".join(f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>{paragraph("Cell", "" if c is None else str(c), bold=not n)}</w:tc>' for c, width in zip(row, widths)) + "</w:tr>"
            for n, row in enumerate(rows)
        )
        return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblBorders>{edges}</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr>'
                f'<w:tblGrid>{"".join(f"""<w:gridCol w:w="{w}"/>""" for w in widths)}</w:tblGrid>{made}</w:tbl><w:p/>')

    body = "".join(table(text) if style == "Table" else paragraph(style, text) for style, text in lines)

    def style(name: str, label: str, size: int, extra: str = "", font: str = "Calibri", level: str = "") -> str:
        default = ' w:default="1"' if name == "Normal" else ""
        return (
            f'<w:style w:type="paragraph"{default} w:styleId="{name}"><w:name w:val="{label}"/><w:qFormat/><w:pPr><w:spacing w:before="{0 if name in ("Normal", "Code", "Cell") else 240}" w:after="120"/>{level}</w:pPr>'
            f'<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:cs="{font}"/>{extra}<w:sz w:val="{size}"/></w:rPr></w:style>'
        )

    styles = (
        style("Normal", "Normal", 22) + style("Title", "Title", 40, "<w:b/>") + style("Heading1", "heading 1", 30, "<w:b/>", level='<w:outlineLvl w:val="0"/>')
        + style("Heading2", "heading 2", 25, "<w:b/>", level='<w:outlineLvl w:val="1"/>') + style("Code", "Code", 18, font="Courier New")
        + style("Cell", "Table cell", 18).replace('w:after="120"', 'w:after="0"')
    )
    kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    main = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        # Without the time of writing, the same content always gives the same file
        put = lambda name, text: z.writestr(zipfile.ZipInfo(name), text, zipfile.ZIP_DEFLATED)  # noqa: E731
        put("[Content_Types].xml", f'{head}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="{main}.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="{main}.styles+xml"/></Types>')
        put("_rels/.rels", f'{head}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="{kind}/officeDocument" Target="word/document.xml"/></Relationships>')
        put("word/_rels/document.xml.rels", f'{head}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="{kind}/styles" Target="styles.xml"/></Relationships>')
        put("word/styles.xml", f"{head}<w:styles {word}>{styles}</w:styles>")
        turn = ' w:orient="landscape"' if wide else ""
        put("word/document.xml", f'{head}<w:document {word}><w:body>{body}<w:sectPr><w:pgSz w:w="{page[0]}" w:h="{page[1]}"{turn}/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1300" w:header="700" w:footer="700" w:gutter="0"/></w:sectPr></w:body></w:document>')
    return out.getvalue()


def get_report(db: Database, request: Request, body: Any) -> Response:
    pid = request.path_params["pid"]
    name = f"search-report-{file_name(require_project(db, pid).title, 'project')}.docx"
    return Response(_docx(_lines(db, pid)), media_type=DOCX, headers={"Content-Disposition": f'attachment; filename="{name}"'})
