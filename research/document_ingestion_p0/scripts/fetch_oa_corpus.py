#!/usr/bin/env python3
"""Fetch a reproducible, lawful open-access JATS XML validation corpus from Europe PMC.

Uses Python stdlib only. Does not modify DALIL production code or install dependencies.
Records PMCID, DOI, title, journal, publisher/source, licence, SHA-256, and byte size.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "corpus" / "jats"
MANIFEST_PATH = ROOT / "corpus" / "manifest.json"

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
FULLTEXT_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
ALLOWED_HOST = "www.ebi.ac.uk"
MAX_XML_BYTES = 10 * 1024 * 1024  # 10 MB per article safety cap

# Stratified queries covering study designs & multiple OA publishers
QUERIES = [
    ("rct", 'OPEN_ACCESS:Y AND IN_EPMC:Y AND HAS_FT:Y AND PUB_YEAR:[2021 TO 2024] AND "randomized controlled trial"', 15),
    ("meta_analysis", 'OPEN_ACCESS:Y AND IN_EPMC:Y AND HAS_FT:Y AND PUB_YEAR:[2021 TO 2024] AND ("systematic review" AND "meta-analysis")', 12),
    ("observational", 'OPEN_ACCESS:Y AND IN_EPMC:Y AND HAS_FT:Y AND PUB_YEAR:[2021 TO 2024] AND "cohort study"', 12),
    ("equations_complex", 'OPEN_ACCESS:Y AND IN_EPMC:Y AND HAS_FT:Y AND PUB_YEAR:[2021 TO 2024] AND "hazard ratio" AND "confidence interval"', 10),
]


def _safe_get(url: str, timeout: int = 10, max_bytes: int = MAX_XML_BYTES) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != ALLOWED_HOST:
        raise ValueError(f"Blocked non-allowlisted URL: {url}")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "DALIL-P0-Research/0.1 (systematic review ingestion validation)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status} for {url}")
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise RuntimeError(f"Response exceeded {max_bytes} bytes for {url}")
        return data


def main() -> int:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    entries: list[dict[str, Any]] = []
    target_total = 30

    for category, query, limit in QUERIES:
        if len(entries) >= target_total:
            break
        params = urllib.parse.urlencode({"query": query, "format": "json", "pageSize": limit, "resultType": "core"})
        raw = _safe_get(f"{SEARCH_URL}?{params}")
        payload = json.loads(raw.decode("utf-8"))
        results = (payload.get("resultList") or {}).get("result") or []

        for item in results:
            if len(entries) >= target_total:
                break
            pmcid = str(item.get("pmcid") or "").strip()
            if not pmcid.startswith("PMC") or pmcid in seen:
                continue
            seen.add(pmcid)
            xml_url = FULLTEXT_URL.format(pmcid=pmcid)
            try:
                xml_bytes = _safe_get(xml_url)
                if b"<article" not in xml_bytes[:4096]:
                    continue
            except Exception as exc:
                print(f"SKIP {pmcid}: {exc}", file=sys.stderr)
                continue

            out_path = CORPUS_DIR / f"{pmcid}.xml"
            out_path.write_bytes(xml_bytes)
            sha = hashlib.sha256(xml_bytes).hexdigest()
            entries.append({
                "pmcid": pmcid,
                "pmid": item.get("pmid"),
                "doi": item.get("doi"),
                "category": category,
                "title": item.get("title", ""),
                "journal": (item.get("journalInfo") or {}).get("journal", {}).get("title") or item.get("journalTitle"),
                "pub_year": item.get("pubYear"),
                "licence": item.get("license"),
                "source_url": xml_url,
                "local_path": str(out_path.relative_to(ROOT)),
                "format": "jats_xml",
                "sha256": sha,
                "byte_size": len(xml_bytes),
                "author_string_count_hint": len([a for a in str(item.get("authorString") or "").split(",") if a.strip()]),
            })
            print(f"[{len(entries):02d}/{target_total}] {pmcid} ({category}) — {len(xml_bytes):,} bytes — {entries[-1]['journal']}")
            time.sleep(0.15)  # polite rate pacing

    manifest = {
        "corpus_name": "DALIL P0 Open-Access JATS XML Validation Corpus",
        "source": "Europe PMC REST API (OPEN_ACCESS:Y)",
        "fetched_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_articles": len(entries),
        "entries": entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), "utf-8")
    print(f"Saved manifest with {len(entries)} real OA JATS XML articles to {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
