#!/usr/bin/env python3
"""Reproducible P0.1 validation, benchmark, anchor verification, ground-truth, and security runner.

Strictly reads the 20 eligible committed XML files from corpus/eligible_manifest.json.
Fails loudly on missing files, SHA-256 mismatch, excluded article entry, or count mismatch.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import statistics
import sys
import time
import tracemalloc
import urllib.error
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent.parent
sys.path.insert(0, str(ROOT))

from prototypes.canonical_model import ExtractionCompleteness, ParseStatus, PublicationType, StructuralCompleteness  # noqa: E402
from prototypes.html_parser import parse_html_lossless  # noqa: E402
from prototypes.jats_parser import PARSER_NAME, PARSER_VERSION, parse_jats_xml, verify_anchor  # noqa: E402
from scripts.build_p01_corpus import _is_public_https  # noqa: E402

ELIGIBLE_MANIFEST = ROOT / "corpus" / "eligible_manifest.json"
EXCLUDED_REGISTRY = ROOT / "corpus" / "excluded_registry.json"
HTML_PAIRS_MANIFEST = ROOT / "corpus" / "independent_html_pairs.json"
GROUND_TRUTH_PATH = ROOT / "ground_truth" / "ground_truth_10.json"
RESULTS_PATH = ROOT / "results" / "BENCHMARK_RESULTS.json"


def _percentile_linear(values: list[float], p: float) -> float | None:
    """Linear-interpolation percentile (R-7 / NumPy default)."""
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(s[int(k)], 3)
    return round(s[f] + (s[c] - s[f]) * (k - f), 3)


def verify_corpus_integrity() -> tuple[list[dict[str, Any]], set[str]]:
    eligible = json.loads(ELIGIBLE_MANIFEST.read_text("utf-8"))["entries"]
    excluded = json.loads(EXCLUDED_REGISTRY.read_text("utf-8"))["entries"]
    excluded_ids = {e["pmcid"] for e in excluded}
    for e in eligible:
        if e["pmcid"] in excluded_ids:
            raise AssertionError(f"Excluded article entered eligible corpus: {e['pmcid']}")
        p = REPO_ROOT / e["repo_relative_path"]
        if not p.is_file():
            raise FileNotFoundError(f"Manifest path missing: {p}")
        actual_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        if actual_sha != e["sha256"]:
            raise AssertionError(f"SHA-256 mismatch for {e['pmcid']}: {actual_sha} != {e['sha256']}")
    return eligible, excluded_ids


def run_benchmark(eligible: list[dict[str, Any]], excluded_ids: set[str]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    times_ms: list[float] = []
    tracemalloc.start()
    for e in eligible:
        if e["pmcid"] in excluded_ids:
            raise AssertionError("Excluded article attempted to enter parsing benchmark")
        raw = (REPO_ROOT / e["repo_relative_path"]).read_bytes()
        t0 = time.perf_counter_ns()
        doc = parse_jats_xml(raw, source_version=e.get("pub_year") or "")
        dt = (time.perf_counter_ns() - t0) / 1e6
        times_ms.append(dt)
        rows.append({
            "pmcid": e["pmcid"],
            "doi": doc.doi or e.get("doi"),
            "licence": e["licence"],
            "licence_version": e["licence_version"],
            "sha256": doc.provenance.source_sha256,
            "byte_size": doc.provenance.byte_size,
            "parse_ms": round(dt, 3),
            "parse_status": doc.parse_status.value,
            "structural_completeness": doc.structural_completeness.value,
            "publication_type": doc.publication_type.value,
            "raw_article_type": doc.raw_article_type,
            "classification_evidence": doc.classification_evidence,
            "extraction_completeness": doc.extraction_completeness.value,
            "human_verification_status": doc.human_verification_status.value,
            "author_count": len(doc.authors),
            "editor_count": len(doc.editors),
            "other_contributor_count": len(doc.other_contributors),
            "unclassified_contributor_count": len(doc.unclassified_contributors),
            "corporate_author_count": sum(1 for a in doc.authors if a.is_corporate),
            "body_sections": len(doc.sections),
            "tables": len(doc.tables),
            "merged_tables": sum(1 for t in doc.tables if t.has_merged_cells),
            "figures": len(doc.figures),
            "equations": len(doc.equations),
            "references": len(doc.references),
            "funding_count": len(doc.funding_statements),
            "coi_count": len(doc.coi_statements),
            "ethics_count": len(doc.ethics_statements),
            "supplements": len(doc.supplements),
            "warnings": doc.warnings,
            "errors": doc.errors,
        })
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    if len(rows) != len(eligible):
        raise AssertionError(f"Benchmark count {len(rows)} != eligible count {len(eligible)}")

    return {
        "eligible_count": len(eligible),
        "benchmarked_count": len(rows),
        "excluded_count_not_benchmarked": len(excluded_ids),
        "parse_success_count": sum(1 for r in rows if r["parse_status"] == ParseStatus.SUCCESS.value),
        "parse_failed_count": sum(1 for r in rows if r["parse_status"] == ParseStatus.FAILED.value),
        "extraction_complete_count": sum(1 for r in rows if r["extraction_completeness"] == ExtractionCompleteness.COMPLETE.value),
        "extraction_partial_count": sum(1 for r in rows if r["extraction_completeness"] == ExtractionCompleteness.PARTIAL.value),
        "extraction_not_applicable_count": sum(1 for r in rows if r["extraction_completeness"] == ExtractionCompleteness.NOT_APPLICABLE.value),
        "gt_10_author_articles": sum(1 for r in rows if r["author_count"] > 10),
        "total_authors_extracted": sum(r["author_count"] for r in rows),
        "total_editors_separated": sum(r["editor_count"] for r in rows),
        "total_unclassified_contributors": sum(r["unclassified_contributor_count"] for r in rows),
        "median_parse_ms": round(statistics.median(times_ms), 3) if times_ms else None,
        "p95_parse_ms_r7_linear": _percentile_linear(times_ms, 0.95),
        "max_parse_ms": round(max(times_ms), 3) if times_ms else None,
        "suite_aggregate_peak_python_mem_mb": round(peak_bytes / (1024 * 1024), 2),
        "articles": rows,
    }


def run_anchor_verification() -> list[dict[str, Any]]:
    raw = (REPO_ROOT / "research/document_ingestion_p0/corpus/jats/PMC11701459.xml").read_bytes()
    doc = parse_jats_xml(raw)
    checks = [
        ("article_title", doc.title_anchor, doc.title[:30]),
        ("author_1", doc.authors[0].anchor if doc.authors else None, doc.authors[0].surname if doc.authors else ""),
        ("section_paragraph", doc.sections[0].paragraphs[0]["anchor"] if doc.sections and doc.sections[0].paragraphs else None, ""),
        ("table_cell", doc.tables[0].cells[0].anchor if doc.tables and doc.tables[0].cells else None, doc.tables[0].cells[0].text[:20] if doc.tables and doc.tables[0].cells else ""),
        ("figure_caption", doc.figures[0].anchor if doc.figures else None, doc.figures[0].label[:10] if doc.figures else ""),
        ("reference_1", doc.references[0]["anchor"] if doc.references else None, ""),
    ]
    out = []
    for label, anc, expected in checks:
        if anc is None:
            out.append({"element": label, "verified": False, "reason": "anchor_missing"})
        else:
            res = verify_anchor(raw, anc, expected)
            out.append({"element": label, **res})
    return out


def run_independent_html_comparison() -> dict[str, Any]:
    meta = json.loads(HTML_PAIRS_MANIFEST.read_text("utf-8"))
    comparisons = []
    for e in meta["entries"]:
        html_raw = (ROOT / e["local_path"]).read_bytes()
        xml_raw = (REPO_ROOT / f"research/document_ingestion_p0/corpus/jats/{e['pmcid']}.xml").read_bytes()
        h = parse_html_lossless(html_raw)
        j = parse_jats_xml(xml_raw)
        comparisons.append({
            "pmcid": e["pmcid"],
            "html_url": e["final_url"],
            "html_sha256": e["sha256"],
            "jats_sha256": j.provenance.source_sha256,
            "jats_title": j.title,
            "html_title": h.title,
            "title_exact_match": j.title.strip().lower() == h.title.strip().lower(),
            "jats_authors": len(j.authors),
            "html_authors": len(h.authors),
            "author_count_match": len(j.authors) == len(h.authors),
            "jats_doi": j.doi,
            "html_doi": h.doi,
            "doi_match": bool(j.doi and h.doi and j.doi.lower() == h.doi.lower()),
            "jats_tables": len(j.tables),
            "html_tables": len(h.tables),
            "jats_figures": len(j.figures),
            "html_figures": len(h.figures),
        })
    return {
        "evidence_type": "INDEPENDENT_PUBLISHER_HTML_VS_JATS_XML",
        "genuine_pairs": len(comparisons),
        "blocked_by_recaptcha": len(meta.get("blocked_or_unavailable", [])),
        "comparisons": comparisons,
    }


def run_ground_truth_eval() -> dict[str, Any]:
    gt = json.loads(GROUND_TRUTH_PATH.read_text("utf-8"))["entries"]
    results = []
    for ref in gt:
        raw = (REPO_ROOT / f"research/document_ingestion_p0/corpus/jats/{ref['pmcid']}.xml").read_bytes()
        doc = parse_jats_xml(raw)
        results.append({
            "pmcid": ref["pmcid"],
            "title_match": doc.title == ref["title"],
            "author_count_gt": ref["author_count"],
            "author_count_pred": len(doc.authors),
            "author_match": len(doc.authors) == ref["author_count"],
            "editor_count_gt": ref["editor_count"],
            "editor_count_pred": len(doc.editors),
            "editor_match": len(doc.editors) == ref["editor_count"],
            "body_sections_match": len(doc.sections) == ref["body_sections"],
            "tables_match": (len(doc.tables) > 0) == ref["has_tables"] and len(doc.tables) == ref["table_count"],
            "figures_match": (len(doc.figures) > 0) == ref["has_figures"] and len(doc.figures) == ref["figure_count"],
            "refs_match": (len(doc.references) > 0) == ref["has_references"] and len(doc.references) == ref["reference_count"],
            "publication_type": doc.publication_type.value,
            "raw_article_type": ref["raw_article_type"],
            "funding_gt": ref["has_funding"],
            "funding_pred": bool(doc.funding_statements),
            "coi_gt": ref["has_coi"],
            "coi_pred": bool(doc.coi_statements),
        })
    n = len(results)
    return {
        "total_documents": n,
        "title_exact": sum(1 for r in results if r["title_match"]),
        "author_count_exact": sum(1 for r in results if r["author_match"]),
        "editor_count_exact": sum(1 for r in results if r["editor_match"]),
        "body_sections_exact": sum(1 for r in results if r["body_sections_match"]),
        "tables_exact": sum(1 for r in results if r["tables_match"]),
        "figures_exact": sum(1 for r in results if r["figures_match"]),
        "references_exact": sum(1 for r in results if r["refs_match"]),
        "funding_presence_match": sum(1 for r in results if r["funding_gt"] == r["funding_pred"]),
        "coi_presence_match": sum(1 for r in results if r["coi_gt"] == r["coi_pred"]),
        "per_document": results,
    }


def run_security_checks() -> list[dict[str, Any]]:
    checks = []
    def rec(name: str, ok: bool, detail: str) -> None:
        checks.append({"test": name, "passed": ok, "detail": detail})

    # Real URL guard used by build_p01_corpus._fetch_html_pair
    for u, exp in [
        ("http://127.0.0.1/x", False),
        ("https://169.254.169.254/latest/meta-data/", False),
        ("file:///etc/passwd", False),
        ("https://evil.example.com/article", False),
        ("https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0363348", True),
    ]:
        rec(f"real_url_guard:{u[:40]}", _is_public_https(u) == exp, f"expected={exp}")

    # Real XML parser: ENTITY past 64 KB
    late_entity = b"<article>" + (b" " * 70000) + b"<!ENTITY x 'y'></article>"
    r = parse_jats_xml(late_entity)
    rec("xml_late_entity_blocked", r.parse_status == ParseStatus.FAILED, "; ".join(r.errors))

    # Real XML parser: streaming depth abort
    deep = b"<article>" + (b"<sec>" * 150) + b"<p>x</p>" + (b"</sec>" * 150) + b"</article>"
    r = parse_jats_xml(deep)
    rec("xml_streaming_depth_aborted", r.parse_status == ParseStatus.FAILED and "during parse" in " ".join(r.errors), "; ".join(r.errors))

    # Real XML parser: malformed
    r = parse_jats_xml(b"<article><sec></article>")
    rec("xml_malformed_failed", r.parse_status == ParseStatus.FAILED and bool(r.errors), "; ".join(r.errors))

    # Real XML parser: oversized (>15 MB)
    r = parse_jats_xml(b"<article>" + (b"a" * (15 * 1024 * 1024 + 5)) + b"</article>")
    rec("xml_oversized_failed", r.parse_status == ParseStatus.FAILED, "; ".join(r.errors))

    # Real XML parser: empty XML never marked complete
    r = parse_jats_xml(b"<article></article>")
    rec("xml_empty_not_complete", r.extraction_completeness != ExtractionCompleteness.COMPLETE and r.structural_completeness == StructuralCompleteness.EMPTY, r.structural_completeness.value)

    # Real XML parser: title-only XML never marked complete
    r = parse_jats_xml(b"<article article-type='research-article'><front><article-meta><title-group><article-title>Only Title</article-title></title-group></article-meta></front></article>")
    rec("xml_title_only_not_complete", r.extraction_completeness != ExtractionCompleteness.COMPLETE, r.extraction_completeness.value)

    # Real HTML parser: malformed & dangerous tags
    h = parse_html_lossless(b"<html><body><script>alert(1)</script><p>ok<table><tr><td>1")
    rec("html_malformed_and_script_safe", h.parse_status == ParseStatus.SUCCESS and "alert(1)" not in " ".join(p["text"] for p in h.sections[0].paragraphs), "; ".join(h.warnings))

    # Real HTML parser: empty HTML never marked complete
    h = parse_html_lossless(b"<html></html>")
    rec("html_empty_not_complete", h.extraction_completeness != ExtractionCompleteness.COMPLETE, h.extraction_completeness.value)

    return checks


def main() -> int:
    eligible, excluded_ids = verify_corpus_integrity()
    results = {
        "suite": "DALIL P0.1 Validation & Benchmark Results",
        "parser_name": PARSER_NAME,
        "parser_version": PARSER_VERSION,
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "corpus_benchmark": run_benchmark(eligible, excluded_ids),
        "anchor_verification": run_anchor_verification(),
        "independent_html_comparison": run_independent_html_comparison(),
        "ground_truth_agreement": run_ground_truth_eval(),
        "security_tests": run_security_checks(),
    }
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True), "utf-8")
    b = results["corpus_benchmark"]
    a = results["anchor_verification"]
    s = results["security_tests"]
    print(f"Eligible={b['eligible_count']} Benchmarked={b['benchmarked_count']} ParseOK={b['parse_success_count']} Authors={b['total_authors_extracted']} Editors={b['total_editors_separated']}")
    print(f"Anchors verified: {sum(1 for x in a if x['verified'])}/{len(a)}")
    print(f"Security tests passed: {sum(1 for x in s if x['passed'])}/{len(s)}")
    print(f"Wrote {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
