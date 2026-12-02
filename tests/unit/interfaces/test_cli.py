"""Unit tests for the thin Typer CLI adapter (`studio`)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from typer.testing import CliRunner

from ssm_studio.agents.deps import NodeDeps
from ssm_studio.agents.graph import StudioWorkflowRunner
from ssm_studio.core.config import IngestionSettings, Settings
from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkType,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
    ParsedBlock,
    ParsedDocument,
)
from ssm_studio.core.contracts.kg import KGEntityDraft, KGEntityType, KGEntityUpsert
from ssm_studio.core.contracts.protocols import PdfParser
from ssm_studio.core.service import ResearchStudioService, ServiceDeps
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.extractor import StructuredKGExtractor
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from ssm_studio.ingestion.pipeline import IngestionDeps, IngestionPipeline
from ssm_studio.interfaces.cli import create_cli_app
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore

_RUNNER = CliRunner()


class _FakePdfParser:
    name = "fake-cli"
    version = "1.0"

    async def parse(self, pdf_path: Path, *, file_hash: str) -> ParsedDocument:
        return ParsedDocument(
            title=pdf_path.stem,
            source_path=str(pdf_path),
            file_hash=file_hash,
            markdown="# Intro\n\nState Space Duality block content.",
            page_count=1,
            parser_name=self.name,
            parser_version=self.version,
            blocks=(
                ParsedBlock(
                    block_type=ChunkType.TEXT,
                    content="State Space Duality block content.",
                    page_number=1,
                    section_title="Intro",
                ),
            ),
        )


def _seed_service(
    base_settings: Settings,
    tmp_path: Path,
    fast_responses: list[str | Exception],
    cloud_responses: list[str | Exception],
) -> ResearchStudioService:
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir(parents=True, exist_ok=True)
    (papers_dir / "S4.pdf").write_bytes(b"%PDF-1.4\ns4")
    settings = base_settings.model_copy(
        update={
            "ingestion": IngestionSettings(
                papers_dir=papers_dir,
                parser="pymupdf4llm",
            )
        }
    )

    store = InMemoryGraphStore()
    embedder = ConceptSemanticEmbedder(dimensions=768)

    async def _seed() -> None:
        await store.ensure_embedding_space(embedder.fingerprint)
        doc, _ = await store.upsert_document(
            DocumentUpsert(
                title="Mamba-2 Paper",
                file_hash=sha256_text("cli-mamba2"),
                source=DocumentSource.LOCAL,
                pipeline_version="v1",
            )
        )
        txt = "Mamba-2 State Space Duality (SSD): $$Y = (L \\circ (Q K^T)) V$$."
        vec = (await embedder.embed_documents([txt]))[0]
        chunk = (
            await store.upsert_chunks(
                doc.id,
                [
                    EmbeddedChunk(
                        draft=ChunkDraft(
                            chunk_index=0,
                            content=txt,
                            content_hash=sha256_text(txt),
                            page_number=4,
                            section_title="3. SSD",
                            chunk_type=ChunkType.EQUATION,
                            token_count=20,
                        ),
                        embedding=tuple(vec),
                        embedding_model=embedder.fingerprint.model,
                    )
                ],
            )
        )[0]
        ent = await store.upsert_entity(
            KGEntityUpsert(
                draft=KGEntityDraft(
                    name="Mamba-2",
                    entity_type=KGEntityType.ARCHITECTURE,
                    aliases=("SSD",),
                ),
                normalized_name=normalize_entity_name("Mamba-2"),
            )
        )
        await store.record_entity_mention(entity_id=ent.id, chunk_id=chunk.id)

    asyncio.run(_seed())

    fast = ScriptedChatProvider(
        fast_responses,
        model_name="fast-cli",
        provider_kind=ProviderKind.LOCAL,
    )
    coder = ScriptedChatProvider(
        [
            "```python\n"
            "import torch\n"
            "import torch.nn as nn\n\n"
            "class SelectiveScan(nn.Module):\n"
            "    def forward(self, x: torch.Tensor) -> torch.Tensor:\n"
            "        return x\n"
            "```\n\nImplemented SelectiveScan [C1].\n"
        ],
        model_name="coder-cli",
        provider_kind=ProviderKind.LOCAL,
    )
    cloud = ScriptedChatProvider(
        cloud_responses,
        model_name="cloud-cli",
        provider_kind=ProviderKind.CLOUD,
    )
    gateway = ModelGateway(
        settings.llm,
        providers={
            ModelProfileName.LOCAL_FAST: fast,
            ModelProfileName.LOCAL_CODER: coder,
            ModelProfileName.CLOUD_STRONG: cloud,
        },
    )
    retriever = HybridGraphRetriever(store=store, embedder=embedder)
    pruner = ContextPruner(token_counter=CalibratedTokenCounter())
    workflow = StudioWorkflowRunner(
        NodeDeps(
            settings=settings,
            gateway=gateway,
            retriever=retriever,
            pruner=pruner,
            prompts=PromptBuilder(),
        )
    )
    parser: PdfParser = _FakePdfParser()
    kg_extractor = StructuredKGExtractor(
        ScriptedChatProvider([json.dumps({"entities": [], "edges": []})]),
        cache_root=tmp_path / "kg_cache",
    )
    pipeline = IngestionPipeline(
        settings,
        IngestionDeps(
            store=store,
            embedder=embedder,
            parser=parser,
            kg_extractor=kg_extractor,
        ),
    )
    return ResearchStudioService.from_deps(
        settings,
        ServiceDeps(
            pipeline=pipeline,
            retriever=retriever,
            workflow=workflow,
            store=store,
        ),
    )


def test_cli_ingest_search_doctor_and_ask(test_settings: Settings, tmp_path: Path) -> None:
    triage_qa = json.dumps(
        {
            "intent": "QA",
            "confidence": 0.95,
            "target_papers": ["Mamba-2"],
            "target_entities": ["Mamba-2"],
            "rewritten_query": "Mamba-2 State Space Duality",
            "used_fallback": False,
        }
    )

    def _factory() -> ResearchStudioService:
        return _seed_service(
            test_settings,
            tmp_path,
            fast_responses=[triage_qa],
            cloud_responses=["Mamba-2 connects SSMs with attention via SSD [C1]."],
        )

    app = create_cli_app(service_factory=_factory)

    res_doctor = _RUNNER.invoke(app, ["doctor"])
    assert res_doctor.exit_code == 0, res_doctor.output
    assert "embedding_space" in res_doctor.output

    res_ingest = _RUNNER.invoke(app, ["ingest", "--reindex-stale", "--dry-run"])
    assert res_ingest.exit_code == 0, res_ingest.output
    assert "S4.pdf" in res_ingest.output

    res_search = _RUNNER.invoke(app, ["search", "State Space Duality", "--top-k", "5"])
    assert res_search.exit_code == 0, res_search.output
    assert "Mamba-2" in res_search.output

    res_ask = _RUNNER.invoke(app, ["ask", "What is State Space Duality?", "--coder", "cloud"])
    assert res_ask.exit_code == 0, res_ask.output
    assert "[C1]" in res_ask.output
    assert "Mamba-2 Paper" in res_ask.output


def test_cli_compare_codegen_and_error_handling(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    def _factory() -> ResearchStudioService:
        return _seed_service(
            test_settings,
            tmp_path,
            fast_responses=[],
            cloud_responses=[
                "S4 uses DPLR while Mamba-2 uses State Space Duality [C1].",
                "S4 and Mamba-2 both express linear recurrences [C1].",
            ],
        )

    app = create_cli_app(service_factory=_factory)

    res_cmp = _RUNNER.invoke(app, ["compare", "S4", "Mamba-2", "--focus", "recurrence"])
    assert res_cmp.exit_code == 0, res_cmp.output
    assert "[C1]" in res_cmp.output

    res_code = _RUNNER.invoke(app, ["codegen", "selective scan block", "--coder", "local"])
    assert res_code.exit_code == 0, res_code.output
    assert "SelectiveScan" in res_code.output

    res_bad_cmp = _RUNNER.invoke(app, ["compare", "S4"])
    assert res_bad_cmp.exit_code != 0

    broken_app = create_cli_app(service_factory=lambda: ResearchStudioService(test_settings))
    res_err = _RUNNER.invoke(broken_app, ["search", "HiPPO"])
    assert res_err.exit_code == 1
    assert "not configured" in res_err.output.lower()
