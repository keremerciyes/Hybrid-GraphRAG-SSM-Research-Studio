"""Unit tests for pure async LangGraph nodes, fallback traces, and prefix hash snapshots."""

from __future__ import annotations

import json
from typing import cast

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.deps import NodeDeps
from ssm_studio.agents.nodes.code_architect import code_architect_node
from ssm_studio.agents.nodes.comparator import comparator_node
from ssm_studio.agents.nodes.finalize import finalize_node
from ssm_studio.agents.nodes.prune import prune_node
from ssm_studio.agents.nodes.retrieve import retrieve_node
from ssm_studio.agents.nodes.tech_doc import tech_doc_node
from ssm_studio.agents.nodes.triage import triage_node
from ssm_studio.agents.nodes.verifier import route_back_node, verifier_node
from ssm_studio.agents.state import AgentState
from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.agents import (
    AgentArtifact,
    ArtifactKind,
    Intent,
    SpecialistName,
    StudioRequest,
    TriageResult,
)
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkType,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
)
from ssm_studio.core.contracts.retrieval import (
    ChunkOrigin,
    Citation,
    ContextBundle,
    ContextItem,
    RetrievalResult,
)
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder, PromptBuildInput
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


async def _make_deps(
    test_settings: Settings,
    *,
    fast_responses: list[str] | None = None,
    coder_responses: list[str] | None = None,
    cloud_responses: list[str] | None = None,
) -> tuple[NodeDeps, ScriptedChatProvider, ScriptedChatProvider, ScriptedChatProvider]:
    store = InMemoryGraphStore()
    embedder = ConceptSemanticEmbedder(dimensions=768)
    await store.ensure_embedding_space(embedder.fingerprint)
    doc, _ = await store.upsert_document(
        DocumentUpsert(
            title="Mamba-2 Paper",
            file_hash=sha256_text("m2"),
            source=DocumentSource.LOCAL,
            pipeline_version="v1",
        )
    )
    txt = "Mamba-2 introduces State Space Duality (SSD) with $$Y = (L \\circ (Q K^T)) V$$."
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

    fast = ScriptedChatProvider(fast_responses or [], model_name="fast-fake")
    coder = ScriptedChatProvider(coder_responses or [], model_name="coder-fake")
    cloud = ScriptedChatProvider(cloud_responses or [], model_name="cloud-fake")
    gateway = ModelGateway(
        test_settings.llm,
        providers={
            ModelProfileName.LOCAL_FAST: fast,
            ModelProfileName.LOCAL_CODER: coder,
            ModelProfileName.CLOUD_STRONG: cloud,
        },
    )
    retriever = HybridGraphRetriever(store=store, embedder=embedder)
    pruner = ContextPruner(token_counter=CalibratedTokenCounter())
    deps = NodeDeps(
        settings=test_settings,
        gateway=gateway,
        retriever=retriever,
        pruner=pruner,
        prompts=PromptBuilder(),
    )
    return deps, fast, coder, cloud


def _cfg(deps: NodeDeps) -> RunnableConfig:
    return {"configurable": {"deps": deps}}


def _sample_context() -> ContextBundle:
    return ContextBundle(
        items=(
            ContextItem(
                citation=Citation(
                    ref="C1",
                    chunk_id="c1",
                    doc_id="d1",
                    doc_title="S4 Paper",
                    page=3,
                    section="3. DPLR",
                    chunk_type=ChunkType.EQUATION,
                ),
                text="S4 DPLR uses $$\\dot{x}(t) = A x(t) + B u(t)$$.",
                origin=ChunkOrigin.HYBRID,
                score=0.9,
                token_count=16,
            ),
        ),
        facts=(),
        raw_tokens=32,
        pruned_tokens=16,
    )


def test_all_five_agent_templates_have_query_invariant_prefix_hashes() -> None:
    builder = PromptBuilder()
    templates = (
        "triage.v1",
        "comparator.v1",
        "code_architect.v1",
        "tech_doc.v1",
        "verifier_critic.v1",
    )
    for tpl in templates:
        p1 = builder.build(PromptBuildInput(template_name=tpl, user_query="Compare S4 and Mamba"))
        p2 = builder.build(
            PromptBuildInput(
                template_name=tpl,
                user_query="Generate an SSD layer in PyTorch",
                context_items=_sample_context().items,
                verifier_feedback="Fix missing citation [C1].",
            )
        )
        assert p1.prefix_sha256 == p2.prefix_sha256


