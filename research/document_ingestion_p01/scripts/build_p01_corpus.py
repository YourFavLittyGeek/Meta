#!/usr/bin/env python3
"""Build P0.1 reproducible corpus manifests (Deliverable A) and fetch up to 5 independent OA HTML pairs (Deliverable E).

Strictly reads committed P0 files without modifying them.
Separates:
- corpus/eligible_manifest.json (20 committed CC BY XML files, verified SHA-256)
- corpus/excluded_registry.json (6 licence-excluded NC/ND records; NO local XML path referenced)
- corpus/independent_html_pairs.json (real independently fetched publisher/PMC HTML vs JATS XML)
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
P0_ROOT = ROOT.parent / "document_ingestion_p0"
P0_MANIFEST = P0_ROOT / "corpus" / "manifest.json"
CORPUS_DIR = ROOT / "corpus"

EXCLUDED_PMCIDS = {
    "PMC11608469": "CC BY-NC-ND 4.0",
    "PMC11625435": "CC BY-NC 3.0",
    "PMC13770952": "CC BY-NC-ND 4.0",
    "PMC13855339": "CC BY-NC 4.0",
    "PMC13871218": "CC BY-NC-ND 4.0",
    "PMC13876743": "CC BY-NC 4.0",
}

ALLOWED_HTML_HOSTS = {"pmc.ncbi.nlm.nih.gov", "journals.plos.org"}


def _is_public_https(url: str) -> bool:
    p = urllib.parse.urlparse(url)
    if p.scheme != "https" or not p.hostname or p.hostname.lower() not in ALLOWED_HTML_HOSTS:
        return False
    try:
        infos = socket.getaddrinfo(p.hostname, None)
        return all(ipaddress.ip_address(str(i[4][0]).split("%")[0]).is_global for i in infos)
    except OSError:
        return False


def _detect_licence(raw_text: str) -> tuple[str, str]:
    m = re.search(r"creativecommons\.org/licenses/([a-z-]+)/([0-9.]+)", raw_text, re.I)
    if m:
        code = m.group(1).upper().replace("-", " ")
        return f"CC {code}", m.group(2)
    if re.search(r"Creative Commons Attribution License \(CC BY\)", raw_text, re.I):
        return "CC BY", "unspecified"
    if re.search(r"CC-BY 4\.0", raw_text, re.I):
        return "CC BY", "4.0"
    return "unknown", "unknown"


def _fetch_html_pair(url: str, max_bytes: int = 5 * 1024 * 1024) -> tuple[bytes, str]:
    """Fetch OA HTML validating initial URL and every redirect target."""
    cur = url
    for _ in range(5):
        if not _is_public_https(cur):
            raise ValueError(f"Blocked URL: {cur}")
        req = urllib.request.Request(cur, headers={"User-Agent": "DALIL-P01-Validation/0.2"})
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(req, timeout=12) as resp:
                data = resp.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise RuntimeError("HTML exceeded max size")
                return data, cur
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308) and exc.headers.get("Location"):
                cur = urllib.parse.urljoin(cur, exc.headers["Location"])
                continue
            raise
    raise RuntimeError("Too many redirects")


def main() -> int:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    p0 = json.loads(P0_MANIFEST.read_text("utf-8"))
    eligible: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for entry in p0["entries"]:
        pmcid = entry["pmcid"]
        if pmcid in EXCLUDED_PMCIDS:
            excluded.append({
                "pmcid": pmcid,
                "pmid": entry.get("pmid"),
                "doi": entry.get("doi"),
                "journal": entry.get("journal"),
                "pub_year": entry.get("pub_year"),
                "licence": EXCLUDED_PMCIDS[pmcid],
                "exclusion_reason": "Excluded from git redistribution due to NC/ND Creative Commons terms.",
                "source_url": entry.get("source_url"),
                "historical_sha256": entry.get("sha256"),
                "available_in_repo": False,
            })
            continue
        xml_path = P0_ROOT / entry["local_path"]
        if not xml_path.is_file():
            raise FileNotFoundError(f"Eligible XML missing: {xml_path}")
        raw = xml_path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if sha != entry["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {pmcid}: {sha} != {entry['sha256']}")
        lic_name, lic_ver = _detect_licence(raw.decode("utf-8", errors="replace"))
        eligible.append({
            "pmcid": pmcid,
            "pmid": entry.get("pmid"),
            "doi": entry.get("doi"),
            "title": entry.get("title"),
            "journal": entry.get("journal"),
            "pub_year": entry.get("pub_year"),
            "licence": lic_name,
            "licence_version": lic_ver,
            "source_url": entry.get("source_url"),
            "repo_relative_path": f"research/document_ingestion_p0/corpus/jats/{pmcid}.xml",
            "format": "jats_xml",
            "sha256": sha,
            "byte_size": len(raw),
            "retrieved_at_utc": p0.get("fetched_at_utc"),
        })

    (CORPUS_DIR / "eligible_manifest.json").write_text(json.dumps({
        "manifest_name": "DALIL P0.1 Redistributable Eligible Corpus",
        "total_eligible": len(eligible),
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "entries": eligible,
    }, indent=2, ensure_ascii=False), "utf-8")

    (CORPUS_DIR / "excluded_registry.json").write_text(json.dumps({
        "registry_name": "DALIL P0.1 Excluded-Source Registry (Not Benchmarked)",
        "total_excluded": len(excluded),
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "entries": excluded,
    }, indent=2, ensure_ascii=False), "utf-8")

    # Fetch up to 5 real, independently sourced OA HTML pages (NOT derived from JATS)
    html_targets = [
        ("PMC11701459", "https://pmc.ncbi.nlm.nih.gov/articles/PMC11701459/"),
        ("PMC11809628", "https://pmc.ncbi.nlm.nih.gov/articles/PMC11809628/"),
        ("PMC13885525", "https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0363348"),
        ("PMC11674304", "https://pmc.ncbi.nlm.nih.gov/articles/PMC11674304/"),
        ("PMC11682608", "https://pmc.ncbi.nlm.nih.gov/articles/PMC11682608/"),
    ]
    pairs: list[dict[str, Any]] = []
    html_dir = CORPUS_DIR / "html_pairs"
    html_dir.mkdir(exist_ok=True)
    for pmcid, url in html_targets:
        try:
            data, final_url = _fetch_html_pair(url)
            out = html_dir / f"{pmcid}.html"
            out.write_bytes(data)
            pairs.append({
                "pmcid": pmcid,
                "source_url": url,
                "final_url": final_url,
                "local_path": f"corpus/html_pairs/{pmcid}.html",
                "sha256": hashlib.sha256(data).hexdigest(),
                "byte_size": len(data),
                "retrieved_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "source_type": "INDEPENDENT_OA_HTML",
            })
            print(f"Fetched HTML pair: {pmcid} ({len(data):,} bytes) from {final_url}")
        except Exception as exc:
            print(f"SKIP HTML pair {pmcid}: {exc}")

    (CORPUS_DIR / "independent_html_pairs.json").write_text(json.dumps({
        "description": "Independently fetched OA HTML/JATS pairs (NOT derived from JATS XML)",
        "total_pairs": len(pairs),
        "entries": pairs,
    }, indent=2, ensure_ascii=False), "utf-8")

    print(f"Eligible={len(eligible)} Excluded={len(excluded)} IndependentHTMLPairs={len(pairs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
