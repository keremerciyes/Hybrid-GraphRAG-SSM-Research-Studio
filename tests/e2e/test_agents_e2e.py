"""End-to-end tests for the compiled LangGraph workflow through ResearchStudioService."""

from __future__ import annotations

import json

import pytest

from ssm_studio.agents.deps import NodeDeps
from ssm_studio.agents.graph import StudioWorkflowRunner
from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.agents import (
    Intent,
    SpecialistName,
    StudioRequest,
    VerificationIssueCode,
)
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkType,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
)
from ssm_studio.core.contracts.events import (
    FinalEvent,
    NodeFinishedEvent,
    RetrievalSummaryEvent,
    VerificationResultEvent,
)
from ssm_studio.core.contracts.kg import (
    KGEdgeInsert,
    KGEntityDraft,
    KGEntityType,
    KGEntityUpsert,
    KGRelationType,
)
from ssm_studio.core.errors import ConfigurationError
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


async def _build_service(
    test_settings: Settings,
    *,
    fast_responses: list[str] | None = None,
    coder_responses: list[str] | None = None,
    cloud_responses: list[str] | None = None,
) -> tuple[
    ResearchStudioService,
    ScriptedChatProvider,
    ScriptedChatProvider,
    ScriptedChatProvider,
]:
    store = InMemoryGraphStore()
    embedder = ConceptSemanticEmbedder(dimensions=768)
    await store.ensure_embedding_space(embedder.fingerprint)

    doc_s4, _ = await store.upsert_document(
        DocumentUpsert(
            title="S4 Paper",
            file_hash=sha256_text("e2e-s4"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    doc_m2, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("e2e-m2"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    t_s4 = "S4 uses Diagonal Plus Low-Rank parameterization: $$\\dot{x}(t) = A x(t) + B u(t)$$."
    t_m2 = "Mamba-2 formulates State Space Duality (SSD): $$Y = (L \\circ (Q K^T)) V$$."
    vecs = await embedder.embed_documents([t_s4, t_m2])
    c_s4 = (
        await store.upsert_chunks(
            doc_s4.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=t_s4,
                        content_hash=sha256_text(t_s4),
                        page_number=3,
                        section_title="3. DPLR",
                        chunk_type=ChunkType.EQUATION,
                        token_count=24,
                    ),
                    embedding=tuple(vecs[0]),
                    embedding_model=embedder.fingerprint.model,
                )
            ],
        )
    )[0]
    c_m2 = (
        await store.upsert_chunks(
            doc_m2.id,
            [
                EmbeddedChunk(
                    draft=ChunkDraft(
                        chunk_index=0,
                        content=t_m2,
                        content_hash=sha256_text(t_m2),
                        page_number=4,
                        section_title="3. SSD",
                        chunk_type=ChunkType.EQUATION,
                        token_count=24,
                    ),
                    embedding=tuple(vecs[1]),
                    embedding_model=embedder.fingerprint.model,
                )
            ],
        )
    )[0]

    e_s4 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(name="S4", entity_type=KGEntityType.ARCHITECTURE),
            normalized_name=normalize_entity_name("S4"),
        )
    )
    e_m2 = await store.upsert_entity(
        KGEntityUpsert(
            draft=KGEntityDraft(
                name="Mamba-2", entity_type=KGEntityType.ARCHITECTURE, aliases=("SSD",)
            ),
            normalized_name=normalize_entity_name("Mamba-2"),
        )
    )
    await store.record_entity_mention(entity_id=e_s4.id, chunk_id=c_s4.id)
    await store.record_entity_mention(entity_id=e_m2.id, chunk_id=c_m2.id)
    await store.upsert_edge(
        KGEdgeInsert(
            source_entity_id=e_m2.id,
            target_entity_id=e_s4.id,
            relation_type=KGRelationType.EXTENDS,
            weight=0.95,
            source_chunk_id=c_m2.id,
            evidence_quote=t_m2,
            extractor_model="test",
        )
    )

    fast = ScriptedChatProvider(fast_responses or [], model_name="fast-e2e")
    coder = ScriptedChatProvider(coder_responses or [], model_name="coder-e2e")
    cloud = ScriptedChatProvider(cloud_responses or [], model_name="cloud-e2e")
    gateway = ModelGateway(
        test_settings.llm,
        providers={
            ModelProfileName.LOCAL_FAST: fast,
            ModelProfileName.LOCAL_CODER: coder,
            ModelProfileName.CLOUD_STRONG: cloud,
        },
    )
    deps = NodeDeps(
        settings=test_settings,
        gateway=gateway,
        retriever=HybridGraphRetriever(store=store, embedder=embedder),
        pruner=ContextPruner(token_counter=CalibratedTokenCounter()),
        prompts=PromptBuilder(),
    )
    runner = StudioWorkflowRunner(deps)
    return ResearchStudioService(test_settings, workflow=runner), fast, coder, cloud


