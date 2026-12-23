# DALIL P2 — Test and Acceptance Results

**Environment:** Python `3.12.16`, `pydantic 2.14.3`, SQLite stdlib (`sqlite3`), Linux.
**Command:** `python3 -m unittest tests/test_p2_document_intelligence.py -v`

## Separated Metrics

| Category | Result | Notes |
| --- | --- | --- |
| **P2 Acceptance Suite (`tests/test_p2_document_intelligence.py`)** | **`8 / 8` PASS** (`0.204s`) | Covers migration, PDF adapter, JATS, malformed/deep/entity XML, anchors, SSRF/DNS rebinding, storage/reliability, scientific integrity |
| **Real 20-doc CC BY JATS Corpus (read-only from P0/P0.1)** | **`20 / 20` `parse_ok`** | `189` authors, `4` editors separated, `15` unknown elements retained |
| **Provenance / Anchor Resolution** | **`20 / 20` real title anchors `verified`** | Plus `8/8` synthetic state tests (`verified`, `unverified`, `ambiguous`, `invalid`, `unavailable`) |
| **Security & DNS-Rebinding Tests** | **100% PASS** | Loopback, private, link-local, multicast, metadata, IPv4-mapped IPv6, mixed DNS, DNS rebinding pinning, redirect SSRF, redirect loop, size limit, content type |
| **Pre-existing DALIL `pytest` suite (`tests/test_phase*.py`)** | **NOT RUN in this container** | `pytest`, `httpx`, `pypdf`, `pdfplumber` are not installed in this container's global Python |

## Defects Found & Fixed in Single Corrective Pass
1. `meta_engine/documents/__init__.py` — added missing `StructuralCompleteness` export.
2. `meta_engine/documents/security.py` — stopped `except ValueError` from swallowing `UnsafeURLError` on non-public literal IPs.
3. `meta_engine/documents/service.py` — overlaid authoritative `human_verification_status` SQL column in `get_canonical_document()`.
