"""Frozen Pydantic v2 contracts for Hybrid + Knowledge Graph retrieval."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import Field

from ssm_studio.core.contracts.common import ModelProfileName, StrictContract
from ssm_studio.core.contracts.documents import ChunkType
from ssm_studio.core.contracts.kg import KGEntityType, KGRelationType

MAX_HOPS = 2
MAX_RPC_ROWS = 200


class ChunkOrigin(StrEnum):
    """Retrieval pathway that surfaced a chunk hit."""

    VECTOR = "vector"
    FTS = "fts"
    HYBRID = "hybrid"
    GRAPH = "graph"


class HybridSearchParams(StrictContract):
    """Parameters for hybrid vector + full-text chunk retrieval."""

    query_embedding: tuple[float, ...] | None = None
    query_text: str = ""
    match_count: int = Field(default=20, ge=1, le=MAX_RPC_ROWS)
    semantic_weight: float = Field(default=1.0, ge=0.0)
    full_text_weight: float = Field(default=1.0, ge=0.0)
    rrf_k: int = Field(default=60, ge=1)
    filter_doc_ids: tuple[str, ...] | None = None


class EntitySearchParams(StrictContract):
    """Parameters for vector + trigram/alias entity lookup."""

    query_embedding: tuple[float, ...] | None = None
    query_text: str = ""
    match_count: int = Field(default=10, ge=1, le=MAX_RPC_ROWS)
    entity_types: tuple[KGEntityType, ...] | None = None


class GraphNeighborhoodParams(StrictContract):
    """Bounded 1-2 hop graph traversal parameters."""

    seed_entity_ids: tuple[str, ...]
    max_hops: int = Field(default=MAX_HOPS, ge=1, le=MAX_HOPS)
    relation_types: tuple[KGRelationType, ...] | None = None
    max_fanout: int = Field(default=15, ge=1, le=50)
    min_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    max_rows: int = Field(default=MAX_RPC_ROWS, ge=1, le=MAX_RPC_ROWS)


class ChunkHit(StrictContract):
    """Retrieved chunk record with per-channel scores and provenance."""

    chunk_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    doc_title: str
    content: str
    page_number: int = Field(ge=1)
    section_title: str | None = None
    chunk_type: ChunkType
    scores: dict[str, float] = Field(default_factory=dict)
    origin: ChunkOrigin


class EntityHit(StrictContract):
    """Retrieved knowledge-graph entity seed."""

    entity_id: str = Field(min_length=1)
    name: str
    entity_type: KGEntityType
    description: str = ""
    score: float = 0.0


class GraphFact(StrictContract):
    """Single traversed edge/neighbor returned by bounded graph_neighborhood."""

    entity_id: str = Field(min_length=1)
    entity_name: str
    entity_type: KGEntityType
    hop: int = Field(ge=0, le=MAX_HOPS)
    path: tuple[str, ...] = ()
    via_relation: KGRelationType | None = None
    direction: Literal["out", "in"] | None = None
    edge_weight: float = 1.0
    source_chunk_id: str | None = None
    source_name: str | None = None


class RetrievalQuery(StrictContract):
    """Query specification for HybridGraphRetriever."""

    text: str = Field(min_length=1)
    target_entities: tuple[str, ...] = ()
    doc_filter: tuple[str, ...] | None = None
    max_hops: Literal[1, 2] = 2
    top_k: int = Field(default=20, ge=1, le=MAX_RPC_ROWS)
    relation_types: tuple[KGRelationType, ...] | None = None
    enable_graph: bool = True
    enable_vector: bool = True
    enable_fts: bool = True
    semantic_weight: float = Field(default=1.0, ge=0.0)
    full_text_weight: float = Field(default=1.0, ge=0.0)
    per_entity_evidence: int = Field(default=2, ge=1, le=10)
    max_fanout: int = Field(default=15, ge=1, le=50)
    min_edge_weight: float = Field(default=0.0, ge=0.0, le=1.0)


class RetrievalResult(StrictContract):
    """Combined hybrid + graph retrieval payload with degradation and timing trace."""

    hits: tuple[ChunkHit, ...] = ()
    facts: tuple[GraphFact, ...] = ()
    seed_entities: tuple[EntityHit, ...] = ()
    degraded: tuple[str, ...] = ()
    empty: bool = False
    timings_ms: dict[str, float] = Field(default_factory=dict)


class Citation(StrictContract):
    """Deterministic [C#] citation reference bound to a specific chunk and page."""

    ref: str = Field(pattern=r"^C[1-9]\d*$")
    chunk_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    doc_title: str
    page: int = Field(ge=1)
    section: str | None = None
    chunk_type: ChunkType = ChunkType.TEXT


class ContextItem(StrictContract):
    """Pruned verbatim chunk/span paired with its deterministic citation."""

    citation: Citation
    text: str
    origin: ChunkOrigin
    score: float = 0.0
    token_count: int = Field(ge=0)


class ContextBundle(StrictContract):
    """Pruned context and graph facts delivered to specialist prompts."""

    items: tuple[ContextItem, ...] = ()
    facts: tuple[GraphFact, ...] = ()
    raw_tokens: int = Field(ge=0)
    pruned_tokens: int = Field(ge=0)
    pruner_profile: ModelProfileName | None = None
    degraded: tuple[str, ...] = ()

    @property
    def reduction_ratio(self) -> float:
        """Fraction of raw tokens removed by pruning (0.0 when raw_tokens == 0)."""
        if self.raw_tokens == 0:
            return 0.0
        return max(0.0, 1.0 - (self.pruned_tokens / self.raw_tokens))

    @property
    def citation_map(self) -> dict[str, Citation]:
        """Lookup mapping from citation ref (e.g. 'C1') to Citation metadata."""
        return {item.citation.ref: item.citation for item in self.items}


class SearchRequest(StrictContract):
    """Service-level GraphRAG search request exposed via ResearchStudioService."""

    query: RetrievalQuery
    prune: bool = False
    max_context_tokens: int = Field(default=2048, gt=0)
