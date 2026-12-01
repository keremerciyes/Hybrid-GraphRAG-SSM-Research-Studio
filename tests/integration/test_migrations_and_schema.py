"""Integration tests verifying SQL migration idempotency, enum sync, RLS, and fingerprints."""

from __future__ import annotations

import asyncpg
import pytest
from scripts.apply_migrations import apply_migrations

from ssm_studio.core.contracts.common import EmbeddingFingerprint
from ssm_studio.core.contracts.kg import KGEntityType, KGRelationType
from ssm_studio.core.errors import EmbeddingFingerprintMismatchError
from ssm_studio.graphrag.store.postgres import PostgresGraphStore


async def test_migrations_idempotent_enums_rls_and_fingerprint(require_postgres: str) -> None:
    first = await apply_migrations(require_postgres, bootstrap_test_roles=True)
    second = await apply_migrations(require_postgres, bootstrap_test_roles=True)
    assert len(first) >= 6
    assert first == second

    conn = await asyncpg.connect(dsn=require_postgres, statement_cache_size=0)
    try:
        # 1. Verify Postgres enums match Python StrEnums verbatim
        entity_labels = [
            str(r["enumlabel"])
            for r in await conn.fetch(
                """
                select e.enumlabel
                from pg_enum e
                join pg_type t on t.oid = e.enumtypid
                where t.typname = 'kg_entity_type'
                order by e.enumsortorder
                """
            )
        ]
        rel_labels = [
            str(r["enumlabel"])
            for r in await conn.fetch(
                """
                select e.enumlabel
                from pg_enum e
                join pg_type t on t.oid = e.enumtypid
                where t.typname = 'kg_relation_type'
                order by e.enumsortorder
                """
            )
        ]
        assert entity_labels == [e.value for e in KGEntityType]
        assert rel_labels == [r.value for r in KGRelationType]

        # 2. Verify RLS is enabled on every public table
        rls_rows = await conn.fetch(
            """
            select relname, relrowsecurity
            from pg_class c
            join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relkind = 'r'
            """
        )
        rls_map = {str(r["relname"]): bool(r["relrowsecurity"]) for r in rls_rows}
        for tbl in (
            "embedding_spaces",
            "documents",
            "ingestion_runs",
            "chunks",
            "telemetry_events",
            "kg_entities",
            "kg_edges",
            "kg_entity_mentions",
        ):
            assert rls_map[tbl] is True

        # 3. Verify authenticated role is read-only and service_role can write
        async with conn.transaction():
            await conn.execute("set local role authenticated")
            _ = await conn.fetch("select id from public.documents limit 1")
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.execute(
                    """
                    insert into public.documents (title, file_hash, source, pipeline_version)
                    values ('x', repeat('a', 64), 'local', 'v1')
                    """
                )

        # Clean fingerprint table before testing mismatch
        await conn.execute("truncate public.embedding_spaces restart identity cascade")
    finally:
        await conn.close()

    store = PostgresGraphStore(require_postgres)
    await store.connect()
    try:
        fp1 = EmbeddingFingerprint(provider="ollama", model="nomic-embed-text", dimensions=768)
        fp2 = EmbeddingFingerprint(
            provider="openai", model="text-embedding-3-small", dimensions=768
        )
        await store.ensure_embedding_space(fp1)
        await store.ensure_embedding_space(fp1)
        with pytest.raises(EmbeddingFingerprintMismatchError):
            await store.ensure_embedding_space(fp2)
    finally:
        await store.close()
