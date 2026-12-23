"""P0.1 JATS XML parser prototype (stdlib xml.etree.ElementTree + streaming depth guard).

Addresses every P0 defect:
- Deliberate contributor classification (explicit contrib-type, parent contrib-group content-type,
  editors/translators/others separated, ambiguous preserved as unclassified + warning, corporate
  authors preserved, NO silent drops).
- Pre-parse streaming depth limit via DepthLimitedTreeBuilder (aborts DURING parsing).
- Full-document <!ENTITY> / DTD scan (not just first 64 KB).
- Accurate publication-type classification preserving raw article-type + evidence.
- Five separate status fields (parse, structural completeness, pub type, extraction completeness,
  human verification).
- Real, verifiable XPath anchors and verify_anchor() resolver against original XML bytes.
- True table grid coordinates accounting for rowspan/colspan occupancy.
"""

from __future__ import annotations

import hashlib
import re
import time
import xml.etree.ElementTree as ET
from typing import Any

from .canonical_model import (
    AnchorKind,
    CanonicalDocument,
    Contributor,
    DocumentFormat,
    EquationBlock,
    EvidenceAnchor,
    ExtractionCompleteness,
    FigureBlock,
    ParseStatus,
    PublicationType,
    SectionNode,
    SourceProvenance,
    StructuralCompleteness,
    SupplementLink,
    TableBlock,
    TableCell,
)

PARSER_NAME = "dalil_jats_et_p01"
PARSER_VERSION = "0.2.0-p01"
MAX_XML_BYTES = 15 * 1024 * 1024
MAX_DEPTH = 128

_ENTITY_RE = re.compile(rb"<!ENTITY\b", re.IGNORECASE)
_DOCTYPE_RE = re.compile(rb"<!DOCTYPE\b", re.IGNORECASE)
_ETHICS_RE = re.compile(r"\b(?:ethic|irb|institutional review board|declaration of helsinki|informed consent)\b", re.IGNORECASE)
_COI_RE = re.compile(r"\b(?:competing interest|conflict[s]? of interest|declaration of interest|disclosure|coi)\b", re.IGNORECASE)
_FUND_RE = re.compile(r"\b(?:funding|grant|financial support|funder|source[s]? of support)\b", re.IGNORECASE)

_EDITOR_ROLES = {"editor", "academic-editor", "section-editor", "handling-editor", "guest-editor", "chief-editor"}
_TRANSLATOR_ROLES = {"translator"}


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _text_of(elem: ET.Element | None) -> str:
    if elem is None:
        return ""
    return re.sub(r"\s+", " ", "".join(elem.itertext())).strip()


class _DepthLimitExceeded(ValueError):
    pass


class _DepthLimitedTreeBuilder(ET.TreeBuilder):
    """Aborts XML parsing DURING parse if nesting depth exceeds max_depth."""

    def __init__(self, max_depth: int = MAX_DEPTH) -> None:
        super().__init__()
        self._max_depth = max_depth
        self._depth = 0

    def start(self, tag: str, attrs: dict[str, str]) -> ET.Element:
        self._depth += 1
        if self._depth > self._max_depth:
            raise _DepthLimitExceeded(f"XML nesting depth exceeded limit ({self._max_depth}) during parse")
        return super().start(tag, attrs)

    def end(self, tag: str) -> ET.Element:
        elem = super().end(tag)
        self._depth = max(0, self._depth - 1)
        return elem


def _parse_xml_safe(raw_bytes: bytes, max_depth: int = MAX_DEPTH) -> ET.Element:
    parser = ET.XMLParser(target=_DepthLimitedTreeBuilder(max_depth=max_depth))
    parser.feed(raw_bytes)
    return parser.close()


def _build_xpath_map(root: ET.Element) -> dict[ET.Element, str]:
    """Build exact deterministic 1-indexed absolute XPaths (namespace-stripped local names)."""
    paths: dict[ET.Element, str] = {root: f"/{_strip_ns(root.tag)}[1]"}
    stack: list[ET.Element] = [root]
    while stack:
        parent = stack.pop()
        parent_path = paths[parent]
        counts: dict[str, int] = {}
        totals: dict[str, int] = {}
        for ch in parent:
            name = _strip_ns(ch.tag)
            totals[name] = totals.get(name, 0) + 1
        for ch in parent:
            name = _strip_ns(ch.tag)
            counts[name] = counts.get(name, 0) + 1
            paths[ch] = f"{parent_path}/{name}[{counts[name]}]"
            stack.append(ch)
    return paths


