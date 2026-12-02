"""Postgres integration tests for telemetry_events persistence and summary analytics."""

from __future__ import annotations

from uuid import uuid4

import asyncpg

from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind
from ssm_studio.core.contracts.documents import DocumentSource, DocumentUpsert
from ssm_studio.core.contracts.telemetry import TelemetryEventRecord
from ssm_studio.graphrag.store.postgres import PostgresGraphStore
from ssm_studio.ingestion.hashing import sha256_text
from tests.integration.test_graph_store_rpcs import _reset_db


async def test_postgres_telemetry_ping_list_docs_and_summary(require_postgres: str) -> None:
    await _reset_db(require_postgres)
    conn = await asyncpg.connect(dsn=require_postgres, statement_cache_size=0)
    try:
        await conn.execute("truncate public.telemetry_events")
    finally:
        await conn.close()

    store = PostgresGraphStore(require_postgres)
    await store.connect()
    try:
        await store.ping()
        await store.upsert_document(
            DocumentUpsert(
                title="HiPPO",
                file_hash=sha256_text("hippo-telemetry-test"),
                source=DocumentSource.LOCAL,
                pipeline_version="v1",
            )
        )
        docs = await store.list_documents()
        assert len(docs) == 1
        assert docs[0].title == "HiPPO"

        run_id = str(uuid4())
        inserted = await store.record_telemetry_events(
            [
                TelemetryEventRecord(
                    run_id=run_id,
                    node="triage",
                    profile=ModelProfileName.LOCAL_FAST,
                    model="qwen2.5:1.5b",
                    provider_kind=ProviderKind.LOCAL,
                    latency_ms=15.0,
                    prompt_tokens=200,
                    completion_tokens=40,
                ),
                TelemetryEventRecord(
                    run_id=run_id,
                    node="synthesizer",
                    profile=ModelProfileName.CLOUD_STRONG,
                    model="gemini-2.5-flash-lite",
                    provider_kind=ProviderKind.CLOUD,
                    latency_ms=180.0,
                    prompt_tokens=500,
                    completion_tokens=90,
                    cached_prompt_tokens=250,
                    raw_tokens=1500,
                    pruned_tokens=450,
                ),
            ]
        )
        assert inserted == 2

        summary = await store.get_telemetry_summary()
        assert summary.total_runs == 1
        assert summary.total_events == 2
        assert summary.local_calls == 1
        assert summary.cloud_calls == 1
        assert summary.total_cached_prompt_tokens == 250
        assert summary.tokens_saved_by_pruner == 1050
        assert summary.estimated_cloud_usd_avoided > 0.0
        assert len(summary.nodes) == 2
    finally:
        await store.close()
