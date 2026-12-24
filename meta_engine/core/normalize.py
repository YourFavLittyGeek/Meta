"""Shared normalization utilities for bibliographic identifiers and text."""

from __future__ import annotations

import re
import unicodedata

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", flags=re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]")
_WHITESPACE_RE = re.compile(r"\s+")
_ALPHA_TOKEN_RE = re.compile(r"[a-z]+(?:-[a-z]+)?")


def normalize_doi(raw: str | None) -> str | None:
    """Normalize a DOI string for deterministic matching."""
    if not raw:
        return None
    cleaned = raw.strip()
    cleaned = _DOI_PREFIX_RE.sub("", cleaned)
    cleaned = cleaned.strip().rstrip(".").lower()
    return cleaned or None


def normalize_pmid(raw: str | None) -> str | None:
    """Normalize a PMID string to digits only."""
    if not raw:
        return None
    digits = re.sub(r"\D+", "", str(raw).strip())
    return digits or None


def normalize_openalex_id(raw: str | None) -> str | None:
    """Normalize an OpenAlex work ID or URL to canonical `W...` form."""
    if not raw:
        return None
    ext = str(raw).strip().rstrip("/").split("/")[-1]
    if ext.upper().startswith("W") and ext[1:].isdigit():
        return f"W{ext[1:]}"
    return None


def normalize_external_id(raw: str | None) -> str | None:
    """Trim and normalize a database-specific external identifier."""
    if not raw:
        return None
    cleaned = str(raw).strip()
    return cleaned or None


def normalize_title(raw: str | None) -> str:
    """Lowercase, strip HTML/accents/punctuation, and collapse whitespace."""
    if not raw:
        return ""
    text = _HTML_TAG_RE.sub(" ", raw)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = _NON_ALNUM_RE.sub(" ", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def extract_first_author_surname(authors: list[str]) -> str | None:
    """Extract normalized surname from the first author entry.

    Handles common bibliographic formats:
    - "Smith, John A." -> "smith"
    - "Smith JA"       -> "smith"
    - "John A. Smith"  -> "smith"
    """
    if not authors:
        return None
    first = authors[0].strip()
    if not first:
        return None
    ascii_name = unicodedata.normalize("NFKD", first).encode("ascii", "ignore").decode("ascii").lower()
    if "," in ascii_name:
        surname_part = ascii_name.split(",", 1)[0].strip()
        tokens = _ALPHA_TOKEN_RE.findall(surname_part)
        return tokens[-1] if tokens else None

    orig_tokens = re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)?", unicodedata.normalize("NFKD", first).encode("ascii", "ignore").decode("ascii"))
    tokens = [t.lower() for t in orig_tokens]
    if not tokens:
        return None
    if len(tokens) >= 2 and len(tokens[0]) >= 2:
        last_orig = orig_tokens[-1]
        if len(tokens) == 2 and (len(last_orig) == 1 or (len(last_orig) <= 3 and last_orig.isupper() and not orig_tokens[0].isupper())):
            return tokens[0]
        if len(tokens) > 2 and all(len(t) <= 2 for t in tokens[1:]):
            return tokens[0]
    return tokens[-1]


def strip_code_fences(raw_text: str) -> str:
    """Remove surrounding markdown code fences from structured LLM outputs."""
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def can_be_looked_up(doi: str | None) -> bool:
    """One DOI in a wrong form makes OpenAlex leave out other papers of the same question, without saying so."""
    return bool(doi and re.fullmatch(r"10\.\d{4,9}/[^\s|,\"]+", doi))


def surname(name: str) -> str:
    """The last name in 'Haddad, Rami', 'Haddad R', 'De Leo V' and 'Rami A. Haddad'."""
    name = " ".join(name.split())
    if "," in name:
        return name.partition(",")[0].strip()
    first, _, end = name.rpartition(" ")
    initials = end.replace(".", "").replace("-", "")
    return first if first and len(initials) <= 3 and initials.isupper() else end