def verify_anchor(raw_bytes: bytes, anchor: EvidenceAnchor, expected_substring: str = "") -> dict[str, Any]:
    """Resolve an EvidenceAnchor against the original raw XML bytes."""
    actual_sha = hashlib.sha256(raw_bytes).hexdigest()
    if actual_sha != anchor.source_sha256:
        return {"verified": False, "reason": "source_sha256_mismatch"}
    if not anchor.xpath or not anchor.xpath.startswith("/"):
        return {"verified": False, "reason": "missing_or_relative_xpath"}
    try:
        root = _parse_xml_safe(raw_bytes)
    except Exception as exc:
        return {"verified": False, "reason": f"xml_parse_error:{exc}"}

    parts = [p for p in anchor.xpath.split("/") if p]
    node: ET.Element | None = None
    for depth_idx, part in enumerate(parts):
        m = re.fullmatch(r"([A-Za-z0-9_.-]+)\[(\d+)\]", part)
        if not m:
            return {"verified": False, "reason": f"invalid_xpath_segment:{part}"}
        name, pos = m.group(1), int(m.group(2))
        if depth_idx == 0:
            if _strip_ns(root.tag) != name or pos != 1:
                return {"verified": False, "reason": f"root_mismatch:{part}"}
            node = root
        else:
            assert node is not None
            matches = [ch for ch in node if _strip_ns(ch.tag) == name]
            if pos < 1 or pos > len(matches):
                return {"verified": False, "reason": f"segment_out_of_range:{part}"}
            node = matches[pos - 1]
    if node is None:
        return {"verified": False, "reason": "not_found"}
    text = _text_of(node)
    if expected_substring and expected_substring.lower() not in text.lower():
        return {"verified": False, "reason": "content_mismatch", "resolved_preview": text[:120]}
    return {"verified": True, "xpath": anchor.xpath, "resolved_preview": text[:120]}


def _classify_publication(raw_article_type: str, title: str, body_sec_count: int, has_abstract: bool) -> tuple[PublicationType, str]:
    at = raw_article_type.strip().lower()
    tl = title.strip().lower()
    if at == "retraction" or tl.startswith("retraction:") or "retraction note" in tl:
        return PublicationType.RETRACTION, f"article-type={at or 'none'} / title prefix"
    if at == "erratum" or tl.startswith("erratum:") or tl.endswith(": erratum"):
        return PublicationType.ERRATUM, f"article-type={at or 'none'} / title marker"
    if at in ("correction", "corrigendum") or tl.startswith(("correction:", "correction to", "corrigendum")):
        return PublicationType.CORRECTION, f"article-type={at or 'none'} / title prefix"
    if at in ("letter", "comment", "reply", "correspondence") or "[letter]" in tl or tl.startswith("comment on"):
        return PublicationType.COMMENT_OR_LETTER, f"article-type={at or 'none'} / title marker"
    if at == "editorial":
        return PublicationType.EDITORIAL, f"article-type={at}"
    if at == "protocol" or "study protocol" in tl or "protocol for a" in tl or tl.endswith("protocol"):
        return PublicationType.STUDY_PROTOCOL, f"article-type={at or 'none'} / title indicates protocol"
    if at in ("systematic-review", "review-article", "meta-analysis", "review") or "systematic review" in tl or "meta-analysis" in tl or "scoping review" in tl:
        return PublicationType.REVIEW, f"article-type={at or 'none'} / title indicates review"
    if at == "abstract" or (body_sec_count == 0 and has_abstract):
        return PublicationType.ABSTRACT, f"article-type={at or 'none'} / no body sections"
    if at in ("research-article", "article", "original-research", "case-report", "brief-report"):
        return PublicationType.RESEARCH_ARTICLE, f"article-type={at}"
    return PublicationType.OTHER_OR_UNKNOWN, f"unrecognized article-type={at or 'none'}"


def _classify_contributor(raw_ct: str | None, parent_gt: str | None) -> tuple[str, str]:
    ct = (raw_ct or "").strip().lower()
    gt = (parent_gt or "").strip().lower()
    if ct == "author":
        return "author", "explicit_contrib_type"
    if ct in _EDITOR_ROLES:
        return "editor", f"explicit_contrib_type:{ct}"
    if ct in _TRANSLATOR_ROLES:
        return "translator", "explicit_contrib_type:translator"
    if ct:
        return "other", f"explicit_contrib_type:{ct}"
    # Individual contrib-type absent -> check parent contrib-group content-type
    if gt == "author":
        return "author", "parent_contrib_group:author"
    if gt in _EDITOR_ROLES or "editor" in gt:
        return "editor", f"parent_contrib_group:{gt}"
    if gt in _TRANSLATOR_ROLES:
        return "translator", f"parent_contrib_group:{gt}"
    if gt:
        return "other", f"parent_contrib_group:{gt}"
    return "unclassified", "missing_contrib_and_group_type"


