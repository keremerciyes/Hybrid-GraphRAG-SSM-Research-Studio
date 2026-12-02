"""Compiled LangGraph multi-agent workflow and StudioEvent streaming runner."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, cast
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from ssm_studio.agents.deps import NodeDeps
from ssm_studio.agents.nodes.code_architect import code_architect_node
from ssm_studio.agents.nodes.comparator import comparator_node
from ssm_studio.agents.nodes.finalize import finalize_node
from ssm_studio.agents.nodes.prune import prune_node
from ssm_studio.agents.nodes.retrieve import retrieve_node
from ssm_studio.agents.nodes.tech_doc import tech_doc_node
from ssm_studio.agents.nodes.triage import triage_node
from ssm_studio.agents.nodes.verifier import route_back_node, verifier_node
from ssm_studio.agents.routing import RouteTarget, route_after_verifier, route_dispatch
from ssm_studio.agents.state import AgentState
from ssm_studio.core.contracts.agents import (
    StudioRequest,
    StudioResponse,
    TraceEvent,
    VerificationReport,
)
from ssm_studio.core.contracts.events import (
    ErrorEvent,
    FinalEvent,
    NodeFinishedEvent,
    NodeStartedEvent,
    RetrievalSummaryEvent,
    StudioEvent,
    VerificationResultEvent,
)
from ssm_studio.core.contracts.retrieval import ContextBundle, RetrievalResult
from ssm_studio.core.errors import StudioError


def _dispatch_node(state: AgentState) -> dict[str, object]:
    _ = state
    return {}


def build_studio_graph(
    *,
    max_verify_retries: int = 2,
    use_checkpointer: bool = True,
) -> Any:
    """Construct and compile the Triage -> Retrieve -> Prune -> Specialists -> Verifier graph."""
    builder: StateGraph[AgentState] = StateGraph(AgentState)
    builder.add_node("triage", triage_node)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("prune", prune_node)
    builder.add_node("dispatch", _dispatch_node)
    builder.add_node(RouteTarget.COMPARATOR.value, comparator_node)
    builder.add_node(RouteTarget.CODE_ARCHITECT.value, code_architect_node)
    builder.add_node(RouteTarget.TECH_DOC.value, tech_doc_node)
    builder.add_node(RouteTarget.VERIFIER.value, verifier_node)
    builder.add_node(RouteTarget.ROUTE_BACK.value, route_back_node)
    builder.add_node(RouteTarget.FINALIZE.value, finalize_node)

    builder.add_edge(START, "triage")
    builder.add_edge("triage", "retrieve")
    builder.add_edge("retrieve", "prune")
    builder.add_edge("prune", "dispatch")

    builder.add_conditional_edges(
        "dispatch",
        lambda state: route_dispatch(state).value,
        {
            RouteTarget.COMPARATOR.value: RouteTarget.COMPARATOR.value,
            RouteTarget.CODE_ARCHITECT.value: RouteTarget.CODE_ARCHITECT.value,
            RouteTarget.TECH_DOC.value: RouteTarget.TECH_DOC.value,
            RouteTarget.VERIFIER.value: RouteTarget.VERIFIER.value,
        },
    )
    builder.add_edge(RouteTarget.COMPARATOR.value, "dispatch")
    builder.add_edge(RouteTarget.CODE_ARCHITECT.value, "dispatch")
    builder.add_edge(RouteTarget.TECH_DOC.value, "dispatch")

    builder.add_conditional_edges(
        RouteTarget.VERIFIER.value,
        lambda state: route_after_verifier(state, max_retries=max_verify_retries).value,
        {
            RouteTarget.ROUTE_BACK.value: RouteTarget.ROUTE_BACK.value,
            RouteTarget.FINALIZE.value: RouteTarget.FINALIZE.value,
        },
    )
    builder.add_edge(RouteTarget.ROUTE_BACK.value, "dispatch")
    builder.add_edge(RouteTarget.FINALIZE.value, END)

    checkpointer = InMemorySaver() if use_checkpointer else None
    return builder.compile(checkpointer=checkpointer)


def _extract_last_trace(update: dict[str, object]) -> TraceEvent | None:
    raw_trace = update.get("trace")
    if isinstance(raw_trace, (list, tuple)) and raw_trace:
        last = raw_trace[-1]
        if isinstance(last, TraceEvent):
            return last
    return None


class StudioWorkflowRunner:
    """Executes the compiled LangGraph workflow and translates updates into StudioEvents."""

    def __init__(
        self,
        deps: NodeDeps,
        *,
        recursion_limit: int = 25,
        use_checkpointer: bool = True,
    ) -> None:
        self._deps = deps
        self._recursion_limit = recursion_limit
        self._graph = build_studio_graph(
            max_verify_retries=deps.settings.agents.max_verify_retries,
            use_checkpointer=use_checkpointer,
        )

    @property
    def deps(self) -> NodeDeps:
        """Return immutable NodeDeps bound to this workflow runner."""
        return self._deps

    def _runnable_config(self, req: StudioRequest) -> RunnableConfig:
        return cast(
            RunnableConfig,
            {
                "configurable": {
                    "deps": self._deps,
                    "thread_id": req.thread_id or str(uuid4()),
                },
                "recursion_limit": self._recursion_limit,
            },
        )

    async def run(self, req: StudioRequest) -> StudioResponse:
        """Execute the full workflow synchronously to completion and return StudioResponse."""
        raw = await self._graph.ainvoke(
            AgentState(request=req),
            config=self._runnable_config(req),
        )
        final = raw["final"]
        if isinstance(final, StudioResponse):
            return final
        return StudioResponse.model_validate(final)

    async def stream(self, req: StudioRequest) -> AsyncIterator[StudioEvent]:
        """Stream UI-agnostic StudioEvent updates across every node transition."""
        cfg = self._runnable_config(req)
        last_retrieval: RetrievalResult | None = None
        try:
            async for chunk in self._graph.astream(
                AgentState(request=req),
                config=cfg,
                stream_mode="updates",
            ):
                if not isinstance(chunk, dict):
                    continue
                for node_name, raw_update in chunk.items():
                    if node_name == "dispatch" or not isinstance(raw_update, dict):
                        continue
                    trace = _extract_last_trace(raw_update)
                    profile = trace.profile if trace is not None else None
                    kind = trace.provider_kind if trace is not None else None
                    usage = trace.usage if trace is not None else None

                    yield NodeStartedEvent(
                        node=node_name,
                        profile=profile,
                        provider_kind=kind,
                        usage=usage,
                    )
                    yield NodeFinishedEvent(
                        node=node_name,
                        profile=profile,
                        provider_kind=kind,
                        usage=usage,
                        latency_ms=trace.latency_ms if trace is not None else 0.0,
                        note=trace.note if trace is not None else None,
                        degraded=trace.degraded if trace is not None else (),
                    )

                    if node_name == "retrieve" and isinstance(
                        raw_update.get("retrieval"), RetrievalResult
                    ):
                        last_retrieval = raw_update["retrieval"]
                    elif node_name == "prune" and isinstance(
                        raw_update.get("context"), ContextBundle
                    ):
                        bundle = raw_update["context"]
                        yield RetrievalSummaryEvent(
                            node="prune",
                            profile=bundle.pruner_profile,
                            provider_kind=kind,
                            usage=usage,
                            hit_count=len(last_retrieval.hits) if last_retrieval else 0,
                            fact_count=len(bundle.facts),
                            raw_tokens=bundle.raw_tokens,
                            pruned_tokens=bundle.pruned_tokens,
                            degraded=bundle.degraded,
                        )
                    elif node_name == "verifier" and isinstance(
                        raw_update.get("verification"), VerificationReport
                    ):
                        yield VerificationResultEvent(
                            node="verifier",
                            profile=profile,
                            provider_kind=kind,
                            usage=usage,
                            report=raw_update["verification"],
                        )
                    elif node_name == "finalize" and raw_update.get("final") is not None:
                        final_raw = raw_update["final"]
                        resp = (
                            final_raw
                            if isinstance(final_raw, StudioResponse)
                            else StudioResponse.model_validate(final_raw)
                        )
                        yield FinalEvent(
                            node="finalize",
                            profile=profile,
                            provider_kind=kind,
                            usage=usage,
                            response=resp,
                        )
        except StudioError as exc:
            yield ErrorEvent(node="workflow", code=exc.code, message=exc.message)
            raise
        except Exception as exc:
            yield ErrorEvent(node="workflow", code="WORKFLOW_ERROR", message=str(exc))
            raise
