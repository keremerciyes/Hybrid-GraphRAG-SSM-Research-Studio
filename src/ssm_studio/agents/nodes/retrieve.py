"""Retrieve node: executes HybridGraphRetriever and records timings/degradation."""

from __future__ import annotations

import time

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.deps import get_deps
from ssm_studio.agents.state import AgentState
from ssm_studio.core.contracts.agents import TraceEvent
from ssm_studio.core.contracts.retrieval import RetrievalQuery


async def retrieve_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Run HybridGraphRetriever using the triaged query and entity targets."""
    deps = get_deps(config)
    triage = state.triage
    query_text = triage.rewritten_query if triage is not None else state.request.query
    targets = triage.target_entities if triage is not None else state.request.target_entities

    t0 = time.perf_counter()
    retrieval = await deps.retriever.retrieve(
        RetrievalQuery(
            text=query_text,
            target_entities=targets,
            doc_filter=state.request.doc_filter,
            max_hops=2,
            top_k=state.request.top_k,
        )
    )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    note = f"hits={len(retrieval.hits)} facts={len(retrieval.facts)} empty={retrieval.empty}"
    return {
        "retrieval": retrieval,
        "trace": [
            TraceEvent(
                node="retrieve",
                latency_ms=latency_ms,
                note=note,
                degraded=retrieval.degraded,
            )
        ],
    }
