"""Prune node: runs extractive ContextPruner and emits token-reduction telemetry."""

from __future__ import annotations

import time

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.deps import get_deps
from ssm_studio.agents.state import AgentState
from ssm_studio.core.contracts.agents import TraceEvent
from ssm_studio.core.contracts.retrieval import RetrievalResult


async def prune_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Compress retrieved hits into a cited verbatim ContextBundle."""
    deps = get_deps(config)
    retrieval = state.retrieval or RetrievalResult(empty=True)
    query_text = state.triage.rewritten_query if state.triage else state.request.query

    t0 = time.perf_counter()
    bundle = await deps.pruner.prune(
        query_text,
        retrieval,
        max_tokens=state.request.max_context_tokens,
    )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    provider_kind = (
        deps.settings.llm.profile(bundle.pruner_profile).kind
        if bundle.pruner_profile is not None
        else None
    )
    model = (
        deps.settings.llm.profile(bundle.pruner_profile).model
        if bundle.pruner_profile is not None
        else None
    )
    note = (
        f"items={len(bundle.items)} raw_tokens={bundle.raw_tokens} "
        f"pruned_tokens={bundle.pruned_tokens} reduction={bundle.reduction_ratio:.2f}"
    )
    return {
        "context": bundle,
        "trace": [
            TraceEvent(
                node="prune",
                profile=bundle.pruner_profile,
                model=model,
                provider_kind=provider_kind,
                latency_ms=latency_ms,
                note=note,
                degraded=bundle.degraded,
            )
        ],
    }
