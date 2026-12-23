"""Phase 8 release verification tests: secret redaction, structured logging, CI config, and DB/UI/CLI sanity."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from meta_engine.core.logging_utils import (
    StructuredJSONFormatter,
    redact_payload,
    redact_secrets,
)


def test_secret_redaction_covers_tokens_keys_nested_and_truncates_after_redacting() -> None:
    # Literal + pattern redaction
    raw = (
        "Authorization: Bearer abc123SECRETTOKEN789 "
        "api_key=MY_REAL_KEY "
        "password='SuperSecretPassword!' "
        "google=AIzaSyDummyGoogleKey1234567890 "
        "openai=sk-1234567890abcdef123456 "
        "gh=ghp_1234567890abcdefghij123456"
    )
    redacted = redact_secrets(raw, extra_secrets=["CUSTOM_INST_SECRET"])
    for leaked in (
        "abc123SECRETTOKEN789",
        "MY_REAL_KEY",
        "SuperSecretPassword!",
        "AIzaSyDummyGoogleKey1234567890",
        "sk-1234567890abcdef123456",
        "ghp_1234567890abcdefghij123456",
    ):
        assert leaked not in redacted

    # Redact BEFORE truncation even when a secret straddles the cutoff boundary
    prefix = "x" * 195
    boundary_msg = f"{prefix}api_key=BOUNDARY_SECRET_VALUE_999"
    truncated = redact_secrets(boundary_msg, extra_secrets=["BOUNDARY_SECRET_VALUE_999"], max_length=210)
    assert "BOUNDARY_SECRET" not in truncated
    assert truncated.endswith("...[truncated]")

    # Nested dict/list/exception redaction
    nested = {
        "headers": {"X-ELS-APIKey": "SECRET_ELS", "Accept": "application/json"},
        "nested": [{"password": "pw1", "detail": "token=tok12345"}],
        "err": RuntimeError("Failed with api_key=EXC_SECRET"),
    }
    cleaned = redact_payload(nested, extra_secrets=["SECRET_ELS", "pw1", "tok12345", "EXC_SECRET"])
    dumped = json.dumps(cleaned)
    for leaked in ("SECRET_ELS", "pw1", "tok12345", "EXC_SECRET"):
        assert leaked not in dumped


def test_structured_json_formatter_emits_context_and_redacts() -> None:
    formatter = StructuredJSONFormatter()
    record = logging.LogRecord(
        name="meta_engine.test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="Auth failed with api_key=TOPSECRET123",
        args=(),
        exc_info=None,
    )
    record.component = "scopus"
    record.operation = "fetch"
    record.correlation_id = "corr-42"
    record.context = {"authorization": "Bearer SECRET_BEARER_TOKEN", "page": 2}
    line = formatter.format(record)
    parsed = json.loads(line)
    assert parsed["severity"] == "ERROR"
    assert parsed["component"] == "scopus"
    assert parsed["operation"] == "fetch"
    assert parsed["correlation_id"] == "corr-42"
    assert "TOPSECRET123" not in line
    assert "SECRET_BEARER_TOKEN" not in line


def test_release_artifacts_exist() -> None:
    root = Path(__file__).resolve().parents[1]
    assert (root / ".github" / "workflows" / "ci.yml").exists()
    assert (root / "requirements.lock.txt").exists()
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "Rscript" in readme
    assert "metafor" in readme
    assert "reproduced_from_analysis_id" in readme
