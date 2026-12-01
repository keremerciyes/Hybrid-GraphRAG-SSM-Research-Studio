"""Unit tests for HybridGraphRetriever, deterministic/LLM ContextPruner, and bundle assembly."""

from __future__ import annotations

import json
from dataclasses import dataclass

import pytest

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.common import EmbeddingFingerprint, ModelProfileName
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
from ssm_studio.core.contracts.retrieval import (
    GraphFact,
    GraphNeighborhoodParams,
    RetrievalQuery,
    SearchRequest,
)
from ssm_studio.core.errors import ConfigurationError, DatabaseError
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.graphrag.bundle import assign_citations, sort_graph_facts
from ssm_studio.graphrag.pruner import ContextPruner, PrunerConfig
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder, FailingEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


async def _build_seeded_store() -> tuple[
    InMemoryGraphStore, ConceptSemanticEmbedder, dict[str, str]
]:
    store = InMemoryGraphStore()
    embedder = ConceptSemanticEmbedder(dimensions=768)
    await store.ensure_embedding_space(embedder.fingerprint)

    doc_hippo, _ = await store.upsert_document(
        DocumentUpsert(
            title="HiPPO Paper",
            file_hash=sha256_text("hippo"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    doc_s4, _ = await store.upsert_document(
        DocumentUpsert(
            title="S4 Paper",
            file_hash=sha256_text("s4"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    doc_m2, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("mamba2"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )

    txt_hippo = (
        "HiPPO projects continuous input history onto Legendre polynomials.\n"
        "$$\n\\dot{c}(t) = A c(t) + B f(t) \\tag{1}\n$$"
    )
    txt_s4 = (
        "S4 introduces Diagonal Plus Low-Rank (DPLR) matrices initialized via HiPPO-LegS. "
        "It computes convolutional kernels in O(N log N) time without quadratic attention."
    )
    txt_m2 = (
        "Mamba-2 formulates State Space Duality (SSD) connecting selective SSMs and "
        "structured semiseparable matrices. Extra filler sentence A. Extra filler sentence B. "
        "Extra filler sentence C. Extra filler sentence D."
    )
    txt_m2_dup = (
        "Mamba-2 formulates State Space Duality (SSD) connecting selective SSMs and "
        "structured semiseparable matrices. Extra filler sentence A. Extra filler sentence B. "
        "Extra filler sentence C. Extra filler sentence D."
    )

    vecs = await embedder.embed_documents([txt_hippo, txt_s4, txt_m2, txt_m2_dup])
    c_hippo = (
        await store.upsert_chunks(
            doc_hippo.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=txt_hippo,
                        content_hash=sha256_text(txt_hippo),
                        page_number=2,
                        section_title="2. HiPPO Framework",
                        chunk_type=ChunkType.EQUATION,
                        token_count=32,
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
                        content=txt_s4,
                        content_hash=sha256_text(txt_s4),
                        page_number=4,
                        section_title="3. DPLR Parameterization",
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
                        content=txt_m2,
                        content_hash=sha256_text(txt_m2),
                        page_number=5,
                        section_title="4. State Space Duality",
                        chunk_type=ChunkType.TEXT,
                        token_count=45,
                    ),
                    embedding=tuple(vecs[2]),
                    embedding_model=embedder.fingerprint.model,
                ),
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=1,
                        content=txt_m2_dup,
                        content_hash=sha256_text("dup-" + txt_m2_dup),
                        page_number=6,
                        section_title="4. State Space Duality",
                        chunk_type=ChunkType.TEXT,
                        token_count=45,
                    ),
                    embedding=tuple(vecs[3]),
                    embedding_model=embedder.fingerprint.model,
                ),
            ],
        )
    )[0]

    e_m2 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(
                name="Mamba-2", entity_type=KGEntityType.ARCHITECTURE, aliases=("SSD",)
            ),
            normalized_name=normalize_entity_name("Mamba-2"),
        )
    )
    e_s4 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="S4", entity_type=KGEntityType.ARCHITECTURE),
            normalized_name=normalize_entity_name("S4"),
        )
    )
    e_hippo = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="HiPPO-LegS", entity_type=KGEntityType.EQUATION),
            normalized_name=normalize_entity_name("HiPPO-LegS"),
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
            evidence_quote="State Space Duality (SSD) connecting selective SSMs",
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
            evidence_quote="Legendre polynomials",
            extractor_model="test",
        )
    )
    ids = {
        "doc_hippo": doc_hippo.id,
        "doc_s4": doc_s4.id,
        "doc_m2": doc_m2.id,
        "c_hippo": c_hippo.id,
        "c_s4": c_s4.id,
        "c_m2": c_m2.id,
    }
    return store, embedder, ids


