"""Integration tests for HybridGraphRetriever, FingerprintGuardedEmbedder, and ContextPruner."""

from __future__ import annotations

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
)
from ssm_studio.core.contracts.kg import (
    KGEdgeInsert,
    KGEntityDraft,
    KGEntityType,
    KGEntityUpsert,
    KGRelationType,
)
from ssm_studio.core.contracts.retrieval import RetrievalQuery
from ssm_studio.core.errors import EmbeddingFingerprintMismatchError
from ssm_studio.core.logs import get_logger
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.graphrag.store.postgres import PostgresGraphStore
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from ssm_studio.llm.embeddings import FingerprintGuardedEmbedder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder, FailingEmbedder, HashEmbedder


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


async def _seed_multi_paper_corpus(
    store: PostgresGraphStore,
    embedder: ConceptSemanticEmbedder,
) -> dict[str, str]:
    await store.ensure_embedding_space(embedder.fingerprint)
    doc_hippo, _ = await store.upsert_document(
        DocumentUpsert(
            title="HiPPO Paper",
            file_hash=sha256_text("int-hippo"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    doc_s4, _ = await store.upsert_document(
        DocumentUpsert(
            title="S4 Paper",
            file_hash=sha256_text("int-s4"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    doc_m2, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("int-m2"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )

    t_hippo = (
        "HiPPO-LegS projects continuous signals onto Legendre polynomials.\n"
        "$$\n\\dot{c}(t) = A c(t) + B f(t) \\tag{1}\n$$\n"
        "Additional experimental benchmark discussion across long-range arena tasks and memory "
        "ablation sweeps across sequence lengths from 1k to 16k tokens with mixed-precision "
        "training schedules, cosine learning rate decay, and multi-seed validation evaluations."
    )
    t_s4 = (
        "S4 introduces Diagonal Plus Low-Rank (DPLR) matrices initialized with HiPPO-LegS. "
        "Cauchy kernel evaluation reduces FFT convolution complexity across deep residual blocks. "
        "Standard benchmarks report accuracy across Path-X, ListOps, and speech classification."
    )
    t_m2 = (
        "Mamba-2 formulates State Space Duality (SSD) using structured semiseparable matrices. "
        "Tensor-core block decomposition enables parallel matmul execution on modern accelerators. "
        "Throughput evaluations compare 2K and 8K context lengths against attention baselines."
    )
    vecs = await embedder.embed_documents([t_hippo, t_s4, t_m2])

    c_hippo = (
        await store.upsert_chunks(
            doc_hippo.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=t_hippo,
                        content_hash=sha256_text(t_hippo),
                        page_number=2,
                        section_title="2. HiPPO",
                        chunk_type=ChunkType.EQUATION,
                        token_count=45,
                    ),
                    embedding=tuple(vecs[0]),
                    embedding_model=embedder.fingerprint.model,
                )
            ],
        )
    )[0]
    c_s4 = (
        await store.upsert_chunks(
            doc_s4.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=t_s4,
                        content_hash=sha256_text(t_s4),
                        page_number=3,
                        section_title="3. DPLR",
                        chunk_type=ChunkType.TEXT,
                        token_count=30,
                    ),
                    embedding=tuple(vecs[1]),
                    embedding_model=embedder.fingerprint.model,
                )
            ],
        )
    )[0]
    c_m2 = (
        await store.upsert_chunks(
            doc_m2.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=t_m2,
                        content_hash=sha256_text(t_m2),
                        page_number=4,
                        section_title="4. SSD",
                        chunk_type=ChunkType.TEXT,
                        token_count=30,
                    ),
                    embedding=tuple(vecs[2]),
                    embedding_model=embedder.fingerprint.model,
                )
            ],
        )
    )[0]

    e_m2 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(
                name="Mamba-2", entity_type=KGEntityType.ARCHITECTURE, aliases=("SSD",)
            ),
            normalized_name=normalize_entity_name("Mamba-2"),
            embedding=tuple(vecs[2]),
            embedding_model=embedder.fingerprint.model,
        )
    )
    e_s4 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="S4", entity_type=KGEntityType.ARCHITECTURE),
            normalized_name=normalize_entity_name("S4"),
            embedding=tuple(vecs[1]),
            embedding_model=embedder.fingerprint.model,
        )
    )
    e_hippo = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="HiPPO-LegS", entity_type=KGEntityType.EQUATION),
            normalized_name=normalize_entity_name("HiPPO-LegS"),
            embedding=tuple(vecs[0]),
            embedding_model=embedder.fingerprint.model,
        )
    )
    await store.record_entity_mention(entity_id=e_m2.id, chunk_id=c_m2.id)
    await store.record_entity_mention(entity_id=e_s4.id, chunk_id=c_s4.id)
    await store.record_entity_mention(entity_id=e_hippo.id, chunk_id=c_hippo.id)

    await store.upsert_edge(
        KGEdgeInsert(
            source_entity_id=e_m2.id,
            target_entity_id=e_s4.id,
            relation_type=KGRelationType.EXTENDS,
            weight=0.95,
            source_chunk_id=c_m2.id,
            evidence_quote=t_m2,
            extractor_model="test",
        )
    )
    await store.upsert_edge(
        KGEdgeInsert(
            source_entity_id=e_s4.id,
            target_entity_id=e_hippo.id,
            relation_type=KGRelationType.USES_EQUATION,
            weight=0.92,
            source_chunk_id=c_hippo.id,
            evidence_quote=t_hippo,
            extractor_model="test",
        )
    )
    return {"c_hippo": c_hippo.id, "c_s4": c_s4.id, "c_m2": c_m2.id}