async def test_e2e_all_four_intents_and_streaming_events(test_settings: Settings) -> None:
    unconfigured = ResearchStudioService(test_settings)
    with pytest.raises(ConfigurationError):
        await unconfigured.run(StudioRequest(query="Explain Mamba-2"))

    # 1. QA intent + streaming
    svc_qa, _, _, _ = await _build_service(
        test_settings,
        fast_responses=[
            json.dumps(
                {
                    "intent": "QA",
                    "confidence": 0.95,
                    "target_papers": ["Mamba-2"],
                    "target_entities": ["Mamba-2"],
                    "rewritten_query": "State Space Duality SSD",
                    "used_fallback": False,
                }
            )
        ],
        cloud_responses=["Mamba-2 connects SSMs via SSD [C1]."],
    )
    events = [e async for e in svc_qa.stream(StudioRequest(query="Explain Mamba-2 SSD"))]
    finished_nodes = [e.node for e in events if isinstance(e, NodeFinishedEvent)]
    assert finished_nodes == ["triage", "retrieve", "prune", "tech_doc", "verifier", "finalize"]
    assert any(isinstance(e, RetrievalSummaryEvent) for e in events)
    assert any(isinstance(e, VerificationResultEvent) and e.report.passed for e in events)
    final_ev = next(e for e in events if isinstance(e, FinalEvent))
    assert final_ev.response.intent == Intent.QA
    assert [c.ref for c in final_ev.response.citations] == ["C1"]

    # 2. PAPER_DIFF via compare_papers convenience method
    svc_diff, _, _, _ = await _build_service(
        test_settings,
        cloud_responses=[
            "S4 uses DPLR [C2], whereas Mamba-2 uses SSD [C1].",
            "## Paper Comparison\nS4 vs Mamba-2 [C1][C2].",
        ],
    )
    diff_res = await svc_diff.compare_papers(["S4", "Mamba-2"], focus="complexity")
    assert diff_res.intent == Intent.PAPER_DIFF
    assert [e.node for e in diff_res.trace] == [
        "triage",
        "retrieve",
        "prune",
        "comparator",
        "tech_doc",
        "verifier",
        "finalize",
    ]
    assert diff_res.verification.passed is True

    # 3. CODE_GEN via generate_ssm_code convenience method
    svc_code, _, _, _ = await _build_service(
        test_settings,
        coder_responses=[
            "Implemented SSD block [C1]:\n"
            "```python\nimport torch\nimport torch.nn as nn\n"
            "class SSDBlock(nn.Module):\n    def forward(self, x):\n        return x\n```"
        ],
    )
    code_res = await svc_code.generate_ssm_code("Build an SSDBlock nn.Module")
    assert code_res.intent == Intent.CODE_GEN
    assert code_res.verification.passed is True
    assert SpecialistName.CODE_ARCHITECT in code_res.artifacts

    # 4. DOC_GEN full pipeline: comparator -> code_architect -> tech_doc -> verifier -> finalize
    svc_doc, _, _, _ = await _build_service(
        test_settings,
        fast_responses=[
            json.dumps(
                {
                    "intent": "DOC_GEN",
                    "confidence": 0.92,
                    "target_papers": ["S4", "Mamba-2"],
                    "target_entities": ["S4", "Mamba-2"],
                    "rewritten_query": "Document S4 and Mamba-2 with PyTorch SSD block",
                    "used_fallback": False,
                }
            )
        ],
        coder_responses=[
            "Code [C1]:\n```python\nimport torch.nn as nn\n"
            "class SSDLayer(nn.Module):\n    def forward(self, x):\n        return x\n```"
        ],
        cloud_responses=[
            "Comparison [C1][C2].",
            "## Architecture Doc\nOverview [C1][C2]\n```mermaid\nflowchart TD\n"
            '    A["S4 (DPLR)"] --> B["Mamba-2 (SSD)"]\n```',
        ],
    )
    doc_res = await svc_doc.run(
        StudioRequest(query="Write technical documentation for S4 and Mamba-2")
    )
    assert doc_res.intent == Intent.DOC_GEN
    assert [e.node for e in doc_res.trace] == [
        "triage",
        "retrieve",
        "prune",
        "comparator",
        "code_architect",
        "tech_doc",
        "verifier",
        "finalize",
    ]
    assert doc_res.verification.passed is True


