"""Unit tests for AgentState reducers, intent routing plans, dispatch, and verifier bounds."""

from __future__ import annotations

from ssm_studio.agents.routing import (
    RouteTarget,
    first_failing_specialist_index,
    plan_for_intent,
    route_after_verifier,
    route_dispatch,
)
from ssm_studio.agents.state import AgentState, merge_artifacts
from ssm_studio.core.contracts.agents import (
    AgentArtifact,
    ArtifactKind,
    Intent,
    SpecialistName,
    StudioRequest,
    VerificationIssue,
    VerificationIssueCode,
    VerificationReport,
)


def test_merge_artifacts_overwrites_by_specialist_key() -> None:
    draft1 = AgentArtifact(
        specialist=SpecialistName.CODE_ARCHITECT,
        kind=ArtifactKind.CODE,
        markdown="broken draft",
        attempt=1,
    )
    comp = AgentArtifact(
        specialist=SpecialistName.COMPARATOR,
        kind=ArtifactKind.COMPARISON,
        markdown="S4 vs Mamba [C1]",
        attempt=1,
    )
    draft2 = AgentArtifact(
        specialist=SpecialistName.CODE_ARCHITECT,
        kind=ArtifactKind.CODE,
        markdown="fixed draft [C1]",
        attempt=2,
    )
    merged = merge_artifacts(
        {SpecialistName.CODE_ARCHITECT: draft1}, {SpecialistName.COMPARATOR: comp}
    )
    merged2 = merge_artifacts(merged, {SpecialistName.CODE_ARCHITECT: draft2})
    assert len(merged2) == 2
    assert merged2[SpecialistName.CODE_ARCHITECT].attempt == 2
    assert merged2[SpecialistName.CODE_ARCHITECT].markdown == "fixed draft [C1]"
    assert merged2[SpecialistName.COMPARATOR].markdown == "S4 vs Mamba [C1]"


def test_plan_for_all_four_intents() -> None:
    assert plan_for_intent(Intent.QA) == [SpecialistName.TECH_DOC]
    assert plan_for_intent(Intent.PAPER_DIFF) == [
        SpecialistName.COMPARATOR,
        SpecialistName.TECH_DOC,
    ]
    assert plan_for_intent(Intent.CODE_GEN) == [SpecialistName.CODE_ARCHITECT]
    assert plan_for_intent(Intent.DOC_GEN) == [
        SpecialistName.COMPARATOR,
        SpecialistName.CODE_ARCHITECT,
        SpecialistName.TECH_DOC,
    ]


def test_route_dispatch_advances_then_verifies() -> None:
    req = StudioRequest(query="Explain Mamba-2")
    s0 = AgentState(
        request=req,
        plan=[SpecialistName.COMPARATOR, SpecialistName.TECH_DOC],
        cursor=0,
    )
    assert route_dispatch(s0) == RouteTarget.COMPARATOR
    s1 = s0.model_copy(update={"cursor": 1})
    assert route_dispatch(s1) == RouteTarget.TECH_DOC
    s2 = s0.model_copy(update={"cursor": 2})
    assert route_dispatch(s2) == RouteTarget.VERIFIER


def test_route_after_verifier_respects_max_retries_and_finds_first_failing() -> None:
    req = StudioRequest(query="Compare and code Mamba")
    plan = [SpecialistName.COMPARATOR, SpecialistName.CODE_ARCHITECT, SpecialistName.TECH_DOC]

    passed_state = AgentState(
        request=req,
        plan=plan,
        verification=VerificationReport(passed=True, attempt=1),
        retry_count=0,
    )
    assert route_after_verifier(passed_state, max_retries=2) == RouteTarget.FINALIZE

    fail_state = AgentState(
        request=req,
        plan=plan,
        verification=VerificationReport(
            passed=False,
            attempt=1,
            issues=(
                VerificationIssue(
                    code=VerificationIssueCode.SYNTAX_ERROR,
                    specialist=SpecialistName.CODE_ARCHITECT,
                    message="bad syntax",
                ),
            ),
        ),
        retry_count=0,
    )
    assert first_failing_specialist_index(fail_state) == 1
    assert route_after_verifier(fail_state, max_retries=2) == RouteTarget.ROUTE_BACK

    exhausted = fail_state.model_copy(update={"retry_count": 2})
    assert route_after_verifier(exhausted, max_retries=2) == RouteTarget.FINALIZE
