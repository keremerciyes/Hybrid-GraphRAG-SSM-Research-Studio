"""Finalize node: compiles StudioResponse with citations, verification, and trace."""

from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.state import AgentState
from ssm_studio.agents.verification.citation_checks import extract_citation_refs
from ssm_studio.core.contracts.agents import (
    Intent,
    SpecialistName,
    StudioResponse,
    TraceEvent,
    VerificationReport,
)
from ssm_studio.core.contracts.retrieval import Citation, ContextBundle


def _select_final_markdown(state: AgentState, intent: Intent) -> str:
    if intent == Intent.CODE_GEN and SpecialistName.CODE_ARCHITECT in state.artifacts:
        return state.artifacts[SpecialistName.CODE_ARCHITECT].markdown
    if SpecialistName.TECH_DOC in state.artifacts:
        return state.artifacts[SpecialistName.TECH_DOC].markdown
    ordered = [
        state.artifacts[spec].markdown
        for spec in state.plan
        if spec in state.artifacts and state.artifacts[spec].markdown.strip()
    ]
    return "\n\n".join(ordered)


def _collect_citations(markdown: str, context: ContextBundle | None) -> tuple[Citation, ...]:
    if context is None:
        return ()
    cit_map = context.citation_map
    refs = extract_citation_refs(markdown)
    out: list[Citation] = []
    for ref in refs:
        cit = cit_map.get(ref)
        if cit is not None:
            out.append(cit)
    return tuple(out)


async def finalize_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Assemble final StudioResponse without dropping warnings or degradation history."""
    _ = config
    intent = state.triage.intent if state.triage is not None else Intent.QA
    markdown = _select_final_markdown(state, intent)
    verification = state.verification or VerificationReport(passed=True, attempt=1)

    degraded: list[str] = []
    if state.retrieval is not None:
        degraded.extend(state.retrieval.degraded)
    if state.context is not None:
        degraded.extend(state.context.degraded)
    for event in state.trace:
        degraded.extend(event.degraded)
    if not verification.passed:
        degraded.append("verification_failed_after_max_retries")

    trace_event = TraceEvent(
        node="finalize",
        note=f"intent={intent.value} passed={verification.passed} retries={state.retry_count}",
        degraded=("verification_failed_after_max_retries",) if not verification.passed else (),
    )
    full_trace = (*state.trace, trace_event)
    citations = _collect_citations(markdown, state.context)

    response = StudioResponse(
        query=state.request.query,
        intent=intent,
        markdown=markdown,
        artifacts=dict(state.artifacts),
        citations=citations,
        verification=verification,
        trace=full_trace,
        degraded=tuple(dict.fromkeys(degraded)),
        raw_tokens=state.context.raw_tokens if state.context is not None else 0,
        pruned_tokens=state.context.pruned_tokens if state.context is not None else 0,
        retry_count=state.retry_count,
    )
    return {
        "final": response,
        "trace": [trace_event],
    }
