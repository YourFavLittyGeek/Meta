"""Structured JSON logging and recursive secret redaction for META.

Ensures API keys, bearer tokens, passwords, and authorization headers are redacted
BEFORE truncation across both flat strings and nested dict/list/exception structures.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from meta_engine.core.models import utc_now_iso

_SECRET_KEY_NAMES = {
    "api_key",
    "apikey",
    "x-api-key",
    "x-apikey",
    "x-els-apikey",
    "authorization",
    "proxy-authorization",
    "password",
    "passwd",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "gemini_api_key",
    "pubmed_api_key",
    "openalex_api_key",
    "scopus_api_key",
    "wos_api_key",
    "embase_api_key",
}

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-+/=]{6,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(basic\s+)[A-Za-z0-9._\-+/=]{6,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)((?:api[_-]?key|x-els-apikey|x-apikey|token|password|passwd|secret)\s*[:=]\s*[\"']?)([^\s\"'&,;}{]+)"), r"\1[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\bsk-[0-9A-Za-z_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
]


def redact_secrets(
    text: str,
    *,
    extra_secrets: list[str] | None = None,
    max_length: int | None = None,
) -> str:
    """Redact known secret patterns and explicit secret literals BEFORE truncating."""
    cleaned = str(text)
    if extra_secrets:
        for secret in extra_secrets:
            if secret and secret.strip():
                cleaned = cleaned.replace(secret.strip(), "[REDACTED]")
    for pattern, repl in _SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    if max_length is not None and len(cleaned) > max_length:
        return cleaned[:max_length] + "...[truncated]"
    return cleaned


def redact_payload(value: Any, *, extra_secrets: list[str] | None = None) -> Any:
    """Recursively redact secrets inside nested dicts, lists, tuples, and strings."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key_low = str(k).strip().lower()
            if key_low in _SECRET_KEY_NAMES:
                out[str(k)] = "[REDACTED]"
            else:
                out[str(k)] = redact_payload(v, extra_secrets=extra_secrets)
        return out
    if isinstance(value, list):
        return [redact_payload(item, extra_secrets=extra_secrets) for item in value]
    if isinstance(value, tuple):
        return [redact_payload(item, extra_secrets=extra_secrets) for item in value]
    if isinstance(value, str):
        return redact_secrets(value, extra_secrets=extra_secrets)
    if isinstance(value, BaseException):
        return redact_secrets(f"{type(value).__name__}: {value}", extra_secrets=extra_secrets)
    return value


class StructuredJSONFormatter(logging.Formatter):
    """Emit structured, secret-redacted JSON log lines with correlation context."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": utc_now_iso(),
            "severity": record.levelname,
            "component": getattr(record, "component", record.name),
            "operation": getattr(record, "operation", ""),
            "correlation_id": getattr(record, "correlation_id", ""),
            "message": redact_secrets(record.getMessage()),
        }
        extra_ctx = getattr(record, "context", None)
        if isinstance(extra_ctx, dict):
            payload["context"] = redact_payload(extra_ctx)
        if record.exc_info and record.exc_info[1] is not None:
            payload["error"] = redact_payload(record.exc_info[1])
        return json.dumps(payload, ensure_ascii=False, default=str)


def get_structured_logger(name: str = "meta_engine", *, level: int = logging.INFO) -> logging.Logger:
    """Return a logger configured with `StructuredJSONFormatter` (idempotent)."""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    if not any(isinstance(h.formatter, StructuredJSONFormatter) for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredJSONFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    return logger
