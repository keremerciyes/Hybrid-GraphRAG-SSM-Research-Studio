"""Integration connectivity check proving auto-skip or live DB reachability."""

from __future__ import annotations


def test_postgres_test_container_reachable(require_postgres: str) -> None:
    assert require_postgres.startswith("postgresql://")
