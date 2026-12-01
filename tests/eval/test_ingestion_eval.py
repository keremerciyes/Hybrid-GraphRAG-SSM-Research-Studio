"""Phase 1 ingestion eval suite (chunk integrity, grounding precision, idempotency)."""

from __future__ import annotations

import json
from pathlib import Path

from ssm_studio.core.config import IngestionSettings, Settings
from ssm_studio.core.contracts.documents import (
    ChunkType,
    IngestRequest,
    ParsedBlock,
    ParsedDocument,
)
from ssm_studio.ingestion.chunking.chunker import MathAwareChunker
from ssm_studio.ingestion.hashing import sha256_file, sha256_text
from ssm_studio.ingestion.kg.extractor import StructuredKGExtractor
from ssm_studio.ingestion.pipeline import IngestionDeps, IngestionPipeline
from tests.fakes.embedder import HashEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore

# Recorded Phase 1 thresholds (never lower silently; update walkthrough if changed)
MIN_EQUATION_INTEGRITY = 1.0
MIN_MONOTONIC_PAGE_RATE = 1.0
MIN_KG_GROUNDING_PRECISION = 0.95
MIN_REINGEST_NOOP_RATE = 1.0


async def test_phase1_ingestion_eval_thresholds(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    pdf_path = papers_dir / "ssm_eval_fixture.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fixture bytes for deterministic hash")

    blocks = (
        ParsedBlock(
            block_type=ChunkType.TEXT,
            content=(
                "# 1. Structured State Spaces\n\n"
                "HiPPO projects history onto orthogonal polynomials."
            ),
            page_number=1,
        ),
        ParsedBlock(
            block_type=ChunkType.TEXT,
            content="$$\n\\dot{x}(t) = A x(t) + B u(t) \\tag{1}\n$$",
            page_number=2,
        ),
        ParsedBlock(
            block_type=ChunkType.TEXT,
            content=(
                "Mamba-2 introduces State Space Duality (SSD) extending Mamba "
                "using semiseparable blocks."
            ),
            page_number=3,
        ),
        ParsedBlock(
            block_type=ChunkType.TEXT,
            content="\\begin{align}\nY &= (L \\circ (Q K^T)) V \\tag{2}\n\\end{align}",
            page_number=3,
        ),
    )

    class _FixtureParser:
        name = "fixture"
        version = "v1"

        async def parse(self, path: Path, *, file_hash: str) -> ParsedDocument:
            _ = path
            md = "\n\n".join(b.content for b in blocks)
            return ParsedDocument(
                title="SSM Eval Fixture",
                source_path=str(pdf_path),
                file_hash=file_hash,
                markdown=md,
                page_count=3,
                parser_name=self.name,
                parser_version=self.version,
                blocks=blocks,
            )

    parsed = await _FixtureParser().parse(pdf_path, file_hash=sha256_file(pdf_path))
    chunks = MathAwareChunker(max_tokens=120).chunk(parsed)

    # 1. Equation block integrity == 100%
    expected_eq_snippets = [
        "\\dot{x}(t) = A x(t) + B u(t)",
        "Y &= (L \\circ (Q K^T)) V",
    ]
    intact = sum(1 for snippet in expected_eq_snippets if any(snippet in c.content for c in chunks))
    integrity = intact / len(expected_eq_snippets)
    assert integrity >= MIN_EQUATION_INTEGRITY

    # 2. Monotonic page attribution == 100%
    pages = [c.page_number for c in chunks]
    assert (1.0 if pages == sorted(pages) else 0.0) >= MIN_MONOTONIC_PAGE_RATE

    # 3. KG grounding precision >= 0.95 (valid edges accepted, hallucinated edge dropped)
    # Recorded fixture returns 1 valid + 1 fabricated edge; grounding must keep ONLY valid ones.
    valid_response = json.dumps(
        {
            "entities": [
                {"name": "Mamba-2", "entity_type": "Architecture", "aliases": ["SSD"]},
                {"name": "Mamba", "entity_type": "Architecture", "aliases": []},
            ],
            "edges": [
                {
                    "source_name": "Mamba-2",
                    "source_type": "Architecture",
                    "target_name": "Mamba",
                    "target_type": "Architecture",
                    "relation_type": "EXTENDS",
                    "weight": 0.95,
                    "evidence_quote": "State Space Duality (SSD) extending Mamba",
                },
                {
                    "source_name": "Mamba-2",
                    "source_type": "Architecture",
                    "target_name": "LSTM",
                    "target_type": "Architecture",
                    "relation_type": "REPLACES",
                    "weight": 0.8,
                    "evidence_quote": "Fabricated claim not present in any chunk.",
                },
            ],
        }
    )
    empty_response = json.dumps({"entities": [], "edges": []})
    scripted_responses = [
        valid_response if "State Space Duality" in c.content else empty_response for c in chunks
    ]
    extractor = StructuredKGExtractor(
        ScriptedChatProvider(scripted_responses),
        cache_root=tmp_path / "kg_cache",
    )

    store = InMemoryGraphStore()
    settings = test_settings.model_copy(
        update={"ingestion": IngestionSettings(papers_dir=papers_dir)}
    )
    pipeline = IngestionPipeline(
        settings,
        IngestionDeps(
            store=store,
            embedder=HashEmbedder(dimensions=768),
            parser=_FixtureParser(),
            kg_extractor=extractor,
        ),
    )

    report1 = await pipeline.run(IngestRequest())
    assert report1.completed == 1
    assert report1.outcomes[0].edges_written == 1
    assert report1.outcomes[0].edges_dropped_ungrounded == 1
    grounding_precision = sum(
        1 for e in store.edges if "State Space Duality" in e.evidence_quote
    ) / len(store.edges)
    assert grounding_precision >= MIN_KG_GROUNDING_PRECISION

    # 4. Re-ingest idempotency == 100% no-op
    chunk_count_before = len(store.chunks)
    edge_count_before = len(store.edges)
    report2 = await pipeline.run(IngestRequest())
    noop_rate = (
        1.0
        if (
            report2.skipped == 1
            and len(store.chunks) == chunk_count_before
            and len(store.edges) == edge_count_before
        )
        else 0.0
    )
    assert noop_rate >= MIN_REINGEST_NOOP_RATE
    _ = sha256_text("ok")
