"""Other names for a search term, from MeSH, the subject headings of the US National Library of Medicine.

The names are looked up, never made up. A term that MeSH does not know is searched as it is.
"""

from __future__ import annotations

import re
from typing import Any

from meta_engine.connectors.pubmed import PubMedClient

ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
# Headings too wide to stand for a longer term: "coeliac disease" is not "disease"
_TOO_WIDE = {"disease", "syndrome", "pain", "wounds and injuries", "pharmaceutical preparations", "therapeutics", "inflammation", "infections", "recurrence"}


def plain(term: str) -> str:
    """For comparing names: case, hyphens, apostrophes and a plural s make no difference."""
    words = re.sub(r"[^a-z0-9 ]", " ", re.sub(r"['’]s?\b", "", term.lower())).split()
    return " ".join(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is")) else w for w in words)


def _find(client: PubMedClient, term: str) -> dict[str, Any] | None:
    # By the name of a heading first. Drugs that are only in the supplement are found by any word
    ids = client.find_ids("mesh", f'"{term}"[mh]', retmax=5) or client.find_ids("mesh", f'"{term}"', retmax=20)
    if not ids:
        return None
    result = client.get_json(ESUMMARY, {"db": "mesh", "id": ",".join(ids), "retmode": "json"}).get("result", {})
    for i in ids:
        entry = result.get(i) or {}
        names = [str(n) for n in entry.get("ds_meshterms") or []]
        kind = entry.get("ds_recordtype")
        if kind in ("descriptor", "supplemental-record") and plain(term) in {plain(n) for n in names}:
            trees = [str(x.get("treenum", "")) for x in entry.get("ds_idxlinks") or []]
            return {
                "heading": names[0], "supplement": kind != "descriptor",
                "names": [n for n in names if "," not in n and not n.endswith(" cpd")],  # "Disease, Coronary" is an entry of an index, not a phrase of an abstract
                "wide": plain(names[0]) in {plain(w) for w in _TOO_WIDE},
                "action": any(t.startswith("D27") for t in trees),  # a kind of drug, such as TNF inhibitors
                "thing": kind != "descriptor" or any(t[:1] in "CD" for t in trees),  # a disease, or a drug or other substance
            }
    return None


def look_up(client: PubMedClient, term: str) -> dict[str, Any] | None:
    """The MeSH heading for a term. For "weekly semaglutide", which MeSH does not have, the one for semaglutide."""
    words = term.replace('"', " ").replace("[", " ").replace("]", " ").split()
    for start in range(len(words)):
        rest = " ".join(words[start:])
        if len(rest) < 3:
            break
        found = _find(client, rest)
        if found and (start == 0 or not found["wide"] and (len(words) - start > 1 or found["thing"])):
            return found
    return None
