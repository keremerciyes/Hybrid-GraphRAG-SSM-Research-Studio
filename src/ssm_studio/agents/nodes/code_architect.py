"""SSMCodeArchitectAgent node: translates SSM theory into typed PyTorch modules."""

from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.deps import get_deps, trace_from_result
from ssm_studio.agents.state import AgentState
from ssm_studio.agents.verification.citation_checks import extract_citation_refs
from ssm_studio.agents.verification.code_checks import extract_code_blocks
from ssm_studio.core.contracts.agents import (
    AgentArtifact,
    ArtifactKind,
    SpecialistName,
    TraceEvent,
)
from ssm_studio.core.contracts.llm import ChatRequest
from ssm_studio.core.contracts.retrieval import ContextBundle
from ssm_studio.llm.prompts.builder import PromptBuildInput


def _format_feedback(state: AgentState, specialist: SpecialistName) -> str | None:
    if state.verification is None or state.verification.passed:
        return None
    relevant = [i for i in state.verification.issues if i.specialist == specialist]
    if not relevant:
        return None
    return "\n".join(f"- [{i.code.value}] {i.message}" for i in relevant)


async def code_architect_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Generate PyTorch SSM module code using configured coder profile."""
    deps = get_deps(config)
    context = state.context or ContextBundle(items=(), facts=(), raw_tokens=0, pruned_tokens=0)
    attempt = state.retry_count + 1

    if (state.retrieval is not None and state.retrieval.empty) or (
        not context.items and not context.facts
    ):
        artifact = AgentArtifact(
            specialist=SpecialistName.CODE_ARCHITECT,
            kind=ArtifactKind.CODE,
            markdown=(
                "Insufficient evidence in the retrieved corpus to ground the requested module."
            ),
            code_blocks=(),
            citations_used=(),
            attempt=attempt,
        )
        return {
            "artifacts": {SpecialistName.CODE_ARCHITECT: artifact},
            "cursor": state.cursor + 1,
            "trace": [
                TraceEvent(
                    node=SpecialistName.CODE_ARCHITECT.value,
                    note="empty_evidence_refusal",
                )
            ],
        }

    profile = state.request.coder_profile or deps.settings.agents.coder_profile
    query_text = state.triage.rewritten_query if state.triage else state.request.query
    prompt = deps.prompts.build(
        PromptBuildInput(
            template_name="code_architect.v1",
            user_query=query_text,
            context_items=context.items,
            graph_facts=context.facts,
            verifier_feedback=_format_feedback(state, SpecialistName.CODE_ARCHITECT),
        )
    )
    result = await deps.gateway.chat(ChatRequest(profile=profile, prompt=prompt))
    blocks = extract_code_blocks(result.text)
    refs = extract_citation_refs(result.text)
    artifact = AgentArtifact(
        specialist=SpecialistName.CODE_ARCHITECT,
        kind=ArtifactKind.CODE,
        markdown=result.text,
        code_blocks=blocks,
        citations_used=refs,
        attempt=attempt,
    )
    return {
        "artifacts": {SpecialistName.CODE_ARCHITECT: artifact},
        "cursor": state.cursor + 1,
        "trace": [
            trace_from_result(
                SpecialistName.CODE_ARCHITECT.value,
                result,
                note=f"attempt={attempt} blocks={len(blocks)} citations={len(refs)}",
            )
        ],
    }
