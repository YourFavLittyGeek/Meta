"""Scratch-only JATS XML parser prototype using Python stdlib xml.etree.ElementTree.

Features:
- Lossless extraction of >10 authors, affiliations, structured abstract, nested sections,
  tables with rowspan/colspan + footnotes, figures, equations, references, funding, COI,
  ethics statements, and supplementary material links.
- Explicit XPath + element-id EvidenceAnchor for every major element.
- Security guards: byte-size cap, DTD/ENTITY rejection (billion laughs protection), max depth check.
"""

from __future__ import annotations

import hashlib
import re
import time
import xml.etree.ElementTree as ET
from typing import Any

from .canonical_model import (
    AnchorKind,
    Author,
    CanonicalDocument,
    DocumentFormat,
    EquationBlock,
    EvidenceAnchor,
    FigureBlock,
    SectionNode,
    SourceProvenance,
    SupplementLink,
    TableBlock,
    TableCell,
)

PARSER_NAME = "dalil_jats_et_prototype"
PARSER_VERSION = "0.1.0-p0"
MAX_XML_BYTES = 15 * 1024 * 1024
MAX_DEPTH = 128

_DTD_ENTITY_RE = re.compile(rb"<!(?:ENTITY|DOCTYPE)\b", re.IGNORECASE)
_ETHICS_RE = re.compile(r"\b(?:ethic|irb|institutional review board|declaration of helsinki|approval|consent)\b", re.IGNORECASE)
_COI_RE = re.compile(r"\b(?:competing interest|conflict[s]? of interest|disclosure|coi)\b", re.IGNORECASE)
_FUND_RE = re.compile(r"\b(?:funding|grant|supported by|financial support|funder)\b", re.IGNORECASE)


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _text_of(elem: ET.Element | None) -> str:
    if elem is None:
        return ""
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


def _check_depth(root: ET.Element, max_depth: int = MAX_DEPTH) -> None:
    stack: list[tuple[ET.Element, int]] = [(root, 1)]
    while stack:
        node, depth = stack.pop()
        if depth > max_depth:
            raise ValueError(f"XML nesting depth exceeded limit ({max_depth})")
        for child in node:
            stack.append((child, depth + 1))


