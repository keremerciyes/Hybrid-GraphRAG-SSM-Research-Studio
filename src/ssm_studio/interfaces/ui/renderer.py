"""Pure UI-agnostic view-model mapping from StudioEvent/StudioResponse to Chainlit steps."""

from __future__ import annotations

from typing import Literal

from ssm_studio.core.contracts.agents import StudioResponse, VerificationReport
from ssm_studio.core.contracts.common import ProviderKind, StrictContract
from ssm_studio.core.contracts.events import (
    ErrorEvent,
    NodeFinishedEvent,
    NodeStartedEvent,
    RetrievalSummaryEvent,
    StudioEvent,
    VerificationResultEvent,
)
from ssm_studio.core.contracts.llm import TokenUsage
from ssm_studio.core.contracts.retrieval import Citation


class StepSpec(StrictContract):
    """Framework-free specification for one Chainlit execution step."""

    name: str
    step_type: Literal["run", "tool", "llm"]
    output: str
    badge: str


class SourceElementSpec(StrictContract):
    """Framework-free specification for one clickable inline citation element."""

    name: str
    display: Literal["inline", "side"] = "inline"
    content: str


def format_provider_badge(provider_kind: ProviderKind | None) -> str:
    """Return user-facing Local / Cloud / System routing badge."""
    if provider_kind is ProviderKind.LOCAL:
        return "Local 🖥"
    if provider_kind is ProviderKind.CLOUD:
        return "Cloud ☁"
    return "System ⚙"


def _format_usage(usage: TokenUsage | None) -> str:
    if usage is None:
        return ""
    cached = f", {usage.cached_prompt_tokens} cached" if usage.cached_prompt_tokens else ""
    return f"Tokens: {usage.prompt_tokens} in / {usage.completion_tokens} out{cached}"


def _format_node_finished(event: NodeFinishedEvent, badge: str) -> StepSpec:
    parts: list[str] = []
    if event.profile is not None:
        parts.append(f"Profile: `{event.profile.value}`")
    parts.append(f"Latency: {event.latency_ms:.1f} ms")
    usage_str = _format_usage(event.usage)
    if usage_str:
        parts.append(usage_str)
    if event.note:
        parts.append(f"Note: {event.note}")
    if event.degraded:
        parts.append(f"Degraded: {', '.join(event.degraded)}")
    return StepSpec(
        name=f"{badge} · {event.node}",
        step_type="llm" if event.profile is not None else "tool",
        output=" | ".join(parts),
        badge=badge,
    )


def event_to_step_spec(event: StudioEvent) -> StepSpec | None:
    """Map a streamed StudioEvent to a Chainlit step spec, or None for token/final events."""
    spec: StepSpec | None = None
    badge = format_provider_badge(event.provider_kind)
    if isinstance(event, NodeStartedEvent):
        profile_txt = (
            f"Profile: `{event.profile.value}`" if event.profile is not None else "Started"
        )
        spec = StepSpec(
            name=f"{badge} · {event.node}",
            step_type="run",
            output=profile_txt,
            badge=badge,
        )
    elif isinstance(event, NodeFinishedEvent):
        spec = _format_node_finished(event, badge)
    elif isinstance(event, RetrievalSummaryEvent):
        parts = [
            f"Hits: {event.hit_count}",
            f"Facts: {event.fact_count}",
            f"Tokens: {event.raw_tokens} -> {event.pruned_tokens}",
        ]
        if event.degraded:
            parts.append(f"Degraded: {', '.join(event.degraded)}")
        spec = StepSpec(
            name=f"{badge} · retrieval",
            step_type="tool",
            output=" | ".join(parts),
            badge=badge,
        )
    elif isinstance(event, VerificationResultEvent):
        status = "PASSED" if event.report.passed else "FAILED"
        output = (
            f"Status: {status} | Attempt: {event.report.attempt} | "
            f"Smoke test: {event.report.smoke_test_status} | Issues: {len(event.report.issues)}"
        )
        spec = StepSpec(
            name=f"{badge} · verifier",
            step_type="run",
            output=output,
            badge=badge,
        )
    elif isinstance(event, ErrorEvent):
        spec = StepSpec(
            name=f"{badge} · error ({event.code})",
            step_type="run",
            output=event.message,
            badge=badge,
        )
    return spec


def verifier_issue_steps(report: VerificationReport) -> list[StepSpec]:
    """Convert VerificationIssue records into child step specs under the verifier step."""
    steps: list[StepSpec] = []
    badge = format_provider_badge(None)
    for issue in report.issues:
        loc = f" | Location: {issue.location}" if issue.location else ""
        sev = issue.severity.value.upper()
        steps.append(
            StepSpec(
                name=f"[{sev}] {issue.code.value} ({issue.specialist.value})",
                step_type="tool",
                output=f"{issue.message}{loc}",
                badge=badge,
            )
        )
    return steps


def build_source_elements(citations: tuple[Citation, ...]) -> list[SourceElementSpec]:
    """Build clickable inline citation specs keyed by deterministic `[C#]` ref."""
    elements: list[SourceElementSpec] = []
    for citation in citations:
        section = f" · {citation.section}" if citation.section else ""
        body = (
            f"**{citation.doc_title}** — p. {citation.page}{section}\n"
            f"- Type: `{citation.chunk_type.value}`\n"
            f"- Chunk ID: `{citation.chunk_id}`\n"
            f"- Doc ID: `{citation.doc_id}`"
        )
        elements.append(
            SourceElementSpec(
                name=f"[{citation.ref}]",
                display="inline",
                content=body,
            )
        )
    return elements


def build_token_savings_card(response: StudioResponse) -> str:
    """Format token savings, Local/Cloud call breakdown, and degradation summary card."""
    saved_pct = (
        max(0.0, (1.0 - (response.pruned_tokens / response.raw_tokens)) * 100.0)
        if response.raw_tokens > 0
        else 0.0
    )
    local_calls = sum(1 for ev in response.trace if ev.provider_kind is ProviderKind.LOCAL)
    cloud_calls = sum(1 for ev in response.trace if ev.provider_kind is ProviderKind.CLOUD)
    system_calls = sum(1 for ev in response.trace if ev.provider_kind is None)
    prompt_tokens = sum(ev.usage.prompt_tokens for ev in response.trace if ev.usage is not None)
    completion_tokens = sum(
        ev.usage.completion_tokens for ev in response.trace if ev.usage is not None
    )
    cached_tokens = sum(
        ev.usage.cached_prompt_tokens or 0 for ev in response.trace if ev.usage is not None
    )
    ver_label = "PASSED" if response.verification.passed else "FAILED"
    lines = [
        "---",
        "### Telemetry & Context Pruning",
        (
            f"- **Context pruning:** {response.raw_tokens} -> {response.pruned_tokens} tokens "
            f"({saved_pct:.1f}% saved)"
        ),
        (
            f"- **Calls:** Local 🖥: {local_calls} | Cloud ☁: {cloud_calls} | "
            f"System ⚙: {system_calls}"
        ),
        (
            f"- **Token usage:** {prompt_tokens} prompt / {completion_tokens} completion "
            f"({cached_tokens} cached)"
        ),
        f"- **Verification:** {ver_label} (retries: {response.retry_count})",
    ]
    if response.degraded:
        lines.append(f"- **Degraded:** {', '.join(response.degraded)}")
    return "\n".join(lines)
