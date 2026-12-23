"""The question frameworks: PICO and its relatives. The browser app reads the same JSON file.

Every framework keeps its parts in the same few fields, so switching between them loses nothing:
an exposure, an index test or a phenomenon of interest is stored where the intervention is.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FRAMEWORKS: dict[str, dict[str, Any]] = {
    f["id"]: f for f in json.loads((Path(__file__).parent / "frameworks.json").read_text(encoding="utf-8"))
}
FIELDS = ("condition", "context", "population", "intervention", "comparison", "outcome", "time", "study_design", "research_type")
# Said once, in the person's words. Synonyms make no sense for these, and they are for screening, not for the search
PLAIN = ("time", "study_design", "research_type")


def fields_of(framework: str) -> tuple[str, ...]:
    return tuple(e["field"] for e in FRAMEWORKS[framework]["elements"])


def convert(elements: dict[str, str], old: str, new: str) -> dict[str, str]:
    """Carry the parts over to another framework. What does not fit stays stored, so switching back restores it."""
    result = dict(elements)
    before, after = fields_of(old), fields_of(new)
    if "condition" in before and "condition" not in after:
        target = "outcome" if "outcome" in after else "intervention"
        if not result.get(target):
            result[target] = result.get("condition", "")
    if "condition" in after and "condition" not in before and not result.get("condition"):
        result["condition"] = result.get("outcome") or result.get("intervention") or ""
    return result
