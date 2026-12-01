"""Contract tests for OpenAICompatProvider across Ollama, llama.cpp, vLLM, OpenAI, and Gemini."""

from __future__ import annotations

import json
from dataclasses import dataclass

import httpx
import pytest
import respx
from tests.contract.fixtures.llm_responses import (
    embeddings_response,
    gemini_compat_chat_response,
    llamacpp_chat_response,
    ollama_chat_response,
    openai_chat_response,
    sse_stream_payload,
    vllm_chat_response,
)

from ssm_studio.core.config import EmbeddingSettings, ModelProfileConfig, Settings
from ssm_studio.core.contracts.common import ModelProfileName, ProviderKind
from ssm_studio.core.contracts.llm import ChatRequest
from ssm_studio.core.errors import EmbeddingFingerprintMismatchError, ProviderUnavailableError
from ssm_studio.llm.gateway import GatewayOptions, ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder, PromptBuildInput
from ssm_studio.llm.providers.openai_compat import OpenAICompatEmbedder, OpenAICompatProvider
from ssm_studio.llm.retry import RetryPolicy


@dataclass(frozen=True)
class _BackendCase:
    backend_name: str
    base_url: str
    model: str
    kind: ProviderKind
    payload: dict[str, object]
    expected_cached: int
    expected_load_ms: float | None


_BACKEND_CASES = [
    _BackendCase(
        backend_name="ollama",
        base_url="http://localhost:11434/v1",
        model="qwen2.5:1.5b-instruct-q4_K_M-8k",
        kind=ProviderKind.LOCAL,
        payload=ollama_chat_response(),
        expected_cached=64,
        expected_load_ms=12.5,
    ),
    _BackendCase(
        backend_name="llamacpp",
        base_url="http://localhost:8080/v1",
        model="qwen2.5-coder-3b-q4_k_m.gguf",
        kind=ProviderKind.LOCAL,
        payload=llamacpp_chat_response(),
        expected_cached=112,
        expected_load_ms=None,
    ),
    _BackendCase(
        backend_name="vllm",
        base_url="http://gpu-box:8000/v1",
        model="Qwen/Qwen2.5-Coder-7B-Instruct-AWQ",
        kind=ProviderKind.LOCAL,
        payload=vllm_chat_response(),
        expected_cached=192,
        expected_load_ms=None,
    ),
    _BackendCase(
        backend_name="openai",
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
        kind=ProviderKind.CLOUD,
        payload=openai_chat_response(),
        expected_cached=96,
        expected_load_ms=None,
    ),
    _BackendCase(
        backend_name="gemini_compat",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-2.5-flash-lite",
        kind=ProviderKind.CLOUD,
        payload=gemini_compat_chat_response(),
        expected_cached=240,
        expected_load_ms=None,
    ),
]


@pytest.mark.parametrize("case", _BACKEND_CASES, ids=lambda c: c.backend_name)
async def test_single_provider_class_handles_all_five_openai_compat_backends(
    case: _BackendCase,
) -> None:
    cfg = ModelProfileConfig(
        base_url=case.base_url,
        model=case.model,
        kind=case.kind,
        cache_prompt=(case.backend_name == "llamacpp"),
    )
    prompt = PromptBuilder().build(
        PromptBuildInput(
            template_name="pruner.v1",
            user_query="Explain State Space Duality.",
            output_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
        )
    )
    endpoint = f"{case.base_url.rstrip('/')}/chat/completions"

    with respx.mock(assert_all_called=True) as mock:
        route = mock.post(endpoint).mock(return_value=httpx.Response(200, json=case.payload))
        async with httpx.AsyncClient() as http_client:
            provider = OpenAICompatProvider(
                ModelProfileName.LOCAL_CODER,
                cfg,
                http_client=http_client,
            )
            result = await provider.chat(
                ChatRequest(
                    profile=ModelProfileName.LOCAL_CODER,
                    prompt=prompt,
                    response_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
                )
            )
        sent_body = json.loads(route.calls[0].request.content.decode("utf-8"))
        assert sent_body["model"] == case.model
        assert sent_body["response_format"]["type"] == "json_schema"
        if case.backend_name == "llamacpp":
            assert sent_body["cache_prompt"] is True

    assert result.model == case.model
    assert result.provider_kind == case.kind
    assert result.usage.cached_prompt_tokens == case.expected_cached
    assert result.load_duration_ms == case.expected_load_ms


