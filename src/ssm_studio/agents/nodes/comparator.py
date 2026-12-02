"""PaperComparatorAgent node: grounded cross-paper SSM comparison specialist."""

from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.deps import get_deps, trace_from_result
from ssm_studio.agents.state import AgentState
from ssm_studio.agents.verification.citation_checks import extract_citation_refs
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


def _has_empty_evidence(state: AgentState, context: ContextBundle) -> bool:
    if state.retrieval is not None and state.retrieval.empty:
        return True
    return not context.items and not context.facts


async def comparator_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Compare retrieved SSM papers using synthesis_profile with inline [C#] citations."""
    deps = get_deps(config)
    context = state.context or ContextBundle(items=(), facts=(), raw_tokens=0, pruned_tokens=0)
    attempt = state.retry_count + 1

    if _has_empty_evidence(state, context):
        artifact = AgentArtifact(
            specialist=SpecialistName.COMPARATOR,
            kind=ArtifactKind.COMPARISON,
            markdown=(
                "Insufficient evidence in the retrieved corpus to compare the requested papers."
            ),
            citations_used=(),
            attempt=attempt,
        )
        return {
            "artifacts": {SpecialistName.COMPARATOR: artifact},
            "cursor": state.cursor + 1,
            "trace": [
                TraceEvent(node=SpecialistName.COMPARATOR.value, note="empty_evidence_refusal")
            ],
        }

    profile = deps.settings.agents.synthesis_profile
    query_text = state.triage.rewritten_query if state.triage else state.request.query
    prompt = deps.prompts.build(
        PromptBuildInput(
            template_name="comparator.v1",
            user_query=query_text,
            context_items=context.items,
            graph_facts=context.facts,
            verifier_feedback=_format_feedback(state, SpecialistName.COMPARATOR),
        )
    )
    result = await deps.gateway.chat(ChatRequest(profile=profile, prompt=prompt))
    refs = extract_citation_refs(result.text)
    artifact = AgentArtifact(
        specialist=SpecialistName.COMPARATOR,
        kind=ArtifactKind.COMPARISON,
        markdown=result.text,
        citations_used=refs,
        attempt=attempt,
    )
    return {
        "artifacts": {SpecialistName.COMPARATOR: artifact},
        "cursor": state.cursor + 1,
        "trace": [
            trace_from_result(
                SpecialistName.COMPARATOR.value,
                result,
                note=f"attempt={attempt} citations={len(refs)}",
            )
        ],
    }
