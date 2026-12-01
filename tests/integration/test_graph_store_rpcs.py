"""Integration tests for hybrid RRF search, bounded graph RPCs, EXPLAIN, and timeouts."""

from __future__ import annotations

from uuid import UUID

import asyncpg
import pytest
from scripts.apply_migrations import apply_migrations

from ssm_studio.core.contracts.common import EmbeddingFingerprint
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkType,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
    StoredChunk,
)
from ssm_studio.core.contracts.kg import (
    KGEdgeInsert,
    KGEntityDraft,
    KGEntityRecord,
    KGEntityType,
    KGEntityUpsert,
    KGRelationType,
)
from ssm_studio.core.contracts.retrieval import (
    EntitySearchParams,
    GraphNeighborhoodParams,
    HybridSearchParams,
)
from ssm_studio.graphrag.store.postgres import PostgresGraphStore
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from tests.fakes.embedder import HashEmbedder


async def _reset_db(dsn: str) -> None:
    await apply_migrations(dsn, bootstrap_test_roles=True)
    conn = await asyncpg.connect(dsn=dsn, statement_cache_size=0)
    try:
        await conn.execute(
            """
            truncate public.kg_entity_mentions, public.kg_edges, public.kg_entities,
                     public.chunks, public.ingestion_runs, public.documents,
                     public.embedding_spaces restart identity cascade
            """
        )
    finally:
        await conn.close()


async def _seed_ssm_graph(
    store: PostgresGraphStore,
    embedder: HashEmbedder,
) -> tuple[str, str, StoredChunk, StoredChunk, dict[str, KGEntityRecord]]:
    await store.ensure_embedding_space(
        EmbeddingFingerprint(provider="fake", model="hash-embed-v1", dimensions=768)
    )
    doc_s4, _ = await store.upsert_document(
        DocumentUpsert(
            title="S4 Paper",
            file_hash=sha256_text("s4-pdf"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    doc_mamba2, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("mamba2-pdf"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )

    text_s4 = "S4 introduces DPLR parameterization using HiPPO-LegS matrices."
    text_mamba2 = "Mamba-2 proposes State Space Duality (SSD) extending selective SSMs."
    vecs = await embedder.embed_documents([text_s4, text_mamba2])

    c_s4 = (
        await store.upsert_chunks(
            doc_s4.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=text_s4,
                        content_hash=sha256_text(text_s4),
                        page_number=2,
                        section_title="2. S4",
                        chunk_type=ChunkType.TEXT,
                        token_count=12,
                    ),
                    embedding=tuple(vecs[0]),
                    embedding_model="hash-embed-v1",
                )
            ],
        )
    )[0]
    c_mamba2 = (
        await store.upsert_chunks(
            doc_mamba2.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=text_mamba2,
                        content_hash=sha256_text(text_mamba2),
                        page_number=3,
                        section_title="3. SSD",
                        chunk_type=ChunkType.TEXT,
                        token_count=12,
                    ),
                    embedding=tuple(vecs[1]),
                    embedding_model="hash-embed-v1",
                )
            ],
        )
    )[0]

    e_m2 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(
                name="Mamba-2",
                entity_type=KGEntityType.ARCHITECTURE,
                aliases=("SSD",),
            ),
            normalized_name=normalize_entity_name("Mamba-2"),
            embedding=tuple(vecs[1]),
            embedding_model="hash-embed-v1",
        )
    )
    e_m1 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="Mamba", entity_type=KGEntityType.ARCHITECTURE),
            normalized_name=normalize_entity_name("Mamba"),
        )
    )
    e_s4 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="S4", entity_type=KGEntityType.ARCHITECTURE),
            normalized_name=normalize_entity_name("S4"),
            embedding=tuple(vecs[0]),
            embedding_model="hash-embed-v1",
        )
    )
    e_hippo = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="HiPPO-LegS", entity_type=KGEntityType.EQUATION),
            normalized_name=normalize_entity_name("HiPPO-LegS"),
        )
    )

    await store.record_entity_mention(entity_id=e_m2.id, chunk_id=c_mamba2.id)
    await store.record_entity_mention(entity_id=e_s4.id, chunk_id=c_s4.id)

    edges = (
        (e_m2.id, e_m1.id, KGRelationType.EXTENDS, 0.95, c_mamba2.id, text_mamba2),
        (e_m1.id, e_s4.id, KGRelationType.EXTENDS, 0.90, c_mamba2.id, text_mamba2),
        (e_s4.id, e_hippo.id, KGRelationType.USES_EQUATION, 0.92, c_s4.id, text_s4),
        (e_m1.id, e_m2.id, KGRelationType.COMPARED_TO, 0.40, c_mamba2.id, text_mamba2),
    )
    for src, tgt, rel, wt, cid, quote in edges:
        await store.upsert_edge(
            KGEdgeInsert(
                source_entity_id=src,
                target_entity_id=tgt,
                relation_type=rel,
                weight=wt,
                source_chunk_id=cid,
                evidence_quote=quote,
                extractor_model="test",
            )
        )
    entities = {"mamba2": e_m2, "mamba": e_m1, "s4": e_s4, "hippo": e_hippo}
    return doc_s4.id, doc_mamba2.id, c_s4, c_mamba2, entities


