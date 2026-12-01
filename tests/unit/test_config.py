"""Unit tests for typed configuration loading, validation, and secret safety."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from ssm_studio.core.config import EmbeddingSettings, ModelProfileConfig, Settings
from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind


def test_hermetic_defaults(test_settings: Settings) -> None:
    assert test_settings.llm.local_fast.model == "qwen2.5:1.5b-instruct-q4_K_M-8k"
    assert test_settings.llm.local_coder.model == "qwen2.5-coder:3b-instruct-q4_K_M-8k"
    assert test_settings.llm.cloud_strong.model == "gemini-2.5-flash-lite"
    assert test_settings.llm.cloud_strong.kind == ProviderKind.CLOUD
    assert test_settings.llm.profile(ModelProfileName.LOCAL_FAST) == test_settings.llm.local_fast
    assert test_settings.embedding.dimensions == 768
    fp = test_settings.embedding.fingerprint()
    assert fp.model == "nomic-embed-text"
    assert fp.dimensions == 768


def test_env_example_loads_cleanly(clean_env: None) -> None:
    _ = clean_env
    repo_root = Path(__file__).resolve().parents[2]
    env_example = repo_root / ".env.example"
    assert env_example.exists()
    settings = Settings(_env_file=env_example)
    assert settings.llm.local_fast.context_window == 8192
    assert settings.llm.local_coder.max_output_tokens == 2048
    assert settings.llm.cloud_strong.base_url == (
        "https://generativelanguage.googleapis.com/v1beta/openai/"
    )
    assert settings.embedding.query_prefix == "search_query: "
    assert settings.embedding.document_prefix == "search_document: "
    assert settings.agents.max_verify_retries == 2
    assert settings.ingestion.parser == "docling"
    assert settings.ingestion.device == "cpu"
    assert "54329" in settings.database.url.get_secret_value()


def test_secret_str_redacted(test_settings: Settings) -> None:
    secret_cfg = ModelProfileConfig(
        base_url="https://example.com/v1",
        model="test-model",
        api_key=SecretStr("super-secret-token-123"),
        kind=ProviderKind.CLOUD,
    )
    assert "super-secret-token-123" not in repr(secret_cfg)
    assert "super-secret-token-123" not in str(secret_cfg)
    assert "postgres:postgres" not in str(test_settings.database.url)


def test_output_tokens_must_be_smaller_than_context_window() -> None:
    with pytest.raises(ValidationError, match="max_output_tokens"):
        ModelProfileConfig(
            base_url="http://localhost:11434/v1",
            model="bad-model",
            context_window=4096,
            max_output_tokens=4096,
        )


def test_embedding_dimensions_capped_at_2000() -> None:
    with pytest.raises(ValidationError):
        EmbeddingSettings(dimensions=2001)


def test_vllm_env_swap_requires_zero_code_changes(
    clean_env: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ = clean_env
    monkeypatch.setenv("LLM__LOCAL_CODER__BASE_URL", "http://gpu-box:8000/v1")
    monkeypatch.setenv("LLM__LOCAL_CODER__MODEL", "Qwen/Qwen2.5-Coder-7B-Instruct-AWQ")
    settings = Settings(_env_file=None)
    coder = settings.llm.profile(ModelProfileName.LOCAL_CODER)
    assert coder.base_url == "http://gpu-box:8000/v1"
    assert coder.model == "Qwen/Qwen2.5-Coder-7B-Instruct-AWQ"
