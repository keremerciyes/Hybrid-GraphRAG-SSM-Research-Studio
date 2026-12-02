"""Opt-in live smoke tests for the full LangGraph workflow (QA and CODE_GEN)."""

from __future__ import annotations

import ast
import os

import httpx
import pytest

from ssm_studio.agents.deps import NodeDeps
from ssm_studio.agents.graph import StudioWorkflowRunner
from ssm_studio.agents.verification.code_checks import extract_code_blocks
from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.agents import Intent, StudioRequest
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkType,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
)
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.llm.embeddings import build_embedder
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.store import InMemoryGraphStore

pytestmark = pytest.mark.live


def _ollama_models() -> set[str] | None:
    try:
        resp = httpx.get("http://127.0.0.1:11434/api/tags", timeout=1.5)
        if resp.status_code != 200:
            return None
        return {str(m.get("name", "")) for m in resp.json().get("models", [])}
    except httpx.HTTPError:
        return None


async def test_live_agents_qa_and_codegen_smoke() -> None:
    pulled = _ollama_models()
    if pulled is None:
        pytest.skip("Ollama not reachable on 127.0.0.1:11434")

    settings = Settings()
    required_local = {
        settings.llm.local_fast.model,
        settings.llm.local_coder.model,
    }
    missing = [m for m in required_local if m not in pulled]
    if missing:
        pytest.skip(f"Ollama models {missing} not pulled yet — run scripts/ollama_setup.ps1")

    emb_model = settings.embedding.model
    if emb_model not in pulled and f"{emb_model}:latest" not in pulled:
        pytest.skip(
            f"Ollama embedding model '{emb_model}' not pulled yet — run scripts/ollama_setup.ps1"
        )

    store = InMemoryGraphStore()
    embedder = build_embedder(settings.embedding, store=store)
    doc, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("live-m2"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    txt = "Mamba-2 formulates State Space Duality (SSD): Y = (L circ (Q K^T)) V."
    vec = (await embedder.embed_documents([txt]))[0]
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

    gateway = ModelGateway.from_settings(settings)
    deps = NodeDeps(
        settings=settings,
        gateway=gateway,
        retriever=HybridGraphRetriever(store=store, embedder=embedder),
        pruner=ContextPruner(token_counter=CalibratedTokenCounter()),
        prompts=PromptBuilder(),
    )
    service = ResearchStudioService(settings, workflow=StudioWorkflowRunner(deps))

    code_res = await service.generate_ssm_code(
        "Write a minimal torch.nn.Module named SSDStub with a forward method."
    )
    blocks = extract_code_blocks(code_res.markdown)
    assert blocks
    ast.parse(blocks[0].code)

    cloud_key = settings.llm.cloud_strong.api_key.get_secret_value().strip()
    if cloud_key and cloud_key != "your-gemini-api-key" and os.environ.get("RUN_LIVE_CLOUD") == "1":
        qa_res = await service.run(
            StudioRequest(query="What is State Space Duality?", intent_override=Intent.QA)
        )
        assert qa_res.markdown.strip()
