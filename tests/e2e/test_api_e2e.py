"""End-to-end FastAPI API and SSE streaming tests backed by ResearchStudioService fakes."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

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
from ssm_studio.core.contracts.kg import (
    KGEntityDraft,
    KGEntityType,
    KGEntityUpsert,
)
from ssm_studio.core.contracts.protocols import PdfParser
from ssm_studio.core.service import ResearchStudioService, ServiceDeps
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.extractor import StructuredKGExtractor
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from ssm_studio.ingestion.pipeline import IngestionDeps, IngestionPipeline
from ssm_studio.interfaces.api.app import create_app
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


class _MiniPdfParser:
    name = "mini-fake"
    version = "v1"

    async def parse(self, pdf_path: Path, *, file_hash: str) -> ParsedDocument:
        return ParsedDocument(
            title=pdf_path.stem,
            source_path=str(pdf_path),
            file_hash=file_hash,
            markdown="# 1. Intro\n\nHiPPO projects onto Legendre polynomials.",
            page_count=1,
            parser_name=self.name,
            parser_version=self.version,
            blocks=(
                ParsedBlock(
                    block_type=ChunkType.TEXT,
                    content="HiPPO projects onto Legendre polynomials.",
                    page_number=1,
                    section_title="1. Intro",
                ),
            ),
        )


async def _build_api_app(
    test_settings: Settings,
    tmp_path: Path,
) -> tuple[object, InMemoryGraphStore]:
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir()
    (papers_dir / "hippo.pdf").write_bytes(b"%PDF-1.4 hippo fixture")
    settings = test_settings.model_copy(
        update={"ingestion": IngestionSettings(papers_dir=papers_dir)}
    )

    store = InMemoryGraphStore()
    embedder = ConceptSemanticEmbedder(dimensions=768)
    await store.ensure_embedding_space(embedder.fingerprint)

    doc_m2, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("api-m2"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    txt = "Mamba-2 formulates State Space Duality (SSD): $$Y = (L \\circ (Q K^T)) V$$."
    vec = (await embedder.embed_documents([txt]))[0]
    c_m2 = (
        await store.upsert_chunks(
            doc_m2.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=txt,
                        content_hash=sha256_text(txt),
                        page_number=4,
                        section_title="3. SSD",
                        chunk_type=ChunkType.EQUATION,
                        token_count=24,
                    ),
                    embedding=tuple(vec),
                    embedding_model=embedder.fingerprint.model,
                )
            ],
        )
    )[0]
    e_m2 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(
                name="Mamba-2", entity_type=KGEntityType.ARCHITECTURE, aliases=("SSD",)
            ),
            normalized_name=normalize_entity_name("Mamba-2"),
        )
    )
    await store.record_entity_mention(entity_id=e_m2.id, chunk_id=c_m2.id)

    fast = ScriptedChatProvider(
        [
            json.dumps(
                {
                    "intent": "QA",
                    "confidence": 0.96,
                    "target_papers": ["Mamba-2"],
                    "target_entities": ["Mamba-2"],
                    "rewritten_query": "Mamba-2 State Space Duality",
                    "used_fallback": False,
                }
            ),
            json.dumps(
                {
                    "intent": "QA",
                    "confidence": 0.94,
                    "target_papers": ["Mamba-2"],
                    "target_entities": ["Mamba-2"],
                    "rewritten_query": "Mamba-2 SSD",
                    "used_fallback": False,
                }
            ),
        ],
        model_name="fast-api",
    )
    cloud = ScriptedChatProvider(
        [
            "Mamba-2 links SSMs and attention via SSD [C1].",
            "Mamba-2 defines State Space Duality [C1].",
        ],
        model_name="cloud-api",
        provider_kind=ProviderKind.CLOUD,
    )
    gateway = ModelGateway(
        settings.llm,
        providers={
            ModelProfileName.LOCAL_FAST: fast,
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
    parser: PdfParser = _MiniPdfParser()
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
    service = ResearchStudioService.from_deps(
        settings,
        ServiceDeps(
            pipeline=pipeline,
            retriever=retriever,
            workflow=workflow,
            store=store,
        ),
    )
    return create_app(service=service, mount_ui=False), store


async def test_api_endpoints_sse_stream_and_telemetry_persistence(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    app, store = await _build_api_app(test_settings, tmp_path)
    transport = httpx.ASGITransport(app=app)  # type: ignore[arg-type]

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Health
        r_health = await client.get("/v1/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        # 2. Ingest + Documents
        r_ingest = await client.post("/v1/ingest", json={})
        assert r_ingest.status_code == 200
        assert r_ingest.json()["completed"] == 1

        r_docs = await client.get("/v1/documents")
        assert r_docs.status_code == 200
        assert len(r_docs.json()) == 2

        # 3. Search GraphRAG
        r_search = await client.post(
            "/v1/search",
            json={"query": {"text": "State Space Duality", "target_entities": ["Mamba-2"]}},
        )
        assert r_search.status_code == 200
        assert r_search.json()["empty"] is False

        # 4. Sync Run -> persists telemetry
        r_run = await client.post("/v1/run", json={"query": "What is State Space Duality?"})
        assert r_run.status_code == 200
        run_data = r_run.json()
        assert run_data["intent"] == "QA"
        assert run_data["verification"]["passed"] is True
        assert len(store.telemetry_events) > 0

        # 5. SSE Stream -> exact StudioEvent order + persists telemetry
        events_before = len(store.telemetry_events)
        async with client.stream(
            "POST",
            "/v1/run/stream",
            json={"query": "Explain Mamba-2 SSD"},
        ) as resp:
            assert resp.status_code == 200
            body_text = (await resp.aread()).decode("utf-8")

        parsed_events: list[tuple[str, dict[str, object]]] = []
        cur_event = ""
        for line in body_text.splitlines():
            if line.startswith("event:"):
                cur_event = line.split(":", maxsplit=1)[1].strip()
            elif line.startswith("data:"):
                raw_json = line.split(":", maxsplit=1)[1].strip()
                parsed_events.append((cur_event, json.loads(raw_json)))

        event_types = [ev_type for ev_type, _ in parsed_events]
        assert "node_started" in event_types
        assert "node_finished" in event_types
        assert "retrieval_summary" in event_types
        assert "verification_result" in event_types
        assert event_types[-1] == "final"
        assert len(store.telemetry_events) > events_before

        # 6. Telemetry summary reflects both runs
        r_tel = await client.get("/v1/telemetry/summary")
        assert r_tel.status_code == 200
        summary = r_tel.json()
        assert summary["total_runs"] == 2
        assert summary["local_calls"] >= 2
        assert summary["cloud_calls"] >= 2
        assert summary["tokens_saved_by_pruner"] >= 0


async def test_api_error_mapping_for_unconfigured_service(test_settings: Settings) -> None:
    service = ResearchStudioService(test_settings)
    app = create_app(service=service, mount_ui=False)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/v1/run", json={"query": "hello"})
        assert res.status_code == 503
        payload = res.json()
        assert payload["code"] == "CONFIGURATION_ERROR"