def parse_jats_xml(raw_bytes: bytes, *, source_version: str = "") -> CanonicalDocument:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    prov = SourceProvenance(
        source_format=DocumentFormat.JATS_XML,
        source_sha256=sha,
        byte_size=len(raw_bytes),
        parser_name=PARSER_NAME,
        parser_version=PARSER_VERSION,
        parser_config={"max_bytes": MAX_XML_BYTES, "max_depth": MAX_DEPTH, "block_dtd_entity": True},
        extracted_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        source_version=source_version,
    )
    doc = CanonicalDocument(provenance=prov)

    if len(raw_bytes) > MAX_XML_BYTES:
        doc.errors.append(f"XML exceeds max size ({len(raw_bytes)} > {MAX_XML_BYTES})")
        doc.completeness = "failed"
        return doc
    if _DTD_ENTITY_RE.search(raw_bytes[:65536]):
        # Reject DOCTYPE/ENTITY declarations to block billion-laughs & external entity expansion
        if re.search(rb"<!ENTITY\b", raw_bytes[:65536], re.IGNORECASE):
            doc.errors.append("Rejected XML containing <!ENTITY> declaration (XXE/billion-laughs protection).")
            doc.completeness = "failed"
            return doc
        doc.warnings.append("XML contains <!DOCTYPE> declaration; stdlib ET does not resolve external DTDs.")

    try:
        root = ET.fromstring(raw_bytes)
        _check_depth(root)
    except (ET.ParseError, ValueError) as exc:
        doc.errors.append(f"XML parse error: {exc}")
        doc.completeness = "failed"
        return doc

    def anchor(xpath: str, elem_id: str | None = None, kind: AnchorKind = AnchorKind.XML_XPATH, **kw: Any) -> EvidenceAnchor:
        return EvidenceAnchor(source_sha256=sha, anchor_kind=kind, xpath=xpath, element_id=elem_id, **kw)

    # Identifiers & title
    doc.title = _text_of(root.find(".//title-group/article-title"))
    for aid in root.findall(".//article-meta/article-id"):
        id_type = aid.attrib.get("pub-id-type", "")
        val = _text_of(aid)
        if id_type == "doi" and val:
            doc.doi = val.lower()
        elif id_type == "pmid" and val:
            doc.pmid = val
        elif id_type in ("pmc", "pmcid") and val:
            doc.pmcid = val if val.startswith("PMC") else f"PMC{val}"
    doc.journal = _text_of(root.find(".//journal-title-group/journal-title")) or None
    year_el = root.find(".//article-meta/pub-date/year")
    doc.pub_year = _text_of(year_el) or None

    # Affiliations
    for idx, aff in enumerate(root.findall(".//aff"), start=1):
        aff_id = aff.attrib.get("id", f"aff-{idx}")
        doc.affiliations[aff_id] = _text_of(aff)

    # Authors (no truncation!)
    for idx, contrib in enumerate(root.findall(".//contrib-group/contrib[@contrib-type='author']"), start=1):
        name_el = contrib.find("name")
        collab_el = contrib.find("collab")
        surname = _text_of(name_el.find("surname")) if name_el is not None else ""
        given = _text_of(name_el.find("given-names")) if name_el is not None else ""
        full = f"{given} {surname}".strip() if (surname or given) else _text_of(collab_el)
        if not full:
            continue
        aff_refs = [x.attrib.get("rid", "") for x in contrib.findall("xref[@ref-type='aff']") if x.attrib.get("rid")]
        orcid_el = contrib.find("contrib-id[@contrib-id-type='orcid']")
        doc.authors.append(
            Author(
                name=full,
                surname=surname,
                given_names=given,
                affiliations=aff_refs,
                orcid=_text_of(orcid_el) or None,
                anchor=anchor(f"//contrib-group/contrib[{idx}]", contrib.attrib.get("id")),
            )
        )

    def _parse_sec(sec: ET.Element, level: int, prefix: str) -> SectionNode:
        sec_id = sec.attrib.get("id", prefix)
        title = _text_of(sec.find("title"))
        node = SectionNode(
            section_id=sec_id,
            title=title,
            level=level,
            anchor=anchor(prefix, sec.attrib.get("id")),
        )
        for p_idx, p in enumerate(sec.findall("p"), start=1):
            ptext = _text_of(p)
            if ptext:
                node.paragraphs.append({"text": ptext, "anchor": anchor(f"{prefix}/p[{p_idx}]", p.attrib.get("id"))})
        for s_idx, sub in enumerate(sec.findall("sec"), start=1):
            node.subsections.append(_parse_sec(sub, level + 1, f"{prefix}/sec[{s_idx}]"))
        joined = f"{title} " + " ".join(p["text"] for p in node.paragraphs)
        if _ETHICS_RE.search(title) or (level <= 2 and _ETHICS_RE.search(joined[:300])):
            if title.lower().startswith(("ethic", "irb", "institutional")) or "ethics" in title.lower():
                doc.ethics_statements.append(joined.strip())
        if _COI_RE.search(title):
            doc.coi_statements.append(joined.strip())
        if _FUND_RE.search(title):
            doc.funding_statements.append(joined.strip())
        return node

    # Abstract
    for a_idx, ab in enumerate(root.findall(".//article-meta/abstract"), start=1):
        ab_secs = ab.findall("sec")
        if ab_secs:
            for s_idx, sec in enumerate(ab_secs, start=1):
                doc.abstract_sections.append(_parse_sec(sec, 1, f"//abstract[{a_idx}]/sec[{s_idx}]"))
        else:
            p_list = [{"text": _text_of(p), "anchor": anchor(f"//abstract[{a_idx}]/p[{i}]")} for i, p in enumerate(ab.findall("p"), start=1) if _text_of(p)]
            doc.abstract_sections.append(SectionNode(section_id=f"abstract-{a_idx}", title="Abstract", level=1, paragraphs=p_list, anchor=anchor(f"//abstract[{a_idx}]")))

    # Body sections
    body = root.find("body")
    if body is not None:
        for s_idx, sec in enumerate(body.findall("sec"), start=1):
            doc.sections.append(_parse_sec(sec, 1, f"//body/sec[{s_idx}]"))
        if not doc.sections:
            p_list = [{"text": _text_of(p), "anchor": anchor(f"//body/p[{i}]")} for i, p in enumerate(body.findall("p"), start=1) if _text_of(p)]
            if p_list:
                doc.sections.append(SectionNode(section_id="body", title="Body", level=1, paragraphs=p_list, anchor=anchor("//body")))

    # Tables (preserving rowspan/colspan & table footnotes)
    for t_idx, tw in enumerate(root.findall(".//table-wrap"), start=1):
        tid = tw.attrib.get("id", f"table-{t_idx}")
        label = _text_of(tw.find("label"))
        caption = _text_of(tw.find("caption"))
        cells: list[TableCell] = []
        merged = False
        r_count = 0
        c_max = 0
        tbl_el = tw.find(".//table")
        if tbl_el is not None:
            for row_el in tbl_el.findall(".//tr"):
                r_count += 1
                col_idx = 0
                for cell_el in list(row_el):
                    tag = _strip_ns(cell_el.tag)
                    if tag not in ("td", "th"):
                        continue
                    col_idx += 1
                    rs = int(cell_el.attrib.get("rowspan", "1") or 1) if str(cell_el.attrib.get("rowspan", "1")).isdigit() else 1
                    cs = int(cell_el.attrib.get("colspan", "1") or 1) if str(cell_el.attrib.get("colspan", "1")).isdigit() else 1
                    if rs > 1 or cs > 1:
                        merged = True
                    cells.append(
                        TableCell(
                            text=_text_of(cell_el),
                            row=r_count,
                            col=col_idx,
                            rowspan=rs,
                            colspan=cs,
                            is_header=(tag == "th"),
                            anchor=anchor(f"//table-wrap[{t_idx}]//tr[{r_count}]/{tag}[{col_idx}]", tid, AnchorKind.TABLE_CELL, table_id=tid, table_row=r_count, table_col=col_idx),
                        )
                    )
                c_max = max(c_max, col_idx)
        fns = [_text_of(fn) for fn in tw.findall(".//table-wrap-foot//fn") if _text_of(fn)]
        doc.tables.append(
            TableBlock(
                table_id=tid,
                label=label,
                caption=caption,
                cells=cells,
                footnotes=fns,
                row_count=r_count,
                col_count=c_max,
                has_merged_cells=merged,
                anchor=anchor(f"//table-wrap[{t_idx}]", tid, AnchorKind.TABLE_CELL, table_id=tid),
            )
        )

    # Figures
    for f_idx, fig in enumerate(root.findall(".//fig"), start=1):
        fid = fig.attrib.get("id", f"fig-{f_idx}")
        graphic = fig.find(".//graphic")
        href = ""
        if graphic is not None:
            href = next((v for k, v in graphic.attrib.items() if k.endswith("href")), "")
        doc.figures.append(
            FigureBlock(
                figure_id=fid,
                label=_text_of(fig.find("label")),
                caption=_text_of(fig.find("caption")),
                asset_ref=href,
                anchor=anchor(f"//fig[{f_idx}]", fid, AnchorKind.FIGURE),
            )
        )

    # Display equations
    for e_idx, eq in enumerate(root.findall(".//disp-formula"), start=1):
        eid = eq.attrib.get("id", f"eq-{e_idx}")
        tex = _text_of(eq.find(".//tex-math"))
        mml_el = next((c for c in eq.iter() if _strip_ns(c.tag) == "math"), None)
        mml = ET.tostring(mml_el, encoding="unicode") if mml_el is not None else ""
        doc.equations.append(
            EquationBlock(
                equation_id=eid,
                latex_or_text=tex or _text_of(eq),
                mathml_raw=mml,
                is_display=True,
                anchor=anchor(f"//disp-formula[{e_idx}]", eid, AnchorKind.EQUATION),
            )
        )

    # Back-matter: funding, COI, ethics, footnotes, references
    for fg in root.findall(".//funding-group/funding-statement"):
        txt = _text_of(fg)
        if txt and txt not in doc.funding_statements:
            doc.funding_statements.append(txt)
    for fn in root.findall(".//fn"):
        fn_type = fn.attrib.get("fn-type", "").lower()
        txt = _text_of(fn)
        if not txt:
            continue
        if "coi" in fn_type or "conflict" in fn_type or "competing" in fn_type:
            if txt not in doc.coi_statements:
                doc.coi_statements.append(txt)
        elif "financial" in fn_type or "fund" in fn_type:
            if txt not in doc.funding_statements:
                doc.funding_statements.append(txt)
        elif "ethic" in fn_type:
            if txt not in doc.ethics_statements:
                doc.ethics_statements.append(txt)
        doc.footnotes.append({"id": fn.attrib.get("id", ""), "type": fn_type, "text": txt})

    # Notes sections (e.g. <notes notes-type="COI-statement">)
    for notes in root.findall(".//notes"):
        ntype = notes.attrib.get("notes-type", "").lower()
        txt = _text_of(notes)
        if not txt:
            continue
        if "coi" in ntype or "competing" in ntype or "conflict" in ntype:
            if txt not in doc.coi_statements:
                doc.coi_statements.append(txt)
        elif "fund" in ntype:
            if txt not in doc.funding_statements:
                doc.funding_statements.append(txt)
        elif "ethic" in ntype or "irb" in ntype:
            if txt not in doc.ethics_statements:
                doc.ethics_statements.append(txt)

    # References
    for r_idx, ref in enumerate(root.findall(".//ref-list/ref"), start=1):
        doc.references.append({
            "id": ref.attrib.get("id", f"ref-{r_idx}"),
            "text": _text_of(ref),
            "anchor": anchor(f"//ref-list/ref[{r_idx}]", ref.attrib.get("id")),
        })

    # Supplementary materials (kept linked, never merged into body prose)
    for s_idx, sm in enumerate(root.findall(".//supplementary-material"), start=1):
        sid = sm.attrib.get("id", f"supp-{s_idx}")
        href = next((v for k, v in sm.attrib.items() if k.endswith("href")), "")
        if not href:
            media = sm.find(".//media")
            if media is not None:
                href = next((v for k, v in media.attrib.items() if k.endswith("href")), "")
        doc.supplements.append(
            SupplementLink(
                supplement_id=sid,
                label=_text_of(sm.find("label")),
                href=href,
                caption=_text_of(sm.find("caption")),
                mime_type=sm.attrib.get("mimetype", ""),
                anchor=anchor(f"//supplementary-material[{s_idx}]", sid),
            )
        )

    if not doc.title and not doc.sections:
        doc.warnings.append("Empty or near-empty JATS document: missing title and body sections.")
        doc.completeness = "partial"
    return doc