async def test_retriever_combines_hybrid_and_two_hop_graph_evidence() -> None:
    store, embedder, ids = await _build_seeded_store()
    retriever = HybridGraphRetriever(store=store, embedder=embedder)

    # Full hybrid + graph retrieval surfaces all relevant papers cleanly
    res = await retriever.retrieve(
        RetrievalQuery(text="SSD", target_entities=("Mamba-2",), max_hops=2, top_k=10)
    )
    assert not res.empty
    assert not res.degraded
    hit_ids = {h.chunk_id for h in res.hits}
    assert ids["c_m2"] in hit_ids
    assert ids["c_hippo"] in hit_ids
    assert "total_ms" in res.timings_ms

    # Pure 2-hop graph path from Mamba-2 (FTS-only query "semiseparable" hits only c_m2)
    res_2hop = await retriever.retrieve(
        RetrievalQuery(
            text="semiseparable",
            target_entities=("Mamba-2",),
            enable_vector=False,
            enable_fts=True,
            max_hops=2,
            top_k=10,
        )
    )
    assert ids["c_hippo"] in {h.chunk_id for h in res_2hop.hits}
    assert any(f.entity_name == "HiPPO-LegS" and f.hop == 2 for f in res_2hop.facts)


async def test_retriever_degrades_gracefully_when_embedder_unavailable() -> None:
    store, _, ids = await _build_seeded_store()
    retriever = HybridGraphRetriever(store=store, embedder=FailingEmbedder())

    res = await retriever.retrieve(
        RetrievalQuery(text="Legendre polynomials", target_entities=("HiPPO-LegS",), max_hops=1)
    )
    assert not res.empty
    assert any("embedder_unavailable:fts_graph_only" in d for d in res.degraded)
    assert ids["c_hippo"] in {h.chunk_id for h in res.hits}


async def test_retriever_retries_graph_with_reduced_bounds_on_database_error() -> None:
    store, embedder, _ = await _build_seeded_store()

    @dataclass
    class _TimeoutOnceStore:
        inner: InMemoryGraphStore
        failed_once: bool = False

        def __getattr__(self, name: str) -> object:
            return getattr(self.inner, name)

        async def graph_neighborhood(self, params: GraphNeighborhoodParams) -> list[GraphFact]:
            if not self.failed_once and params.max_hops == 2:
                self.failed_once = True
                raise DatabaseError("statement timeout")
            return await self.inner.graph_neighborhood(params)

    wrapped = _TimeoutOnceStore(store)
    retriever = HybridGraphRetriever(store=wrapped, embedder=embedder)  # type: ignore[arg-type]
    res = await retriever.retrieve(RetrievalQuery(text="SSD", target_entities=("Mamba-2",)))
    assert "graph_timeout_retry_reduced_bounds" in res.degraded
    assert all(f.hop <= 1 for f in res.facts)


