"""SSE serialization helpers for StudioEvent streams."""

from __future__ import annotations

from collections.abc import AsyncIterator

from ssm_studio.core.contracts.events import StudioEvent


def encode_studio_event(event: StudioEvent) -> dict[str, str]:
    """Serialize a StudioEvent discriminated union item into an SSE event dict."""
    return {
        "event": event.event_type,
        "data": event.model_dump_json(),
    }


async def stream_studio_events(events: AsyncIterator[StudioEvent]) -> AsyncIterator[dict[str, str]]:
    """Adapt an AsyncIterator[StudioEvent] into EventSourceResponse frames."""
    async for event in events:
        yield encode_studio_event(event)
