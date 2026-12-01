"""Structured LLM call telemetry collection and stderr logging."""

from __future__ import annotations

from collections import defaultdict

from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.llm import LLMCallTelemetry
from ssm_studio.core.logs import get_logger


class TelemetryRecorder:
    """In-session collector for LLMCallTelemetry emitted by ModelGateway."""

    def __init__(self) -> None:
        self._events: list[LLMCallTelemetry] = []
        self._logger = get_logger(__name__)

    @property
    def events(self) -> tuple[LLMCallTelemetry, ...]:
        """Return immutable snapshot of recorded telemetry events."""
        return tuple(self._events)

    def record(self, event: LLMCallTelemetry) -> None:
        """Append telemetry event and emit structured stderr log (without prompt content)."""
        self._events.append(event)
        self._logger.info(
            "llm.call",
            profile=event.profile.value,
            model=event.model,
            provider_kind=event.provider_kind.value,
            latency_ms=round(event.latency_ms, 2),
            load_duration_ms=event.load_duration_ms,
            prompt_tokens=event.usage.prompt_tokens,
            completion_tokens=event.usage.completion_tokens,
            cached_prompt_tokens=event.usage.cached_prompt_tokens,
            prefix_sha256=event.prefix_sha256[:12],
            repaired=event.repaired,
            degraded=list(event.degraded),
        )

    @property
    def total_prompt_tokens(self) -> int:
        """Total prompt tokens across recorded calls."""
        return sum(e.usage.prompt_tokens for e in self._events)

    @property
    def total_completion_tokens(self) -> int:
        """Total completion tokens across recorded calls."""
        return sum(e.usage.completion_tokens for e in self._events)

    @property
    def total_cached_prompt_tokens(self) -> int:
        """Total cached prompt tokens across recorded calls."""
        return sum(e.usage.cached_prompt_tokens or 0 for e in self._events)

    def by_profile(self) -> dict[ModelProfileName, list[LLMCallTelemetry]]:
        """Group recorded events by logical ModelProfileName."""
        grouped: dict[ModelProfileName, list[LLMCallTelemetry]] = defaultdict(list)
        for event in self._events:
            grouped[event.profile].append(event)
        return dict(grouped)

    def clear(self) -> None:
        """Reset recorded events."""
        self._events.clear()
