"""Shared pytest fixtures, marker assignment, and integration DB probing."""

from __future__ import annotations

import os
import socket
from collections.abc import Iterator

import pytest

from ssm_studio.core.config import Settings, get_settings

_DIR_MARKERS = ("unit", "contract", "integration", "e2e", "eval")
_ENV_PREFIXES = (
    "LLM__",
    "EMBEDDING__",
    "AGENTS__",
    "INGESTION__",
    "KG__",
    "DATABASE__",
    "SUPABASE__",
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Apply test-taxonomy markers automatically from the test file directory."""
    for item in items:
        parts = set(item.path.parts)
        for marker in _DIR_MARKERS:
            if marker in parts:
                item.add_marker(getattr(pytest.mark, marker))


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Strip studio env overrides and reset cached Settings before and after a test."""
    for key in list(os.environ):
        if key.startswith(_ENV_PREFIXES) or key == "LOG_LEVEL":
            monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def test_settings(clean_env: None) -> Settings:
    """Return hermetic default Settings unaffected by local .env files."""
    _ = clean_env
    return Settings(_env_file=None)


@pytest.fixture
def require_postgres() -> str:
    """Return test Postgres DSN if reachable, else skip with an explicit reason."""
    host = os.environ.get("TEST_DB_HOST", "127.0.0.1")
    port = int(os.environ.get("TEST_DB_PORT", "54329"))
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return f"postgresql://postgres:postgres@{host}:{port}/ssm_studio"
    except OSError:
        pytest.skip(f"Integration DB unreachable at {host}:{port} — run 'uv run poe db-up' first")
