"""Verifier and bounded route_back nodes enforcing AST, policy, citation, and Mermaid rules."""

from __future__ import annotations

import time
from typing import Literal

import anyio
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from ssm_studio.agents.deps import get_deps
from ssm_studio.agents.routing import first_failing_specialist_index
from ssm_studio.agents.state import AgentState
from ssm_studio.agents.verification.citation_checks import check_citations_and_equations
from ssm_studio.agents.verification.code_checks import check_python_syntax_and_policy
from ssm_studio.agents.verification.mermaid_checks import check_mermaid_blocks
from ssm_studio.agents.verification.sandbox import run_code_smoke_test
from ssm_studio.core.contracts.agents import (
    SpecialistName,
    TraceEvent,
    VerificationIssue,
    VerificationIssueCode,
    VerificationReport,
    VerificationSeverity,
)
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.errors import LLMError
from ssm_studio.llm.prompts.builder import PromptBuildInput


class _CriticVerdict(BaseModel):
    supported: bool
    reason: str


async def _run_optional_critic(
    state: AgentState,
    config: RunnableConfig,
) -> tuple[list[VerificationIssue], list[str], TraceEvent | None]:
    deps = get_deps(config)
    context = state.context
    if not state.request.enable_llm_critic or context is None or not context.items:
        return [], [], None

    target_spec = (
        SpecialistName.TECH_DOC
        if SpecialistName.TECH_DOC in state.artifacts
        else (SpecialistName.COMPARATOR if SpecialistName.COMPARATOR in state.artifacts else None)
    )
    if target_spec is None:
        return [], [], None
    artifact = state.artifacts[target_spec]
    prompt = deps.prompts.build(
        PromptBuildInput(
            template_name="verifier_critic.v1",
            user_query=f"Candidate claims:\n{artifact.markdown}",
            output_schema=_CriticVerdict.model_json_schema(),
            context_items=context.items,
            graph_facts=context.facts,
        )
    )
    try:
        verdict, result = await deps.gateway.chat_structured(
            profile=ModelProfileName.LOCAL_FAST,
            prompt=prompt,
            response_model=_CriticVerdict,
            fallback=lambda _raw: _CriticVerdict(supported=True, reason="critic_parse_fallback"),
        )
        issues: list[VerificationIssue] = []
        degraded = list(result.degraded)
        if not verdict.supported:
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.MISSING_CITATION,
                    specialist=target_spec,
                    message=f"Grounding critic flagged unsupported claim: {verdict.reason}",
                    location="critic",
                )
            )
        trace = TraceEvent(
            node="verifier_critic",
            profile=result.profile,
            model=result.model,
            provider_kind=result.provider_kind,
            latency_ms=result.latency_ms,
            usage=result.usage,
            note=f"supported={verdict.supported}",
            degraded=tuple(degraded),
        )
        return issues, degraded, trace
    except LLMError as exc:
        return [], [f"verifier_critic_unavailable:{exc.code}"], None


async def verifier_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Run deterministic code/citation/equation/Mermaid checks and optional smoke/critic."""
    deps = get_deps(config)
    t0 = time.perf_counter()
    attempt = state.retry_count + 1
    retrieval_empty = bool(state.retrieval and state.retrieval.empty) or (
        state.context is not None and not state.context.items and not state.context.facts
    )

    issues: list[VerificationIssue] = []
    degraded: list[str] = []

    for spec in state.plan:
        artifact = state.artifacts.get(spec)
        if artifact is None:
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.EMPTY_OUTPUT,
                    specialist=spec,
                    message=f"Specialist '{spec.value}' produced no artifact",
                )
            )
            continue
        issues.extend(
            check_citations_and_equations(
                artifact,
                state.context,
                retrieval_empty=retrieval_empty,
            )
        )
        if spec == SpecialistName.CODE_ARCHITECT or artifact.code_blocks:
            issues.extend(
                check_python_syntax_and_policy(
                    artifact.code_blocks,
                    specialist=spec,
                    require_nn_module=(
                        spec == SpecialistName.CODE_ARCHITECT and not retrieval_empty
                    ),
                )
            )
        if spec == SpecialistName.TECH_DOC or "```mermaid" in artifact.markdown.lower():
            issues.extend(check_mermaid_blocks(artifact.markdown, specialist=spec))

    smoke_status: Literal["not_run", "passed", "failed", "skipped"] = "not_run"
    smoke_detail: str | None = None
    allow_smoke = (
        state.request.allow_code_smoke_test
        if state.request.allow_code_smoke_test is not None
        else deps.settings.agents.allow_code_smoke_test
    )
    code_art = state.artifacts.get(SpecialistName.CODE_ARCHITECT)
    code_has_errors = any(i.specialist == SpecialistName.CODE_ARCHITECT for i in issues)
    if allow_smoke and code_art is not None and code_art.code_blocks and not code_has_errors:
        combined_code = "\n\n".join(b.code for b in code_art.code_blocks)
        outcome = await anyio.to_thread.run_sync(
            lambda: run_code_smoke_test(
                combined_code,
                timeout_s=deps.smoke_timeout_s,
                require_torch=True,
            )
        )
        smoke_status = outcome.status
        smoke_detail = outcome.detail
        if outcome.status == "skipped":
            degraded.append("smoke_test_skipped:torch_unavailable")
        elif outcome.status == "failed":
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.SMOKE_TEST_FAILED,
                    specialist=SpecialistName.CODE_ARCHITECT,
                    message=f"Smoke test failed: {outcome.detail}",
                    location="smoke_test",
                )
            )

    critic_issues, critic_deg, critic_trace = await _run_optional_critic(state, config)
    issues.extend(critic_issues)
    degraded.extend(critic_deg)

    passed = not any(i.severity == VerificationSeverity.ERROR for i in issues)
    report = VerificationReport(
        passed=passed,
        issues=tuple(issues),
        attempt=attempt,
        smoke_test_status=smoke_status,
        smoke_test_detail=smoke_detail,
    )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    traces = [
        TraceEvent(
            node="verifier",
            latency_ms=latency_ms,
            note=f"passed={passed} issues={len(issues)} smoke={smoke_status}",
            degraded=tuple(dict.fromkeys(degraded)),
        )
    ]
    if critic_trace is not None:
        traces.append(critic_trace)

    return {
        "verification": report,
        "trace": traces,
    }


async def route_back_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Increment retry_count and rewind cursor to the earliest failing specialist."""
    _ = config
    next_cursor = first_failing_specialist_index(state)
    new_retry = state.retry_count + 1
    return {
        "retry_count": new_retry,
        "cursor": next_cursor,
        "trace": [
            TraceEvent(
                node="route_back",
                note=f"retry_count={new_retry} reset_cursor={next_cursor}",
            )
        ],
    }