async def test_triage_node_happy_path_and_regex_fallback_in_trace(test_settings: Settings) -> None:
    deps_ok, _, _, _ = await _make_deps(
        test_settings,
        fast_responses=[
            json.dumps(
                {
                    "intent": "PAPER_DIFF",
                    "confidence": 0.94,
                    "target_papers": ["S4", "Mamba-2"],
                    "target_entities": ["S4", "Mamba-2"],
                    "rewritten_query": "Compare S4 DPLR and Mamba-2 SSD",
                    "used_fallback": False,
                }
            )
        ],
    )
    s_in = AgentState(request=StudioRequest(query="Compare S4 and Mamba-2"))
    upd = await triage_node(s_in, _cfg(deps_ok))
    assert s_in.triage is None
    assert isinstance(upd["triage"], TriageResult)
    assert upd["triage"].intent == Intent.PAPER_DIFF
    assert upd["triage"].used_fallback is False
    assert upd["plan"] == [SpecialistName.COMPARATOR, SpecialistName.TECH_DOC]

    deps_fb, _, _, _ = await _make_deps(test_settings, fast_responses=["not json", "still bad"])
    s_code = AgentState(request=StudioRequest(query="Implement selective scan PyTorch nn.Module"))
    upd_fb = await triage_node(s_code, _cfg(deps_fb))
    s_fb = s_code.model_copy(update=upd_fb)
    assert s_fb.triage is not None
    assert s_fb.triage.used_fallback is True
    assert s_fb.triage.intent == Intent.CODE_GEN
    assert "triage_regex_fallback" in s_fb.trace[0].degraded


async def test_retrieve_and_prune_nodes_emit_trace_events(test_settings: Settings) -> None:
    deps, _, _, _ = await _make_deps(test_settings)
    state = AgentState(
        request=StudioRequest(query="What is State Space Duality?"),
        triage=TriageResult(
            intent=Intent.QA,
            confidence=0.9,
            target_entities=("Mamba-2",),
            rewritten_query="State Space Duality SSD",
        ),
    )
    ret_upd = await retrieve_node(state, _cfg(deps))
    state2 = state.model_copy(update=ret_upd)
    assert state2.retrieval is not None
    assert not state2.retrieval.empty
    assert state2.trace[0].node == "retrieve"

    prune_upd = await prune_node(state2, _cfg(deps))
    state3 = state2.model_copy(update=prune_upd)
    assert state3.context is not None
    assert state3.context.items
    assert state3.trace[-1].node == "prune"


