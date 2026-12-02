"""Deterministic intent-to-plan mapping, cursor dispatch, and verifier retry routing."""

from __future__ import annotations

from enum import StrEnum

from ssm_studio.agents.state import AgentState
from ssm_studio.core.contracts.agents import Intent, SpecialistName


class RouteTarget(StrEnum):
    """Named graph edge targets returned by conditional routing functions."""

    COMPARATOR = "comparator"
    CODE_ARCHITECT = "code_architect"
    TECH_DOC = "tech_doc"
    VERIFIER = "verifier"
    ROUTE_BACK = "route_back"
    FINALIZE = "finalize"


_SPECIALIST_TO_TARGET: dict[SpecialistName, RouteTarget] = {
    SpecialistName.COMPARATOR: RouteTarget.COMPARATOR,
    SpecialistName.CODE_ARCHITECT: RouteTarget.CODE_ARCHITECT,
    SpecialistName.TECH_DOC: RouteTarget.TECH_DOC,
}


def plan_for_intent(intent: Intent) -> list[SpecialistName]:
    """Return the sequential specialist execution queue for a classified intent."""
    if intent == Intent.QA:
        return [SpecialistName.TECH_DOC]
    if intent == Intent.PAPER_DIFF:
        return [SpecialistName.COMPARATOR, SpecialistName.TECH_DOC]
    if intent == Intent.CODE_GEN:
        return [SpecialistName.CODE_ARCHITECT]
    return [
        SpecialistName.COMPARATOR,
        SpecialistName.CODE_ARCHITECT,
        SpecialistName.TECH_DOC,
    ]


def route_dispatch(state: AgentState) -> RouteTarget:
    """Dispatch to the next specialist in state.plan, or verifier when exhausted."""
    if state.cursor < len(state.plan):
        return _SPECIALIST_TO_TARGET[state.plan[state.cursor]]
    return RouteTarget.VERIFIER


def first_failing_specialist_index(state: AgentState) -> int:
    """Return earliest plan index whose specialist produced a verification issue."""
    if state.verification is None or not state.verification.issues:
        return 0
    failing = {issue.specialist for issue in state.verification.issues}
    for idx, specialist in enumerate(state.plan):
        if specialist in failing:
            return idx
    return 0


def route_after_verifier(state: AgentState, *, max_retries: int) -> RouteTarget:
    """Route to finalize when passed or max_retries reached; otherwise route_back."""
    if state.verification is not None and state.verification.passed:
        return RouteTarget.FINALIZE
    if state.retry_count < max_retries:
        return RouteTarget.ROUTE_BACK
    return RouteTarget.FINALIZE
