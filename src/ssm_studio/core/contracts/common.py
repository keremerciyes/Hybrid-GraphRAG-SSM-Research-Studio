"""Common frozen Pydantic contracts and StrEnums shared across SSM Studio layers."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

MAX_EMBEDDING_DIMENSIONS = 2000


class StrictContract(BaseModel):
    """Base model for immutable cross-module data contracts."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ModelProfileName(StrEnum):
    """Named LLM profiles resolved from configuration rather than hardcoded model strings."""

    LOCAL_FAST = "LOCAL_FAST"
    LOCAL_CODER = "LOCAL_CODER"
    CLOUD_STRONG = "CLOUD_STRONG"


class ProviderKind(StrEnum):
    """Execution locality of a model endpoint for telemetry and routing."""

    LOCAL = "local"
    CLOUD = "cloud"


class EmbeddingFingerprint(StrictContract):
    """Canonical embedding space descriptor stored alongside vector indexes."""

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    dimensions: int = Field(gt=0, le=MAX_EMBEDDING_DIMENSIONS)
    normalized: bool = True


class HealthStatus(StrEnum):
    """Health status levels reported by studio subsystems."""

    OK = "ok"
    DEGRADED = "degraded"
    DOWN = "down"


class ComponentHealth(StrictContract):
    """Health report entry for a single subsystem."""

    name: str
    status: HealthStatus
    detail: str


class HealthReport(StrictContract):
    """Aggregated health report returned by ResearchStudioService.health()."""

    status: HealthStatus
    components: tuple[ComponentHealth, ...]
