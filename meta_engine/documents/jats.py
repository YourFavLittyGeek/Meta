"""Production JATS/XML parser for DALIL's Scientific Document Intelligence Engine.

Security & scientific-integrity guarantees:
- `<!ENTITY>` rejection (XXE / billion-laughs protection) by byte scan AND by expat's declaration
  handler, so UTF-16 or otherwise encoded input cannot bypass it; `<!DOCTYPE>` warning.
- Streaming nesting-depth guard (`_DepthLimitedTreeBuilder`) aborting DURING parse.
- Byte-size cap (`MAX_XML_BYTES = 15 MB`).
- Namespace-agnostic traversal and deterministic 1-indexed absolute XPath generation.
- Deliberate contributor classification (explicit author, parent contrib-group author,
  corporate `<collab>`, editors/translators/others separated, ambiguous preserved as
  `unclassified` with warning — zero silent drops).
- True table grid occupancy (`grid_col_start`/`grid_col_end` honoring `rowspan`/`colspan`).
- Superscripts/subscripts stay visible (`45^{1}`, `10^{-5}`), because flattening them changes numbers.
- Metadata comes from the article's own `<front>`: never from `<sub-article>`, `<response>` or references.
- Preserves lists, nested sections, back matter, appendices, figures/captions, equations/MathML,
  footnotes, references, funding, COI, ethics, publication types, correction/retraction
  relationships, supplements, and unrecognized elements in full (`unknown_elements` + warning).
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from typing import Any, Iterator
from xml.parsers import expat

from meta_engine.documents.models import (
    AnchorKind,
    CanonicalDocument,
    Contributor,
    DocumentFormat,
    DocumentRelationship,
    DocumentStatus,
    EquationBlock,
    EvidenceAnchor,
    ExtractionCompleteness,
    FigureBlock,
    ParseStatus,
    PublicationType,
    RetainedUnknownElement,
    SectionBlock,
    SectionNode,
    StructuralCompleteness,
    SupplementLink,
    TableBlock,
    TableCell,
)

PARSER_NAME = "dalil_jats_xml"
PARSER_VERSION = "1.1.0"
MAX_XML_BYTES = 15 * 1024 * 1024
MAX_DEPTH = 128
MAX_COLSPAN = 1000  # same limit as the HTML table model
MAX_GRID_SLOTS = 1_000_000  # merged-cell slots per table; stops `rowspan`/`colspan` memory bombs

_ENTITY_RE = re.compile(rb"<!ENTITY\b", re.IGNORECASE)
_DOCTYPE_RE = re.compile(rb"<!DOCTYPE\b", re.IGNORECASE)
_ETHICS_RE = re.compile(r"\b(?:ethics?|ethical|irb|institutional review board|declaration of helsinki|informed consent)\b", re.IGNORECASE)
_COI_RE = re.compile(r"\b(?:(?:competing|conflicting) (?:financial )?interests?|conflicts? of interests?|declarations? of interests?|disclosures?|coi)\b", re.IGNORECASE)
_FUND_RE = re.compile(r"\b(?:funding|grants?|financial support|funders?|sources? of support)\b", re.IGNORECASE)
_EDITOR_ROLES = frozenset({"editor", "academic-editor", "section-editor", "handling-editor", "guest-editor", "chief-editor"})
_TRANSLATOR_ROLES = frozenset({"translator"})
# Collected document-wide into their own lists, so sections do not repeat them
_COLLECTED_ELSEWHERE = frozenset({"title", "label", "table-wrap", "fig", "disp-formula", "supplementary-material", "ref-list"})
# Scientific prose that is not a plain paragraph: kept in reading order as its own block type
_TEXT_BLOCKS = {
    "boxed-text": "boxed_text", "disp-quote": "quote", "def-list": "definition_list", "statement": "statement",
    "preformat": "preformatted", "fn-group": "footnote_group", "verse-group": "verse", "attrib": "attribution",
}
_NESTED_ARTICLES = frozenset({"sub-article", "response"})
_SPACED = frozenset({
    "break", "p", "title", "label", "caption", "list", "list-item", "def-item", "term", "def", "sec", "table", "tr", "td", "th",
    "table-wrap", "fig", "disp-formula", "fn", "boxed-text", "disp-quote", "attrib", "award-group", "funding-source", "award-id",
})


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _render(elem: ET.Element, *, markup: bool, skip: frozenset[str] = frozenset()) -> Iterator[str]:
    if elem.text:
        yield elem.text
    for ch in elem:
        name = strip_ns(ch.tag)
        if name not in skip:
            inner = "".join(_render(ch, markup=markup, skip=skip))
            if markup and name in ("sup", "sub") and re.search(r"[^\W_]|[+\-\u2212]", inner):
                yield f"{'^' if name == 'sup' else '_'}{{{inner.strip()}}}"
            else:
                yield f" {inner} " if name in _SPACED else inner
        if ch.tail:
            yield ch.tail


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _text_of(elem: ET.Element | None) -> str:
    """Element text with superscripts/subscripts marked and line/block breaks kept as spaces.

    Without this `45<sup>1</sup>` reads as 451 and `12<break/>34` as 1234.
    """
    return "" if elem is None else _collapse("".join(_render(elem, markup=True)))


def _plain_text_of(elem: ET.Element | None, skip: frozenset[str] = frozenset()) -> str:
    """Text without superscript markers, for names and titles that are matched against other sources."""
    return "" if elem is None else _collapse("".join(_render(elem, markup=False, skip=skip)))


class DepthLimitExceeded(ValueError):
    """Raised during streaming XML parse when nesting exceeds MAX_DEPTH."""


class _DepthLimitedTreeBuilder(ET.TreeBuilder):
    def __init__(self, max_depth: int = MAX_DEPTH) -> None:
        super().__init__()
        self._max_depth = max_depth
        self._depth = 0

    def start(self, tag: str, attrs: dict[str, str]) -> ET.Element:
        self._depth += 1
        if self._depth > self._max_depth:
            raise DepthLimitExceeded(f"XML nesting depth exceeded limit ({self._max_depth}) during parse")
        return super().start(tag, attrs)

    def end(self, tag: str) -> ET.Element:
        elem = super().end(tag)
        self._depth = max(0, self._depth - 1)
        return elem


class EntityDeclarationError(ValueError):
    """Raised when a document declares XML entities, in any encoding."""


def _reject_entity_declarations(raw_bytes: bytes) -> None:
    def _declared(name: str, *_: Any) -> None:
        raise EntityDeclarationError(f"Rejected XML containing an entity declaration ({name!r}).")

    scanner = expat.ParserCreate()
    scanner.EntityDeclHandler = _declared
    try:
        scanner.Parse(raw_bytes, True)
    except expat.ExpatError:
        pass  # not well-formed: the real parse below reports it


def safe_parse_xml(raw_bytes: bytes, max_depth: int = MAX_DEPTH) -> ET.Element:
    _reject_entity_declarations(raw_bytes)
    parser = ET.XMLParser(target=_DepthLimitedTreeBuilder(max_depth=max_depth))
    parser.feed(raw_bytes)
    return parser.close()


def build_xpath_map(root: ET.Element) -> dict[ET.Element, str]:
    paths: dict[ET.Element, str] = {root: f"/{strip_ns(root.tag)}[1]"}
    stack: list[ET.Element] = [root]
    while stack:
        parent = stack.pop()
        parent_path = paths[parent]
        counts: dict[str, int] = {}
        for ch in parent:
            name = strip_ns(ch.tag)
            counts[name] = counts.get(name, 0) + 1
            paths[ch] = f"{parent_path}/{name}[{counts[name]}]"
            stack.append(ch)
    return paths


def _iter_outside(root: ET.Element, skip: frozenset[str]) -> Iterator[ET.Element]:
    """Document-order traversal that does not enter `skip` elements below `root`."""
    yield root
    for ch in root:
        if strip_ns(ch.tag) not in skip:
            yield from _iter_outside(ch, skip)


def _find_first_ns(elem: ET.Element, local_tag: str) -> ET.Element | None:
    for el in elem.iter():
        if strip_ns(el.tag) == local_tag:
            return el
    return None


def _direct_children_ns(elem: ET.Element, local_tag: str) -> list[ET.Element]:
    return [ch for ch in elem if strip_ns(ch.tag) == local_tag]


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
    if gt == "author":
        return "author", "parent_contrib_group:author"
    if gt in _EDITOR_ROLES or "editor" in gt:
        return "editor", f"parent_contrib_group:{gt}"
    if gt in _TRANSLATOR_ROLES:
        return "translator", "parent_contrib_group:translator"
    if gt:
        return "other", f"parent_contrib_group:{gt}"
    return "unclassified", "missing_contrib_and_group_type"


def _classify_publication(raw_article_type: str, title: str, body_sec_count: int, has_abstract: bool) -> tuple[PublicationType, str]:
    at = raw_article_type.strip().lower()
    tl = title.strip().lower()
    if at == "retraction" or tl.startswith("retraction:") or "retraction note" in tl:
        return PublicationType.RETRACTION, f"article-type={at or 'none'} / title"
    if at == "erratum" or tl.startswith("erratum:") or tl.endswith(": erratum"):
        return PublicationType.ERRATUM, f"article-type={at or 'none'} / title"
    if at in ("correction", "corrigendum") or tl.startswith(("correction:", "correction to", "corrigendum")):
        return PublicationType.CORRECTION, f"article-type={at or 'none'} / title"
    if at in ("letter", "comment", "reply", "correspondence") or "[letter]" in tl or tl.startswith("comment on"):
        return PublicationType.COMMENT_OR_LETTER, f"article-type={at or 'none'} / title"
    if at == "editorial":
        return PublicationType.EDITORIAL, f"article-type={at}"
    if at == "protocol" or "study protocol" in tl or "protocol for a" in tl or tl.endswith("protocol"):
        return PublicationType.STUDY_PROTOCOL, f"article-type={at or 'none'} / title"
    if at in ("systematic-review", "review-article", "meta-analysis", "review") or any(k in tl for k in ("systematic review", "meta-analysis", "scoping review")):
        return PublicationType.REVIEW, f"article-type={at or 'none'} / title"
    if at == "abstract" or (body_sec_count == 0 and has_abstract):
        return PublicationType.ABSTRACT, f"article-type={at or 'none'} / no body sections"
    if at in ("research-article", "article", "original-research", "case-report", "brief-report"):
        return PublicationType.RESEARCH_ARTICLE, f"article-type={at}"
    return PublicationType.OTHER_OR_UNKNOWN, f"unrecognized article-type={at or 'none'}"


def _detect_licence(raw_text: str) -> tuple[str | None, str | None]:
    m = re.search(r"creativecommons\.org/licenses/([a-z-]+)/([0-9.]+)", raw_text, re.I)
    if m:
        return f"CC {m.group(1).upper().replace('-', ' ')}", m.group(2)
    if re.search(r"Creative Commons Attribution License \(CC BY\)", raw_text, re.I):
        return "CC BY", None
    if re.search(r"CC-BY 4\.0", raw_text, re.I):
        return "CC BY", "4.0"
    return None, None


def _span(raw: str | None, limit: int) -> tuple[int, bool]:
    """Usable `rowspan`/`colspan` and whether the declared value could be used unchanged."""
    if raw is None or raw.strip() in ("", "1"):
        return 1, True
    if not re.fullmatch(r"[0-9]{1,6}", raw.strip()) or int(raw) < 1:
        return 1, False
    return min(int(raw), limit), int(raw) <= limit


def parse_jats_xml(
    raw_bytes: bytes,
    *,
    source_document_id: str | None = None,
    extraction_run_id: str | None = None,
    source_version: str = "",
    max_bytes: int = MAX_XML_BYTES,
    max_depth: int = MAX_DEPTH,
) -> CanonicalDocument:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    doc = CanonicalDocument(
        source_document_id=source_document_id,
        extraction_run_id=extraction_run_id,
        source_format=DocumentFormat.JATS_XML,
        source_sha256=sha,
        byte_size=len(raw_bytes),
        source_version=source_version,
        parser_name=PARSER_NAME,
        parser_version=PARSER_VERSION,
        parser_config={"max_bytes": max_bytes, "max_depth": max_depth, "block_entity": True, "streaming_depth_guard": True},
    )

    if len(raw_bytes) > max_bytes:
        doc.errors.append(f"XML exceeds max size ({len(raw_bytes)} > {max_bytes})")
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        doc.document_status = DocumentStatus.VERIFICATION_FAILED
        return doc
    if _ENTITY_RE.search(raw_bytes):
        doc.errors.append("Rejected XML containing <!ENTITY> declaration (XXE/billion-laughs protection).")
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        doc.document_status = DocumentStatus.VERIFICATION_FAILED
        return doc
    if _DOCTYPE_RE.search(raw_bytes):
        doc.warnings.append("XML contains <!DOCTYPE> declaration; external DTDs are never resolved.")

    try:
        root = safe_parse_xml(raw_bytes, max_depth=max_depth)
    except (ET.ParseError, DepthLimitExceeded, ValueError) as exc:
        doc.errors.append(f"XML parse error: {exc}")
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        doc.document_status = DocumentStatus.VERIFICATION_FAILED
        return doc

    def fail(message: str) -> CanonicalDocument:
        doc.errors.append(message)
        doc.parse_status = ParseStatus.FAILED
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        doc.document_status = DocumentStatus.VERIFICATION_FAILED
        return doc

    xpaths = build_xpath_map(root)
    # Services such as NCBI wrap the article; several articles in one file would be mixed into one paper
    articles = [root] if strip_ns(root.tag) == "article" else [el for el in _iter_outside(root, frozenset({"article"}) | _NESTED_ARTICLES)
                                                                for el in _direct_children_ns(el, "article")]
    if len(articles) != 1:
        return fail(f"Expected exactly one JATS <article>, found {len(articles)} (root element <{strip_ns(root.tag)}>).")
    root = articles[0]
    main_elements = list(_iter_outside(root, _NESTED_ARTICLES))
    gaps: list[str] = []  # content that is in the source but could not be structured

    def find_main(local_tag: str) -> list[ET.Element]:
        """Elements of this article only, without peer reviews, replies and translations."""
        return [el for el in main_elements if strip_ns(el.tag) == local_tag]

    def retain(elem: ET.Element) -> None:
        doc.unknown_elements.append(RetainedUnknownElement(
            tag=strip_ns(elem.tag), xpath=xpaths.get(elem), attrs=dict(elem.attrib),
            text=_text_of(elem), raw_fragment=ET.tostring(elem, encoding="unicode"),
        ))

    nested = [el for tag in _NESTED_ARTICLES for el in _direct_children_ns(root, tag)]
    if nested:
        doc.warnings.append(
            f"{len(nested)} nested article(s) (peer review, reply or translation) are not part of this paper and were not parsed: "
            + ", ".join(xpaths[el] for el in nested)
        )
    front = next(iter(_direct_children_ns(root, "front")), None)
    meta = next(iter(_direct_children_ns(front, "article-meta")), None) if front is not None else None
    if meta is None:
        doc.warnings.append("No <front>/<article-meta>: title, authors and identifiers could not be located.")
        meta = ET.Element("article-meta")

    def mk_anchor(elem: ET.Element, kind: AnchorKind = AnchorKind.XML_XPATH, elem_id: str | None = None, text: str | None = None, **kw: Any) -> EvidenceAnchor:
        return EvidenceAnchor(
            source_sha256=sha,
            source_document_id=source_document_id,
            source_version=source_version,
            parser_name=PARSER_NAME,
            parser_version=PARSER_VERSION,
            extraction_run_id=extraction_run_id,
            anchor_kind=kind,
            xpath=xpaths.get(elem),
            element_id=elem_id or elem.attrib.get("id"),
            source_text=text if text is not None else _text_of(elem)[:500],
            **kw,
        )

    doc.raw_article_type = root.attrib.get("article-type", "")
    permissions = _find_first_ns(meta, "permissions")
    lic_name, lic_ver = _detect_licence(ET.tostring(permissions, encoding="unicode")) if permissions is not None else (None, None)
    doc.licence, doc.licence_version = lic_name, lic_ver

    title_group = next(iter(_direct_children_ns(meta, "title-group")), None)
    title_el = _find_first_ns(title_group, "article-title") if title_group is not None else None
    if title_el is None:
        doc.warnings.append("No article title found in the article metadata.")
    else:
        doc.title = _plain_text_of(title_el, frozenset({"fn", "xref"}))
        doc.title_anchor = mk_anchor(title_el)

    for aid in _direct_children_ns(meta, "article-id"):
        id_type = aid.attrib.get("pub-id-type", "")
        val = _text_of(aid)
        if id_type == "doi" and val and not doc.doi:
            doc.doi = val.lower()
        elif id_type == "pmid" and val and not doc.pmid:
            doc.pmid = val
        elif id_type in ("pmc", "pmcid") and val and not doc.pmcid:
            doc.pmcid = val if val.startswith("PMC") else f"PMC{val}"

    jt_el = _find_first_ns(front, "journal-title") if front is not None else None
    doc.journal = _text_of(jt_el) or None
    years = {
        el.attrib.get("pub-type") or el.attrib.get("date-type") or "unspecified": _text_of(_find_first_ns(el, "year"))
        for el in reversed(_direct_children_ns(meta, "pub-date"))
        if _find_first_ns(el, "year") is not None and "pmc-release" not in (el.attrib.get("pub-type"), el.attrib.get("date-type"))
    }
    if years:
        doc.pub_year = list(years.values())[-1] or None  # the first one in the document
        if len(set(years.values())) > 1:
            doc.warnings.append(f"Publication dates disagree on the year; using {doc.pub_year}: {dict(reversed(years.items()))}")

    for idx, aff in enumerate(find_main("aff"), start=1):
        doc.affiliations[aff.attrib.get("id", f"aff-{idx}")] = _plain_text_of(aff)

    # Relationships (correction/erratum/retraction/supplement links)
    for rel_el in find_main("related-article"):
        rtype = rel_el.attrib.get("related-article-type", "related")
        href = next((v for k, v in rel_el.attrib.items() if k.endswith("href")), "")
        doc.relationships.append(DocumentRelationship(
            relation_type=rtype,
            target_id=href or rel_el.attrib.get("ext-link-type", ""),
            id_type=rel_el.attrib.get("ext-link-type", ""),
            label=_text_of(rel_el),
        ))

    # Deliberate contributor classification (zero silent drops)
    parents = {ch: el for el in main_elements for ch in el}
    in_front = set(_iter_outside(meta, frozenset()))

    def _ingest_contrib(c_el: ET.Element, parent_gt: str | None, *, standalone: bool, group: str | None) -> None:
        role, basis = _classify_contributor(c_el.attrib.get("contrib-type"), parent_gt)
        if group is not None:  # listed inside a <collab>: part of the group, not an author in the byline
            role, basis = "collaborator", f"member_of_collab:{group}"
        elif c_el not in in_front:
            role, basis = "other", f"outside_article_metadata:{basis}"
        elif standalone:
            basis = f"standalone:{basis}"
        own = list(_iter_outside(c_el, frozenset({"collab"})))  # without the members of a group
        name_el = next((el for el in own if strip_ns(el.tag) == "name"), None)
        collab_el = _find_first_ns(c_el, "collab")
        surname = _plain_text_of(_find_first_ns(name_el, "surname")) if name_el is not None else ""
        given = _plain_text_of(_find_first_ns(name_el, "given-names")) if name_el is not None else ""
        collab = _plain_text_of(collab_el, frozenset({"contrib-group", "contrib", "xref"}))
        is_corp = name_el is None and collab_el is not None
        full = f"{given} {surname}".strip() if (surname or given) else collab
        if not full:
            doc.warnings.append(f"Contributor at {xpaths.get(c_el)} had no extractable name/collab.")
            retain(c_el)
            return
        if name_el is not None and collab:
            doc.warnings.append(f"Contributor '{full}' is also listed with the group '{collab}' at {xpaths.get(c_el)}")
        aff_refs = [x.attrib["rid"] for x in own if strip_ns(x.tag) == "xref" and x.attrib.get("ref-type") == "aff" and x.attrib.get("rid")]
        orcid = next((_text_of(x) or None for x in own if strip_ns(x.tag) == "contrib-id" and x.attrib.get("contrib-id-type", "").lower() == "orcid"), None)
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
            anchor=mk_anchor(c_el),  # the source's own text: "Smith Alice" there is "Alice Smith" here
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

    for c_el in find_main("contrib"):
        holder: ET.Element | None = parents.get(c_el)
        in_group = holder is not None and strip_ns(holder.tag) == "contrib-group"
        parent_type = holder.attrib.get("content-type") if in_group and holder is not None else None
        group_name = None
        while holder is not None:
            if strip_ns(holder.tag) == "collab":
                group_name = _plain_text_of(holder, frozenset({"contrib-group", "contrib", "xref"}))
                break
            holder = parents.get(holder)
        _ingest_contrib(c_el, parent_type, standalone=not in_group, group=group_name)

    def _note_statement(target: list[str], text: str) -> None:
        if text and text not in target:
            target.append(text)

    def _add_blocks(node: SectionNode, children: list[ET.Element], level: int) -> None:
        """Append `children` in reading order. Whatever is not recognized is retained, never dropped."""
        for ch in children:
            tag = strip_ns(ch.tag)
            text = _text_of(ch)
            if tag == "p":
                if text:
                    node.blocks.append(SectionBlock(block_type="paragraph", text=text, anchor=mk_anchor(ch)))
            elif tag == "list":
                items = [t for t in (_text_of(li) for li in _direct_children_ns(ch, "list-item")) if t]
                if items:
                    node.blocks.append(SectionBlock(block_type="list", items=items, text="; ".join(items), anchor=mk_anchor(ch)))
            elif tag in ("sec", "app", "notes", "ack", "glossary"):
                node.subsections.append(_parse_sec(ch, level + 1))
            elif tag in _TEXT_BLOCKS:
                if text:
                    node.blocks.append(SectionBlock(block_type=_TEXT_BLOCKS[tag], text=text, anchor=mk_anchor(ch)))
            elif tag not in _COLLECTED_ELSEWHERE:
                retain(ch)

    def _parse_sec(sec: ET.Element, level: int) -> SectionNode:
        tag = strip_ns(sec.tag)
        t_els = _direct_children_ns(sec, "title")
        stitle = _text_of(t_els[0]) if t_els else ""
        node = SectionNode(section_id=sec.attrib.get("id", xpaths.get(sec, "")), title=stitle, level=level,
                           kind="" if tag == "sec" else tag, anchor=mk_anchor(sec, text=stitle or None))
        _add_blocks(node, list(sec), level)
        kind = f"{stitle} {(sec.attrib.get('sec-type') or sec.attrib.get('notes-type') or '').replace('-', ' ')}"
        for pattern, target in ((_ETHICS_RE, doc.ethics_statements), (_COI_RE, doc.coi_statements), (_FUND_RE, doc.funding_statements)):
            if pattern.search(kind) and (node.blocks or node.subsections):
                _note_statement(target, _text_of(sec))
        return node

    def _loose(parent: ET.Element) -> list[ET.Element]:
        return [ch for ch in parent if strip_ns(ch.tag) != "sec"]

    for a_idx, ab in enumerate(find_main("abstract") + find_main("trans-abstract"), start=1):
        ab_kind = ab.attrib.get("abstract-type", "") or ("translated" if strip_ns(ab.tag) == "trans-abstract" else "")
        own_title = next((_text_of(t) for t in _direct_children_ns(ab, "title")), "")
        node = SectionNode(section_id=f"abstract-{a_idx}", title=own_title or "Abstract", level=1, kind=ab_kind, anchor=mk_anchor(ab))
        _add_blocks(node, _loose(ab), 1)
        if node.blocks:
            doc.abstract_sections.append(node)
        for sec in _direct_children_ns(ab, "sec"):
            part = _parse_sec(sec, 1)
            part.kind = ab_kind
            doc.abstract_sections.append(part)

    body = next(iter(_direct_children_ns(root, "body")), None)
    if body is not None:
        node = SectionNode(section_id="body", title="Body", level=1, anchor=mk_anchor(body))
        _add_blocks(node, _loose(body), 1)
        if node.blocks or node.subsections:  # text beside or instead of sections
            doc.sections.append(node)
        doc.sections.extend(_parse_sec(sec, 1) for sec in _direct_children_ns(body, "sec"))

    for back in _direct_children_ns(root, "back"):
        for ch in back:
            tag = strip_ns(ch.tag)
            if tag == "app-group":
                doc.back_sections.extend(_parse_sec(app, 1) for app in _direct_children_ns(ch, "app"))
            elif tag in ("sec", "ack", "app", "notes", "glossary"):
                doc.back_sections.append(_parse_sec(ch, 1))
            elif tag in _TEXT_BLOCKS or tag in ("p", "list"):
                node = SectionNode(section_id=ch.attrib.get("id", xpaths[ch]), title="", level=1, kind=tag, anchor=mk_anchor(ch))
                _add_blocks(node, [ch], 1)
                doc.back_sections.append(node)
            elif tag not in _COLLECTED_ELSEWHERE:
                retain(ch)
    for ch in root:
        if strip_ns(ch.tag) not in _NESTED_ARTICLES | {"front", "body", "back", "floats-group", "processing-meta"}:
            retain(ch)

    # Tables with true grid occupancy honoring rowspan/colspan
    for t_idx, tw in enumerate(find_main("table-wrap"), start=1):
        tid = tw.attrib.get("id", f"table-{t_idx}")
        lbl_el = _find_first_ns(tw, "label")
        cap_el = _find_first_ns(tw, "caption")
        cells: list[TableCell] = []
        merged = False
        r_count = 0
        c_max = 0
        occupied: set[tuple[int, int]] = set()
        clipped = False
        tables = [el for el in _iter_outside(tw, frozenset({"td", "th"})) if strip_ns(el.tag) == "table"]
        for tbl_el in tables:
            in_table = list(_iter_outside(tbl_el, frozenset({"td", "th"})))
            head_rows = {row for el in in_table if strip_ns(el.tag) == "thead" for row in _direct_children_ns(el, "tr")}
            rows = [el for el in in_table if strip_ns(el.tag) == "tr"]
            last_row = r_count + len(rows)
            for row_el in rows:
                r_count += 1
                grid_col = 1
                el_col = 0
                for cell_el in row_el:
                    tag = strip_ns(cell_el.tag)
                    if tag not in ("td", "th"):
                        continue
                    el_col += 1
                    while (r_count, grid_col) in occupied:
                        grid_col += 1
                    rs, rs_ok = _span(cell_el.attrib.get("rowspan"), last_row - r_count + 1)
                    cs, cs_ok = _span(cell_el.attrib.get("colspan"), MAX_COLSPAN)
                    if len(occupied) + rs * cs > MAX_GRID_SLOTS:
                        rs, cs, cs_ok = 1, 1, False
                    clipped = clipped or not (rs_ok and cs_ok)
                    if rs > 1 or cs > 1:
                        merged = True
                        occupied.update((r_count + dr, grid_col + dc) for dr in range(rs) for dc in range(cs))
                    ctext = _text_of(cell_el)
                    cells.append(TableCell(
                        text=ctext, row=r_count, col=el_col,
                        grid_col_start=grid_col, grid_col_end=grid_col + cs - 1,
                        rowspan=rs, colspan=cs, is_header=(tag == "th" or row_el in head_rows),
                        anchor=mk_anchor(cell_el, AnchorKind.TABLE_CELL, tid, text=ctext, table_id=tid, table_row=r_count, table_col=grid_col),
                    ))
                    grid_col += cs
                    c_max = max(c_max, grid_col - 1)
        if not cells:
            gaps.append(f"Table '{tid}' has no readable cells (image only or unsupported markup); its data must be read from the source.")
        if clipped:
            gaps.append(f"Table '{tid}' declares invalid or oversized merged cells; column positions need checking.")
        if len(tables) > 1:
            doc.warnings.append(f"Table '{tid}' consists of {len(tables)} separate grids; rows are numbered through.")
        fns: list[str] = []
        for foot_el in _direct_children_ns(tw, "table-wrap-foot"):
            for part in _iter_outside(foot_el, frozenset({"fn", "p", "attrib"})):
                for note in part:
                    if strip_ns(note.tag) in ("fn", "p", "attrib") and _text_of(note):
                        fns.append(_text_of(note))
        doc.tables.append(TableBlock(
            table_id=tid, label=_text_of(lbl_el), caption=_text_of(cap_el),
            cells=cells, footnotes=fns, row_count=r_count, col_count=c_max, has_merged_cells=merged,
            anchor=mk_anchor(tw, AnchorKind.TABLE_CELL, tid, table_id=tid),
        ))

    for f_idx, fig in enumerate(find_main("fig"), start=1):
        fid = fig.attrib.get("id", f"fig-{f_idx}")
        graphic = _find_first_ns(fig, "graphic")
        href = next((v for k, v in graphic.attrib.items() if k.endswith("href")), "") if graphic is not None else ""
        doc.figures.append(FigureBlock(
            figure_id=fid, label=_text_of(_find_first_ns(fig, "label")),
            caption=_text_of(_find_first_ns(fig, "caption")), asset_ref=href,
            anchor=mk_anchor(fig, AnchorKind.FIGURE, fid),
        ))

    for e_idx, eq in enumerate(find_main("disp-formula"), start=1):
        eid = eq.attrib.get("id", f"eq-{e_idx}")
        tex = _text_of(_find_first_ns(eq, "tex-math"))
        mml_el = _find_first_ns(eq, "math")
        doc.equations.append(EquationBlock(
            equation_id=eid, latex_or_text=tex or _text_of(eq),
            mathml_raw=ET.tostring(mml_el, encoding="unicode") if mml_el is not None else "",
            anchor=mk_anchor(eq, AnchorKind.EQUATION, eid),
        ))

    for fg in find_main("funding-statement"):
        txt = _text_of(fg)
        if txt and txt not in doc.funding_statements:
            doc.funding_statements.append(txt)
    for group in find_main("funding-group"):
        if _find_first_ns(group, "funding-statement") is None:
            for award in _direct_children_ns(group, "award-group"):
                _note_statement(doc.funding_statements, _text_of(award))
    for fn in find_main("fn"):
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
        else:  # PLOS and BMJ use plain footnotes that open with "Competing interests: ..."
            lead = re.match(r"[^:.]{3,60}[:.]", txt)
            for pattern, target in ((_ETHICS_RE, doc.ethics_statements), (_COI_RE, doc.coi_statements), (_FUND_RE, doc.funding_statements)):
                if lead and pattern.match(lead.group()):
                    _note_statement(target, txt)
        doc.footnotes.append({"id": fn.attrib.get("id", ""), "type": fn_type, "text": txt, "anchor": mk_anchor(fn, text=txt[:300]).model_dump()})
    for notes in find_main("notes"):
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

    for r_idx, ref in enumerate(find_main("ref"), start=1):
        doc.references.append({"id": ref.attrib.get("id", f"ref-{r_idx}"), "text": _text_of(ref), "anchor": mk_anchor(ref, AnchorKind.REFERENCE, ref.attrib.get("id")).model_dump()})

    for s_idx, sm in enumerate(find_main("supplementary-material"), start=1):
        sid = sm.attrib.get("id", f"supp-{s_idx}")
        href = next((v for k, v in sm.attrib.items() if k.endswith("href")), "")
        if not href:
            media = _find_first_ns(sm, "media")
            if media is not None:
                href = next((v for k, v in media.attrib.items() if k.endswith("href")), "")
        doc.supplements.append(SupplementLink(
            supplement_id=sid, label=_text_of(_find_first_ns(sm, "label")),
            href=href, caption=_text_of(_find_first_ns(sm, "caption")),
            mime_type=sm.attrib.get("mimetype", ""),
            anchor=mk_anchor(sm, AnchorKind.SUPPLEMENT_REF, sid),
        ))

    if doc.unknown_elements:
        gaps.append(f"Retained {len(doc.unknown_elements)} unrecognized XML element(s) without discarding content.")
    doc.warnings.extend(gaps)
    # Not finding a statement says nothing about whether the authors made one
    doc.not_located = [name for name, found in (
        ("title", doc.title), ("doi", doc.doi), ("authors", doc.authors), ("abstract", doc.abstract_sections), ("body", doc.sections),
        ("references", doc.references), ("funding", doc.funding_statements), ("conflicts_of_interest", doc.coi_statements),
        ("ethics", doc.ethics_statements),
    ) if not found]

    pub_type, evidence = _classify_publication(doc.raw_article_type, doc.title, len(doc.sections), bool(doc.abstract_sections))
    doc.publication_type = pub_type
    doc.classification_evidence = evidence

    if not doc.title and not doc.abstract_sections and not doc.sections:
        doc.structural_completeness = StructuralCompleteness.EMPTY
        doc.extraction_completeness = ExtractionCompleteness.FAILED
        doc.parse_status = ParseStatus.PARTIAL
        doc.document_status = DocumentStatus.VERIFICATION_FAILED
        doc.warnings.append("Document parsed as XML but contains no title, abstract, or body sections.")
    elif pub_type in (PublicationType.CORRECTION, PublicationType.ERRATUM, PublicationType.RETRACTION, PublicationType.COMMENT_OR_LETTER, PublicationType.EDITORIAL):
        doc.structural_completeness = StructuralCompleteness.NOTICE
        doc.extraction_completeness = ExtractionCompleteness.NOT_APPLICABLE if not doc.sections else ExtractionCompleteness.COMPLETE
        doc.document_status = DocumentStatus.REQUIRES_HUMAN_VERIFICATION
    elif pub_type == PublicationType.ABSTRACT or (not doc.sections and doc.abstract_sections):
        doc.structural_completeness = StructuralCompleteness.ABSTRACT_ONLY
        doc.extraction_completeness = ExtractionCompleteness.PARTIAL
        doc.document_status = DocumentStatus.PARTIALLY_EXTRACTED
        doc.warnings.append("Abstract-only XML deposit (no body sections).")
    elif len(doc.sections) >= 2 and doc.references:
        doc.structural_completeness = StructuralCompleteness.FULL_TEXT
        doc.extraction_completeness = ExtractionCompleteness.COMPLETE if doc.authors else ExtractionCompleteness.PARTIAL
        doc.document_status = DocumentStatus.REQUIRES_HUMAN_VERIFICATION if doc.authors else DocumentStatus.PARTIALLY_EXTRACTED
        if not doc.authors:
            doc.warnings.append("Full-text article has zero extracted authors.")
    else:
        doc.structural_completeness = StructuralCompleteness.MINIMAL
        doc.extraction_completeness = ExtractionCompleteness.PARTIAL
        doc.document_status = DocumentStatus.PARTIALLY_EXTRACTED
        doc.warnings.append("Minimal body structure or missing references.")
    if gaps and doc.extraction_completeness == ExtractionCompleteness.COMPLETE:
        doc.extraction_completeness = ExtractionCompleteness.PARTIAL
    return doc
