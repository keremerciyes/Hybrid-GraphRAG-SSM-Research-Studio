"""End-to-end Phase 1 integration test: fixture PDF -> IngestionPipeline -> PostgresGraphStore."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol, cast

import pymupdf
from scripts.apply_migrations import apply_migrations

from ssm_studio.core.config import IngestionSettings, Settings
from ssm_studio.core.contracts.documents import IngestionStage, IngestionStatus, IngestRequest
from ssm_studio.core.contracts.retrieval import HybridSearchParams
from ssm_studio.graphrag.store.postgres import PostgresGraphStore
from ssm_studio.ingestion.kg.extractor import StructuredKGExtractor
from ssm_studio.ingestion.parsers.pymupdf4llm_parser import PyMuPDF4LLMParser
from ssm_studio.ingestion.pipeline import IngestionDeps, IngestionPipeline
from tests.fakes.embedder import HashEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.integration.test_graph_store_rpcs import _reset_db


class _PageProto(Protocol):
    def insert_text(self, point: tuple[float, float], text: str) -> object: ...


class _DocProto(Protocol):
    def new_page(self) -> _PageProto: ...
    def save(self, filename: str) -> None: ...
    def close(self) -> None: ...


class _PyMuPdfProto(Protocol):
    def open(self) -> _DocProto: ...


async def test_ingestion_pipeline_postgres_e2e_and_resume(
    require_postgres: str,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    await _reset_db(require_postgres)
    await apply_migrations(require_postgres, bootstrap_test_roles=True)

    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    pdf_path = papers_dir / "mamba_e2e.pdf"
    doc = cast(_PyMuPdfProto, pymupdf).open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        (
            "# 1. Selective SSM\n\n"
            "Mamba introduces selective scan over S4 state matrices.\n\n"
            "$$h_t = \\bar{A} h_{t-1} + \\bar{B} x_t$$"
        ),
    )
    doc.save(str(pdf_path))
    doc.close()

    settings = test_settings.model_copy(
        update={"ingestion": IngestionSettings(papers_dir=papers_dir)}
    )
    store = PostgresGraphStore(require_postgres)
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
                    "weight": 0.9,
                    "evidence_quote": "Mamba introduces selective scan over S4",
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

    await store.connect()
    try:
        r1 = await pipeline.run(IngestRequest())
        assert r1.completed == 1
        assert r1.outcomes[0].chunks_written >= 1
        assert r1.outcomes[0].edges_written == 1

        # Re-ingest is a no-op
        r2 = await pipeline.run(IngestRequest())
        assert r2.skipped == 1

        # Simulate mid-stage crash after EMBEDDED -> resume completes without duplicating chunks
        doc_id = r1.outcomes[0].doc_id
        assert doc_id is not None
        await store.record_ingestion_stage(
            doc_id, IngestionStage.EMBEDDED, IngestionStatus.COMPLETED
        )
        r3 = await pipeline.run(IngestRequest())
        assert r3.completed == 1
        assert r3.outcomes[0].chunks_written == 0

        q_vec = await embedder.embed_query("selective scan S4")
        hits = await store.hybrid_search_chunks(
            HybridSearchParams(query_embedding=tuple(q_vec), query_text="selective scan")
        )
        assert hits
    finally:
        await store.close()
