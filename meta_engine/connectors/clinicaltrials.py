"""ClinicalTrials.gov: trials that were registered, also those never published. Free and without a key (API version 2)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from meta_engine.core.config import Settings, get_settings
from meta_engine.core.db import Database
from meta_engine.core.models import RawRecord, SearchMethod, SearchRun, SourceDB

URL = "https://clinicaltrials.gov/api/v2/studies"
PAGE = 1000
_FIELDS = (
    "NCTId", "SecondaryId", "BriefTitle", "OfficialTitle", "OverallStatus", "StudyFirstPostDate", "StartDate", "LeadSponsorName", "BriefSummary",
    "Condition", "InterventionName", "StudyType", "DesignAllocation", "EnrollmentCount", "EnrollmentType", "PrimaryOutcomeMeasure", "ReferencePMID", "ReferenceType", "HasResults",
)


def _list(items: Any, key: str, most: int = 8) -> str:
    names = [" ".join(str(i.get(key) or "").split()) for i in items or []]
    return "; ".join(n for n in names[:most] if n)


def _status(text: Any) -> str:
    return str(text or "").replace("_", " ").lower().replace("active not recruiting", "active, not recruiting").capitalize()


def parse_study(study: dict[str, Any], *, run_id: str, project_id: str) -> RawRecord:
    p = study.get("protocolSection") or {}
    ids, status, design = p.get("identificationModule") or {}, p.get("statusModule") or {}, p.get("designModule") or {}
    nct = str(ids.get("nctId") or "")
    people = design.get("enrollmentInfo") or {}
    allocation = str((design.get("designInfo") or {}).get("allocation") or "").replace("_", "-").lower()
    kind = str(design.get("studyType") or "").replace("_", " ").capitalize() + (f", {allocation}" if allocation not in ("", "na") else "")
    posted = str((status.get("studyFirstPostDateStruct") or status.get("startDateStruct") or {}).get("date") or "")
    # The parts that a reviewer needs to screen it, because a register has no abstract
    parts = [
        " ".join(str((p.get("descriptionModule") or {}).get("briefSummary") or "").split()),
        *(f"{name}: {text.rstrip('.')}." for name, text in (
            ("Conditions", "; ".join((p.get("conditionsModule") or {}).get("conditions") or [])),
            ("Interventions", _list((p.get("armsInterventionsModule") or {}).get("interventions"), "name")),
            ("Main outcomes", _list((p.get("outcomesModule") or {}).get("primaryOutcomes"), "measure")),
            ("Type of study", kind),
            ("People", f"{people['count']} ({'planned' if people.get('type') == 'ESTIMATED' else 'enrolled'})" if people.get("count") is not None else ""),
        ) if text),
    ]
    papers = [str(r["pmid"]) for r in (p.get("referencesModule") or {}).get("references") or [] if r.get("pmid") and r.get("type") in ("RESULT", "DERIVED")]
    sponsor = ((p.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name")
    return RawRecord(
        run_id=run_id, project_id=project_id, source_db=SourceDB.CTGOV, external_id=nct, title=ids.get("officialTitle") or ids.get("briefTitle") or nct,
        abstract="\n".join(x for x in parts if x) or None, authors=[sponsor] if sponsor else [], year=int(posted[:4]) if posted[:4].isdigit() else None, journal="ClinicalTrials.gov",
        raw_payload={
            "id": nct, "type": "trial registration", "registry": [nct, *(str(i["id"]) for i in ids.get("secondaryIdInfos") or [] if i.get("id"))],
            "url": f"https://clinicaltrials.gov/study/{nct}", "status": _status(status.get("overallStatus")), "results": bool(study.get("hasResults")), "papers": papers,
        },
    )


class ClinicalTrialsClient:
    def __init__(self, settings: Settings | None = None, http_client: httpx.Client | None = None, *, max_retries: int = 3, sleep_fn: Any = time.sleep) -> None:
        self.settings = settings or get_settings()
        self.settings.require_connector("clinicaltrials")
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=60.0)
        self.max_retries = max_retries
        self._sleep = sleep_fn

    def __enter__(self) -> ClinicalTrialsClient:
        return self

    def __exit__(self, *_: Any) -> None:
        if self._owns_client:
            self.client.close()

    def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        for attempt in range(self.max_retries + 1):
            response = self.client.get(URL, params=params)
            if attempt < self.max_retries and response.status_code in (429, 500, 502, 503, 504):
                self._sleep(1.0 + attempt)
                continue
            break
        if response.status_code == 400:  # it says in words what is wrong with the search
            raise RuntimeError(f"ClinicalTrials.gov did not understand this search. {response.text[:200]}")
        response.raise_for_status()
        return dict(response.json())

    def search(self, query: str, *, max_records: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        total, found, token = 0, [], None
        while True:
            size = PAGE if max_records is None else min(PAGE, max_records - len(found))
            params = {"query.term": query, "pageSize": size, "countTotal": "true", "fields": ",".join(_FIELDS)}
            data = self._get(params | ({"pageToken": token} if token else {}))
            total = total or int(data.get("totalCount") or 0)
            rows = data.get("studies") or []
            found += rows
            token = data.get("nextPageToken")
            if not rows or not token or (max_records is not None and len(found) >= max_records):
                return total, found[:max_records]

    def fetch_and_store(self, db: Database, project_id: str, query: str, *, max_records: int | None = None) -> tuple[SearchRun, list[RawRecord]]:
        total, found = self.search(query, max_records=max_records)
        run = db.create_search_run(SearchRun(project_id=project_id, source_db=SourceDB.CTGOV, method=SearchMethod.API, query_string=query, raw_hit_count=total))
        records = [parse_study(s, run_id=run.run_id, project_id=project_id) for s in found]
        db.insert_raw_records(records)
        return run, records
