"""Frozen Pydantic v2 contracts for persistent telemetry events and analytics summary."""

from __future__ import annotations

from pydantic import Field

from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind, StrictContract


class TelemetryEventRecord(StrictContract):
    """Single node telemetry row persisted into public.telemetry_events."""

    run_id: str = Field(min_length=1)
    node: str = Field(min_length=1)
    profile: ModelProfileName | None = None
    model: str | None = None
    provider_kind: ProviderKind | None = None
    latency_ms: float = Field(default=0.0, ge=0.0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    cached_prompt_tokens: int | None = Field(default=None, ge=0)
    raw_tokens: int | None = Field(default=None, ge=0)
    pruned_tokens: int | None = Field(default=None, ge=0)


class NodeTelemetryStats(StrictContract):
    """Per-node latency and volume summary."""

    node: str
    call_count: int = Field(ge=0)
    avg_latency_ms: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)


class TelemetrySummary(StrictContract):
    """Aggregated telemetry analytics returned by GET /v1/telemetry/summary."""

    total_runs: int = Field(ge=0)
    total_events: int = Field(ge=0)
    local_calls: int = Field(ge=0)
    cloud_calls: int = Field(ge=0)
    local_ratio: float = Field(ge=0.0, le=1.0)
    total_prompt_tokens: int = Field(ge=0)
    total_completion_tokens: int = Field(ge=0)
    total_cached_prompt_tokens: int = Field(ge=0)
    total_raw_tokens: int = Field(ge=0)
    total_pruned_tokens: int = Field(ge=0)
    tokens_saved_by_pruner: int = Field(ge=0)
    estimated_cloud_usd_avoided: float = Field(ge=0.0)
    nodes: tuple[NodeTelemetryStats, ...] = ()
