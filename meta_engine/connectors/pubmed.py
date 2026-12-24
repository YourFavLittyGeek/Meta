"""NCBI E-utilities (PubMed) client with rate pacing and >9,999 date-range splitting."""

from __future__ import annotations

import calendar
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any

import httpx

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB

NCBI_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
NCBI_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
PUBMED_MAX_RETSTART = 9998
PUBMED_CAP = 9999


class _RateLimiter:
    """Simple monotonic-clock rate limiter enforcing NCBI request pacing."""

    def __init__(self, requests_per_second: float) -> None:
        self.min_interval = 1.0 / max(requests_per_second, 0.1)
        self._last_call = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_call
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.monotonic()


def _inner_text(elem: ET.Element | None) -> str:
    """Extract concatenated text from an XML element including inline sub-tags."""
    if elem is None:
        return ""
    return "".join(elem.itertext()).strip()


def _normalize_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    cleaned = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi:\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip().lower() or None


def _extract_year(article_elem: ET.Element) -> int | None:
    year_text = _inner_text(article_elem.find(".//Journal/JournalIssue/PubDate/Year"))
    if year_text.isdigit():
        return int(year_text)
    medline = _inner_text(article_elem.find(".//Journal/JournalIssue/PubDate/MedlineDate"))
    match = re.search(r"\b(19|20)\d{2}\b", medline)
    if match:
        return int(match.group(0))
    return None


def parse_efetch_xml(
    xml_text: str,
    *,
    run_id: str,
    project_id: str,
) -> list[RawRecord]:
    """Parse PubMed EFetch XML (PubmedArticleSet) into RawRecord models."""
    root = ET.fromstring(xml_text)
    records: list[RawRecord] = []

    for article in root.findall(".//PubmedArticle"):
        pmid = _inner_text(article.find(".//MedlineCitation/PMID")) or None
        title = _inner_text(article.find(".//ArticleTitle"))

        # Structured or plain abstract
        abstract_parts: list[str] = []
        for ab_elem in article.findall(".//Abstract/AbstractText"):
            text = _inner_text(ab_elem)
            if not text:
                continue
            label = ab_elem.attrib.get("Label")
            abstract_parts.append(f"{label}: {text}" if label else text)
        abstract = "\n".join(abstract_parts) if abstract_parts else None

        # DOI from ArticleIdList
        doi: str | None = None
        for aid in article.findall(".//PubmedData/ArticleIdList/ArticleId"):
            if aid.attrib.get("IdType") == "doi":
                doi = _normalize_doi(_inner_text(aid))
                break

        # Authors
        authors: list[str] = []
        for author in article.findall(".//AuthorList/Author"):
            collective = _inner_text(author.find("CollectiveName"))
            if collective:
                authors.append(collective)
                continue
            last = _inner_text(author.find("LastName"))
            initials = _inner_text(author.find("Initials"))
            forename = _inner_text(author.find("ForeName"))
            if last:
                suffix = initials or forename
                authors.append(f"{last} {suffix}".strip())

        journal = (
            _inner_text(article.find(".//Journal/Title"))
            or _inner_text(article.find(".//Journal/ISOAbbreviation"))
            or None
        )
        year = _extract_year(article)

        records.append(
            RawRecord(
                run_id=run_id,
                project_id=project_id,
                source_db=SourceDB.PUBMED,
                external_id=pmid,
                doi=doi,
                pmid=pmid,
                title=title,
                abstract=abstract,
                authors=authors,
                year=year,
                journal=journal,
                raw_payload={
                    "pmid": pmid, "doi": doi, "source": "pubmed_efetch",
                    "volume": _inner_text(article.find(".//JournalIssue/Volume")), "issue": _inner_text(article.find(".//JournalIssue/Issue")),
                    "registry": [_inner_text(x) for x in article.findall(".//DataBankList/DataBank/AccessionNumberList/AccessionNumber")],
                    "pages": _inner_text(article.find(".//Pagination/MedlinePgn")),
                },
            )
        )

    return records


