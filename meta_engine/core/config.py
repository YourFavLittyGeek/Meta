"""Application settings and API connector gating logic."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_ON_CONNECTORS = ("pubmed", "openalex")
GATED_CONNECTORS = ("scopus", "wos", "embase")
ALL_CONNECTORS = DEFAULT_ON_CONNECTORS + GATED_CONNECTORS


class ConnectorDisabledError(RuntimeError):
    """Raised when a gated or disabled API connector is invoked without authorization."""


def _has_non_empty_key(value: str | None) -> bool:
    return bool(value and value.strip())


class Settings(BaseSettings):
    """Environment-backed runtime settings for meta_engine."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Storage ---
    db_path: Path = Field(default=Path("data/meta_engine.db"))

    # --- LLM Configuration (100% Free Default: Gemini API Free Tier) ---
    llm_provider: Literal["gemini", "ollama"] = Field(default="gemini")
    gemini_api_key: str | None = Field(default=None)
    gemini_screening_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_extraction_model: str = Field(default="gemini-4-hydrogen")

    # --- Offline LLM Alternative (Ollama) ---
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_screening_model: str = Field(default="llama3.1")
    ollama_extraction_model: str = Field(default="llama3.1")

    # --- Default-ON API Connectors ---
    pubmed_enabled: bool = Field(default=True)
    pubmed_api_key: str | None = Field(default=None)
    pubmed_tool: str = Field(default="meta_engine")
    pubmed_email: str = Field(default="user@example.com")

    openalex_enabled: bool = Field(default=True)
    openalex_api_key: str | None = Field(default=None)
    openalex_email: str | None = Field(default=None)

    # --- Gated Institutional API Connectors (OFF by default) ---
    # Both *_enabled=True AND a non-empty *_api_key are required at runtime.
    scopus_enabled: bool = Field(default=False)
    scopus_api_key: str | None = Field(default=None)

    wos_enabled: bool = Field(default=False)
    wos_api_key: str | None = Field(default=None)

    embase_enabled: bool = Field(default=False)
    embase_api_key: str | None = Field(default=None)

    def is_connector_active(self, name: str) -> bool:
        """Return True if the named API connector is allowed to run.

        Policy:
        - PubMed and OpenAlex are ON by default (controlled by *_enabled).
        - Scopus, WoS, and Embase are gated: BOTH *_enabled=True AND a
          non-empty *_api_key must be set.
        """
        key = name.strip().lower()
        if key == "pubmed":
            return bool(self.pubmed_enabled)
        if key == "openalex":
            return bool(self.openalex_enabled)
        if key == "scopus":
            return bool(self.scopus_enabled and _has_non_empty_key(self.scopus_api_key))
        if key == "wos":
            return bool(self.wos_enabled and _has_non_empty_key(self.wos_api_key))
        if key == "embase":
            return bool(self.embase_enabled and _has_non_empty_key(self.embase_api_key))
        raise ValueError(f"Unknown connector '{name}'. Expected one of {ALL_CONNECTORS}.")

    def active_api_connectors(self) -> dict[str, bool]:
        """Return a mapping of every supported database to its API active status."""
        return {name: self.is_connector_active(name) for name in ALL_CONNECTORS}

    def require_connector(self, name: str) -> None:
        """Raise ConnectorDisabledError if the connector is not active at runtime."""
        key = name.strip().lower()
        if self.is_connector_active(key):
            return

        if key in GATED_CONNECTORS:
            enabled = getattr(self, f"{key}_enabled")
            has_key = _has_non_empty_key(getattr(self, f"{key}_api_key"))
            reasons = []
            if not enabled:
                reasons.append(f"{key.upper()}_ENABLED=true is not set")
            if not has_key:
                reasons.append(f"{key.upper()}_API_KEY is missing or empty")
            detail = " and ".join(reasons)
            raise ConnectorDisabledError(
                f"Automated API connector '{key}' is locked ({detail}). "
                f"Use Boolean query generation + .ris/.nbib/.csv/.xlsx file import instead."
            )

        raise ConnectorDisabledError(
            f"Automated API connector '{key}' is disabled ({key.upper()}_ENABLED=false)."
        )

    @property
    def pubmed_rate_limit_rps(self) -> float:
        """NCBI E-utilities rate limit: 10 req/s with free key, 3 req/s keyless."""
        return 10.0 if _has_non_empty_key(self.pubmed_api_key) else 3.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached default Settings loaded from environment / .env."""
    return Settings()
