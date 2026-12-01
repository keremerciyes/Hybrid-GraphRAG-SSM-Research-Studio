"""Unit tests for ModelGateway: profile routing, structured repair/fallback, overflow, telemetry."""

from __future__ import annotations

import json

import pytest
from pydantic import BaseModel

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind
from ssm_studio.core.contracts.llm import ChatMessage, ChatRequest, ChatRole
from ssm_studio.core.errors import (
    ContextOverflowError,
    EmbeddingFingerprintMismatchError,
    ProviderUnavailableError,
    StructuredOutputError,
)
from ssm_studio.llm.embeddings import FingerprintGuardedEmbedder
from ssm_studio.llm.gateway import GatewayOptions, ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder, PromptBuildInput
from ssm_studio.llm.retry import RetryPolicy
from ssm_studio.llm.telemetry import TelemetryRecorder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import HashEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


class _RouterDecision(BaseModel):
    intent: str
    confidence: float


async def test_gateway_structured_output_repair_preserves_prefix_hash(
    test_settings: Settings,
) -> None:
    fast = ScriptedChatProvider(
        [
            "{not valid json",
            '```json\n{"intent": "QA", "confidence": 0.91}\n```',
        ],
        model_name="qwen2.5:1.5b-instruct-q4_K_M-8k",
        provider_kind=ProviderKind.LOCAL,
        cached_prompt_tokens=120,
    )
    telemetry = TelemetryRecorder()
    gateway = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_FAST: fast},
        options=GatewayOptions(token_counter=CalibratedTokenCounter(), telemetry=telemetry),
    )
    prompt = PromptBuilder().build(
        PromptBuildInput(
            template_name="pruner.v1",
            user_query="What is HiPPO?",
            output_schema=_RouterDecision.model_json_schema(),
        )
    )

    decision, result = await gateway.chat_structured(
        profile=ModelProfileName.LOCAL_FAST,
        prompt=prompt,
        response_model=_RouterDecision,
    )
    assert decision.intent == "QA"
    assert decision.confidence == 0.91
    assert result.repaired is True
    assert len(fast.recorded_requests) == 2
    assert fast.recorded_requests[0].prompt.prefix_sha256 == prompt.prefix_sha256
    assert fast.recorded_requests[1].prompt.prefix_sha256 == prompt.prefix_sha256
    req0_prefix = fast.recorded_requests[0].prompt.static_prefix
    req1_prefix = fast.recorded_requests[1].prompt.static_prefix
    assert req0_prefix == req1_prefix
    assert "validation" in fast.recorded_requests[1].prompt.dynamic_suffix[-1].content.lower()
    assert len(telemetry.events) == 2
    assert telemetry.total_cached_prompt_tokens == 240


async def test_gateway_structured_output_deterministic_fallback_and_strict_error(
    test_settings: Settings,
) -> None:
    fast = ScriptedChatProvider(["bad-1", "bad-2"])
    telemetry = TelemetryRecorder()
    gateway = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_FAST: fast},
        options=GatewayOptions(telemetry=telemetry),
    )
    prompt = PromptBuilder().build(
        PromptBuildInput(template_name="pruner.v1", user_query="Compare S4 and Mamba")
    )

    decision, result = await gateway.chat_structured(
        profile=ModelProfileName.LOCAL_FAST,
        prompt=prompt,
        response_model=_RouterDecision,
        fallback=lambda _raw: _RouterDecision(intent="PAPER_DIFF", confidence=0.5),
    )
    assert decision.intent == "PAPER_DIFF"
    assert "structured_output_fallback" in result.degraded
    assert telemetry.events[-1].degraded == ("structured_output_fallback",)

    # Without fallback, second validation failure raises StructuredOutputError
    fast2 = ScriptedChatProvider(["bad-1", "bad-2"])
    gateway2 = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_FAST: fast2},
    )
    with pytest.raises(StructuredOutputError):
        await gateway2.chat_structured(
            profile=ModelProfileName.LOCAL_FAST,
            prompt=prompt,
            response_model=_RouterDecision,
        )