async def test_pruner_dedup_extractive_llm_and_verbatim_guard(test_settings: Settings) -> None:
    store, embedder, _ = await _build_seeded_store()
    retriever = HybridGraphRetriever(store=store, embedder=embedder)
    res = await retriever.retrieve(
        RetrievalQuery(text="Mamba-2 SSD HiPPO equation", target_entities=("Mamba-2",), top_k=10)
    )

    counter = CalibratedTokenCounter()
    # Alphabetical order of docs: C1=HiPPO Paper, C2=Mamba-2 Paper, C3=S4 Paper.
    # Scripted LOCAL_FAST picks C1 & C2 verbatim + adds a hallucinated span that MUST be rejected.
    scripted = ScriptedChatProvider(
        [
            json.dumps(
                {
                    "selections": [
                        {
                            "ref": "C1",
                            "keep_all": False,
                            "verbatim_spans": [
                                "$$\n\\dot{c}(t) = A c(t) + B f(t) \\tag{1}\n$$",
                                "PARAPHRASED HALLUCINATION NOT IN CHUNK",
                            ],
                        },
                        {
                            "ref": "C2",
                            "keep_all": False,
                            "verbatim_spans": [
                                "Mamba-2 formulates State Space Duality (SSD) connecting "
                                "selective SSMs and structured semiseparable matrices."
                            ],
                        },
                    ]
                }
            )
        ]
    )
    gateway = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_FAST: scripted},
    )
    pruner = ContextPruner(
        token_counter=counter,
        gateway=gateway,
        prompt_builder=PromptBuilder(),
    )
    bundle = await pruner.prune("Mamba-2 SSD HiPPO equation", res, max_tokens=200)

    assert bundle.pruner_profile == ModelProfileName.LOCAL_FAST
    assert bundle.pruned_tokens <= bundle.raw_tokens
    joined = "\n".join(item.text for item in bundle.items)
    assert "PARAPHRASED HALLUCINATION" not in joined
    assert "\\dot{c}(t) = A c(t) + B f(t)" in joined
    # Citations assigned deterministically C1..Ck
    assert [item.citation.ref for item in bundle.items] == [
        f"C{i}" for i in range(1, len(bundle.items) + 1)
    ]


async def test_pruner_falls_back_to_deterministic_when_llm_fails(test_settings: Settings) -> None:
    store, embedder, _ = await _build_seeded_store()
    retriever = HybridGraphRetriever(store=store, embedder=embedder)
    res = await retriever.retrieve(RetrievalQuery(text="DPLR HiPPO", top_k=10))

    bad_fast = ScriptedChatProvider(["not json 1", "not json 2"])
    gateway = ModelGateway(test_settings.llm, providers={ModelProfileName.LOCAL_FAST: bad_fast})
    pruner = ContextPruner(
        token_counter=CalibratedTokenCounter(),
        gateway=gateway,
        config=PrunerConfig(dedup_threshold=0.95),
    )
    bundle = await pruner.prune("DPLR HiPPO", res, max_tokens=100)
    assert bundle.pruner_profile is None
    assert any(d.startswith("pruner_llm_fallback:") for d in bundle.degraded)
    assert bundle.pruned_tokens <= 100
    assert bundle.items


async def test_bundle_helpers_and_service_search_graphrag(test_settings: Settings) -> None:
    store, embedder, _ = await _build_seeded_store()
    retriever = HybridGraphRetriever(store=store, embedder=embedder)
    res = await retriever.retrieve(RetrievalQuery(text="SSD", top_k=5))
    counter = CalibratedTokenCounter()
    items = assign_citations(res.hits, counter)
    assert items[0].citation.ref == "C1"
    sorted_facts = sort_graph_facts(res.facts)
    assert tuple(f.hop for f in sorted_facts) == tuple(sorted(f.hop for f in sorted_facts))

    svc_unconfigured = ResearchStudioService(test_settings)
    with pytest.raises(ConfigurationError):
        await svc_unconfigured.search_graphrag(SearchRequest(query=RetrievalQuery(text="SSD")))

    svc = ResearchStudioService(test_settings, retriever=retriever)
    svc_res = await svc.search_graphrag(SearchRequest(query=RetrievalQuery(text="SSD")))
    assert not svc_res.empty
    _ = EmbeddingFingerprint
