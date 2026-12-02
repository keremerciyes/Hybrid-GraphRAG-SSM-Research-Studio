"""Behavioural typing.Protocol seams enabling in-memory fakes for every dependency."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

from ssm_studio.core.contracts.common import EmbeddingFingerprint
from ssm_studio.core.contracts.documents import (
    DocumentRecord,
    DocumentUpsert,
    EmbeddedChunk,
    IngestionStage,
    IngestionStatus,
    ParsedDocument,
    StoredChunk,
)
from ssm_studio.core.contracts.kg import (
    GroundedKGExtraction,
    KGEdgeInsert,
    KGEntityRecord,
    KGEntityUpsert,
)
from ssm_studio.core.contracts.llm import (
    ChatMessage,
    ChatRequest,
    ChatResult,
    ProviderCapabilities,
    TokenDelta,
)
from ssm_studio.core.contracts.retrieval import (
    ChunkHit,
    EntityHit,
    EntitySearchParams,
    GraphFact,
    GraphNeighborhoodParams,
    HybridSearchParams,
)
from ssm_studio.core.contracts.telemetry import TelemetryEventRecord, TelemetrySummary


@runtime_checkable
class Embedder(Protocol):
    """Produces fixed-dimension vectors in a single canonical embedding space."""

    @property
    def fingerprint(self) -> EmbeddingFingerprint:
        """Canonical embedding space descriptor."""
        ...

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed document texts using the configured document task prefix."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Embed a search query using the configured query task prefix."""
        ...


@runtime_checkable
class PdfParser(Protocol):
    """Parses PDF files into math- and layout-aware Markdown blocks."""

    name: str
    version: str

    async def parse(self, pdf_path: Path, *, file_hash: str) -> ParsedDocument:
        """Parse a PDF at pdf_path into a ParsedDocument."""
        ...


@runtime_checkable
class JsonCompleter(Protocol):
    """Minimal JSON-completion seam used by offline KG extraction."""

    @property
    def model_name(self) -> str:
        """Name of the underlying model for provenance."""
        ...

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, object],
    ) -> tuple[str, int, int]:
        """Return (raw_json, prompt_tokens, completion_tokens)."""
        ...


@runtime_checkable
class KGExtractor(Protocol):
    """Extracts and grounds entities/edges from a stored document chunk."""

    prompt_version: str

    async def extract(self, chunk: StoredChunk) -> GroundedKGExtraction:
        """Extract grounded KG entities and edges for one chunk."""
        ...


@runtime_checkable
class GraphStore(Protocol):
    """Unified persistence and retrieval store over pgvector + full-text + KG tables."""

    async def ensure_embedding_space(self, fingerprint: EmbeddingFingerprint) -> None:
        """Verify or initialize the active canonical embedding space."""
        ...

    async def get_document_by_hash(self, file_hash: str) -> DocumentRecord | None:
        """Return existing document record for file_hash, or None."""
        ...

    async def upsert_document(self, payload: DocumentUpsert) -> tuple[DocumentRecord, bool]:
        """Idempotently insert document or return existing; bool indicates fresh insert."""
        ...

    async def update_document_pipeline_version(self, doc_id: str, pipeline_version: str) -> None:
        """Update pipeline_version on an existing document during stale re-indexing."""
        ...

    async def record_ingestion_stage(
        self,
        doc_id: str,
        stage: IngestionStage,
        status: IngestionStatus,
        error: str | None = None,
    ) -> None:
        """Persist stage checkpoint progress for resumable ingestion."""
        ...

    async def get_latest_ingestion_stage(
        self,
        doc_id: str,
    ) -> tuple[IngestionStage, IngestionStatus] | None:
        """Return the latest recorded stage and status for doc_id."""
        ...

    async def upsert_chunks(
        self,
        doc_id: str,
        chunks: Sequence[EmbeddedChunk],
    ) -> list[StoredChunk]:
        """Idempotently upsert embedded chunks for doc_id and return stored records."""
        ...

    async def get_chunks_for_document(self, doc_id: str) -> list[StoredChunk]:
        """Return all stored chunks for doc_id ordered by chunk_index."""
        ...

    async def list_entities(self) -> list[KGEntityRecord]:
        """Return all KG entities currently persisted in the store."""
        ...

    async def upsert_entity(self, payload: KGEntityUpsert) -> KGEntityRecord:
        """Idempotently insert or merge a KG entity by (normalized_name, entity_type)."""
        ...

    async def upsert_edge(self, edge: KGEdgeInsert) -> None:
        """Idempotently insert a grounded KG edge."""
        ...

    async def record_entity_mention(
        self,
        *,
        entity_id: str,
        chunk_id: str,
        confidence: float = 1.0,
    ) -> None:
        """Idempotently link an entity mention to a source chunk."""
        ...

    async def hybrid_search_chunks(self, params: HybridSearchParams) -> list[ChunkHit]:
        """Execute RRF-fused vector + full-text chunk search."""
        ...

    async def match_entities(self, params: EntitySearchParams) -> list[EntityHit]:
        """Locate seed KG entities via vector + trigram/alias similarity."""
        ...

    async def entities_for_chunks(self, chunk_ids: Sequence[str]) -> list[EntityHit]:
        """Return KG entities mentioned in the specified chunks."""
        ...

    async def graph_neighborhood(self, params: GraphNeighborhoodParams) -> list[GraphFact]:
        """Traverse 1-2 bounded hops over the bidirectional KG edge view."""
        ...

    async def evidence_chunks_for_entities(
        self,
        entity_ids: Sequence[str],
        *,
        per_entity: int = 2,
    ) -> list[ChunkHit]:
        """Retrieve supporting evidence chunks for traversed KG entities."""
        ...

    async def ping(self) -> bool:
        """Verify store connectivity and readiness."""
        ...

    async def list_documents(self, *, limit: int = 100) -> list[DocumentRecord]:
        """List persisted documents ordered newest first."""
        ...

    async def record_telemetry_events(self, events: Sequence[TelemetryEventRecord]) -> int:
        """Persist node telemetry rows and return number of rows written."""
        ...

    async def get_telemetry_summary(self) -> TelemetrySummary:
        """Aggregate persisted node telemetry into TelemetrySummary."""
        ...


@runtime_checkable
class ChatProvider(Protocol):
    """OpenAI-compatible or native LLM provider seam for ModelGateway."""

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Feature support flags for this provider profile."""
        ...

    async def chat(self, req: ChatRequest) -> ChatResult:
        """Execute a non-streaming chat completion."""
        ...

    def stream(self, req: ChatRequest) -> AsyncIterator[TokenDelta]:
        """Stream chat completion token deltas."""
        ...


@runtime_checkable
class TokenCounter(Protocol):
    """Estimates token counts for pre-flight context budgeting and pruning."""

    def count_text(self, text: str, *, model: str | None = None) -> int:
        """Count tokens in a plain string."""
        ...

    def count_messages(self, messages: Sequence[ChatMessage], *, model: str | None = None) -> int:
        """Count tokens across a sequence of chat messages."""
        ...
