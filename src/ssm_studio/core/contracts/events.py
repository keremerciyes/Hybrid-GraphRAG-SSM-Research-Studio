"""UI-agnostic discriminated StudioEvent union emitted by streaming execution."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from ssm_studio.core.contracts.agents import StudioResponse, VerificationReport
from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind, StrictContract
from ssm_studio.core.contracts.llm import TokenUsage


class _BaseStudioEvent(StrictContract):
    node: str
    profile: ModelProfileName | None = None
    provider_kind: ProviderKind | None = None
    usage: TokenUsage | None = None


class NodeStartedEvent(_BaseStudioEvent):
    """Emitted when a workflow node begins execution."""

    event_type: Literal["node_started"] = "node_started"


class NodeFinishedEvent(_BaseStudioEvent):
    """Emitted when a workflow node finishes with latency and optional note."""

    event_type: Literal["node_finished"] = "node_finished"
    latency_ms: float = Field(default=0.0, ge=0.0)
    note: str | None = None
    degraded: tuple[str, ...] = ()


class TokenDeltaEvent(_BaseStudioEvent):
    """Emitted for incremental streamed token output."""

    event_type: Literal["token_delta"] = "token_delta"
    text: str


class RetrievalSummaryEvent(_BaseStudioEvent):
    """Emitted after retrieval/pruning with hit counts and token-saving telemetry."""

    event_type: Literal["retrieval_summary"] = "retrieval_summary"
    hit_count: int = Field(default=0, ge=0)
    fact_count: int = Field(default=0, ge=0)
    raw_tokens: int = Field(default=0, ge=0)
    pruned_tokens: int = Field(default=0, ge=0)
    degraded: tuple[str, ...] = ()


class VerificationResultEvent(_BaseStudioEvent):
    """Emitted after verifier evaluation with pass/fail and issue details."""

    event_type: Literal["verification_result"] = "verification_result"
    report: VerificationReport


class FinalEvent(_BaseStudioEvent):
    """Terminal event carrying the complete StudioResponse."""

    event_type: Literal["final"] = "final"
    response: StudioResponse


class ErrorEvent(_BaseStudioEvent):
    """Terminal error event carrying typed error code and message."""

    event_type: Literal["error"] = "error"
    code: str
    message: str


StudioEvent = Annotated[
    NodeStartedEvent
    | NodeFinishedEvent
    | TokenDeltaEvent
    | RetrievalSummaryEvent
    | VerificationResultEvent
    | FinalEvent
    | ErrorEvent,
    Field(discriminator="event_type"),
]
