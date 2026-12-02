"""Chainlit web UI adapter calling ResearchStudioService via studio contracts."""

from __future__ import annotations

from typing import Any

import chainlit as cl

from ssm_studio.core.container import build_service
from ssm_studio.core.contracts.agents import StudioRequest
from ssm_studio.core.contracts.events import (
    ErrorEvent,
    FinalEvent,
    StudioEvent,
    TokenDeltaEvent,
    VerificationResultEvent,
)
from ssm_studio.core.errors import StudioError
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.interfaces.ui.renderer import (
    build_source_elements,
    build_token_savings_card,
    event_to_step_spec,
    verifier_issue_steps,
)

_SERVICE_KEY = "ssm_studio_service"


async def _get_or_init_service() -> ResearchStudioService:
    cached = cl.user_session.get(_SERVICE_KEY)
    if isinstance(cached, ResearchStudioService):
        return cached
    service = build_service()
    await service.startup()
    cl.user_session.set(_SERVICE_KEY, service)
    return service


async def _emit_step_for_event(event: StudioEvent) -> None:
    spec = event_to_step_spec(event)
    if spec is None:
        return
    async with cl.Step(name=spec.name, type=spec.step_type) as step:
        step.output = spec.output
        if isinstance(event, VerificationResultEvent):
            for child_spec in verifier_issue_steps(event.report):
                async with cl.Step(name=child_spec.name, type=child_spec.step_type) as child:
                    child.output = child_spec.output


@cl.on_chat_start
async def on_chat_start() -> None:
    """Initialize ResearchStudioService for the chat session and show health status."""
    service = await _get_or_init_service()
    report = await service.health()
    components = ", ".join(f"{c.name}={c.status}" for c in report.components)
    await cl.Message(
        content=(
            "**SSM Studio** ready for State Space Model paper research and PyTorch synthesis.\n"
            f"- Health: `{report.status}` ({components})"
        )
    ).send()


@cl.on_chat_end
async def on_chat_end() -> None:
    """Close session-owned DB/HTTP pools when a Chainlit chat ends."""
    cached = cl.user_session.get(_SERVICE_KEY)
    if isinstance(cached, ResearchStudioService):
        await cached.shutdown()


@cl.on_message
async def on_message(message: cl.Message) -> None:
    """Stream StudioEvents into Chainlit steps, inline citations, and telemetry cards."""
    service = await _get_or_init_service()
    req = StudioRequest(query=message.content)
    outgoing = cl.Message(content="")
    final_event: FinalEvent | None = None

    try:
        async for event in service.stream(req):
            if isinstance(event, TokenDeltaEvent):
                await outgoing.stream_token(event.text)
            elif isinstance(event, FinalEvent):
                final_event = event
            else:
                await _emit_step_for_event(event)
                if isinstance(event, ErrorEvent):
                    await cl.Message(content=f"**Error (`{event.code}`):** {event.message}").send()
                    return
    except StudioError as exc:
        await cl.Message(content=f"**StudioError (`{exc.code}`):** {exc.message}").send()
        return

    if final_event is not None:
        response = final_event.response
        elements: list[Any] = [
            cl.Text(name=spec.name, display=spec.display, content=spec.content)
            for spec in build_source_elements(response.citations)
        ]
        outgoing.content = f"{response.markdown}\n\n{build_token_savings_card(response)}"
        outgoing.elements = elements
        await outgoing.send()
