"""Unit tests for IngestionPipeline idempotency, crash-resume, stale reindex, and service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol, cast

import pymupdf
import pytest

from ssm_studio.core.config import IngestionSettings, Settings
from ssm_studio.core.contracts.documents import (
    ChunkType,
    IngestionStage,
    IngestionStatus,
    IngestRequest,
    ParsedBlock,
    ParsedDocument,
)
from ssm_studio.core.errors import ConfigurationError
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.ingestion.hashing import sha256_file, sha256_text
from ssm_studio.ingestion.kg.extractor import StructuredKGExtractor
from ssm_studio.ingestion.parsers.pymupdf4llm_parser import PyMuPDF4LLMParser
from ssm_studio.ingestion.pipeline import IngestionDeps, IngestionPipeline
from tests.fakes.embedder import HashEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


class _PageProto(Protocol):
    def insert_text(self, point: tuple[float, float], text: str) -> object: ...


class _DocProto(Protocol):
    def new_page(self) -> _PageProto: ...
    def save(self, filename: str) -> None: ...
    def close(self) -> None: ...


class _PyMuPdfProto(Protocol):
    def open(self) -> _DocProto: ...


def _create_pdf(path: Path, text: str) -> None:
    doc = cast(_PyMuPdfProto, pymupdf).open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()


class _FakeParser:
    name = "fake"
    version = "v1"

    async def parse(self, pdf_path: Path, *, file_hash: str) -> ParsedDocument:
        md = (
            "# 1. Selective SSM\n\n"
            "Mamba extends S4 with input-dependent selection.\n\n"
            "$$\\bar{A} = \\exp(\\Delta A)$$"
        )
        return ParsedDocument(
            title=pdf_path.stem,
            source_path=str(pdf_path),
            file_hash=file_hash,
            markdown=md,
            page_count=1,
            parser_name=self.name,
            parser_version=self.version,
            blocks=(ParsedBlock(block_type=ChunkType.TEXT, content=md, page_number=1),),
        )


async def test_pipeline_ingest_idempotent_and_resume_after_crash(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    pdf_path = papers_dir / "mamba.pdf"
    _create_pdf(pdf_path, "Mamba extends S4 with input-dependent selection.")

    settings = test_settings.model_copy(
        update={"ingestion": IngestionSettings(papers_dir=papers_dir)}
    )
    store = InMemoryGraphStore()
    embedder = HashEmbedder(dimensions=768)
    kg_payload = json.dumps(
        {
            "entities": [
                {"name": "Mamba", "entity_type": "Architecture", "aliases": []},
                {"name": "S4", "entity_type": "Architecture", "aliases": []},
            ],
            "edges": [
                {
                    "source_name": "Mamba",
                    "source_type": "Architecture",
                    "target_name": "S4",
                    "target_type": "Architecture",
                    "relation_type": "EXTENDS",
                    "weight": 0.95,
                    "evidence_quote": "Mamba extends S4 with input-dependent selection.",
                }
            ],
        }
    )
    extractor = StructuredKGExtractor(
        ScriptedChatProvider([kg_payload]),
        cache_root=tmp_path / "kg_cache",
    )
    pipeline = IngestionPipeline(
        settings,
        IngestionDeps(
            store=store,
            embedder=embedder,
            parser=PyMuPDF4LLMParser(cache_root=tmp_path / "parse_cache"),
            kg_extractor=extractor,
        ),
    )

    service = ResearchStudioService(settings, pipeline=pipeline)
    report1 = await service.ingest(IngestRequest())
    assert report1.completed == 1
    assert report1.skipped == 0
    assert report1.outcomes[0].chunks_written >= 1
    assert report1.outcomes[0].edges_written == 1

    # Re-ingest is a strict no-op
    report2 = await service.ingest(IngestRequest())
    assert report2.skipped == 1
    assert report2.completed == 0
    assert len(store.chunks) == report1.outcomes[0].chunks_written

    # Simulate crash after EMBEDDED stage -> resume should skip re-chunking & complete KG
    doc_id = report1.outcomes[0].doc_id
    assert doc_id is not None
    await store.record_ingestion_stage(doc_id, IngestionStage.EMBEDDED, IngestionStatus.COMPLETED)
    extractor_resume = StructuredKGExtractor(
        ScriptedChatProvider([kg_payload]),
        cache_root=tmp_path / "kg_cache_2",
    )
    resumed_pipeline = IngestionPipeline(
        settings,
        IngestionDeps(
            store=store,
            embedder=embedder,
            parser=PyMuPDF4LLMParser(cache_root=tmp_path / "parse_cache"),
            kg_extractor=extractor_resume,
        ),
    )
    report3 = await resumed_pipeline.run(IngestRequest())
    assert report3.completed == 1
    assert report3.outcomes[0].chunks_written == 0  # reused existing chunks
    assert report3.outcomes[0].edges_written == 1


async def test_pipeline_dry_run_and_reindex_stale(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    pdf_path = papers_dir / "s4.pdf"
    _create_pdf(pdf_path, "S4 paper content.")
    settings = test_settings.model_copy(
        update={"ingestion": IngestionSettings(papers_dir=papers_dir)}
    )
    store = InMemoryGraphStore()
    embedder = HashEmbedder(dimensions=768)

    pipe_v1 = IngestionPipeline(
        settings,
        IngestionDeps(store=store, embedder=embedder, parser=_FakeParser()),
    )
    dry = await pipe_v1.run(IngestRequest(dry_run=True))
    assert dry.completed == 1
    assert len(store.documents) == 0

    await pipe_v1.run(IngestRequest(skip_kg=True))
    doc = await store.get_document_by_hash(sha256_file(pdf_path))
    assert doc is not None
    await store.update_document_pipeline_version(doc.id, sha256_text("older-version")[:12])

    # Without reindex_stale -> skipped; with reindex_stale -> re-processed
    skipped = await pipe_v1.run(IngestRequest(skip_kg=True, reindex_stale=False))
    assert skipped.skipped == 1
    reindexed = await pipe_v1.run(IngestRequest(skip_kg=True, reindex_stale=True))
    assert reindexed.completed == 1


async def test_service_ingest_without_pipeline_raises(test_settings: Settings) -> None:
    service = ResearchStudioService(test_settings)
    with pytest.raises(ConfigurationError, match="IngestionPipeline"):
        await service.ingest()