async def test_streaming_and_retry_contract_via_respx(test_settings: Settings) -> None:
    base_url = "http://gpu-box:8000/v1"
    endpoint = f"{base_url}/chat/completions"
    cfg = ModelProfileConfig(
        base_url=base_url,
        model="Qwen/Qwen2.5-Coder-7B-Instruct-AWQ",
        kind=ProviderKind.LOCAL,
    )
    prompt = PromptBuilder().build(
        PromptBuildInput(template_name="pruner.v1", user_query="Stream S4 block.")
    )

    with respx.mock(assert_all_called=True) as mock:
        mock.post(endpoint).mock(
            side_effect=[
                httpx.Response(429, json={"error": {"message": "rate limit"}}),
                httpx.Response(200, json=vllm_chat_response()),
            ]
        )
        async with httpx.AsyncClient() as http_client:
            provider = OpenAICompatProvider(
                ModelProfileName.LOCAL_CODER,
                cfg,
                http_client=http_client,
            )
            gateway = ModelGateway(
                test_settings.llm.model_copy(update={"local_coder": cfg}),
                providers={ModelProfileName.LOCAL_CODER: provider},
                options=GatewayOptions(
                    retry_policy=RetryPolicy(max_attempts=2, min_wait_s=0.0, max_wait_s=0.0)
                ),
            )
            res = await gateway.chat(
                ChatRequest(profile=ModelProfileName.LOCAL_CODER, prompt=prompt)
            )
            assert res.model == "Qwen/Qwen2.5-Coder-7B-Instruct-AWQ"

    sse = sse_stream_payload(model=cfg.model, tokens=["def ", "ssm(): pass"])
    with respx.mock(assert_all_called=True) as mock:
        mock.post(endpoint).mock(
            return_value=httpx.Response(
                200,
                content=sse.encode("utf-8"),
                headers={"content-type": "text/event-stream"},
            )
        )
        async with httpx.AsyncClient() as http_client:
            provider = OpenAICompatProvider(
                ModelProfileName.LOCAL_CODER,
                cfg,
                http_client=http_client,
            )
            deltas = [
                d
                async for d in provider.stream(
                    ChatRequest(profile=ModelProfileName.LOCAL_CODER, prompt=prompt)
                )
            ]
            assert "".join(d.text for d in deltas) == "def ssm(): pass"
            assert deltas[-1].usage is not None
            assert deltas[-1].usage.prompt_tokens == 50

    with respx.mock(assert_all_called=True) as mock:
        route_401 = mock.post(endpoint).mock(
            return_value=httpx.Response(401, json={"error": {"message": "bad key"}})
        )
        async with httpx.AsyncClient() as http_client:
            provider = OpenAICompatProvider(
                ModelProfileName.LOCAL_CODER,
                cfg,
                http_client=http_client,
            )
            gateway = ModelGateway(
                test_settings.llm.model_copy(update={"local_coder": cfg}),
                providers={ModelProfileName.LOCAL_CODER: provider},
                options=GatewayOptions(
                    retry_policy=RetryPolicy(max_attempts=3, min_wait_s=0.0, max_wait_s=0.0)
                ),
            )
            with pytest.raises(ProviderUnavailableError):
                await gateway.chat(ChatRequest(profile=ModelProfileName.LOCAL_CODER, prompt=prompt))
            assert len(route_401.calls) == 1


async def test_openai_compat_embedder_prefixes_and_dimension_guard() -> None:
    emb_settings = EmbeddingSettings(
        provider="ollama",
        base_url="http://localhost:11434/v1",
        model="nomic-embed-text",
        dimensions=768,
        query_prefix="search_query: ",
        document_prefix="search_document: ",
    )
    endpoint = "http://localhost:11434/v1/embeddings"

    with respx.mock(assert_all_called=True) as mock:
        route = mock.post(endpoint).mock(
            side_effect=[
                httpx.Response(
                    200, json=embeddings_response(model="nomic-embed-text", dims=768, count=1)
                ),
                httpx.Response(
                    200, json=embeddings_response(model="nomic-embed-text", dims=768, count=2)
                ),
            ]
        )
        async with httpx.AsyncClient() as http_client:
            embedder = OpenAICompatEmbedder(emb_settings, http_client=http_client)
            q_vec = await embedder.embed_query("State Space Duality")
            d_vecs = await embedder.embed_documents(["Doc A", "Doc B"])

        assert len(q_vec) == 768
        assert len(d_vecs) == 2
        q_body = json.loads(route.calls[0].request.content.decode("utf-8"))
        d_body = json.loads(route.calls[1].request.content.decode("utf-8"))
        assert q_body["input"] == ["search_query: State Space Duality"]
        assert d_body["input"] == ["search_document: Doc A", "search_document: Doc B"]
        assert "dimensions" not in q_body

    with respx.mock(assert_all_called=True) as mock:
        mock.post(endpoint).mock(
            return_value=httpx.Response(
                200, json=embeddings_response(model="wrong-model", dims=512, count=1)
            )
        )
        async with httpx.AsyncClient() as http_client:
            embedder = OpenAICompatEmbedder(emb_settings, http_client=http_client)
            with pytest.raises(EmbeddingFingerprintMismatchError):
                await embedder.embed_query("mismatch")