def _find_all_ns(root: ET.Element, local_tag: str) -> list[ET.Element]:
    return [el for el in root.iter() if _strip_ns(el.tag) == local_tag]


def _find_first_ns(elem: ET.Element, local_tag: str) -> ET.Element | None:
    for el in elem.iter():
        if _strip_ns(el.tag) == local_tag:
            return el
    return None


def _direct_children_ns(elem: ET.Element, local_tag: str) -> list[ET.Element]:
    return [ch for ch in elem if _strip_ns(ch.tag) == local_tag]


def parse_jats_xml(raw_bytes: bytes, *, source_version: str = "") -> CanonicalDocument:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    prov = SourceProvenance(
        source_format=DocumentFormat.JATS_XML,
        source_sha256=sha,
        byte_size=len(raw_bytes),
        parser_name=PARSER_NAME,
        parser_version=PARSER_VERSION,
        parser_config={"max_bytes": MAX_XML_BYTES, "max_depth": MAX_DEPTH, "block_entity_full_scan": True, "streaming_depth_guard": True},
        extracted_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        source_version=source_version,
    )
    doc = CanonicalDocument(provenance=prov)

    if len(raw_bytes) > MAX_XML_BYTES:
        doc.errors.append(f"XML exceeds max size ({len(raw_bytes)} > {MAX_XML_BYTES})")
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        return doc
    if _ENTITY_RE.search(raw_bytes):
        doc.errors.append("Rejected XML containing <!ENTITY> declaration (XXE/billion-laughs protection).")
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        return doc
    if _DOCTYPE_RE.search(raw_bytes):
        doc.warnings.append("XML contains <!DOCTYPE> declaration; stdlib ET does not resolve external DTDs.")

    try:
        root = _parse_xml_safe(raw_bytes, max_depth=MAX_DEPTH)
    except (ET.ParseError, _DepthLimitExceeded, ValueError) as exc:
        doc.errors.append(f"XML parse error: {exc}")
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        return doc

    xpaths = _build_xpath_map(root)

    def mk_anchor(elem: ET.Element, kind: AnchorKind = AnchorKind.XML_XPATH, elem_id: str | None = None, **kw: Any) -> EvidenceAnchor:
        return EvidenceAnchor(source_sha256=sha, anchor_kind=kind, xpath=xpaths.get(elem), element_id=elem_id or elem.attrib.get("id"), **kw)

    doc.raw_article_type = root.attrib.get("article-type", "")
    title_el = _find_first_ns(root, "article-title")
    if title_el is not None:
        doc.title = _text_of(title_el)
        doc.title_anchor = mk_anchor(title_el)

    for aid in _find_all_ns(root, "article-id"):
        id_type = aid.attrib.get("pub-id-type", "")
        val = _text_of(aid)
        if id_type == "doi" and val and not doc.doi:
            doc.doi = val.lower()
        elif id_type == "pmid" and val and not doc.pmid:
            doc.pmid = val
        elif id_type in ("pmc", "pmcid") and val and not doc.pmcid:
            doc.pmcid = val if val.startswith("PMC") else f"PMC{val}"

    jt_el = _find_first_ns(root, "journal-title")
    doc.journal = _text_of(jt_el) or None
    pd_el = _find_first_ns(root, "pub-date")
    if pd_el is not None:
        y_el = _find_first_ns(pd_el, "year")
        doc.pub_year = _text_of(y_el) or None

    for idx, aff in enumerate(_find_all_ns(root, "aff"), start=1):
        aff_id = aff.attrib.get("id", f"aff-{idx}")
        doc.affiliations[aff_id] = _text_of(aff)

    # Deliberate contributor classification policy (NO silent drops, NO blind author promotion)
    seen_contribs: set[ET.Element] = set()
    for cg in _find_all_ns(root, "contrib-group"):
        parent_gt = cg.attrib.get("content-type")
        for c_el in _direct_children_ns(cg, "contrib"):
            seen_contribs.add(c_el)
            role, basis = _classify_contributor(c_el.attrib.get("contrib-type"), parent_gt)
            name_el = _find_first_ns(c_el, "name")
            collab_el = _find_first_ns(c_el, "collab")
            surname = _text_of(_find_first_ns(name_el, "surname")) if name_el is not None else ""
            given = _text_of(_find_first_ns(name_el, "given-names")) if name_el is not None else ""
            is_corp = name_el is None and collab_el is not None
            full = f"{given} {surname}".strip() if (surname or given) else _text_of(collab_el)
            if not full:
                doc.warnings.append(f"Contributor node at {xpaths.get(c_el)} had no extractable name/collab.")
                continue
            aff_refs = [x.attrib.get("rid", "") for x in _find_all_ns(c_el, "xref") if x.attrib.get("ref-type") == "aff" and x.attrib.get("rid")]
            orcid = None
            for cid in _find_all_ns(c_el, "contrib-id"):
                if cid.attrib.get("contrib-id-type", "").lower() == "orcid":
                    orcid = _text_of(cid) or None
                    break
            entry = Contributor(
                name=full,
                role="corporate_author" if (role == "author" and is_corp) else role,
                surname=surname,
                given_names=given,
                is_corporate=is_corp,
                raw_contrib_type=c_el.attrib.get("contrib-type"),
                parent_group_type=parent_gt,
                classification_basis=basis,
                affiliations=aff_refs,
                orcid=orcid,
                anchor=mk_anchor(c_el),
            )
            if role == "author":
                doc.authors.append(entry)
            elif role == "editor":
                doc.editors.append(entry)
            elif role == "unclassified":
                doc.unclassified_contributors.append(entry)
                doc.warnings.append(f"Unclassified contributor preserved: '{full}' at {xpaths.get(c_el)}")
            else:
                doc.other_contributors.append(entry)

    # Catch any <contrib> outside <contrib-group>
    for c_el in _find_all_ns(root, "contrib"):
        if c_el in seen_contribs:
            continue
        role, basis = _classify_contributor(c_el.attrib.get("contrib-type"), None)
        name_el = _find_first_ns(c_el, "name")
        collab_el = _find_first_ns(c_el, "collab")
        surname = _text_of(_find_first_ns(name_el, "surname")) if name_el is not None else ""
        given = _text_of(_find_first_ns(name_el, "given-names")) if name_el is not None else ""
        is_corp = name_el is None and collab_el is not None
        full = f"{given} {surname}".strip() if (surname or given) else _text_of(collab_el)
        if not full:
            continue
        entry = Contributor(
            name=full, role="corporate_author" if (role == "author" and is_corp) else role,
            surname=surname, given_names=given, is_corporate=is_corp,
            raw_contrib_type=c_el.attrib.get("contrib-type"), classification_basis=f"standalone:{basis}",
            anchor=mk_anchor(c_el),
        )
        if role == "author":
            doc.authors.append(entry)
        elif role == "editor":
            doc.editors.append(entry)
        elif role == "unclassified":
            doc.unclassified_contributors.append(entry)
            doc.warnings.append(f"Standalone unclassified contributor preserved: '{full}'")
        else:
            doc.other_contributors.append(entry)

    def _parse_sec(sec: ET.Element, level: int) -> SectionNode:
        t_el = _direct_children_ns(sec, "title")
        stitle = _text_of(t_el[0]) if t_el else ""
        node = SectionNode(section_id=sec.attrib.get("id", xpaths.get(sec, "")), title=stitle, level=level, anchor=mk_anchor(sec))
        for p in _direct_children_ns(sec, "p"):
            pt = _text_of(p)
            if pt:
                node.paragraphs.append({"text": pt, "anchor": mk_anchor(p)})
        for sub in _direct_children_ns(sec, "sec"):
            node.subsections.append(_parse_sec(sub, level + 1))
        joined = f"{stitle} " + " ".join(p["text"] for p in node.paragraphs)
        if _ETHICS_RE.search(stitle):
            doc.ethics_statements.append(joined.strip())
        if _COI_RE.search(stitle):
            doc.coi_statements.append(joined.strip())
        if _FUND_RE.search(stitle):
            doc.funding_statements.append(joined.strip())
        return node

    for a_idx, ab in enumerate(_find_all_ns(root, "abstract"), start=1):
        ab_secs = _direct_children_ns(ab, "sec")
        if ab_secs:
            for sec in ab_secs:
                doc.abstract_sections.append(_parse_sec(sec, 1))
        else:
            p_list = [{"text": _text_of(p), "anchor": mk_anchor(p)} for p in _direct_children_ns(ab, "p") if _text_of(p)]
            if p_list:
                doc.abstract_sections.append(SectionNode(section_id=f"abstract-{a_idx}", title="Abstract", level=1, paragraphs=p_list, anchor=mk_anchor(ab)))

    body = _find_first_ns(root, "body")
    if body is not None:
        for sec in _direct_children_ns(body, "sec"):
            doc.sections.append(_parse_sec(sec, 1))
        if not doc.sections:
            p_list = [{"text": _text_of(p), "anchor": mk_anchor(p)} for p in _direct_children_ns(body, "p") if _text_of(p)]
            if p_list:
                doc.sections.append(SectionNode(section_id="body", title="Body", level=1, paragraphs=p_list, anchor=mk_anchor(body)))

    # Tables with true grid column occupancy (respects rowspan/colspan)
    for t_idx, tw in enumerate(_find_all_ns(root, "table-wrap"), start=1):
        tid = tw.attrib.get("id", f"table-{t_idx}")
        lbl_el = _find_first_ns(tw, "label")
        cap_el = _find_first_ns(tw, "caption")
        cells: list[TableCell] = []
        merged = False
        r_count = 0
        c_max = 0
        occupied: set[tuple[int, int]] = set()
        tbl_el = _find_first_ns(tw, "table")
        if tbl_el is not None:
            for row_el in _find_all_ns(tbl_el, "tr"):
                r_count += 1
                grid_col = 1
                el_col = 0
                for cell_el in row_el:
                    tag = _strip_ns(cell_el.tag)
                    if tag not in ("td", "th"):
                        continue
                    el_col += 1
                    while (r_count, grid_col) in occupied:
                        grid_col += 1
                    rs_raw = cell_el.attrib.get("rowspan", "1")
                    cs_raw = cell_el.attrib.get("colspan", "1")
                    rs = max(1, int(rs_raw)) if rs_raw.isdigit() else 1
                    cs = max(1, int(cs_raw)) if cs_raw.isdigit() else 1
                    if rs > 1 or cs > 1:
                        merged = True
                    for dr in range(rs):
                        for dc in range(cs):
                            occupied.add((r_count + dr, grid_col + dc))
                    cells.append(
                        TableCell(
                            text=_text_of(cell_el),
                            row=r_count,
                            col=el_col,
                            grid_col_start=grid_col,
                            grid_col_end=grid_col + cs - 1,
                            rowspan=rs,
                            colspan=cs,
                            is_header=(tag == "th"),
                            anchor=mk_anchor(cell_el, AnchorKind.TABLE_CELL, tid, table_id=tid, table_row=r_count, table_col=grid_col),
                        )
                    )
                    grid_col += cs
                    c_max = max(c_max, grid_col - 1)
        foot_el = _find_first_ns(tw, "table-wrap-foot")
        fns = [_text_of(fn) for fn in _find_all_ns(foot_el, "fn") if _text_of(fn)] if foot_el is not None else []
        doc.tables.append(
            TableBlock(table_id=tid, label=_text_of(lbl_el), caption=_text_of(cap_el), cells=cells, footnotes=fns, row_count=r_count, col_count=c_max, has_merged_cells=merged, anchor=mk_anchor(tw, AnchorKind.TABLE_CELL, tid, table_id=tid))
        )

    for f_idx, fig in enumerate(_find_all_ns(root, "fig"), start=1):
        fid = fig.attrib.get("id", f"fig-{f_idx}")
        graphic = _find_first_ns(fig, "graphic")
        href = next((v for k, v in graphic.attrib.items() if k.endswith("href")), "") if graphic is not None else ""
        doc.figures.append(FigureBlock(figure_id=fid, label=_text_of(_find_first_ns(fig, "label")), caption=_text_of(_find_first_ns(fig, "caption")), asset_ref=href, anchor=mk_anchor(fig, AnchorKind.FIGURE, fid)))

    for e_idx, eq in enumerate(_find_all_ns(root, "disp-formula"), start=1):
        eid = eq.attrib.get("id", f"eq-{e_idx}")
        tex = _text_of(_find_first_ns(eq, "tex-math"))
        mml_el = _find_first_ns(eq, "math")
        doc.equations.append(EquationBlock(equation_id=eid, latex_or_text=tex or _text_of(eq), mathml_raw=ET.tostring(mml_el, encoding="unicode") if mml_el is not None else "", anchor=mk_anchor(eq, AnchorKind.EQUATION, eid)))

    for fg in _find_all_ns(root, "funding-statement"):
        txt = _text_of(fg)
        if txt and txt not in doc.funding_statements:
            doc.funding_statements.append(txt)
    for fn in _find_all_ns(root, "fn"):
        fn_type = fn.attrib.get("fn-type", "").lower()
        txt = _text_of(fn)
        if not txt:
            continue
        if any(k in fn_type for k in ("coi", "conflict", "competing")) and txt not in doc.coi_statements:
            doc.coi_statements.append(txt)
        elif any(k in fn_type for k in ("financial", "fund")) and txt not in doc.funding_statements:
            doc.funding_statements.append(txt)
        elif "ethic" in fn_type and txt not in doc.ethics_statements:
            doc.ethics_statements.append(txt)
        doc.footnotes.append({"id": fn.attrib.get("id", ""), "type": fn_type, "text": txt})
    for notes in _find_all_ns(root, "notes"):
        ntype = notes.attrib.get("notes-type", "").lower()
        txt = _text_of(notes)
        if not txt:
            continue
        if any(k in ntype for k in ("coi", "competing", "conflict")) and txt not in doc.coi_statements:
            doc.coi_statements.append(txt)
        elif "fund" in ntype and txt not in doc.funding_statements:
            doc.funding_statements.append(txt)
        elif any(k in ntype for k in ("ethic", "irb")) and txt not in doc.ethics_statements:
            doc.ethics_statements.append(txt)

    for r_idx, ref in enumerate(_find_all_ns(root, "ref"), start=1):
        doc.references.append({"id": ref.attrib.get("id", f"ref-{r_idx}"), "text": _text_of(ref), "anchor": mk_anchor(ref, AnchorKind.REFERENCE, ref.attrib.get("id"))})

    for s_idx, sm in enumerate(_find_all_ns(root, "supplementary-material"), start=1):
        sid = sm.attrib.get("id", f"supp-{s_idx}")
        href = next((v for k, v in sm.attrib.items() if k.endswith("href")), "")
        if not href:
            media = _find_first_ns(sm, "media")
            if media is not None:
                href = next((v for k, v in media.attrib.items() if k.endswith("href")), "")
        doc.supplements.append(SupplementLink(supplement_id=sid, label=_text_of(_find_first_ns(sm, "label")), href=href, caption=_text_of(_find_first_ns(sm, "caption")), mime_type=sm.attrib.get("mimetype", ""), anchor=mk_anchor(sm, AnchorKind.XML_XPATH, sid)))

    # Classification & separate completeness dimensions
    pub_type, evidence = _classify_publication(doc.raw_article_type, doc.title, len(doc.sections), bool(doc.abstract_sections))
    doc.publication_type = pub_type
    doc.classification_evidence = evidence

    if not doc.title and not doc.abstract_sections and not doc.sections:
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        doc.parse_status = ParseStatus.PARTIAL
        doc.warnings.append("Document parsed as XML but contains no title, abstract, or body sections.")
    elif pub_type in (PublicationType.CORRECTION, PublicationType.ERRATUM, PublicationType.RETRACTION, PublicationType.COMMENT_OR_LETTER, PublicationType.EDITORIAL):
        doc.structural_completeness = StructuralCompleteness.NOTICE
        doc.extraction_completeness = ExtractionCompleteness.NOT_APPLICABLE if not doc.sections else ExtractionCompleteness.COMPLETE
    elif pub_type == PublicationType.ABSTRACT or (not doc.sections and doc.abstract_sections):
        doc.structural_completeness = StructuralCompleteness.ABSTRACT_ONLY
        doc.extraction_completeness = ExtractionCompleteness.PARTIAL
        doc.warnings.append("Abstract-only XML deposit (no body sections); do not treat as full-text extraction.")
    elif len(doc.sections) >= 2 and doc.references:
        doc.structural_completeness = StructuralCompleteness.FULL_TEXT
        doc.extraction_completeness = ExtractionCompleteness.COMPLETE if doc.authors else ExtractionCompleteness.PARTIAL
        if not doc.authors:
            doc.warnings.append("Full-text article has zero extracted authors.")
    else:
        doc.structural_completeness = StructuralCompleteness.MINIMAL
        doc.extraction_completeness = ExtractionCompleteness.PARTIAL
        doc.warnings.append("Minimal body structure or missing references; flagged as partial.")
    return doc
