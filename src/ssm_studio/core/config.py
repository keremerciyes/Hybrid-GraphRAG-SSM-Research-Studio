"""Typed application settings loaded from environment variables and .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from platformdirs import user_cache_path
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ssm_studio.core.contracts.common import (
    MAX_EMBEDDING_DIMENSIONS,
    EmbeddingFingerprint,
    ModelProfileName,
    ProviderKind,
)
from ssm_studio.core.contracts.llm import ProviderCapabilities


class ModelProfileConfig(BaseModel):
    """Connection and budget configuration for a single named LLM profile."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    base_url: str = Field(min_length=1)
    model: str = Field(min_length=1)
    api_key: SecretStr = Field(default=SecretStr("ollama"))
    kind: ProviderKind = ProviderKind.LOCAL
    context_window: int = Field(default=8192, gt=0)
    max_output_tokens: int = Field(default=1024, gt=0)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    timeout_s: float = Field(default=60.0, gt=0.0)
    max_concurrency: int = Field(default=2, gt=0)
    supports_json_schema: bool = True
    supports_usage_cached_tokens: bool = True
    cache_prompt: bool = False

    def capabilities(self) -> ProviderCapabilities:
        """Build ProviderCapabilities derived from this profile configuration."""
        return ProviderCapabilities(
            json_schema=self.supports_json_schema,
            prompt_cache_control=False,
            usage_cached_tokens=self.supports_usage_cached_tokens,
            streaming=True,
        )

    @model_validator(mode="after")
    def _validate_token_budget(self) -> Self:
        if self.max_output_tokens >= self.context_window:
            msg = (
                f"max_output_tokens ({self.max_output_tokens}) must be less than "
                f"context_window ({self.context_window})"
            )
            raise ValueError(msg)
        return self


def _default_local_fast() -> ModelProfileConfig:
    return ModelProfileConfig(
        base_url="http://localhost:11434/v1",
        model="qwen2.5:1.5b-instruct-q4_K_M-8k",
        api_key=SecretStr("ollama"),
        kind=ProviderKind.LOCAL,
        context_window=8192,
        max_output_tokens=1024,
    )


def _default_local_coder() -> ModelProfileConfig:
    return ModelProfileConfig(
        base_url="http://localhost:11434/v1",
        model="qwen2.5-coder:3b-instruct-q4_K_M-8k",
        api_key=SecretStr("ollama"),
        kind=ProviderKind.LOCAL,
        context_window=8192,
        max_output_tokens=2048,
    )


def _default_cloud_strong() -> ModelProfileConfig:
    return ModelProfileConfig(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-2.5-flash-lite",
        api_key=SecretStr(""),
        kind=ProviderKind.CLOUD,
        context_window=131072,
        max_output_tokens=8192,
    )


class LLMSettings(BaseModel):
    """Model profiles keyed by logical role."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    local_fast: ModelProfileConfig = Field(default_factory=_default_local_fast)
    local_coder: ModelProfileConfig = Field(default_factory=_default_local_coder)
    cloud_strong: ModelProfileConfig = Field(default_factory=_default_cloud_strong)

    def profile(self, name: ModelProfileName) -> ModelProfileConfig:
        """Resolve a named profile to its runtime configuration."""
        mapping: dict[ModelProfileName, ModelProfileConfig] = {
            ModelProfileName.LOCAL_FAST: self.local_fast,
            ModelProfileName.LOCAL_CODER: self.local_coder,
            ModelProfileName.CLOUD_STRONG: self.cloud_strong,
        }
        return mapping[name]


class EmbeddingSettings(BaseModel):
    """Canonical embedding model settings."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: str = "ollama"
    base_url: str = "http://localhost:11434/v1"
    model: str = "nomic-embed-text"
    api_key: SecretStr = Field(default=SecretStr("ollama"))
    dimensions: int = Field(default=768, gt=0, le=MAX_EMBEDDING_DIMENSIONS)
    query_prefix: str = "search_query: "
    document_prefix: str = "search_document: "
    normalized: bool = True
    batch_size: int = Field(default=32, gt=0)

    def fingerprint(self) -> EmbeddingFingerprint:
        """Return the immutable canonical embedding space fingerprint."""
        return EmbeddingFingerprint(
            provider=self.provider,
            model=self.model,
            dimensions=self.dimensions,
            normalized=self.normalized,
        )


class AgentsSettings(BaseModel):
    """Routing and verification policy for multi-agent execution."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    coder_profile: ModelProfileName = ModelProfileName.LOCAL_CODER
    synthesis_profile: ModelProfileName = ModelProfileName.CLOUD_STRONG
    qa_prefer_local: bool = False
    max_verify_retries: int = Field(default=2, ge=0, le=5)
    allow_code_smoke_test: bool = False


class IngestionSettings(BaseModel):
    """PDF parsing and paper directory configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parser: Literal["docling", "pymupdf4llm"] = "docling"
    device: Literal["cpu", "cuda"] = "cpu"
    do_formula_enrichment: bool = True
    papers_dir: Path = Field(default=Path("papers"))


class KGSettings(BaseModel):
    """Offline knowledge-graph extraction and entity resolution settings."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    extraction_profile: ModelProfileName = ModelProfileName.CLOUD_STRONG
    max_usd_per_paper: float = Field(default=0.50, ge=0.0)
    max_tokens_per_run: int = Field(default=500_000, gt=0)
    entity_merge_threshold: float = Field(default=0.92, gt=0.0, le=1.0)


class DatabaseSettings(BaseModel):
    """PostgreSQL / pgvector connection configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url: SecretStr = Field(
        default=SecretStr("postgresql://postgres:postgres@localhost:54329/ssm_studio")
    )
    use_pooler: bool = False
    statement_timeout_ms: int = Field(default=15_000, gt=0)


class SupabaseSettings(BaseModel):
    """Optional Supabase project settings for Storage paper sync."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str = ""
    service_role_key: SecretStr = Field(default=SecretStr(""))
    storage_bucket: str = "papers"


class Settings(BaseSettings):
    """Top-level application configuration loaded from environment and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    llm: LLMSettings = Field(default_factory=LLMSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    agents: AgentsSettings = Field(default_factory=AgentsSettings)
    ingestion: IngestionSettings = Field(default_factory=IngestionSettings)
    kg: KGSettings = Field(default_factory=KGSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    supabase: SupabaseSettings = Field(default_factory=SupabaseSettings)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


def cache_dir() -> Path:
    """Return platform-appropriate cache directory outside OneDrive."""
    return Path(user_cache_path("ssm-studio"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance loaded from .env and process environment."""
    return Settings()
