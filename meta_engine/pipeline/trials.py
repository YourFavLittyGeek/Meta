"""Two papers about the same people: found by the number of a trial registry or by equal group sizes, settled by a person.

Papers often report one trial several times. Each stays a paper of its own for screening and PRISMA, but its people
may count only once in an analysis. DALIL never joins papers by itself: it asks, and keeps the answers in the audit log.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from meta_engine.core.db import Database
from meta_engine.core.models import Report
from meta_engine.core.normalize import surname
from meta_engine.pipeline.pdf_parser import PDFProcessingError, parse_pdf
from meta_engine.pipeline.planted import planted_orders

LINK, NOTES = "same_people", "paper_notes"
_NUMBERS = re.compile(
    r"\b(?:NCT\s?\d{8}|ISRCTN\s?\d{8}|ACTRN\s?\d{14}|DRKS\s?\d{8}|KCT\s?\d{7}|PACTR\s?\d{12,16}|IRCT[\dN]{8,20}|UMIN\s?\d{9}|jRCT[a-z]?\d{9,10}"
    r"|ChiCTR[-A-Z]*\d{8,12}|CTRI/\d{4}/\d{2,3}/\d{6}|(?:NTR|NL)\s?\d{4,5}|(?:EudraCT\D{0,20})?20\d{2}-\d{6}-\d{2})\b",
    re.IGNORECASE,
)
_OWN = re.compile(r"regist|identifier|trial number|clinicaltrials\.gov|eudract", re.IGNORECASE)
_REFERENCES = re.compile(r"^\W{0,4}(?:references|bibliography)\W{0,4}$", re.IGNORECASE | re.MULTILINE)


def _plain(number: str) -> str:
    return re.sub(r"^EUDRACT\D*", "", re.sub(r"\s", "", number).upper())


def registry_numbers(text: str, *, whole_paper: bool = False) -> set[str]:
    """In a whole paper only numbers beside words such as "registered", because its discussion names other trials too."""
    if whole_paper and (end := _REFERENCES.search(text, len(text) // 2)):
        text = text[: end.start()]
    return {_plain(m[0]) for m in _NUMBERS.finditer(text) if not whole_paper or _OWN.search(text[max(0, m.start() - 150) : m.end() + 60])}


def note_paper(db: Database, report: Report, path: Path) -> dict[str, Any]:
    """Read the PDF once for its registry number and for text that gives orders to an AI."""
    try:
        text = parse_pdf(path).full_markdown()
    except (PDFProcessingError, FileNotFoundError):
        text = ""
    payload = {"pdf": path.name, "registry": sorted(registry_numbers(text, whole_paper=True)), "orders": planted_orders(text)}
    db.append_audit_event(project_id=report.project_id, entity_type=NOTES, entity_id=report.report_id, action="read", payload=payload)
    return payload


def paper_notes(db: Database, project_id: str) -> dict[str, dict[str, Any]]:
    """By report id, for the PDF the paper has now."""
    saved = {(e.entity_id, e.payload["pdf"]): e.payload for e in db.list_audit_events(project_id, entity_type=NOTES)}
    now = {r.report_id: Path(r.pdf_path).name for r in db.list_reports(project_id) if r.pdf_path}
    return {rid: saved[rid, name] for rid, name in now.items() if (rid, name) in saved}


def read_missing_notes(db: Database, project_id: str, ids: Iterable[str]) -> None:
    """PDFs added before DALIL looked for registry numbers."""
    from meta_engine.pipeline.fulltext import resolve_pdf_path

    known = paper_notes(db, project_id)
    for report in _reports(db, project_id, ids).values():
        if report.report_id not in known and (path := resolve_pdf_path(db, report)):
            note_paper(db, report, path)


def _reports(db: Database, project_id: str, ids: Iterable[str]) -> dict[str, Report]:
    """By the id the analysis uses: the study of a search, or the report of a paper added directly."""
    of_study = db.map_study_reports(project_id)
    own = {r.report_id: r for r in db.list_reports(project_id)}
    return {i: r for i in ids if (r := of_study.get(i) or own.get(i))}


# --- What people said --------------------------------------------------------------------------


def _answers(db: Database, project_id: str) -> dict[frozenset[str], bool]:
    return {frozenset(e.payload["papers"]): e.action == "same" for e in db.list_audit_events(project_id, entity_type=LINK)}


def settle(db: Database, project_id: str, a: str, b: str, same: bool, reviewer_id: str | None) -> None:
    papers = {s.study_id for s in db.list_canonical_studies(project_id)} | {r.report_id for r in db.list_reports(project_id)}
    if a == b or not {a, b} <= papers:
        raise ValueError("These papers are not in the project.")
    db.append_audit_event(
        project_id=project_id, actor_reviewer_id=reviewer_id, entity_type=LINK, entity_id="|".join(sorted((a, b))),
        action="same" if same else "different", payload={"papers": sorted((a, b))},
    )


def linked(db: Database, project_id: str) -> list[set[str]]:
    """Papers that report the same people, in groups of two or more."""
    groups: list[set[str]] = []
    for pair, same in _answers(db, project_id).items():
        if same:
            touching = [g for g in groups if g & pair]
            groups = [g for g in groups if not g & pair] + [set(pair).union(*touching)]
    return groups


def count_studies(db: Database, project_id: str, papers: Iterable[str]) -> int:
    """How many studies these papers are, when papers of one trial count once."""
    ids = set(papers)
    return len(ids) - sum(len(g & ids) - 1 for g in linked(db, project_id) if len(g & ids) > 1)


# --- What to ask -------------------------------------------------------------------------------


def open_pairs(db: Database, project_id: str, papers: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Pairs that may be about the same people and that nobody has judged. `papers`: label and group sizes, by id.

    Only a shared registry number is `sure` enough to stop an analysis. Equal sizes can be chance.
    """
    if len(papers) < 2:
        return []
    answers, groups = _answers(db, project_id), linked(db, project_id)
    studies = {s.study_id: s for s in db.list_canonical_studies(project_id)}
    reports, notes = _reports(db, project_id, papers), paper_notes(db, project_id)
    numbers, names = {}, {}
    for i in papers:
        source: Any = studies.get(i) or reports.get(i)
        numbers[i] = registry_numbers(f"{getattr(source, 'title', '')}\n{getattr(source, 'abstract', '') or ''}")
        if i in reports:
            numbers[i] |= set(notes.get(reports[i].report_id, {}).get("registry", []))
        names[i] = {surname(a).lower() for a in (getattr(source, "authors", None) or [])}
    study_of = {e.raw_id: e.canonical_study_id for e in db.list_dedup_log(project_id)}
    for record in db.list_raw_records(project_id):
        if (study_id := study_of.get(record.raw_id)) in numbers:
            numbers[study_id] |= registry_numbers(" ".join(record.raw_payload.get("registry") or []))
    ids, found = list(papers), []
    for n, a in enumerate(ids):
        for b in ids[n + 1 :]:
            if frozenset((a, b)) in answers or any({a, b} <= g for g in groups):
                continue
            shared = sorted(numbers[a] & numbers[b])
            if shared:
                why = f"Both give the registry number {shared[0]}."
            elif papers[a]["sizes"] and papers[a]["sizes"] == papers[b]["sizes"] and names[a] & names[b]:
                why = f"The groups have the same size ({' and '.join(str(x) for x in papers[a]['sizes'])}) and the papers share an author."
            else:
                continue
            found.append({"a": {"id": a, "label": papers[a]["label"]}, "b": {"id": b, "label": papers[b]["label"]}, "why": why, "sure": bool(shared)})
    return sorted(found, key=lambda p: not p["sure"])
