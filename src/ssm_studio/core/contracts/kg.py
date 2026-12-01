"""Frozen Pydantic v2 contracts for Knowledge Graph entities, edges, and grounding."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import Field

from ssm_studio.core.contracts.common import StrictContract
from ssm_studio.core.contracts.documents import MetadataScalar


class KGEntityType(StrEnum):
    """Closed vocabulary mirroring public.kg_entity_type in PostgreSQL."""

    PAPER = "Paper"
    ARCHITECTURE = "Architecture"
    EQUATION = "Equation"
    ALGORITHM = "Algorithm"
    CODE_MODULE = "CodeModule"
    HYPERPARAMETER = "Hyperparameter"


class KGRelationType(StrEnum):
    """Closed vocabulary mirroring public.kg_relation_type in PostgreSQL."""

    EXTENDS = "EXTENDS"
    REPLACES = "REPLACES"
    IMPLEMENTS = "IMPLEMENTS"
    USES_EQUATION = "USES_EQUATION"
    COMPARED_TO = "COMPARED_TO"


class KGEntityDraft(StrictContract):
    """Candidate knowledge-graph entity produced by an extractor."""

    name: str = Field(min_length=1)
    entity_type: KGEntityType
    description: str = ""
    aliases: tuple[str, ...] = ()
    attributes: dict[str, MetadataScalar] = Field(default_factory=dict)


class KGEdgeDraft(StrictContract):
    """Candidate directed relation requiring an evidence quote from the source chunk."""

    source_name: str = Field(min_length=1)
    source_type: KGEntityType
    target_name: str = Field(min_length=1)
    target_type: KGEntityType
    relation_type: KGRelationType
    weight: float = Field(default=1.0, ge=0.0, le=1.0)
    evidence_quote: str = Field(min_length=1)


class KGExtractionOutput(StrictContract):
    """Strict JSON schema target returned by the LLM KG extractor."""

    entities: tuple[KGEntityDraft, ...] = ()
    edges: tuple[KGEdgeDraft, ...] = ()


class GroundedKGExtraction(StrictContract):
    """Post-grounding extraction output separating accepted vs dropped edges."""

    chunk_id: str | None = None
    entities: tuple[KGEntityDraft, ...] = ()
    accepted_edges: tuple[KGEdgeDraft, ...] = ()
    dropped_edges: tuple[KGEdgeDraft, ...] = ()
    extractor_model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_usd: float = 0.0


class KGEntityUpsert(StrictContract):
    """Payload to insert or merge an entity in GraphStore."""

    draft: KGEntityDraft
    normalized_name: str = Field(min_length=1)
    embedding: tuple[float, ...] | None = None
    embedding_model: str | None = None


class KGEntityRecord(StrictContract):
    """Persisted knowledge-graph entity returned from GraphStore."""

    id: str = Field(min_length=1)
    name: str
    normalized_name: str
    entity_type: KGEntityType
    description: str = ""
    aliases: tuple[str, ...] = ()
    attributes: dict[str, MetadataScalar] = Field(default_factory=dict)
    embedding: tuple[float, ...] | None = None
    embedding_model: str | None = None


class KGEdgeInsert(StrictContract):
    """Payload to persist a grounded directed edge in GraphStore."""

    source_entity_id: str = Field(min_length=1)
    target_entity_id: str = Field(min_length=1)
    relation_type: KGRelationType
    weight: float = Field(default=1.0, ge=0.0, le=1.0)
    source_chunk_id: str | None = None
    evidence_quote: str = ""
    extractor_model: str = ""


class EntityMatchCandidate(StrictContract):
    """Result of resolving a candidate entity against existing KG entities."""

    matched_entity: KGEntityRecord | None = None
    resolution: Literal["exact", "alias", "embedding_review", "new"]
    similarity: float = 0.0