def _format_dp_filter(start: date, end: date) -> str:
    return f'("{start:%Y/%m/%d}"[dp] : "{end:%Y/%m/%d}"[dp])'


def _split_date_range(start: date, end: date) -> list[tuple[date, date]]:
    """Split a date range into two roughly equal contiguous sub-ranges."""
    if start >= end:
        return [(start, end)]
    # Prefer clean year boundary when spanning multiple years
    if start.year < end.year:
        mid_year = start.year + (end.year - start.year) // 2
        left_end = date(mid_year, 12, 31)
        right_start = date(mid_year + 1, 1, 1)
        return [(start, min(left_end, end)), (max(right_start, start), end)]
    # Prefer month boundary when spanning multiple months in the same year
    if start.month < end.month:
        mid_month = start.month + (end.month - start.month) // 2
        last_day = calendar.monthrange(start.year, mid_month)[1]
        left_end = date(start.year, mid_month, last_day)
        right_start = left_end + timedelta(days=1)
        return [(start, min(left_end, end)), (max(right_start, start), end)]
    # Fallback: split by day midpoint
    total_days = (end - start).days
    mid = start + timedelta(days=total_days // 2)
    return [(start, mid), (mid + timedelta(days=1), end)]


class PubMedClient:
    """NCBI E-utilities client enforcing tool/email, pacing, and >9,999 date splitting."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.Client | None = None,
        *,
        sleep_enabled: bool = True,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.require_connector("pubmed")
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=30.0)
        self._sleep_enabled = sleep_enabled
        self._limiter = _RateLimiter(self.settings.pubmed_rate_limit_rps)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> PubMedClient:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _base_params(self) -> dict[str, str]:
        params: dict[str, str] = {
            "db": "pubmed",
            "tool": self.settings.pubmed_tool,
            "email": self.settings.pubmed_email,
        }
        if self.settings.pubmed_api_key and self.settings.pubmed_api_key.strip():
            params["api_key"] = self.settings.pubmed_api_key.strip()
        return params

    def _pace(self) -> None:
        if self._sleep_enabled:
            self._limiter.wait()

    def _get(self, url: str, params: dict[str, str]) -> httpx.Response:
        """A paced request that waits and tries again when PubMed says it is too busy."""
        for attempt in range(4):
            self._pace()
            # A long search does not fit in an address
            resp = self.client.get(url, params=params) if len(params.get("term", "")) < 1500 else self.client.post(url, data=params)
            if resp.status_code != 429 or attempt == 3:
                break
            if self._sleep_enabled:
                time.sleep(1.5 * (attempt + 1))
        resp.raise_for_status()
        return resp

    def get_json(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        return self._get(url, {**self._base_params(), **params}).json()

    def find_ids(self, database: str, term: str, *, retmax: int) -> list[str]:
        """The first records of another NCBI database, such as MeSH."""
        found = self.get_json(NCBI_ESEARCH_URL, {"db": database, "term": term, "retmode": "json", "retmax": str(retmax)})
        return [str(i) for i in found.get("esearchresult", {}).get("idlist", [])]

    def esearch(
        self,
        query: str,
        *,
        retstart: int = 0,
        retmax: int = 200,
    ) -> tuple[int, list[str]]:
        """Run NCBI ESearch and return (total_count, list_of_pmids)."""
        if retstart > PUBMED_MAX_RETSTART:
            raise ValueError(
                f"NCBI ESearch rejects retstart > {PUBMED_MAX_RETSTART}; got {retstart}."
            )
        params = {
            **self._base_params(),
            "term": query,
            "retmode": "json",
            "retstart": str(retstart),
            "retmax": str(retmax),
        }
        resp = self._get(NCBI_ESEARCH_URL, params)
        data = resp.json()["esearchresult"]
        count = int(data.get("count", 0))
        idlist = [str(pid) for pid in data.get("idlist", [])]
        return count, idlist

    def collect_pmids(
        self,
        query: str,
        *,
        max_records: int | None = None,
        batch_size: int = 200,
        date_range: tuple[date, date] | None = None,
    ) -> tuple[int, list[str]]:
        """Collect PMIDs matching `query`, automatically splitting `[dp]` ranges above 9,999 hits."""
        effective_query = query
        if date_range is not None:
            effective_query = f"({query}) AND {_format_dp_filter(*date_range)}"

        # Initial probe to discover total count
        probe_max = min(batch_size, max_records) if max_records is not None else batch_size
        count, first_ids = self.esearch(effective_query, retstart=0, retmax=probe_max)

        # If caller explicitly capped retrieval below the 9,999 ceiling, no split is needed.
        if max_records is not None and max_records <= PUBMED_CAP:
            pmids = list(first_ids)
            retstart = len(pmids)
            while retstart < min(count, max_records) and retstart <= PUBMED_MAX_RETSTART:
                step = min(batch_size, max_records - retstart)
                _, page_ids = self.esearch(effective_query, retstart=retstart, retmax=step)
                if not page_ids:
                    break
                pmids.extend(page_ids)
                retstart += len(page_ids)
            return count, pmids[:max_records]

        # If over NCBI's 9,999 cap, recursively split by [dp] date range.
        if count > PUBMED_CAP:
            bounds = date_range or (date(1900, 1, 1), date.today())
            if bounds[0] < bounds[1]:
                seen: set[str] = set()
                merged: list[str] = []
                for sub_start, sub_end in _split_date_range(*bounds):
                    remaining = (max_records - len(merged)) if max_records is not None else None
                    if remaining is not None and remaining <= 0:
                        break
                    _, sub_ids = self.collect_pmids(
                        query,
                        max_records=remaining,
                        batch_size=batch_size,
                        date_range=(sub_start, sub_end),
                    )
                    for pid in sub_ids:
                        if pid not in seen:
                            seen.add(pid)
                            merged.append(pid)
                return count, merged

        # Within 9,999 cap (or single-day slice that cannot split further): paginate safely.
        pmids = list(first_ids)
        retstart = len(pmids)
        target = min(count, PUBMED_CAP)
        if max_records is not None:
            target = min(target, max_records)
        while retstart < target and retstart <= PUBMED_MAX_RETSTART:
            step = min(batch_size, target - retstart)
            _, page_ids = self.esearch(effective_query, retstart=retstart, retmax=step)
            if not page_ids:
                break
            pmids.extend(page_ids)
            retstart += len(page_ids)
        return count, pmids

    def efetch(
        self,
        pmids: list[str],
        *,
        run_id: str,
        project_id: str,
        batch_size: int = 200,
    ) -> list[RawRecord]:
        """Fetch full XML metadata for PMIDs and parse into RawRecord models."""
        records: list[RawRecord] = []
        for i in range(0, len(pmids), batch_size):
            chunk = pmids[i : i + batch_size]
            if not chunk:
                continue
            params = {
                **self._base_params(),
                "id": ",".join(chunk),
                "retmode": "xml",
                "rettype": "abstract",
            }
            resp = self._get(NCBI_EFETCH_URL, params)
            records.extend(
                parse_efetch_xml(resp.text, run_id=run_id, project_id=project_id)
            )
        return records

    def fetch_and_store(
        self,
        db: Database,
        project_id: str,
        query: str,
        *,
        max_records: int | None = None,
        batch_size: int = 200,
    ) -> tuple[SearchRun, list[RawRecord]]:
        """Execute PubMed search, store SearchRun + RawRecords in SQLite, and return them."""
        total_hits, pmids = self.collect_pmids(
            query, max_records=max_records, batch_size=batch_size
        )
        run = db.create_search_run(
            SearchRun(
                project_id=project_id,
                source_db=SourceDB.PUBMED,
                method=SearchMethod.API,
                query_string=query,
                raw_hit_count=total_hits,
            )
        )
        records = self.efetch(
            pmids, run_id=run.run_id, project_id=project_id, batch_size=batch_size
        )
        db.insert_raw_records(records)
        return run, records
