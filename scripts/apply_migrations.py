"""Apply ordered SQL migrations from supabase/migrations/ using asyncpg."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

import asyncpg

from ssm_studio.core.config import get_settings

_TEST_ROLE_BOOTSTRAP_SQL = """
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'anon') then
        create role anon nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'authenticated') then
        create role authenticated nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'service_role') then
        create role service_role nologin bypassrls;
    end if;
end
$$;
"""


def default_migrations_dir() -> Path:
    """Return repository supabase/migrations directory."""
    return Path(__file__).resolve().parents[1] / "supabase" / "migrations"


async def apply_migrations(
    dsn: str,
    *,
    migrations_dir: Path | None = None,
    bootstrap_test_roles: bool = False,
) -> list[str]:
    """Apply sorted *.sql migrations idempotently and return applied filenames."""
    resolved_dir = migrations_dir or default_migrations_dir()
    files = sorted(resolved_dir.glob("*.sql"))
    conn = await asyncpg.connect(dsn=dsn, statement_cache_size=0)
    applied: list[str] = []
    try:
        if bootstrap_test_roles:
            await conn.execute(_TEST_ROLE_BOOTSTRAP_SQL)
        for sql_file in files:
            sql_text = sql_file.read_text(encoding="utf-8")
            if not sql_text.strip():
                continue
            await conn.execute(sql_text)
            applied.append(sql_file.name)
    finally:
        await conn.close()
    return applied


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for applying SQL migrations."""
    parser = argparse.ArgumentParser(description="Apply SSM Studio SQL migrations")
    parser.add_argument(
        "--dsn",
        default=None,
        help="PostgreSQL DSN (defaults to DATABASE__URL from Settings)",
    )
    parser.add_argument(
        "--bootstrap-test-roles",
        action="store_true",
        help="Create anon/authenticated/service_role stub roles before applying migrations",
    )
    args = parser.parse_args(argv)
    dsn = args.dsn or get_settings().database.url.get_secret_value()
    applied = asyncio.run(
        apply_migrations(dsn, bootstrap_test_roles=bool(args.bootstrap_test_roles))
    )
    for name in applied:
        print(f"applied: {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
