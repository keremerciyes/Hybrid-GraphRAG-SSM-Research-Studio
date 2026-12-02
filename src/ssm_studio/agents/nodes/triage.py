"""Triage node: LOCAL_FAST intent classification with regex deterministic fallback."""

from __future__ import annotations

import re
import time

from langchain_core.runnables import RunnableConfig

from ssm_studio.agents.deps import get_deps, trace_from_result
from ssm_studio.agents.routing import plan_for_intent
from ssm_studio.agents.state import AgentState
from ssm_studio.core.contracts.agents import Intent, TraceEvent, TriageResult
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.errors import LLMError
from ssm_studio.llm.prompts.builder import PromptBuildInput

_SSM_ENTITY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Mamba-2", re.compile(r"\bmamba[\s\-]?2\b|\bssd\b", re.IGNORECASE)),
    ("Mamba", re.compile(r"\bmamba\b|\bs6\b", re.IGNORECASE)),
    ("S5", re.compile(r"\bs5\b", re.IGNORECASE)),
    ("S4", re.compile(r"\bs4\b|\bdplr\b", re.IGNORECASE)),
    ("H3", re.compile(r"\bh3\b", re.IGNORECASE)),
    ("HiPPO", re.compile(r"\bhippo\b", re.IGNORECASE)),
)
_CODE_KW_RE = re.compile(
    r"\b(code|implement|pytorch|torch|nn\.module|class|forward|kernel|script|block)\b",
    re.IGNORECASE,
)
_DIFF_KW_RE = re.compile(
    r"\b(compare|comparison|versus|vs\.?|diff|difference|contrast)\b", re.IGNORECASE
)
_DOC_KW_RE = re.compile(
    r"\b(document|documentation|doc|guide|architecture\s+doc|mermaid|diagram|writeup|spec)\b",
    re.IGNORECASE,
)


def fallback_triage(
    query: str,
    *,
    intent_override: Intent | None = None,
    target_papers: tuple[str, ...] = (),
    target_entities: tuple[str, ...] = (),
    used_fallback: bool = True,
) -> TriageResult:
    """Deterministic keyword/regex triage classifier used on override or LLM failure."""
    has_code = bool(_CODE_KW_RE.search(query))
    has_diff = bool(_DIFF_KW_RE.search(query))
    has_doc = bool(_DOC_KW_RE.search(query))

    if intent_override is not None:
        intent = intent_override
    elif has_doc or (has_code and has_diff):
        intent = Intent.DOC_GEN
    elif has_code:
        intent = Intent.CODE_GEN
    elif has_diff:
        intent = Intent.PAPER_DIFF
    else:
        intent = Intent.QA

    inferred_entities = list(target_entities)
    for canonical, pat in _SSM_ENTITY_PATTERNS:
        if pat.search(query) and canonical not in inferred_entities:
            inferred_entities.append(canonical)

    inferred_papers = list(target_papers) or list(inferred_entities)
    return TriageResult(
        intent=intent,
        confidence=1.0 if intent_override is not None else 0.55,
        target_papers=tuple(inferred_papers),
        target_entities=tuple(inferred_entities),
        rewritten_query=query.strip(),
        used_fallback=used_fallback,
    )


async def triage_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
    """Classify request intent and extract retrieval targets using LOCAL_FAST."""
    deps = get_deps(config)
    req = state.request
    if req.intent_override is not None:
        triage = fallback_triage(
            req.query,
            intent_override=req.intent_override,
            target_papers=req.target_papers,
            target_entities=req.target_entities,
            used_fallback=False,
        )
        return {
            "triage": triage,
            "plan": plan_for_intent(triage.intent),
            "cursor": 0,
            "trace": [
                TraceEvent(
                    node="triage",
                    note=f"intent_override={triage.intent.value}",
                )
            ],
        }

    prompt = deps.prompts.build(
        PromptBuildInput(
            template_name="triage.v1",
            user_query=req.query,
            output_schema=TriageResult.model_json_schema(),
        )
    )
    t0 = time.perf_counter()
    try:
        parsed, result = await deps.gateway.chat_structured(
            profile=ModelProfileName.LOCAL_FAST,
            prompt=prompt,
            response_model=TriageResult,
            fallback=lambda _raw: fallback_triage(
                req.query,
                target_papers=req.target_papers,
                target_entities=req.target_entities,
                used_fallback=True,
            ),
        )
        merged_entities = tuple(dict.fromkeys([*req.target_entities, *parsed.target_entities]))
        merged_papers = tuple(dict.fromkeys([*req.target_papers, *parsed.target_papers]))
        final_triage = parsed.model_copy(
            update={
                "target_entities": merged_entities,
                "target_papers": merged_papers,
                "used_fallback": parsed.used_fallback
                or ("structured_output_fallback" in result.degraded),
            }
        )
        extra_deg = ("triage_regex_fallback",) if final_triage.used_fallback else ()
        return {
            "triage": final_triage,
            "plan": plan_for_intent(final_triage.intent),
            "cursor": 0,
            "trace": [
                trace_from_result(
                    "triage",
                    result,
                    note=f"intent={final_triage.intent.value}",
                    extra_degraded=extra_deg,
                )
            ],
        }
    except LLMError as exc:
        latency_ms = (time.perf_counter() - t0) * 1000.0
        triage = fallback_triage(
            req.query,
            target_papers=req.target_papers,
            target_entities=req.target_entities,
            used_fallback=True,
        )
        return {
            "triage": triage,
            "plan": plan_for_intent(triage.intent),
            "cursor": 0,
            "trace": [
                TraceEvent(
                    node="triage",
                    profile=ModelProfileName.LOCAL_FAST,
                    latency_ms=latency_ms,
                    note=f"intent={triage.intent.value} fallback_error={exc.code}",
                    degraded=("triage_regex_fallback", f"triage_llm_error:{exc.code}"),
                )
            ],
        }
