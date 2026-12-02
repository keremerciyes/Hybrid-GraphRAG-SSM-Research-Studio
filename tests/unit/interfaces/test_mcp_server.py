"""Unit tests for the thin FastMCP server wrapper (`studio-mcp`)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from ssm_studio.agents.deps import NodeDeps
from ssm_studio.agents.graph import StudioWorkflowRunner
from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkType,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
)
from ssm_studio.core.contracts.kg import KGEntityDraft, KGEntityType, KGEntityUpsert
from ssm_studio.core.logs import configure_logging
from ssm_studio.core.service import ResearchStudioService, ServiceDeps
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from ssm_studio.interfaces.mcp_server import create_mcp_server
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


async def _build_mcp_test_service(settings: Settings) -> ResearchStudioService:
    store = InMemoryGraphStore()
    embedder = ConceptSemanticEmbedder(dimensions=768)
    await store.ensure_embedding_space(embedder.fingerprint)

    doc, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("mcp-mamba2"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    txt = "Mamba-2 proves State Space Duality (SSD) over structured matrices."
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
                        page_number=2,
                        section_title="2.1 SSD",
                        chunk_type=ChunkType.TEXT,
                        token_count=18,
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

    coder = ScriptedChatProvider(
        [
            "```python\n"
            "import torch\n"
            "import torch.nn as nn\n\n"
            "class SSDBlock(nn.Module):\n"
            "    def forward(self, x: torch.Tensor) -> torch.Tensor:\n"
            "        return x\n"
            "```\n\nSSDBlock module grounded in Mamba-2 [C1].\n"
        ],
        model_name="coder-mcp",
        provider_kind=ProviderKind.LOCAL,
    )
    cloud = ScriptedChatProvider(
        [
            "S4 uses DPLR structured kernels while Mamba-2 uses SSD block decomposition [C1].",
            "Grounded synthesis summarizing S4 vs Mamba-2 [C1].",
        ],
        model_name="cloud-mcp",
        provider_kind=ProviderKind.CLOUD,
    )
    gateway = ModelGateway(
        settings.llm,
        providers={
            ModelProfileName.LOCAL_FAST: ScriptedChatProvider([], model_name="fast-mcp"),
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
    return ResearchStudioService.from_deps(
        settings,
        ServiceDeps(retriever=retriever, workflow=workflow, store=store),
    )


async def test_mcp_tools_resources_and_clean_stdout(
    test_settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging()
    service = await _build_mcp_test_service(test_settings)
    mcp = create_mcp_server(service_factory=lambda: service)

    async with Client(mcp) as client:
        tools = await client.list_tools()
        tool_names = {tool.name for tool in tools}
        assert {"search_graphrag", "compare_papers", "generate_ssm_code"} <= tool_names

        resources = await client.read_resource("papers://list")
        docs = json.loads(str(getattr(resources[0], "text", "")))
        assert len(docs) == 1
        assert docs[0]["title"] == "Mamba-2 Paper"

        search_res = await client.call_tool(
            "search_graphrag",
            {"query": "State Space Duality", "top_k": 5, "max_hops": 2},
        )
        search_payload = search_res.structured_content
        assert search_payload is not None
        assert search_payload["empty"] is False
        assert len(search_payload["hits"]) >= 1

        cmp_res = await client.call_tool(
            "compare_papers",
            {"papers": ["S4", "Mamba-2"], "focus": "kernels"},
        )
        cmp_payload = cmp_res.structured_content
        assert cmp_payload is not None
        assert cmp_payload["verification_passed"] is True
        assert cmp_payload["citations"][0]["doc_title"] == "Mamba-2 Paper"

        code_res = await client.call_tool(
            "generate_ssm_code",
            {"spec": "Implement an SSDBlock module", "coder": "local"},
        )
        code_payload = code_res.structured_content
        assert code_payload is not None
        assert code_payload["verification_passed"] is True
        assert "SSDBlock" in code_payload["markdown"]

    assert capsys.readouterr().out == ""


async def test_mcp_maps_validation_and_studio_errors_cleanly(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    _ = tmp_path
    service = ResearchStudioService(test_settings)
    mcp = create_mcp_server(service_factory=lambda: service)

    async with Client(mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool("search_graphrag", {"query": "Mamba-2", "max_hops": 3})

        with pytest.raises(ToolError):
            await client.call_tool("compare_papers", {"papers": ["Mamba-2"]})

        with pytest.raises(ToolError, match="not configured"):
            await client.call_tool("search_graphrag", {"query": "Mamba-2"})
