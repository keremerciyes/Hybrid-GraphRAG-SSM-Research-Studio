"""Unit tests for pure Chainlit UI event, citation, and telemetry rendering helpers."""

from __future__ import annotations

from ssm_studio.core.contracts.agents import (
    Intent,
    SpecialistName,
    StudioResponse,
    TraceEvent,
    VerificationIssue,
    VerificationIssueCode,
    VerificationReport,
    VerificationSeverity,
)
from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind
from ssm_studio.core.contracts.documents import ChunkType
from ssm_studio.core.contracts.events import (
    ErrorEvent,
    FinalEvent,
    NodeFinishedEvent,
    NodeStartedEvent,
    RetrievalSummaryEvent,
    VerificationResultEvent,
)
from ssm_studio.core.contracts.llm import TokenUsage
from ssm_studio.core.contracts.retrieval import Citation
from ssm_studio.interfaces.ui.renderer import (
    build_source_elements,
    build_token_savings_card,
    event_to_step_spec,
    format_provider_badge,
    verifier_issue_steps,
)


def test_format_provider_badge_values() -> None:
    assert format_provider_badge(ProviderKind.LOCAL) == "Local 🖥"
    assert format_provider_badge(ProviderKind.CLOUD) == "Cloud ☁"
    assert format_provider_badge(None) == "System ⚙"


def test_event_to_step_spec_renders_badges_latency_and_tokens() -> None:
    started = NodeStartedEvent(
        node="triage",
        profile=ModelProfileName.LOCAL_FAST,
        provider_kind=ProviderKind.LOCAL,
    )
    started_spec = event_to_step_spec(started)
    assert started_spec is not None
    assert "Local 🖥" in started_spec.name
    assert "triage" in started_spec.name

    finished = NodeFinishedEvent(
        node="comparator",
        profile=ModelProfileName.CLOUD_STRONG,
        provider_kind=ProviderKind.CLOUD,
        latency_ms=412.5,
        usage=TokenUsage(prompt_tokens=300, completion_tokens=120, cached_prompt_tokens=200),
        note="Compared S4 vs Mamba-2",
        degraded=("critic_skipped",),
    )
    finished_spec = event_to_step_spec(finished)
    assert finished_spec is not None
    assert "Cloud ☁" in finished_spec.name
    assert "412.5" in finished_spec.output
    assert "300" in finished_spec.output
    assert "200 cached" in finished_spec.output
    assert "critic_skipped" in finished_spec.output

    retrieval = RetrievalSummaryEvent(
        node="retrieve",
        hit_count=8,
        fact_count=5,
        raw_tokens=1600,
        pruned_tokens=480,
    )
    ret_spec = event_to_step_spec(retrieval)
    assert ret_spec is not None
    assert "System ⚙" in ret_spec.name
    assert "8" in ret_spec.output
    assert "1600 -> 480" in ret_spec.output

    ver_event = VerificationResultEvent(
        node="verifier",
        report=VerificationReport(
            passed=False,
            attempt=1,
            smoke_test_status="failed",
            issues=(
                VerificationIssue(
                    code=VerificationIssueCode.MISSING_CITATION,
                    specialist=SpecialistName.COMPARATOR,
                    message="Need [C1] on SSD claim",
                    location="line 2",
                    severity=VerificationSeverity.ERROR,
                ),
            ),
        ),
    )
    ver_spec = event_to_step_spec(ver_event)
    assert ver_spec is not None
    assert "FAILED" in ver_spec.output
    assert "Issues: 1" in ver_spec.output

    err_spec = event_to_step_spec(ErrorEvent(node="api", code="PROVIDER_DOWN", message="offline"))
    assert err_spec is not None
    assert "PROVIDER_DOWN" in err_spec.name
    assert "offline" in err_spec.output

    final_resp = StudioResponse(
        query="Compare S4 and Mamba-2",
        intent=Intent.PAPER_DIFF,
        markdown="Comparison [C1]",
        verification=VerificationReport(passed=True),
    )
    assert event_to_step_spec(FinalEvent(node="final", response=final_resp)) is None


def test_verifier_issue_steps_and_source_elements() -> None:
    report = VerificationReport(
        passed=False,
        issues=(
            VerificationIssue(
                code=VerificationIssueCode.SYNTAX_ERROR,
                specialist=SpecialistName.CODE_ARCHITECT,
                message="Invalid Python syntax",
                location="block 1 line 4",
                severity=VerificationSeverity.ERROR,
            ),
        ),
    )
    issue_specs = verifier_issue_steps(report)
    assert len(issue_specs) == 1
    assert "SYNTAX_ERROR" in issue_specs[0].name
    assert "block 1 line 4" in issue_specs[0].output

    citations = (
        Citation(
            ref="C1",
            chunk_id="chunk-1",
            doc_id="doc-1",
            doc_title="Mamba-2",
            page=5,
            section="3.2 SSD",
            chunk_type=ChunkType.EQUATION,
        ),
    )
    elements = build_source_elements(citations)
    assert len(elements) == 1
    assert elements[0].name == "[C1]"
    assert "Mamba-2" in elements[0].content
    assert "p. 5" in elements[0].content
    assert "3.2 SSD" in elements[0].content


def test_build_token_savings_card_computes_reduction_and_telemetry() -> None:
    response = StudioResponse(
        query="What is SSD?",
        intent=Intent.QA,
        markdown="SSD links SSMs and attention [C1].",
        citations=(
            Citation(
                ref="C1",
                chunk_id="c1",
                doc_id="d1",
                doc_title="Mamba-2",
                page=4,
            ),
        ),
        verification=VerificationReport(passed=True, smoke_test_status="not_run"),
        trace=(
            TraceEvent(
                node="triage",
                profile=ModelProfileName.LOCAL_FAST,
                model="qwen2.5:1.5b",
                provider_kind=ProviderKind.LOCAL,
                latency_ms=12.0,
                usage=TokenUsage(prompt_tokens=200, completion_tokens=40),
            ),
            TraceEvent(
                node="synthesizer",
                profile=ModelProfileName.CLOUD_STRONG,
                model="gemini-2.5-flash-lite",
                provider_kind=ProviderKind.CLOUD,
                latency_ms=250.0,
                usage=TokenUsage(
                    prompt_tokens=500,
                    completion_tokens=110,
                    cached_prompt_tokens=300,
                ),
            ),
        ),
        degraded=("critic_skipped",),
        raw_tokens=2000,
        pruned_tokens=500,
        retry_count=1,
    )
    card = build_token_savings_card(response)
    assert "2000 -> 500" in card
    assert "75.0% saved" in card
    assert "Local 🖥: 1" in card
    assert "Cloud ☁: 1" in card
    assert "300 cached" in card
    assert "critic_skipped" in card