async def test_hybrid_search_chunks_and_filters(require_postgres: str) -> None:
    await _reset_db(require_postgres)
    store = PostgresGraphStore(require_postgres)
    embedder = HashEmbedder(dimensions=768)
    await store.connect()
    try:
        doc_s4_id, _, _, _, _ = await _seed_ssm_graph(store, embedder)
        q_vec = await embedder.embed_query("State Space Duality SSD")

        hybrid_hits = await store.hybrid_search_chunks(
            HybridSearchParams(
                query_embedding=tuple(q_vec),
                query_text="State Space Duality",
                match_count=5,
            )
        )
        assert hybrid_hits
        assert hybrid_hits[0].doc_title == "Mamba-2 Paper"

        fts_only = await store.hybrid_search_chunks(
            HybridSearchParams(query_embedding=None, query_text="HiPPO DPLR", match_count=5)
        )
        assert len(fts_only) == 1
        assert fts_only[0].doc_id == doc_s4_id

        filtered = await store.hybrid_search_chunks(
            HybridSearchParams(
                query_embedding=tuple(q_vec),
                query_text="State Space",
                filter_doc_ids=(doc_s4_id,),
            )
        )
        assert all(hit.doc_id == doc_s4_id for hit in filtered)
    finally:
        await store.close()


async def test_graph_neighborhood_bounds_explain_and_timeout(require_postgres: str) -> None:
    await _reset_db(require_postgres)
    store = PostgresGraphStore(require_postgres)
    embedder = HashEmbedder(dimensions=768)
    await store.connect()
    try:
        _, _, c_s4, c_mamba2, entities = await _seed_ssm_graph(store, embedder)
        e_m2 = entities["mamba2"]
        e_s4 = entities["s4"]

        matched = await store.match_entities(EntitySearchParams(query_text="SSD"))
        assert matched
        assert matched[0].entity_id == e_m2.id

        mentioned = await store.entities_for_chunks([c_mamba2.id])
        assert {m.entity_id for m in mentioned} == {e_m2.id}

        facts_2hop = await store.graph_neighborhood(
            GraphNeighborhoodParams(seed_entity_ids=(e_m2.id,), max_hops=2, min_weight=0.5)
        )
        hop_by_name = {f.entity_name: f.hop for f in facts_2hop}
        assert hop_by_name["Mamba-2"] == 0
        assert hop_by_name["Mamba"] == 1
        assert hop_by_name["S4"] == 2
        assert "HiPPO-LegS" not in hop_by_name

        ev_chunks = await store.evidence_chunks_for_entities([e_s4.id, e_m2.id], per_entity=2)
        assert {c.chunk_id for c in ev_chunks} >= {c_s4.id, c_mamba2.id}

        for idx in range(5):
            extra = await store.upsert_entity(
                KGEntityUpsert(
                    draft=KGEntityDraft(
                        name=f"Param_{idx}",
                        entity_type=KGEntityType.HYPERPARAMETER,
                    ),
                    normalized_name=f"param{idx}",
                )
            )
            await store.upsert_edge(
                KGEdgeInsert(
                    source_entity_id=e_s4.id,
                    target_entity_id=extra.id,
                    relation_type=KGRelationType.COMPARED_TO,
                    weight=0.2 + idx * 0.1,
                    source_chunk_id=c_s4.id,
                    evidence_quote=c_s4.content,
                    extractor_model="test",
                )
            )
        fanout_capped = await store.graph_neighborhood(
            GraphNeighborhoodParams(seed_entity_ids=(e_s4.id,), max_hops=1, max_fanout=2)
        )
        assert len([f for f in fanout_capped if f.hop == 1]) == 2
    finally:
        await store.close()

    conn = await asyncpg.connect(dsn=require_postgres, statement_cache_size=0)
    try:
        explain_rows = await conn.fetch(
            "explain (analyze, buffers) select * from public.graph_neighborhood($1, 2)",
            [UUID(e_m2.id)],
        )
        assert explain_rows
        async with conn.transaction():
            await conn.execute("set local statement_timeout = '50ms'")
            with pytest.raises(asyncpg.QueryCanceledError):
                await conn.execute("select pg_sleep(0.25)")
    finally:
        await conn.close()
