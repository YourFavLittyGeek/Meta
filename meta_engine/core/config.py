"""Application settings and API connector gating logic."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_ON_CONNECTORS = ("pubmed", "openalex", "europepmc", "clinicaltrials")
GATED_CONNECTORS = ("scopus", "wos", "embase")
EXTRA_CONNECTORS = ("semantic", "arxiv", "crossref_search", "datacite")  # free, and off until they are turned on
ALL_CONNECTORS = DEFAULT_ON_CONNECTORS + GATED_CONNECTORS + EXTRA_CONNECTORS


class ConnectorDisabledError(RuntimeError):
    """Raised when a gated or disabled API connector is invoked without authorization."""


class CloudLLMConsentError(PermissionError):
    """Raised when a cloud LLM is invoked without explicit user authorization."""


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
    allow_cloud_llm: bool = Field(default=False)
    llm_timeout_seconds: float = Field(default=60.0, ge=1.0)
    llm_max_retries: int = Field(default=2, ge=0, le=10)
    llm_retry_backoff_seconds: float = Field(default=1.0, ge=0.0)
    gemini_api_key: str | None = Field(default=None)
    gemini_screening_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_extraction_model: str = Field(default="gemini-4-hydrogen")

    # --- Offline LLM Alternative (Ollama) ---
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_screening_model: str = Field(default="llama3.1")
    ollama_extraction_model: str = Field(default="llama3.1")

    # --- Network ---
    # Only for networks whose proxy the computer does not know itself, for example http://proxy.example.org:8080
    proxy_url: str | None = Field(default=None)

    # --- Default-ON API Connectors ---
    # Advanced methods, off until somebody turns them on in Settings
    method_small_study_enabled: bool = Field(default=False)
    method_influence_enabled: bool = Field(default=False)
    method_cumulative_enabled: bool = Field(default=False)
    method_regression_enabled: bool = Field(default=False)
    method_rates_enabled: bool = Field(default=False)
    method_accuracy_enabled: bool = Field(default=False)
    method_correlation_enabled: bool = Field(default=False)
    method_plots_enabled: bool = Field(default=False)
    method_designs_enabled: bool = Field(default=False)
    method_network_enabled: bool = Field(default=False)
    method_several_enabled: bool = Field(default=False)
    method_dose_enabled: bool = Field(default=False)
    forest_style: Literal["dalil", "cochrane", "jama"] = Field(default="cochrane")  # Cochrane reviews, JAMA or Murph

    @field_validator("forest_style", mode="before")
    @classmethod
    def _old_style(cls, value: object) -> object:
        """Settings saved before Dec 30, 2026 call the Cochrane look by its old name."""
        return "cochrane" if value == "revman" else value

    pubmed_enabled: bool = Field(default=True)
    pubmed_api_key: str | None = Field(default=None)
    pubmed_tool: str = Field(default="meta_engine")
    pubmed_email: str = Field(default="user@example.com")

    openalex_enabled: bool = Field(default=True)
    openalex_api_key: str | None = Field(default=None)
    openalex_email: str | None = Field(default=None)

    europepmc_enabled: bool = Field(default=True)  # needs no key
    clinicaltrials_enabled: bool = Field(default=True)  # needs no key

    semantic_enabled: bool = Field(default=False)  # its key is the one for full texts
    arxiv_enabled: bool = Field(default=False)
    crossref_search_enabled: bool = Field(default=False)
    datacite_enabled: bool = Field(default=False)

    # --- Full text, beside PubMed Central and OpenAlex ---
    unpaywall_enabled: bool = Field(default=True)  # works once there is an email, which the service asks for
    unpaywall_email: str | None = Field(default=None)
    semanticscholar_enabled: bool = Field(default=True)
    semanticscholar_api_key: str | None = Field(default=None)
    core_enabled: bool = Field(default=True)  # works once there is a free key
    core_api_key: str | None = Field(default=None)
    crossref_enabled: bool = Field(default=True)
    preprints_enabled: bool = Field(default=True)
    elsevier_enabled: bool = Field(default=True)  # both work once there is a key
    elsevier_api_key: str | None = Field(default=None)
    wiley_enabled: bool = Field(default=True)
    wiley_api_key: str | None = Field(default=None)
    fulltext_auto: bool = Field(default=True)  # look for free PDFs without being asked, once screening is done
    screen_twice: bool = Field(default=True)  # read what the AI would exclude a second time
    search_monthly: bool = Field(default=True)  # when Murph opens, look once a month for new papers with the saved searches
    library_link: str | None = Field(default=None)  # the user's university, with {doi} in it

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
        - PubMed, OpenAlex, Europe PMC and ClinicalTrials.gov are ON by default (controlled by *_enabled).
        - Scopus, WoS, and Embase are gated: BOTH *_enabled=True AND a
          non-empty *_api_key must be set.
        """
        key = name.strip().lower()
        if key == "pubmed":
            return bool(self.pubmed_enabled)
        if key == "openalex":
            return bool(self.openalex_enabled)
        if key == "europepmc":
            return bool(self.europepmc_enabled)
        if key == "clinicaltrials":
            return bool(self.clinicaltrials_enabled)
        if key in EXTRA_CONNECTORS:
            return bool(getattr(self, f"{key}_enabled"))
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
    def llm_stays_local(self) -> bool:
        """True only when the model runs on this computer. Ollama can also be set to a remote address."""
        from urllib.parse import urlparse

        host = (urlparse(self.ollama_base_url).hostname or "").strip().lower()
        return self.llm_provider == "ollama" and host in ("localhost", "127.0.0.1", "::1")

    @property
    def llm_ready(self) -> bool:
        return self.llm_provider == "ollama" or _has_non_empty_key(self.gemini_api_key)

    def require_cloud_llm_consent(
        self,
        provider: str | None = None,
        *,
        consent_granted: bool = False,
    ) -> None:
        """Enforce explicit user authorization before transmitting study text to an external LLM."""
        from urllib.parse import urlparse

        active_provider = (provider or self.llm_provider).strip().lower()
        if active_provider == "ollama":
            host = (urlparse(self.ollama_base_url).hostname or "").strip().lower()
            if host in ("localhost", "127.0.0.1", "::1"):
                return
        if consent_granted or self.allow_cloud_llm:
            return
        raise CloudLLMConsentError(
            f"External LLM provider '{active_provider}' requires explicit user authorization before "
            "sending research abstracts or study text outside this local machine. "
            "Pass explicit consent (UI checkbox / consent flag), set ALLOW_CLOUD_LLM=true, "
            "or switch to a local loopback Ollama endpoint (LLM_PROVIDER=ollama)."
        )

    @property
    def pubmed_rate_limit_rps(self) -> float:
        """NCBI E-utilities rate limit: 10 req/s with free key, 3 req/s keyless."""
        return 10.0 if _has_non_empty_key(self.pubmed_api_key) else 3.0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached default Settings loaded from environment / .env."""
    return Settings()