async def test_specialists_handle_empty_retrieval_refusal_and_verifier_loop(
    test_settings: Settings,
) -> None:
    deps, _, coder, cloud = await _make_deps(
        test_settings,
        coder_responses=[
            "```python\nimport torch\nimport torch.nn as nn\nclass MambaBlock(nn.Module):\n"
            "    def forward(self, x):\n        return x\n```\nImplemented [C1]."
        ],
        cloud_responses=[
            "Comparison between S4 and Mamba-2 [C1].",
            "Final summary answer [C1].",
        ],
    )
    empty_state = AgentState(
        request=StudioRequest(query="Explain unknown topic"),
        triage=TriageResult(intent=Intent.QA, confidence=0.9, rewritten_query="unknown"),
        retrieval=RetrievalResult(hits=(), facts=(), empty=True),
        context=ContextBundle(items=(), facts=(), raw_tokens=0, pruned_tokens=0),
        plan=[SpecialistName.TECH_DOC],
        cursor=0,
    )
    refusal_upd = await tech_doc_node(empty_state, _cfg(deps))
    s_ref = empty_state.model_copy(update=refusal_upd)
    assert "insufficient evidence" in s_ref.artifacts[SpecialistName.TECH_DOC].markdown.lower()
    assert cloud.recorded_requests == []

    ctx = _sample_context()
    rich_state = AgentState(
        request=StudioRequest(query="Compare and implement S4"),
        triage=TriageResult(
            intent=Intent.DOC_GEN,
            confidence=0.95,
            rewritten_query="Compare and implement S4",
        ),
        retrieval=RetrievalResult(hits=(), facts=(), empty=False),
        context=ctx,
        plan=[SpecialistName.COMPARATOR, SpecialistName.CODE_ARCHITECT, SpecialistName.TECH_DOC],
        cursor=0,
    )
    u_comp = await comparator_node(rich_state, _cfg(deps))
    s1 = rich_state.model_copy(update=u_comp)
    u_code = await code_architect_node(s1, _cfg(deps))
    assert len(coder.recorded_requests) == 1
    code_arts = cast(dict[SpecialistName, AgentArtifact], u_code["artifacts"])
    s2 = s1.model_copy(
        update={
            "artifacts": {**s1.artifacts, **code_arts},
            "cursor": u_code["cursor"],
        }
    )
    u_doc = await tech_doc_node(s2, _cfg(deps))
    doc_arts = cast(dict[SpecialistName, AgentArtifact], u_doc["artifacts"])
    s3 = s2.model_copy(
        update={
            "artifacts": {**s2.artifacts, **doc_arts},
            "cursor": u_doc["cursor"],
        }
    )
    u_ver = await verifier_node(s3, _cfg(deps))
    s4 = s3.model_copy(update=u_ver)
    assert s4.verification is not None
    assert s4.verification.passed is True
    u_fin = await finalize_node(s4, _cfg(deps))
    s5 = s4.model_copy(update=u_fin)
    assert s5.final is not None
    assert s5.final.verification.passed is True

    bad_art = AgentArtifact(
        specialist=SpecialistName.CODE_ARCHITECT,
        kind=ArtifactKind.CODE,
        markdown="```python\ndef broken(:\n```",
    )
    bad_state = s3.model_copy(
        update={"artifacts": {**s3.artifacts, SpecialistName.CODE_ARCHITECT: bad_art}}
    )
    u_ver_bad = await verifier_node(bad_state, _cfg(deps))
    s_bad = bad_state.model_copy(update=u_ver_bad)
    assert s_bad.verification is not None
    assert s_bad.verification.passed is False
    u_rb = await route_back_node(s_bad, _cfg(deps))
    s_rb = s_bad.model_copy(update=u_rb)
    assert s_rb.retry_count == 1
    assert s_rb.cursor == 1


async def test_verifier_optional_smoke_skip_and_llm_critic(test_settings: Settings) -> None:
    deps, _, _, _ = await _make_deps(
        test_settings,
        fast_responses=[
            json.dumps({"supported": False, "reason": "Claim lacks citation [C1]."}),
        ],
    )
    ctx = _sample_context()
    state = AgentState(
        request=StudioRequest(
            query="Write SSM block",
            allow_code_smoke_test=True,
            enable_llm_critic=True,
        ),
        triage=TriageResult(intent=Intent.DOC_GEN, confidence=0.95, rewritten_query="SSM block"),
        retrieval=RetrievalResult(hits=(), facts=(), empty=False),
        context=ctx,
        plan=[SpecialistName.CODE_ARCHITECT, SpecialistName.TECH_DOC],
        artifacts={
            SpecialistName.CODE_ARCHITECT: AgentArtifact(
                specialist=SpecialistName.CODE_ARCHITECT,
                kind=ArtifactKind.CODE,
                markdown=(
                    "Implemented [C1]:\n```python\nimport torch.nn as nn\n"
                    "class Block(nn.Module):\n    def forward(self, x):\n        return x\n```"
                ),
                code_blocks=(),
                citations_used=("C1",),
            ),
            SpecialistName.TECH_DOC: AgentArtifact(
                specialist=SpecialistName.TECH_DOC,
                kind=ArtifactKind.DOC,
                markdown="Doc claim [C1].",
                citations_used=("C1",),
            ),
        },
    )
    # Populate extracted code block via code_architect contract shape
    from ssm_studio.agents.verification.code_checks import extract_code_blocks

    code_art = state.artifacts[SpecialistName.CODE_ARCHITECT].model_copy(
        update={
            "code_blocks": extract_code_blocks(
                state.artifacts[SpecialistName.CODE_ARCHITECT].markdown
            )
        }
    )
    state = state.model_copy(
        update={"artifacts": {**state.artifacts, SpecialistName.CODE_ARCHITECT: code_art}}
    )
    upd = await verifier_node(state, _cfg(deps))
    v_state = state.model_copy(update=upd)
    assert v_state.verification is not None
    assert v_state.verification.smoke_test_status in {"skipped", "passed"}
    assert v_state.verification.passed is False
    assert any("critic" in (i.location or "") for i in v_state.verification.issues)
