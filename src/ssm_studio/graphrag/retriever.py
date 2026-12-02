"""Hybrid vector + FTS + bounded 1-2 hop Knowledge Graph retriever."""

from __future__ import annotations

import hashlib
import re
import time
from collections.abc import Sequence

from ssm_studio.core.contracts.protocols import Embedder, GraphStore
from ssm_studio.core.contracts.retrieval import (
    ChunkHit,
    ChunkOrigin,
    EntityHit,
    EntitySearchParams,
    GraphFact,
    GraphNeighborhoodParams,
    HybridSearchParams,
    RetrievalQuery,
    RetrievalResult,
)
from ssm_studio.core.errors import DatabaseError, ProviderUnavailableError
from ssm_studio.core.logs import get_logger
from ssm_studio.graphrag.bundle import sort_graph_facts

_RRF_K = 60
_GRAPH_NEW_WEIGHT = 1.0
_GRAPH_BOOST_WEIGHT = 0.10
_REDUCED_RETRY_FANOUT = 5
_WS_RE = re.compile(r"\s+")


def _norm_content_hash(text: str) -> str:
    normalized = _WS_RE.sub(" ", text.strip()).casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _merge_seed_entities(groups: Sequence[Sequence[EntityHit]]) -> list[EntityHit]:
    best: dict[str, EntityHit] = {}
    for group in groups:
        for ent in group:
            prev = best.get(ent.entity_id)
            if prev is None or ent.score > prev.score:
                best[ent.entity_id] = ent
    return sorted(best.values(), key=lambda e: (-e.score, e.entity_id))


def _merge_hits(
    *,
    hybrid_hits: Sequence[ChunkHit],
    graph_hits: Sequence[ChunkHit],
    top_k: int,
) -> tuple[ChunkHit, ...]:
    merged_by_id: dict[str, ChunkHit] = {}
    seen_content_hashes: dict[str, str] = {}

    for rank, hit in enumerate(hybrid_hits, start=1):
        rrf = float(hit.scores.get("rrf") or (1.0 / (_RRF_K + rank)))
        c_hash = _norm_content_hash(hit.content)
        if c_hash in seen_content_hashes and seen_content_hashes[c_hash] != hit.chunk_id:
            continue
        seen_content_hashes[c_hash] = hit.chunk_id
        merged_by_id[hit.chunk_id] = hit.model_copy(
            update={"scores": {**hit.scores, "fused_rrf": rrf}}
        )

    for rank, hit in enumerate(graph_hits, start=1):
        existing = merged_by_id.get(hit.chunk_id)
        if existing is not None:
            boost = _GRAPH_BOOST_WEIGHT / (_RRF_K + rank)
            fused = float(existing.scores.get("fused_rrf", 0.0)) + boost
            merged_by_id[hit.chunk_id] = existing.model_copy(
                update={
                    "scores": {
                        **existing.scores,
                        "graph_evidence": float(hit.scores.get("graph_evidence", 1.0)),
                        "fused_rrf": fused,
                    },
                    "origin": ChunkOrigin.HYBRID,
                }
            )
            continue

        graph_rrf = _GRAPH_NEW_WEIGHT / (_RRF_K + rank)
        c_hash = _norm_content_hash(hit.content)
        if c_hash in seen_content_hashes:
            continue
        seen_content_hashes[c_hash] = hit.chunk_id
        merged_by_id[hit.chunk_id] = hit.model_copy(
            update={"scores": {**hit.scores, "fused_rrf": graph_rrf}}
        )

    ordered = sorted(
        merged_by_id.values(),
        key=lambda h: (-float(h.scores.get("fused_rrf", 0.0)), h.chunk_id),
    )
    return tuple(ordered[:top_k])


