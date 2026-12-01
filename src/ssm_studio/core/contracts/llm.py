"""Frozen Pydantic v2 contracts for LLM Gateway, KV-cache prompts, and telemetry."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind, StrictContract


class ChatRole(StrEnum):
    """Message role in OpenAI-compatible chat prompts."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class ProviderCapabilities(StrictContract):
    """Declared feature support for a configured LLM backend profile."""

    json_schema: bool = True
    prompt_cache_control: bool = False
    usage_cached_tokens: bool = True
    streaming: bool = True


class ChatMessage(StrictContract):
    """Single immutable chat turn inside a PromptParts segment."""

    role: ChatRole
    content: str


class PromptParts(StrictContract):
    """KV-cache-structured prompt split into static prefix and dynamic suffix."""

    template_id: str = Field(min_length=1)
    static_prefix: tuple[ChatMessage, ...]
    dynamic_suffix: tuple[ChatMessage, ...]
    prefix_sha256: str = Field(min_length=64, max_length=64)

    @property
    def messages(self) -> tuple[ChatMessage, ...]:
        """Return ordered chat messages with static prefix strictly before dynamic suffix."""
        return (*self.static_prefix, *self.dynamic_suffix)


class TokenUsage(StrictContract):
    """Provider-reported token counts including optional prompt-cache hits."""

    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    cached_prompt_tokens: int | None = Field(default=None, ge=0)

    @property
    def total_tokens(self) -> int:
        """Return sum of prompt and completion tokens."""
        return self.prompt_tokens + self.completion_tokens


class TokenDelta(StrictContract):
    """Single streamed token delta emitted during streaming chat completion."""

    text: str
    finish_reason: str | None = None
    usage: TokenUsage | None = None


class ChatRequest(StrictContract):
    """Model-profile request dispatched through ModelGateway."""

    profile: ModelProfileName
    prompt: PromptParts
    response_schema: dict[str, object] | None = None
    response_schema_name: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, gt=0)
    extra_body: dict[str, object] = Field(default_factory=dict)


class ChatResult(StrictContract):
    """Completed model response with usage, latency, and degradation telemetry."""

    text: str
    usage: TokenUsage
    model: str
    profile: ModelProfileName
    provider_kind: ProviderKind
    latency_ms: float = Field(ge=0.0)
    load_duration_ms: float | None = Field(default=None, ge=0.0)
    prefix_sha256: str
    repaired: bool = False
    degraded: tuple[str, ...] = ()


class LLMCallTelemetry(StrictContract):
    """Structured telemetry record emitted for every LLM gateway invocation."""

    profile: ModelProfileName
    model: str
    provider_kind: ProviderKind
    latency_ms: float = Field(ge=0.0)
    load_duration_ms: float | None = Field(default=None, ge=0.0)
    usage: TokenUsage
    prefix_sha256: str
    repaired: bool = False
    degraded: tuple[str, ...] = ()
