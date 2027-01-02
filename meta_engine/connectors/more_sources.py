"""Semantic Scholar, arXiv, Crossref and DataCite. All free; off until someone turns them on in Plugins.

Semantic Scholar, arXiv and DataCite search exactly what the text says. Crossref does not: it puts the best matches first and always finds
a great many, so only the top of its list is useful and the search cannot be repeated exactly.
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from meta_engine.connectors.europepmc import _plain
from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB
from meta_engine.core.normalize import normalize_doi, normalize_pmid

_YEARS = re.compile(r"\s+year:(\d{4})?-(\d{4})?\s*$")  # at the end of a search, for the two that take the years apart from the words
_ATOM = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom", "o": "http://a9.com/-/spec/opensearch/1.1/"}


def _split_years(query: str) -> tuple[str, str, str]:
    m = _YEARS.search(query)
    return (query[: m.start()].strip(), m[1] or "", m[2] or "") if m else (query.strip(), "", "")


def _year(value: Any) -> int | None:
    text = str(value or "")[:4]
    return int(text) if text.isdigit() and 1500 <= int(text) <= 2200 else None


def _first(value: Any) -> str:
    """Crossref keeps titles in lists, which are sometimes empty."""
    return str(value[0] or "") if isinstance(value, list) and value else value if isinstance(value, str) else ""


class _Client:
    source: SourceDB
    pause = 0.0  # seconds between two pages, where the service asks for it

    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None, *, max_retries: int = 4, sleep_fn: Any = time.sleep) -> None:
        self.settings = settings or get_settings()
        self.settings.require_connector(self.source.value)
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=60.0, follow_redirects=True)
        self.max_retries, self._sleep = max_retries, sleep_fn

    def __enter__(self) -> Any:
        return self

    def __exit__(self, *_: Any) -> None:
        if self._owns_client:
            self.client.close()

    def _get(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> httpx.Response:
        for attempt in range(self.max_retries + 1):
            response = self.client.get(url, params=params, headers=headers)
            if attempt < self.max_retries and response.status_code in (429, 500, 502, 503, 504):
                self._sleep(2.0 * (attempt + 1))
                continue
            break
        response.raise_for_status()
        return response

    def _page(self, query: str, size: int, at: Any) -> tuple[int, list[Any], Any]:
        """The number found, the records of one page, and where the next page begins, or None."""
        raise NotImplementedError

    def parse(self, item: Any, *, run_id: str, project_id: str) -> RawRecord:
        raise NotImplementedError

    def search(self, query: str, *, max_records: int | None = None) -> tuple[int, list[Any]]:
        total, found, at = 0, [], None
        while True:
            count, rows, following = self._page(query, 1000 if max_records is None else max_records - len(found), at)
            total = total or count
            found += rows
            if not rows or following is None or (max_records is not None and len(found) >= max_records):
                return total, found[:max_records]
            at = following
            if self.pause:
                self._sleep(self.pause)

    def fetch_and_store(self, db: Database, project_id: str, query: str, *, max_records: int | None = None) -> tuple[SearchRun, list[RawRecord]]:
        total, found = self.search(query, max_records=max_records)
        if self.source == SourceDB.CROSSREF:  # nearly everything "matches", so what was looked at is what was identified
            total = len(found)
        run = db.create_search_run(SearchRun(project_id=project_id, source_db=self.source, method=SearchMethod.API, query_string=query, raw_hit_count=total))
        records = [r for r in (self.parse(i, run_id=run.run_id, project_id=project_id) for i in found) if r.title]
        db.insert_raw_records(records)
        return run, records


class SemanticScholarClient(_Client):
    """Words as in `("heart failure" | HF) + exercise`, then the years as in `year:2015-2024`."""

    source = SourceDB.SEMANTIC
    url = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"

    def _page(self, query: str, size: int, at: Any) -> tuple[int, list[Any], Any]:
        words, start, end = _split_years(query)
        params = {"query": words, "fields": "title,abstract,year,authors,venue,journal,externalIds,publicationTypes"}
        if start or end:
            params["year"] = f"{start}-{end}"
        if at:
            params["token"] = at
        key = (self.settings.semanticscholar_api_key or "").strip()
        try:
            data = self._get(self.url, params, {"x-api-key": key} if key else None).json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise RuntimeError("Semantic Scholar is busy now. Wait a minute and try again. With a free key, added in Plugins, this happens less often.") from exc
            raise
        return int(data.get("total") or 0), data.get("data") or [], data.get("token")

    def parse(self, item: Any, *, run_id: str, project_id: str) -> RawRecord:
        ids, journal, kinds = item.get("externalIds") or {}, item.get("journal") or {}, item.get("publicationTypes") or []
        doi = normalize_doi(ids.get("DOI")) or (f"10.48550/arxiv.{ids['ArXiv']}" if ids.get("ArXiv") else None)
        preprint = bool(ids.get("ArXiv")) and not ids.get("PubMed") and (doi or "").startswith("10.48550/")
        return RawRecord(
            run_id=run_id, project_id=project_id, source_db=self.source, external_id=str(item.get("paperId") or "") or None, doi=doi,
            pmid=normalize_pmid(str(ids.get("PubMed") or "") or None), title=_plain(item.get("title")), abstract=_plain(item.get("abstract")) or None,
            authors=[str(a["name"]) for a in item.get("authors") or [] if a.get("name")], year=_year(item.get("year")), journal=journal.get("name") or item.get("venue") or None,
            raw_payload={"id": item.get("paperId"), "doi": doi, "source": self.source.value, "type": "preprint" if preprint else "article", "publication_types": kinds,
                         "volume": journal.get("volume"), "pages": journal.get("pages")},
        )


class ArxivClient(_Client):
    source = SourceDB.ARXIV
    pause = 3.0  # as arXiv asks
    url = "https://export.arxiv.org/api/query"

    def _page(self, query: str, size: int, at: Any) -> tuple[int, list[Any], Any]:
        start, size = at or 0, min(size, 200)
        root = ET.fromstring(self._get(self.url, {"search_query": query, "start": start, "max_results": size, "sortBy": "submittedDate"}).content)  # noqa: S314
        rows = root.findall("a:entry", _ATOM)
        if rows and "/api/errors" in (rows[0].findtext("a:id", "", _ATOM)):
            raise RuntimeError(f"arXiv did not understand this search: {rows[0].findtext('a:summary', '', _ATOM).strip()}")
        total = int(root.findtext("o:totalResults", "0", _ATOM) or 0)
        following = start + len(rows)
        return total, rows, following if rows and following < total else None

    def parse(self, item: Any, *, run_id: str, project_id: str) -> RawRecord:
        number = re.sub(r"v\d+$", "", item.findtext("a:id", "", _ATOM).rsplit("/abs/", 1)[-1])
        published = normalize_doi(item.findtext("x:doi", None, _ATOM))  # the DOI of the article, when there is one
        doi = published or (f"10.48550/arxiv.{number}" if number else None)
        return RawRecord(
            run_id=run_id, project_id=project_id, source_db=self.source, external_id=number or None, doi=doi, title=_plain(item.findtext("a:title", "", _ATOM)),
            abstract=_plain(item.findtext("a:summary", "", _ATOM)) or None, authors=[" ".join((a.text or "").split()) for a in item.findall("a:author/a:name", _ATOM)],
            year=_year(item.findtext("a:published", "", _ATOM)), journal=" ".join(item.findtext("x:journal_ref", "", _ATOM).split()) or "arXiv",
            raw_payload={"id": number, "doi": doi, "source": self.source.value, "type": "preprint"},
        )


def crossref_details(item: dict[str, Any]) -> dict[str, Any]:
    """What Crossref says about one work, in plain fields."""
    parts = next((p for k in ("published-print", "issued", "published", "published-online") if (p := ((item.get(k) or {}).get("date-parts") or [[None]])[0]) and p[0]), [None])
    title = ": ".join(t for t in (_plain(_first(item.get("title"))), _plain(_first(item.get("subtitle")))) if t)
    return {
        "doi": normalize_doi(item.get("DOI")), "title": title, "year": _year(parts[0]), "journal": _plain(_first(item.get("container-title"))) or None,
        "authors": [f"{a.get('family') or ''} {a.get('given') or ''}".strip() or str(a.get("name") or "") for a in item.get("author") or []],
        "volume": item.get("volume"), "issue": item.get("issue"), "pages": item.get("page"), "type": str(item.get("type") or ""),
        "retracted": any(u.get("type") in ("retraction", "withdrawal", "removal") for u in item.get("updated-by") or []),
    }


class CrossrefClient(_Client):
    """Words only, then the years as in `year:2015-2024`. The best matches come first."""

    source = SourceDB.CROSSREF
    url = "https://api.crossref.org/works"

    def _page(self, query: str, size: int, at: Any) -> tuple[int, list[Any], Any]:
        words, start, end = _split_years(query)
        size, offset = min(size, 500), at or 0
        params: dict[str, Any] = {"query.bibliographic": words, "rows": size, "offset": offset}
        only = ["type:journal-article", "type:posted-content", "type:proceedings-article", *([f"from-pub-date:{start}"] if start else []), *([f"until-pub-date:{end}"] if end else [])]
        params["filter"] = ",".join(only)
        data = self._get(self.url, params).json()["message"]
        rows, total = data.get("items") or [], int(data.get("total-results") or 0)
        following = offset + len(rows)
        return total, rows, following if rows and following < min(total, 10_000) else None  # Crossref goes no further

    def parse(self, item: Any, *, run_id: str, project_id: str) -> RawRecord:
        d = crossref_details(item)
        return RawRecord(
            run_id=run_id, project_id=project_id, source_db=self.source, external_id=d["doi"], doi=d["doi"], title=d["title"],
            abstract=re.sub(r"^(?:Abstract|ABSTRACT)[:\s]+", "", _plain(re.sub(r"</jats:title>", ": ", str(item.get("abstract") or "")))) or None, authors=[a for a in d["authors"] if a], year=d["year"], journal=d["journal"],
            raw_payload={"id": d["doi"], "doi": d["doi"], "source": self.source.value, "type": "preprint" if d["type"] == "posted-content" else "article",
                         "volume": d["volume"], "issue": d["issue"], "pages": d["pages"]},
        )


class DataCiteClient(_Client):
    source = SourceDB.DATACITE
    url = "https://api.datacite.org/dois"

    def _page(self, query: str, size: int, at: Any) -> tuple[int, list[Any], Any]:
        data = self._get(at).json() if at else self._get(self.url, {"query": query, "page[size]": min(max(size, 1), 500), "page[cursor]": 1}).json()
        return int((data.get("meta") or {}).get("total") or 0), data.get("data") or [], (data.get("links") or {}).get("next")

    def parse(self, item: Any, *, run_id: str, project_id: str) -> RawRecord:
        a = item.get("attributes") or {}
        doi, kind = normalize_doi(a.get("doi")), str((a.get("types") or {}).get("resourceTypeGeneral") or "")
        about = next((d.get("description") for d in a.get("descriptions") or [] if d.get("descriptionType") == "Abstract"), None)
        return RawRecord(
            run_id=run_id, project_id=project_id, source_db=self.source, external_id=doi, doi=doi, title=_plain(next((t.get("title") for t in a.get("titles") or [] if t.get("title")), "")),
            abstract=_plain(about) or None, authors=[f"{c.get('familyName')} {c.get('givenName') or ''}".strip() if c.get("familyName") else str(c.get("name") or "") for c in a.get("creators") or []],
            year=_year(a.get("publicationYear")), journal=(a.get("container") or {}).get("title") or (a["publisher"] if isinstance(a.get("publisher"), str) else None),
            raw_payload={"id": doi, "doi": doi, "source": self.source.value, "type": "preprint" if kind == "Preprint" else "article", "publication_types": [kind] if kind else []},
        )


EXTRA_CLIENTS = {c.source: c for c in (SemanticScholarClient, ArxivClient, CrossrefClient, DataCiteClient)}
