"""Find the PDFs of papers where they may be downloaded.

First the PubMed Central open collection, then the publishers for whom the user has a key, then what Unpaywall, OpenAlex,
Semantic Scholar, CORE and Crossref know to be open, and preprints last.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator
from urllib.parse import quote, urljoin

import httpx

from meta_engine.core.config import get_settings

EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
OPENALEX_WORK_URL = "https://api.openalex.org/works/"
PMC_FILES_URL = "https://pmc-oa-opendata.s3.amazonaws.com/{id}.{version}/{id}.{version}.pdf"
MAX_BYTES = 100 * 1024 * 1024
MAX_LINKS = 12
UNPAYWALL_URL = "https://api.unpaywall.org/v2/"
SEMANTIC_URL = "https://api.semanticscholar.org/graph/v1/paper/"
CORE_URL = "https://api.core.ac.uk/v3/search/works/"
CROSSREF_URL = "https://api.crossref.org/works/"
ELSEVIER_URL = "https://api.elsevier.com/content/article/doi/"
WILEY_URL = "https://api.wiley.com/onlinelibrary/tdm/v1/articles/"
# A key is only useful for the papers of its publisher, and nobody else needs to hear about the rest
_ELSEVIER = ("10.1016/", "10.1006/", "10.1053/", "10.1054/", "10.1067/", "10.1078/", "10.3182/")
_WILEY = ("10.1002/", "10.1111/", "10.1046/", "10.1113/", "10.1096/", "10.1034/", "10.1582/", "10.1634/", "10.3322/")
PREPRINT, ACCEPTED = "preprint", "accepted manuscript"
_VERSIONS = {"submittedVersion": PREPRINT, "acceptedVersion": ACCEPTED}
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


@dataclass
class Link:
    url: str
    source: str
    version: str = ""  # empty for the published paper, as far as known
    headers: dict[str, str] = field(default_factory=dict)  # a key, only for the host of `url`


class OpenAccessClient:
    """`preprints` also takes a preprint of a published paper. Its numbers can differ, so only where the user is told."""

    def __init__(self, http_client: httpx.Client | None = None, *, preprints: bool = False) -> None:
        self.client = http_client or httpx.Client(timeout=httpx.Timeout(20.0, read=60.0), headers=_HEADERS)
        self.preprints = preprints
        self.settings = get_settings()
        self.found: Link | None = None  # where the last PDF came from
        self.asked: list[str] = []

    def close(self) -> None:
        self.client.close()

    def _json(self, url: str, params: dict[str, str], headers: dict[str, str] | None = None) -> dict[str, Any]:
        response = self.client.get(url, params=params, headers=headers)
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    def _key(self, name: str) -> str:
        return str(getattr(self.settings, f"{name}_api_key", None) or "").strip()

    def _pmc(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        query = f'DOI:"{doi}"' if doi else f"EXT_ID:{pmid} AND SRC:MED"
        found = (self._json(EUROPE_PMC_URL, {"query": query, "format": "json"}).get("resultList") or {}).get("result") or []
        pmc = next((str(r["pmcid"]) for r in found if re.fullmatch(r"PMC\d+", str(r.get("pmcid") or ""))), None)
        for version in (1, 2) if pmc else ():
            yield Link(PMC_FILES_URL.format(id=pmc, version=version), "PubMed Central")

    def _elsevier(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        if doi and doi.lower().startswith(_ELSEVIER):
            yield Link(f"{ELSEVIER_URL}{quote(doi, safe='/')}", "Elsevier", "", {"X-ELS-APIKey": self._key("elsevier"), "Accept": "application/pdf"})

    def _wiley(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        if doi and doi.lower().startswith(_WILEY):
            yield Link(f"{WILEY_URL}{quote(doi, safe='')}", "Wiley", "", {"Wiley-TDM-Client-Token": self._key("wiley")})

    def _unpaywall(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        if doi:
            work = self._json(f"{UNPAYWALL_URL}{quote(doi, safe='/')}", {"email": str(self.settings.unpaywall_email)})
            for place in [work.get("best_oa_location"), *(work.get("oa_locations") or [])]:
                if place and place.get("url_for_pdf"):
                    yield Link(str(place["url_for_pdf"]), "Unpaywall", _VERSIONS.get(str(place.get("version")), ""))

    def _openalex(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        work = self._json(OPENALEX_WORK_URL + (f"doi:{doi}" if doi else f"pmid:{pmid}"), {"select": "best_oa_location,locations"})
        for place in [work.get("best_oa_location"), *(work.get("locations") or [])]:
            if place and place.get("is_oa") and place.get("pdf_url"):
                yield Link(str(place["pdf_url"]), "OpenAlex", _VERSIONS.get(str(place.get("version")), ""))

    def _semanticscholar(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        key = self._key("semanticscholar")
        paper = self._json(f"{SEMANTIC_URL}{f'DOI:{doi}' if doi else f'PMID:{pmid}'}", {"fields": "openAccessPdf,externalIds"}, {"x-api-key": key} if key else None)
        if url := (paper.get("openAccessPdf") or {}).get("url"):
            yield Link(str(url), "Semantic Scholar", PREPRINT if "arxiv.org" in str(url) else "")
        if arxiv := (paper.get("externalIds") or {}).get("ArXiv"):
            yield Link(f"https://arxiv.org/pdf/{quote(str(arxiv), safe='/')}", "arXiv", PREPRINT)

    def _core(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        if doi:
            found = self._json(CORE_URL, {"q": f'doi:"{doi}"', "limit": "3"}, {"Authorization": f"Bearer {self._key('core')}"}).get("results") or []
            for work in found:
                if work.get("downloadUrl") and str(work.get("doi") or "").lower() == doi.lower():
                    yield Link(str(work["downloadUrl"]), "CORE", ACCEPTED)  # repositories mostly keep the author's copy

    def _crossref(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        if doi:
            work = self._json(f"{CROSSREF_URL}{quote(doi, safe='/')}", {}).get("message") or {}
            for link in work.get("link") or []:
                if link.get("content-type") == "application/pdf" and link.get("URL"):
                    yield Link(str(link["URL"]), "the publisher")

    def _preprint(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        """The paper itself is a preprint, so its DOI already says where it is."""
        low = (doi or "").lower()
        if low.startswith("10.48550/arxiv."):
            yield Link(f"https://arxiv.org/pdf/{quote(low.removeprefix('10.48550/arxiv.'), safe='/')}", "arXiv")
        elif low.startswith(("10.1101/", "10.64898/")):
            for site in ("medRxiv", "bioRxiv"):
                yield Link(f"https://www.{site.lower()}.org/content/{quote(low, safe='/')}.full.pdf", site)

    def _places(self) -> list[tuple[str, Callable[[str | None, str | None], Iterator[Link]]]]:
        """Where to look, best first. A service that is off or has no key is left out."""
        s = self.settings
        return [(name, look) for name, look, on in (
            ("PubMed Central", self._pmc, True),
            ("preprint servers", self._preprint, s.preprints_enabled),
            ("Elsevier", self._elsevier, s.elsevier_enabled and self._key("elsevier")),
            ("Wiley", self._wiley, s.wiley_enabled and self._key("wiley")),
            ("Unpaywall", self._unpaywall, s.unpaywall_enabled and (s.unpaywall_email or "").strip()),
            ("OpenAlex", self._openalex, True),
            ("Semantic Scholar", self._semanticscholar, s.semanticscholar_enabled),
            ("CORE", self._core, s.core_enabled and self._key("core")),
            ("Crossref", self._crossref, s.crossref_enabled),
        ) if on]

    def _links(self, doi: str | None, pmid: str | None) -> Iterator[Link]:
        """Links to try, best first. One service being down does not stop the others."""
        failed: httpx.HTTPError | None = None
        later = []
        for name, look in self._places():
            try:
                for link in look(doi, pmid):
                    if link.version == PREPRINT:
                        later.append(link)
                    else:
                        yield link
                self.asked.append(name)
            except httpx.HTTPError as exc:
                if name == "OpenAlex":  # the one that knows most papers: without it nobody can say that there is no free copy
                    failed = exc
            except (ValueError, AttributeError, TypeError):
                pass  # an answer that is not as documented
        if self.preprints:
            yield from later
        if failed:
            raise failed

    def _download(self, link: Link) -> bytes | None:
        url = httpx.URL(link.url)
        home = url.host
        for _ in range(6):
            if not _public(url):
                return None
            # The key goes to its own service, encrypted, and never along to where that one sends us
            with self.client.stream("GET", url, headers=link.headers if url.host == home and url.scheme == "https" else None) as response:
                if response.is_redirect:
                    url = httpx.URL(urljoin(str(url), response.headers["location"]))
                    continue
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()  # busy for a moment
                if response.status_code != 200:
                    return None
                if "limited" in response.headers.get("x-els-status", "").lower():
                    return None  # Elsevier sends only the first page when the subscription does not cover the paper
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
        self.asked = []
        for link in self._links(doi, pmid):
            if link.url in tried or len(tried) >= MAX_LINKS:
                continue
            tried.add(link.url)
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
                self.found = link
                yield content