async def test_gateway_preflight_context_overflow_raises_before_provider_call(
    test_settings: Settings,
) -> None:
    fast = ScriptedChatProvider(["should never be called"])
    gateway = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_FAST: fast},
        options=GatewayOptions(token_counter=CalibratedTokenCounter()),
    )
    huge_text = "ssm " * 12_000
    prompt = PromptBuilder().build(
        PromptBuildInput(template_name="pruner.v1", user_query=huge_text)
    )
    with pytest.raises(ContextOverflowError):
        await gateway.chat(ChatRequest(profile=ModelProfileName.LOCAL_FAST, prompt=prompt))
    assert fast.calls == []


async def test_gateway_retries_transient_provider_error_but_not_permanent_error(
    test_settings: Settings,
) -> None:
    transient = ProviderUnavailableError("rate limited", details={"retryable": True, "status": 429})
    fast = ScriptedChatProvider([transient, json.dumps({"ok": True})])
    gateway = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_FAST: fast},
        options=GatewayOptions(
            retry_policy=RetryPolicy(max_attempts=3, min_wait_s=0.0, max_wait_s=0.0)
        ),
    )
    prompt = PromptBuilder().build(PromptBuildInput(template_name="pruner.v1", user_query="hi"))
    res = await gateway.chat(ChatRequest(profile=ModelProfileName.LOCAL_FAST, prompt=prompt))
    assert res.text == '{"ok": true}'
    assert len(fast.recorded_requests) == 2

    permanent = ProviderUnavailableError(
        "unauthorized", details={"retryable": False, "status": 401}
    )
    fast_perm = ScriptedChatProvider([permanent, "never"])
    gateway_perm = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_FAST: fast_perm},
        options=GatewayOptions(
            retry_policy=RetryPolicy(max_attempts=3, min_wait_s=0.0, max_wait_s=0.0)
        ),
    )
    with pytest.raises(ProviderUnavailableError, match="unauthorized"):
        await gateway_perm.chat(ChatRequest(profile=ModelProfileName.LOCAL_FAST, prompt=prompt))
    assert len(fast_perm.recorded_requests) == 1


async def test_gateway_stream_records_telemetry(test_settings: Settings) -> None:
    coder = ScriptedChatProvider(["import torch"], model_name="qwen2.5-coder:3b-instruct-q4_K_M-8k")
    telemetry = TelemetryRecorder()
    gateway = ModelGateway(
        test_settings.llm,
        providers={ModelProfileName.LOCAL_CODER: coder},
        options=GatewayOptions(telemetry=telemetry),
    )
    prompt = PromptBuilder().build(PromptBuildInput(template_name="pruner.v1", user_query="code"))
    chunks = [
        delta.text
        async for delta in gateway.stream(
            ChatRequest(profile=ModelProfileName.LOCAL_CODER, prompt=prompt)
        )
    ]
    assert "".join(chunks) == "import torch"
    assert len(telemetry.events) == 1
    assert telemetry.events[0].profile == ModelProfileName.LOCAL_CODER


async def test_fingerprint_guarded_embedder_refuses_mismatch() -> None:
    store = InMemoryGraphStore()
    emb_a = HashEmbedder(dimensions=768, provider="ollama", model="nomic-embed-text")
    emb_b = HashEmbedder(dimensions=768, provider="openai", model="text-embedding-3-small")

    guarded_a = FingerprintGuardedEmbedder(emb_a, store)
    await guarded_a.verify_startup()
    vecs = await guarded_a.embed_documents(["HiPPO"])
    assert len(vecs) == 1

    guarded_b = FingerprintGuardedEmbedder(emb_b, store)
    with pytest.raises(EmbeddingFingerprintMismatchError):
        await guarded_b.verify_startup()

    _ = ChatMessage(role=ChatRole.USER, content="ok")
