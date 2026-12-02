"""TechDocAgent node: handles QA (answer mode) and technical doc synthesis (doc mode)."""

from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.deps import get_deps, trace_from_result
from ssm_studio.agents.state import AgentState
from ssm_studio.agents.verification.citation_checks import extract_citation_refs
from ssm_studio.agents.verification.code_checks import extract_code_blocks
from ssm_studio.core.contracts.agents import (
    AgentArtifact,
    ArtifactKind,
    Intent,
    SpecialistName,
    TraceEvent,
)
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.llm import ChatRequest
from ssm_studio.core.contracts.retrieval import ContextBundle
from ssm_studio.llm.prompts.builder import PromptBuildInput

_SMALL_QA_BUNDLE_TOKENS = 1500


def _format_feedback(state: AgentState, specialist: SpecialistName) -> str | None:
    if state.verification is None or state.verification.passed:
        return None
    relevant = [i for i in state.verification.issues if i.specialist == specialist]
    if not relevant:
        return None
    return "\n".join(f"- [{i.code.value}] {i.message}" for i in relevant)


def _select_profile(
    state: AgentState,
    context: ContextBundle,
    *,
    default_syn: ModelProfileName,
    qa_prefer_local: bool,
) -> ModelProfileName:
    intent = state.triage.intent if state.triage is not None else Intent.QA
    prefer_local = (
        state.request.prefer_local if state.request.prefer_local is not None else qa_prefer_local
    )
    if intent == Intent.QA and prefer_local and context.pruned_tokens <= _SMALL_QA_BUNDLE_TOKENS:
        return ModelProfileName.LOCAL_CODER
    return default_syn


def _build_dynamic_query(state: AgentState, *, mode: str) -> str:
    base = state.triage.rewritten_query if state.triage else state.request.query
    sections = [f"Mode: {mode}", f"Request: {base}"]
    prior = [
        (spec.value, state.artifacts[spec].markdown)
        for spec in (SpecialistName.COMPARATOR, SpecialistName.CODE_ARCHITECT)
        if spec in state.artifacts
    ]
    if prior:
        drafts = "\n\n".join(f"### Prior {name} output\n{body}" for name, body in prior)
        sections.append(f"Prior specialist drafts to integrate and cite cleanly:\n{drafts}")
    return "\n\n".join(sections)


async def tech_doc_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Produce cited QA answers or full technical documentation with Mermaid diagrams."""
    deps = get_deps(config)
    context = state.context or ContextBundle(items=(), facts=(), raw_tokens=0, pruned_tokens=0)
    intent = state.triage.intent if state.triage is not None else Intent.QA
    mode = "answer" if intent == Intent.QA else "doc"
    kind = ArtifactKind.ANSWER if mode == "answer" else ArtifactKind.DOC
    attempt = state.retry_count + 1

    if (state.retrieval is not None and state.retrieval.empty) or (
        not context.items and not context.facts
    ):
        artifact = AgentArtifact(
            specialist=SpecialistName.TECH_DOC,
            kind=kind,
            markdown="Insufficient evidence in the retrieved corpus to answer this request.",
            citations_used=(),
            attempt=attempt,
        )
        return {
            "artifacts": {SpecialistName.TECH_DOC: artifact},
            "cursor": state.cursor + 1,
            "trace": [
                TraceEvent(
                    node=SpecialistName.TECH_DOC.value,
                    note=f"mode={mode} empty_evidence_refusal",
                )
            ],
        }

    profile = _select_profile(
        state,
        context,
        default_syn=deps.settings.agents.synthesis_profile,
        qa_prefer_local=deps.settings.agents.qa_prefer_local,
    )
    prompt = deps.prompts.build(
        PromptBuildInput(
            template_name="tech_doc.v1",
            user_query=_build_dynamic_query(state, mode=mode),
            context_items=context.items,
            graph_facts=context.facts,
            verifier_feedback=_format_feedback(state, SpecialistName.TECH_DOC),
        )
    )
    result = await deps.gateway.chat(ChatRequest(profile=profile, prompt=prompt))
    refs = extract_citation_refs(result.text)
    blocks = extract_code_blocks(result.text)
    artifact = AgentArtifact(
        specialist=SpecialistName.TECH_DOC,
        kind=kind,
        markdown=result.text,
        code_blocks=blocks,
        citations_used=refs,
        attempt=attempt,
    )
    return {
        "artifacts": {SpecialistName.TECH_DOC: artifact},
        "cursor": state.cursor + 1,
        "trace": [
            trace_from_result(
                SpecialistName.TECH_DOC.value,
                result,
                note=f"mode={mode} attempt={attempt} citations={len(refs)}",
            )
        ],
    }