async def test_retriever_and_pruner_over_real_postgres(require_postgres: str) -> None:
    await _reset_db(require_postgres)
    store = PostgresGraphStore(require_postgres)
    embedder = ConceptSemanticEmbedder(dimensions=768)
    await store.connect()
    try:
        ids = await _seed_multi_paper_corpus(store, embedder)

        # 1. FingerprintGuardedEmbedder succeeds on match and rejects mismatch
        guarded_ok = FingerprintGuardedEmbedder(embedder, store)
        await guarded_ok.verify_startup()

        wrong_emb = HashEmbedder(dimensions=768, provider="openai", model="text-embedding-3-small")
        guarded_bad = FingerprintGuardedEmbedder(wrong_emb, store)
        with pytest.raises(EmbeddingFingerprintMismatchError):
            await guarded_bad.verify_startup()

        # 2. HybridGraphRetriever reaches 2-hop HiPPO chunk from semiseparable FTS + Mamba-2 seed
        retriever = HybridGraphRetriever(store=store, embedder=embedder)
        res = await retriever.retrieve(
            RetrievalQuery(
                text="semiseparable tensor-core",
                target_entities=("Mamba-2",),
                max_hops=2,
                top_k=10,
            )
        )
        assert not res.empty
        assert ids["c_m2"] in {h.chunk_id for h in res.hits}
        assert ids["c_hippo"] in {h.chunk_id for h in res.hits}
        assert res.timings_ms["total_ms"] > 0.0
        get_logger(__name__).info(
            "integration.retriever.timings",
            **{k: round(v, 2) for k, v in res.timings_ms.items()},
        )

        # 3. FailingEmbedder degrades cleanly to FTS + graph against real Postgres
        degraded_retriever = HybridGraphRetriever(store=store, embedder=FailingEmbedder())
        deg_res = await degraded_retriever.retrieve(
            RetrievalQuery(text="Legendre polynomials", target_entities=("HiPPO-LegS",))
        )
        assert not deg_res.empty
        assert "embedder_unavailable:fts_graph_only" in deg_res.degraded
        assert ids["c_hippo"] in {h.chunk_id for h in deg_res.hits}

        # 4. ContextPruner compresses retrieved bundle while keeping verbatim equation
        pruner = ContextPruner(token_counter=CalibratedTokenCounter())
        bundle = await pruner.prune(
            "Mamba-2 HiPPO \\dot{c}(t) = A c(t) + B f(t)", res, max_tokens=110
        )
        assert bundle.pruned_tokens < bundle.raw_tokens
        assert any("\\dot{c}(t) = A c(t) + B f(t)" in item.text for item in bundle.items)
        _ = EmbeddingFingerprint
    finally:
        await store.close()
