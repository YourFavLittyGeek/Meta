"""Find free, legal PDFs of papers: the PubMed Central open collection, then open-access links known to OpenAlex."""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from typing import Any, Iterator
from urllib.parse import urljoin

import httpx

EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
OPENALEX_WORK_URL = "https://api.openalex.org/works/"
PMC_FILES_URL = "https://pmc-oa-opendata.s3.amazonaws.com/{id}.{version}/{id}.{version}.pdf"
MAX_BYTES = 100 * 1024 * 1024
MAX_LINKS = 6
RETRY_AFTER = 2.0
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DALIL systematic review app)", "Accept": "application/pdf,*/*;q=0.8"}


def _public(url: httpx.URL) -> bool:
    """These links come from outside, so they must not reach this computer or the local network."""
    if url.scheme not in ("http", "https") or not url.host:
        return False
    try:
        addresses = {str(info[4][0]) for info in socket.getaddrinfo(url.host, None)}
    except OSError:
        return not re.fullmatch(r"[\d.:\[\]a-fx]+|localhost|[^.]+|.*\.local", url.host, re.I)
    return all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses)


class OpenAccessClient:
    def __init__(self, http_client: httpx.Client | None = None) -> None:
        self.client = http_client or httpx.Client(timeout=httpx.Timeout(20.0, read=60.0), headers=_HEADERS)

    def close(self) -> None:
        self.client.close()

    def _json(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        response = self.client.get(url, params=params)
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    def _links(self, doi: str | None, pmid: str | None) -> Iterator[str]:
        """Links to try, best first. One service being down does not stop the other."""
        query = f'DOI:"{doi}"' if doi else f"EXT_ID:{pmid} AND SRC:MED"
        try:
            found = (self._json(EUROPE_PMC_URL, {"query": query, "format": "json"}).get("resultList") or {}).get("result") or []
        except (httpx.HTTPError, ValueError):
            found = []
        pmc = next((str(r["pmcid"]) for r in found if re.fullmatch(r"PMC\d+", str(r.get("pmcid") or ""))), None)
        if pmc:
            for version in (1, 2):
                yield PMC_FILES_URL.format(id=pmc, version=version)
        work = self._json(OPENALEX_WORK_URL + (f"doi:{doi}" if doi else f"pmid:{pmid}"), {"select": "best_oa_location,locations"})
        for place in [work.get("best_oa_location"), *(work.get("locations") or [])]:
            if place and place.get("is_oa") and place.get("pdf_url"):
                yield str(place["pdf_url"])

    def _download(self, link: str) -> bytes | None:
        url = httpx.URL(link)
        for _ in range(6):
            if not _public(url):
                return None
            with self.client.stream("GET", url) as response:
                if response.is_redirect:
                    url = httpx.URL(urljoin(str(url), response.headers["location"]))
                    continue
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()  # busy for a moment
                if response.status_code != 200:
                    return None
                content = bytearray()
                for chunk in response.iter_bytes():
                    content += chunk
                    if len(content) > MAX_BYTES or (len(content) >= 1024 and b"%PDF" not in content[:1024]):
                        return None  # usually a web page in place of the file
                return bytes(content) if b"%PDF" in content[:1024] else None
        return None

    def pdfs(self, doi: str | None, pmid: str | None) -> Iterator[bytes]:
        """Every free PDF found, so that the caller can pass over one that is not the right paper."""
        if not doi and not pmid:
            return
        tried: set[str] = set()
        for link in self._links(doi, pmid):
            if link in tried or len(tried) >= MAX_LINKS:
                continue
            tried.add(link)
            content = None
            for wait in (RETRY_AFTER, None):  # a busy site must not make a free paper look as if it were not free
                try:
                    content = self._download(link)
                    break
                except httpx.HTTPError:
                    if wait is not None:
                        time.sleep(wait)
                except (httpx.InvalidURL, ValueError):
                    break
            if content:
                yield content
