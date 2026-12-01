"""Scripted fake LLM provider implementing Phase 0 complete and JsonCompleter."""

from __future__ import annotations

from collections import deque

from ssm_studio.core.errors import StructuredOutputError


class ScriptedChatProvider:
    """Queues pre-scripted responses and records incoming prompts."""

    def __init__(
        self,
        responses: list[str] | None = None,
        *,
        model_name: str = "scripted-fake-v1",
    ) -> None:
        self._queue: deque[str] = deque(responses or [])
        self._model_name = model_name
        self.calls: list[str] = []

    @property
    def model_name(self) -> str:
        """Model name reported for provenance."""
        return self._model_name

    def push(self, response: str) -> None:
        """Append another scripted response to the queue."""
        self._queue.append(response)

    async def complete(self, prompt: str) -> str:
        """Record prompt and return the next scripted response."""
        self.calls.append(prompt)
        if not self._queue:
            raise StructuredOutputError("ScriptedChatProvider queue exhausted")
        return self._queue.popleft()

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
