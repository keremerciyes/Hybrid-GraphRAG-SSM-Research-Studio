"""LangGraph AgentState definition and replace-by-key artifact reducer."""

from __future__ import annotations

import operator
from typing import Annotated

from pydantic import BaseModel, Field

from ssm_studio.core.contracts.agents import (
    AgentArtifact,
    SpecialistName,
    StudioRequest,
    StudioResponse,
    TraceEvent,
    TriageResult,
    VerificationReport,
)
from ssm_studio.core.contracts.retrieval import ContextBundle, RetrievalResult


def merge_artifacts(
    old: dict[SpecialistName, AgentArtifact],
    new: dict[SpecialistName, AgentArtifact],
) -> dict[SpecialistName, AgentArtifact]:
    """Replace-by-key reducer so verifier retries overwrite stale specialist drafts."""
    return {**old, **new}


class AgentState(BaseModel):
    """Typed LangGraph workflow state shared across orchestration nodes."""

    request: StudioRequest
    triage: TriageResult | None = None
    retrieval: RetrievalResult | None = None
    context: ContextBundle | None = None
    plan: list[SpecialistName] = Field(default_factory=list)
    cursor: int = 0
    artifacts: Annotated[dict[SpecialistName, AgentArtifact], merge_artifacts] = Field(
        default_factory=dict
    )
    verification: VerificationReport | None = None
    retry_count: int = 0
    trace: Annotated[list[TraceEvent], operator.add] = Field(default_factory=list)
    final: StudioResponse | None = None
