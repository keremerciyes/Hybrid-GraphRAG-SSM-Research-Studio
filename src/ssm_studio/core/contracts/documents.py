"""Frozen Pydantic v2 contracts for document ingestion, chunking, and staging."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from ssm_studio.core.contracts.common import StrictContract


class DocumentSource(StrEnum):
    """Origin storage kind of an ingested paper."""

    LOCAL = "local"
    SUPABASE_STORAGE = "supabase_storage"


class ChunkType(StrEnum):
    """Structural classification of an atomic or composite document chunk."""

    TEXT = "text"
    EQUATION = "equation"
    TABLE = "table"
    CODE = "code"
    PSEUDOCODE = "pseudocode"


class IngestionStage(StrEnum):
    """Resumable pipeline stage checkpoints."""

    PARSED = "parsed"
    CHUNKED = "chunked"
    EMBEDDED = "embedded"
    KG_EXTRACTED = "kg_extracted"
    DONE = "done"
    FAILED = "failed"


class IngestionStatus(StrEnum):
    """Terminal or in-flight status of an ingestion run or document outcome."""

    RUNNING = "running"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"


MetadataScalar = str | int | float | bool
ChunkMetadataValue = str | int | float | bool | list[str]


class ParsedBlock(StrictContract):
    """Single atomic Markdown block emitted by a PdfParser with page provenance."""

    block_type: ChunkType = ChunkType.TEXT
    content: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    page_end: int | None = Field(default=None, ge=1)
    section_title: str | None = None
    equation_labels: tuple[str, ...] = ()
    is_heading: bool = False


class ParsedDocument(StrictContract):
    """Full parsed representation of a PDF paper before chunking."""

    title: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    file_hash: str = Field(min_length=64, max_length=64)
    markdown: str = Field(min_length=1)
    page_count: int = Field(ge=1)
    parser_name: str = Field(min_length=1)
    parser_version: str = Field(min_length=1)
    blocks: tuple[ParsedBlock, ...] = ()
    metadata: dict[str, MetadataScalar] = Field(default_factory=dict)


class ChunkDraft(StrictContract):
    """Unembedded chunk produced by MathAwareChunker."""

    chunk_index: int = Field(ge=0)
    content: str = Field(min_length=1)
    content_hash: str = Field(min_length=64, max_length=64)
    page_number: int = Field(ge=1)
    page_end: int | None = Field(default=None, ge=1)
    section_title: str | None = None
    chunk_type: ChunkType = ChunkType.TEXT
    token_count: int = Field(ge=1)
    metadata: dict[str, ChunkMetadataValue] = Field(default_factory=dict)


class EmbeddedChunk(StrictContract):
    """Chunk paired with its canonical-space vector embedding."""

    draft: ChunkDraft
    embedding: tuple[float, ...] = Field(min_length=1)
    embedding_model: str = Field(min_length=1)


class DocumentUpsert(StrictContract):
    """Payload for idempotent document insertion/update in GraphStore."""

    title: str = Field(min_length=1)
    file_hash: str = Field(min_length=64, max_length=64)
    source: DocumentSource
    storage_path: str | None = None
    pipeline_version: str = Field(min_length=1)
    metadata: dict[str, MetadataScalar] = Field(default_factory=dict)


class DocumentRecord(StrictContract):
    """Persisted document row returned from GraphStore."""

    id: str = Field(min_length=1)
    title: str
    file_hash: str = Field(min_length=64, max_length=64)
    storage_path: str | None = None
    source: DocumentSource
    pipeline_version: str
    metadata: dict[str, MetadataScalar] = Field(default_factory=dict)
    created_at: datetime | None = None


class StoredChunk(StrictContract):
    """Persisted chunk row returned from GraphStore."""

    id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    chunk_index: int = Field(ge=0)
    content: str
    content_hash: str = Field(min_length=64, max_length=64)
    page_number: int = Field(ge=1)
    page_end: int | None = None
    section_title: str | None = None
    chunk_type: ChunkType
    token_count: int = Field(ge=1)
    embedding_model: str | None = None
    metadata: dict[str, ChunkMetadataValue] = Field(default_factory=dict)


class IngestRequest(StrictContract):
    """Request passed to ResearchStudioService.ingest() or IngestionPipeline.run()."""

    paths: tuple[Path, ...] = ()
    reindex_stale: bool = False
    dry_run: bool = False
    skip_kg: bool = False
    from_supabase_storage: bool = False


class DocumentIngestOutcome(StrictContract):
    """Per-document result emitted inside IngestReport."""

    file_name: str
    file_hash: str
    doc_id: str | None = None
    status: IngestionStatus
    stage_reached: IngestionStage
    chunks_written: int = 0
    entities_written: int = 0
    edges_written: int = 0
    edges_dropped_ungrounded: int = 0
    error: str | None = None


class IngestReport(StrictContract):
    """Aggregate summary of an ingestion run."""

    outcomes: tuple[DocumentIngestOutcome, ...]
    pipeline_version: str
    total_files: int
    completed: int
    skipped: int
    failed: int