class HybridGraphRetriever:
    """Composes hybrid vector+FTS search with bounded 1-2 hop KG evidence expansion."""

    def __init__(
        self,
        store: GraphStore,
        embedder: Embedder | None = None,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._logger = get_logger(__name__)

    @property
    def store(self) -> GraphStore:
        """Return the GraphStore bound to this retriever."""
        return self._store

    async def _try_embed_query(
        self,
        query: RetrievalQuery,
        degraded: list[str],
    ) -> tuple[float, ...] | None:
        if not query.enable_vector:
            return None
        if self._embedder is None:
            degraded.append("embedder_not_configured:fts_graph_only")
            return None
        try:
            vec = await self._embedder.embed_query(query.text)
            return tuple(vec)
        except (ProviderUnavailableError, OSError) as exc:
            self._logger.warning("retrieval.embed_degraded", error=str(exc))
            degraded.append("embedder_unavailable:fts_graph_only")
            return None

    async def _run_graph_expansion(
        self,
        *,
        query: RetrievalQuery,
        query_vec: tuple[float, ...] | None,
        hybrid_hits: Sequence[ChunkHit],
        degraded: list[str],
        timings: dict[str, float],
    ) -> tuple[list[EntityHit], list[GraphFact], list[ChunkHit]]:
        t_seed = time.perf_counter()
        target_groups: list[Sequence[EntityHit]] = []
        for target in query.target_entities:
            stripped = target.strip()
            if stripped:
                matched = await self._store.match_entities(
                    EntitySearchParams(query_embedding=None, query_text=stripped, match_count=5)
                )
                if matched:
                    target_groups.append(
                        [hit.model_copy(update={"score": hit.score + 2.0}) for hit in matched]
                    )

        if target_groups:
            seeds = _merge_seed_entities(target_groups)
        else:
            seed_groups: list[Sequence[EntityHit]] = [
                await self._store.match_entities(
                    EntitySearchParams(
                        query_embedding=query_vec,
                        query_text=query.text,
                        match_count=10,
                    )
                )
            ]
            if hybrid_hits:
                seed_groups.append(
                    await self._store.entities_for_chunks([h.chunk_id for h in hybrid_hits])
                )
            seeds = _merge_seed_entities(seed_groups)
        timings["seed_entities_ms"] = (time.perf_counter() - t_seed) * 1000.0
        if not seeds:
            return [], [], []

        seed_ids = tuple(s.entity_id for s in seeds[:10])
        t_walk = time.perf_counter()
        facts: list[GraphFact] = []
        try:
            facts = await self._store.graph_neighborhood(
                GraphNeighborhoodParams(
                    seed_entity_ids=seed_ids,
                    max_hops=query.max_hops,
                    relation_types=query.relation_types,
                    max_fanout=query.max_fanout,
                    min_weight=query.min_edge_weight,
                )
            )
        except DatabaseError as exc:
            self._logger.warning("retrieval.graph_retry_reduced_bounds", error=str(exc))
            degraded.append("graph_timeout_retry_reduced_bounds")
            try:
                facts = await self._store.graph_neighborhood(
                    GraphNeighborhoodParams(
                        seed_entity_ids=seed_ids,
                        max_hops=1,
                        relation_types=query.relation_types,
                        max_fanout=min(_REDUCED_RETRY_FANOUT, query.max_fanout),
                        min_weight=query.min_edge_weight,
                    )
                )
            except DatabaseError as retry_exc:
                self._logger.warning("retrieval.graph_unavailable", error=str(retry_exc))
                degraded.append("graph_traversal_unavailable")
                facts = []
        timings["graph_neighborhood_ms"] = (time.perf_counter() - t_walk) * 1000.0

        t_ev = time.perf_counter()
        ordered_facts = sort_graph_facts(facts)
        # Prioritize traversed neighbor entities (hop >= 1) ahead of hop-0 seeds so
        # graph-expanded evidence ranks high when merging with hybrid chunk hits.
        neighbor_ids = [
            f.entity_id
            for f in sorted(
                (f for f in ordered_facts if f.hop >= 1),
                key=lambda item: (-item.edge_weight, item.hop, item.entity_id),
            )
        ]
        seed_only_ids = [f.entity_id for f in ordered_facts if f.hop == 0]
        entity_ids = (
            [*neighbor_ids, *seed_only_ids] if ordered_facts else [s.entity_id for s in seeds]
        )
        unique_entity_ids = list(dict.fromkeys(entity_ids))
        ev_hits = await self._store.evidence_chunks_for_entities(
            unique_entity_ids,
            per_entity=query.per_entity_evidence,
        )
        if query.doc_filter is not None:
            allowed_docs = set(query.doc_filter)
            ev_hits = [h for h in ev_hits if h.doc_id in allowed_docs]
        timings["graph_evidence_ms"] = (time.perf_counter() - t_ev) * 1000.0
        return seeds, list(ordered_facts), ev_hits

    async def retrieve(self, query: RetrievalQuery) -> RetrievalResult:
        """Execute hybrid vector + FTS + bounded graph retrieval with degradation tracking."""
        t_total = time.perf_counter()
        degraded: list[str] = []
        timings: dict[str, float] = {}

        t_emb = time.perf_counter()
        query_vec = await self._try_embed_query(query, degraded)
        timings["embed_ms"] = (time.perf_counter() - t_emb) * 1000.0

        eff_sem = query.semantic_weight if (query.enable_vector and query_vec is not None) else 0.0
        eff_fts = query.full_text_weight if query.enable_fts else 0.0

        hybrid_hits: list[ChunkHit] = []
        if eff_sem > 0.0 or eff_fts > 0.0:
            t_hyb = time.perf_counter()
            hybrid_hits = await self._store.hybrid_search_chunks(
                HybridSearchParams(
                    query_embedding=query_vec,
                    query_text=query.text if eff_fts > 0.0 else "",
                    match_count=query.top_k,
                    semantic_weight=eff_sem,
                    full_text_weight=eff_fts,
                    filter_doc_ids=query.doc_filter,
                )
            )
            timings["hybrid_search_ms"] = (time.perf_counter() - t_hyb) * 1000.0

        seeds: list[EntityHit] = []
        facts: list[GraphFact] = []
        graph_hits: list[ChunkHit] = []
        if query.enable_graph:
            seeds, facts, graph_hits = await self._run_graph_expansion(
                query=query,
                query_vec=query_vec,
                hybrid_hits=hybrid_hits,
                degraded=degraded,
                timings=timings,
            )

        merged_hits = _merge_hits(
            hybrid_hits=hybrid_hits,
            graph_hits=graph_hits,
            top_k=query.top_k,
        )
        timings["total_ms"] = (time.perf_counter() - t_total) * 1000.0

        return RetrievalResult(
            hits=merged_hits,
            facts=tuple(facts),
            seed_entities=tuple(seeds),
            degraded=tuple(dict.fromkeys(degraded)),
            empty=(not merged_hits and not facts),
            timings_ms=timings,
        )
