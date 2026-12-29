"""Reads collections, papers and the places of PDFs from the Zotero that is open on this computer.

Zotero answers other programs on this computer at one address, when its owner allows it in the settings. Murph only asks:
nothing here changes anything in Zotero, and nothing leaves this computer.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

import httpx

from meta_engine.connectors.file_importer import _record
from meta_engine.core.models import RawRecord, SourceDB

ADDRESS = "http://127.0.0.1:23119"
CLOSED = "Zotero is not open on this computer. Start it, then try again."
OFF = "Zotero does not let other programs read your library yet. In Zotero, open Settings, then Advanced, and tick “Allow other applications on this computer to communicate with Zotero”. Then try again."
OLD = "This Zotero cannot share its library with other programs. Install Zotero 7 or newer, or export the collection to a file and import that."
_LIBRARY = re.compile(r"users/0|groups/\d{1,12}")
_KEY = re.compile(r"[A-Z0-9]{8}")
_NOT_PAPERS = ("attachment", "note", "annotation")
_EXTRA = re.compile(r"^\s*(doi|pmid)\s*:\s*(\S+)\s*$", re.I | re.M)
_MORE = {"volume": "volume", "issue": "number", "pages": "pages", "url": "url", "publisher": "publisher", "place": "place", "ISSN": "issn", "ISBN": "isbn", "language": "language"}


def library(value: Any) -> str:
    if not isinstance(value, str) or not _LIBRARY.fullmatch(value):
        raise ValueError("This Zotero library is not known.")
    return value


def key(value: Any) -> str:
    if not isinstance(value, str) or not _KEY.fullmatch(value):
        raise ValueError("This entry of Zotero is not known.")
    return value


class Zotero:
    def __init__(self) -> None:
        # A proxy must never see this, and a redirect would point to a file
        self._client = httpx.Client(base_url=ADDRESS, timeout=httpx.Timeout(180, connect=3), trust_env=False, follow_redirects=False, headers={"Zotero-API-Version": "3"})

    def __enter__(self) -> Zotero:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def _get(self, path: str) -> httpx.Response:
        try:
            answer = self._client.get(f"/api/{path}")
        except httpx.ConnectError as exc:
            raise ValueError(CLOSED) from exc
        except httpx.TimeoutException as exc:
            raise ValueError("Zotero did not answer in time. Wait until it has finished what it is doing, then try again.") from exc
        except httpx.HTTPError as exc:
            raise ValueError("The connection to Zotero broke off. Try again.") from exc
        if answer.status_code == 403:
            raise ValueError(OFF)
        return answer

    def _list(self, path: str) -> list[dict[str, Any]]:
        answer = self._get(path)
        if answer.status_code == 404:
            raise ValueError("This collection is no longer in Zotero. Choose it again." if "/collections/" in path else OLD)
        try:
            found = answer.json()
        except ValueError:
            found = None
        if answer.status_code != 200 or not isinstance(found, list):
            raise ValueError(f"Zotero gave an answer that Murph cannot read (code {answer.status_code}).")
        return [x for x in found if isinstance(x, dict)]

    def collections(self) -> list[dict[str, str]]:
        """Every library and its collections, each below the one that holds it. `path` names the ones around it."""
        places = [("users/0", "My Library")]
        for g in self._list("users/0/groups"):
            name = (g.get("data") or {}).get("name") or g.get("name")
            places.append((f"groups/{g.get('id')}", str(name or "Group library")))
        out: list[dict[str, str]] = []
        for lib, title in places:
            if not _LIBRARY.fullmatch(lib):
                continue
            out.append({"library": lib, "key": "", "path": title})
            below: dict[str, list[tuple[str, str]]] = {}
            for c in self._list(f"{lib}/collections"):
                d = c.get("data") or {}
                if _KEY.fullmatch(str(d.get("key"))) and not d.get("deleted"):
                    below.setdefault(str(d.get("parentCollection") or ""), []).append((str(d.get("name") or "Without a name"), d["key"]))

            def walk(parent: str, path: str, lib: str = lib, below: dict[str, list[tuple[str, str]]] = below) -> None:
                for name, k in sorted(below.pop(parent, []), key=lambda x: x[0].lower()):
                    out.append({"library": lib, "key": k, "path": f"{path} › {name}"})
                    walk(k, f"{path} › {name}")

            walk("", title)
        return out

    def _inside(self, lib: str, collection: str) -> list[str]:
        """This collection and all below it. Zotero lists only the papers that are directly in one."""
        parents = {str((c.get("data") or {}).get("key")): str((c.get("data") or {}).get("parentCollection") or "") for c in self._list(f"{lib}/collections")}
        if collection not in parents:
            raise ValueError("This collection is no longer in Zotero. Choose it again.")
        found = [collection]
        for k in found:
            found += [c for c, p in parents.items() if p == k and c not in found]
        return found

    def papers(self, lib: str, collection: str) -> tuple[list[dict[str, Any]], dict[str, list[str]], int]:
        """The papers, the PDFs of each by its key, the oldest first, and how many PDFs have no paper around them."""
        paths = [f"{lib}/collections/{k}/items" for k in self._inside(lib, collection)] if collection else [f"{lib}/items"]
        items: dict[str, dict[str, Any]] = {}
        children: dict[str, int] = {}
        for path in paths:
            for item in self._list(path):
                data = item.get("data") or {}
                if _KEY.fullmatch(str(data.get("key"))) and not data.get("deleted"):
                    items[data["key"]] = data
                    children[data["key"]] = int((item.get("meta") or {}).get("numChildren") or 0)
        papers = [d for d in items.values() if d.get("itemType") not in _NOT_PAPERS]
        listed = {d.get("parentItem") for d in items.values()}
        for p in papers:  # in case a version of Zotero leaves out what belongs to a paper
            if children[p["key"]] and p["key"] not in listed:
                items |= {c["data"]["key"]: c["data"] for c in self._list(f"{lib}/items/{p['key']}/children") if (c.get("data") or {}).get("key")}
        pdfs: dict[str, list[str]] = {}
        alone = 0
        for d in sorted(items.values(), key=lambda d: str(d.get("dateAdded") or "")):
            if d.get("itemType") == "attachment" and d.get("linkMode") != "linked_url" and d.get("contentType") == "application/pdf":
                if d.get("parentItem"):
                    pdfs.setdefault(d["parentItem"], []).append(d["key"])
                else:
                    alone += 1
        return papers, pdfs, alone

    def pdf_path(self, lib: str, attachment: str) -> Path | None:
        """Where the file is. None when Zotero knows of it but it is not on this computer."""
        answer = self._get(f"{lib}/items/{attachment}/file/view/url")
        where = urlsplit(answer.text.strip()) if answer.status_code == 200 else None
        if where is None or where.scheme != "file" or where.netloc not in ("", "localhost"):
            return None
        path = Path(url2pathname(where.path))
        return path if path.is_file() else None


def record(data: dict[str, Any], lib: str, run_id: str, project_id: str) -> RawRecord:
    extra = {k.lower(): v for k, v in _EXTRA.findall(str(data.get("extra") or ""))}
    names = [c for c in data.get("creators") or [] if isinstance(c, dict)]
    authors = [c for c in names if c.get("creatorType") == "author"] or [c for c in names if c.get("creatorType") not in ("editor", "translator", "seriesEditor", "reviewedAuthor")]
    payload = {ours: str(data[theirs]) for theirs, ours in _MORE.items() if data.get(theirs)}
    payload |= {"type": str(data.get("itemType") or ""), "zotero": f"{lib}/{data['key']}"}
    if tags := [str(t["tag"]) for t in data.get("tags") or [] if isinstance(t, dict) and t.get("tag")]:
        payload["keywords"] = tags  # type: ignore[assignment]
    if editors := [", ".join(p for p in (c.get("lastName"), c.get("firstName")) if p) or str(c.get("name") or "") for c in names if c.get("creatorType") == "editor"]:
        payload["editors"] = editors  # type: ignore[assignment]
    year = re.search(r"\b(?:1[5-9]|20)\d\d\b", str(data.get("date") or ""))
    return _record(
        run_id, project_id, SourceDB.LIBRARY, payload, doi=data.get("DOI") or extra.get("doi"), pmid=data.get("PMID") or extra.get("pmid"),
        title=str(data.get("title") or data.get("caseName") or data.get("subject") or data.get("nameOfAct") or "").strip(), abstract=str(data.get("abstractNote") or "").strip() or None,
        year=int(year[0]) if year else None, authors=[a for c in authors if (a := str(c.get("name") or ", ".join(p for p in (c.get("lastName"), c.get("firstName")) if p)).strip())],
        journal=next((str(data[k]) for k in ("publicationTitle", "proceedingsTitle", "bookTitle", "repository", "university", "institution") if data.get(k)), None),
    )
