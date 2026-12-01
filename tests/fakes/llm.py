"""Scripted fake LLM provider implementing JsonCompleter and ChatProvider."""

from __future__ import annotations

from collections import deque
from collections.abc import AsyncIterator, Sequence

from ssm_studio.core.contracts.common import ProviderKind
from ssm_studio.core.contracts.llm import (
    ChatRequest,
    ChatResult,
    ProviderCapabilities,
    TokenDelta,
    TokenUsage,
)
from ssm_studio.core.errors import StructuredOutputError


class ScriptedChatProvider:
    """Queues pre-scripted responses (or errors) and records incoming requests."""

    def __init__(
        self,
        responses: Sequence[str | Exception] | None = None,
        *,
        model_name: str = "scripted-fake-v1",
        provider_kind: ProviderKind = ProviderKind.LOCAL,
        capabilities: ProviderCapabilities | None = None,
        cached_prompt_tokens: int | None = None,
    ) -> None:
        self._queue: deque[str | Exception] = deque(responses or [])
        self._model_name = model_name
        self._provider_kind = provider_kind
        self._capabilities = capabilities or ProviderCapabilities()
        self._cached_prompt_tokens = cached_prompt_tokens
        self.calls: list[str] = []
        self.recorded_requests: list[ChatRequest] = []

    @property
    def model_name(self) -> str:
        """Model name reported for provenance."""
        return self._model_name

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Declared provider capabilities for ChatProvider compliance."""
        return self._capabilities

    def push(self, response: str | Exception) -> None:
        """Append another scripted response or exception to the queue."""
        self._queue.append(response)

    def _next_item(self) -> str:
        if not self._queue:
            raise StructuredOutputError("ScriptedChatProvider queue exhausted")
        item = self._queue.popleft()
        if isinstance(item, Exception):
            raise item
        return item

    async def complete(self, prompt: str) -> str:
        """Record prompt and return the next scripted response."""
        self.calls.append(prompt)
        return self._next_item()

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, object],
    ) -> tuple[str, int, int]:
        """Return (raw_json, prompt_tokens, completion_tokens) for JsonCompleter."""
        _ = schema
        combined = f"{system_prompt}\n---\n{user_prompt}"
        text = await self.complete(combined)
        prompt_tokens = max(1, len(combined) // 4)
        completion_tokens = max(1, len(text) // 4)
        return text, prompt_tokens, completion_tokens

    async def chat(self, req: ChatRequest) -> ChatResult:
        """Execute a scripted ChatProvider completion and record the full ChatRequest."""
        self.recorded_requests.append(req)
        combined = "\n".join(f"[{m.role.value}] {m.content}" for m in req.prompt.messages)
        self.calls.append(combined)
        text = self._next_item()
        prompt_tokens = max(1, len(combined) // 4)
        completion_tokens = max(1, len(text) // 4)
        return ChatResult(
            text=text,
            usage=TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cached_prompt_tokens=self._cached_prompt_tokens,
            ),
            model=self._model_name,
            profile=req.profile,
            provider_kind=self._provider_kind,
            latency_ms=1.0,
            prefix_sha256=req.prompt.prefix_sha256,
        )

    async def stream(self, req: ChatRequest) -> AsyncIterator[TokenDelta]:
        """Stream the next scripted response as two token deltas plus final usage."""
        result = await self.chat(req)
        midpoint = max(1, len(result.text) // 2)
        first = result.text[:midpoint]
        second = result.text[midpoint:]
        if first:
            yield TokenDelta(text=first)
        yield TokenDelta(text=second, finish_reason="stop", usage=result.usage)
