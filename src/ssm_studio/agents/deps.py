"""Dependency injection container passed via LangGraph RunnableConfig."""

from __future__ import annotations

from dataclasses import dataclass

from langchain_core.runnables import RunnableConfig

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.agents import TraceEvent
from ssm_studio.core.contracts.llm import ChatResult
from ssm_studio.core.errors import ConfigurationError
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder


@dataclass(frozen=True)
class NodeDeps:
    """Immutable dependencies injected into pure async workflow nodes."""

    settings: Settings
    gateway: ModelGateway
    retriever: HybridGraphRetriever
    pruner: ContextPruner
    prompts: PromptBuilder
    smoke_timeout_s: float = 20.0


def get_deps(config: RunnableConfig) -> NodeDeps:
    """Extract NodeDeps from LangGraph config['configurable']['deps']."""
    configurable = config.get("configurable")
    if not isinstance(configurable, dict):
        raise ConfigurationError("Missing 'configurable' mapping in RunnableConfig")
    deps = configurable.get("deps")
    if not isinstance(deps, NodeDeps):
        raise ConfigurationError("RunnableConfig['configurable']['deps'] must be a NodeDeps")
    return deps


def trace_from_result(
    node: str,
    result: ChatResult,
    *,
    note: str | None = None,
    extra_degraded: tuple[str, ...] = (),
) -> TraceEvent:
    """Build a TraceEvent from a ModelGateway ChatResult."""
    degraded = tuple(dict.fromkeys([*result.degraded, *extra_degraded]))
    return TraceEvent(
        node=node,
        profile=result.profile,
        model=result.model,
        provider_kind=result.provider_kind,
        latency_ms=result.latency_ms,
        usage=result.usage,
        note=note,
        degraded=degraded,
    )