async def test_e2e_verifier_syntax_retry_and_unknown_citation_repair(
    test_settings: Settings,
) -> None:
    # Code syntax error on attempt 1 -> feedback injected -> corrected on retry 1
    svc_fix, _, coder, _ = await _build_service(
        test_settings,
        coder_responses=[
            "Draft 1 [C1]:\n```python\ndef broken(:\n    pass\n```",
            "Draft 2 [C1]:\n```python\nimport torch.nn as nn\n"
            "class FixedBlock(nn.Module):\n    def forward(self, x):\n        return x\n```",
        ],
    )
    res_fix = await svc_fix.generate_ssm_code("Build FixedBlock")
    assert res_fix.verification.passed is True
    assert res_fix.retry_count == 1
    assert res_fix.artifacts[SpecialistName.CODE_ARCHITECT].attempt == 2
    assert "FixedBlock" in res_fix.markdown
    assert "SYNTAX_ERROR" in coder.recorded_requests[1].prompt.dynamic_suffix[-1].content

    # Unknown [C9] citation caught and repaired on retry 1
    svc_cit, _, _, cloud = await _build_service(
        test_settings,
        fast_responses=[
            json.dumps(
                {
                    "intent": "QA",
                    "confidence": 0.9,
                    "target_entities": ["Mamba-2"],
                    "rewritten_query": "Mamba-2 SSD",
                    "used_fallback": False,
                }
            )
        ],
        cloud_responses=[
            "Mamba-2 uses SSD [C9].",
            "Mamba-2 uses SSD [C1].",
        ],
    )
    res_cit = await svc_cit.run(StudioRequest(query="Explain Mamba-2 SSD"))
    assert res_cit.verification.passed is True
    assert res_cit.retry_count == 1
    assert "UNKNOWN_CITATION" in cloud.recorded_requests[1].prompt.dynamic_suffix[-1].content


async def test_e2e_persistent_forbidden_construct_caps_at_two_retries(
    test_settings: Settings,
) -> None:
    bad_code = (
        "Attempt [C1]:\n```python\nimport subprocess\nimport torch.nn as nn\n"
        "class Bad(nn.Module):\n    def forward(self, x):\n        return x\n```"
    )
    svc_bad, _, _, _ = await _build_service(
        test_settings,
        coder_responses=[bad_code, bad_code, bad_code],
    )
    res_bad = await svc_bad.generate_ssm_code("Build Bad block")
    assert res_bad.retry_count == 2
    assert res_bad.verification.passed is False
    assert "verification_failed_after_max_retries" in res_bad.degraded
    assert any(
        i.code == VerificationIssueCode.FORBIDDEN_CONSTRUCT for i in res_bad.verification.issues
    )
