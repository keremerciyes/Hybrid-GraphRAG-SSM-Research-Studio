"""Frozen Pydantic v2 contracts for LangGraph multi-agent orchestration and verification."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import Field

from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind, StrictContract
from ssm_studio.core.contracts.llm import TokenUsage
from ssm_studio.core.contracts.retrieval import Citation


class Intent(StrEnum):
    """Supported user request intents routed through the LangGraph workflow."""

    QA = "QA"
    PAPER_DIFF = "PAPER_DIFF"
    CODE_GEN = "CODE_GEN"
    DOC_GEN = "DOC_GEN"


class SpecialistName(StrEnum):
    """Ordered specialist agent nodes in the workflow."""

    COMPARATOR = "comparator"
    CODE_ARCHITECT = "code_architect"
    TECH_DOC = "tech_doc"


class ArtifactKind(StrEnum):
    """Output artifact categories emitted by specialists."""

    ANSWER = "answer"
    COMPARISON = "comparison"
    CODE = "code"
    DOC = "doc"


class VerificationIssueCode(StrEnum):
    """Deterministic and critic verification issue codes."""

    SYNTAX_ERROR = "SYNTAX_ERROR"
    FORBIDDEN_CONSTRUCT = "FORBIDDEN_CONSTRUCT"
    SMOKE_TEST_FAILED = "SMOKE_TEST_FAILED"
    UNKNOWN_CITATION = "UNKNOWN_CITATION"
    MISSING_CITATION = "MISSING_CITATION"
    UNGROUNDED_EQUATION = "UNGROUNDED_EQUATION"
    MERMAID_INVALID = "MERMAID_INVALID"
    EMPTY_OUTPUT = "EMPTY_OUTPUT"


class VerificationSeverity(StrEnum):
    """Severity of a verification finding."""

    ERROR = "error"
    WARNING = "warning"


class StudioRequest(StrictContract):
    """Top-level workflow request passed into ResearchStudioService.run() / stream()."""

    query: str = Field(min_length=1)
    intent_override: Intent | None = None
    target_papers: tuple[str, ...] = ()
    target_entities: tuple[str, ...] = ()
    doc_filter: tuple[str, ...] | None = None
    coder_profile: ModelProfileName | None = None
    prefer_local: bool | None = None
    allow_code_smoke_test: bool | None = None
    enable_llm_critic: bool = False
    max_context_tokens: int = Field(default=2048, gt=0)
    top_k: int = Field(default=10, ge=1, le=200)
    thread_id: str | None = None


class TriageResult(StrictContract):
    """Structured intent classification and target extraction emitted by triage."""

    intent: Intent
    confidence: float = Field(ge=0.0, le=1.0)
    target_papers: tuple[str, ...] = ()
    target_entities: tuple[str, ...] = ()
    rewritten_query: str = Field(min_length=1)
    used_fallback: bool = False


class CodeBlock(StrictContract):
    """Python or fenced code block extracted from a specialist artifact."""

    language: str = "python"
    code: str
    expected_module_class: str | None = None


class AgentArtifact(StrictContract):
    """Structured specialist output stored keyed by SpecialistName in AgentState."""

    specialist: SpecialistName
    kind: ArtifactKind
    markdown: str
    code_blocks: tuple[CodeBlock, ...] = ()
    citations_used: tuple[str, ...] = ()
    attempt: int = Field(default=1, ge=1)


class VerificationIssue(StrictContract):
    """Single actionable verification defect bound to a specialist artifact."""

    code: VerificationIssueCode
    specialist: SpecialistName
    message: str
    location: str | None = None
    severity: VerificationSeverity = VerificationSeverity.ERROR


class VerificationReport(StrictContract):
    """Aggregate verifier output deciding pass vs bounded route_back."""

    passed: bool
    issues: tuple[VerificationIssue, ...] = ()
    attempt: int = Field(default=1, ge=1)
    smoke_test_status: Literal["not_run", "passed", "failed", "skipped"] = "not_run"
    smoke_test_detail: str | None = None


class TraceEvent(StrictContract):
    """Per-node execution, model profile, token, and degradation record."""

    node: str
    profile: ModelProfileName | None = None
    model: str | None = None
    provider_kind: ProviderKind | None = None
    latency_ms: float = Field(default=0.0, ge=0.0)
    usage: TokenUsage | None = None
    note: str | None = None
    degraded: tuple[str, ...] = ()


class StudioResponse(StrictContract):
    """Final verified response emitted by ResearchStudioService.run()."""

    query: str
    intent: Intent
    markdown: str
    artifacts: dict[SpecialistName, AgentArtifact] = Field(default_factory=dict)
    citations: tuple[Citation, ...] = ()
    verification: VerificationReport
    trace: tuple[TraceEvent, ...] = ()
    degraded: tuple[str, ...] = ()
    raw_tokens: int = Field(default=0, ge=0)
    pruned_tokens: int = Field(default=0, ge=0)
    retry_count: int = Field(default=0, ge=0)
