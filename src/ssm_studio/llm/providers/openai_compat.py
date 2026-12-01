"""OpenAI-compatible ChatProvider and Embedder for Ollama, llama.cpp, vLLM, OpenAI, and Gemini."""

from __future__ import annotations

import math
import time
from collections.abc import AsyncIterator, Sequence
from typing import Any, cast

import httpx
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
)
from openai.types.chat import ChatCompletionMessageParam

from ssm_studio.core.config import EmbeddingSettings, ModelProfileConfig
from ssm_studio.core.contracts.common import (
    EmbeddingFingerprint,
    ModelProfileName,
    ProviderKind,
)
from ssm_studio.core.contracts.llm import (
    ChatRequest,
    ChatResult,
    ProviderCapabilities,
    TokenDelta,
    TokenUsage,
)
from ssm_studio.core.errors import EmbeddingFingerprintMismatchError, ProviderUnavailableError

_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_SERVER_ERROR_MIN = 500


def _extract_cached_tokens(usage_obj: Any, extra_obj: Any) -> int | None:
    if usage_obj is not None:
        details = getattr(usage_obj, "prompt_tokens_details", None)
        if details is not None:
            cached = getattr(details, "cached_tokens", None)
            if isinstance(cached, int):
                return cached
        usage_extra = getattr(usage_obj, "model_extra", None)
        if isinstance(usage_extra, dict):
            details_dict = usage_extra.get("prompt_tokens_details")
            if isinstance(details_dict, dict) and isinstance(
                details_dict.get("cached_tokens"), int
            ):
                return int(details_dict["cached_tokens"])
    if isinstance(extra_obj, dict):
        timings = extra_obj.get("timings")
        if isinstance(timings, dict) and isinstance(timings.get("cache_n"), int):
            return int(timings["cache_n"])
    return None


def _extract_load_duration_ms(extra_obj: Any) -> float | None:
    if isinstance(extra_obj, dict):
        raw_ns = extra_obj.get("load_duration")
        if isinstance(raw_ns, (int, float)) and raw_ns >= 0:
            return float(raw_ns) / 1_000_000.0
    return None


def _translate_openai_error(exc: Exception, *, endpoint_label: str) -> ProviderUnavailableError:
    if isinstance(exc, APITimeoutError):
        return ProviderUnavailableError(
            f"Timeout calling {endpoint_label}: {exc}",
            details={"retryable": True, "reason": "timeout"},
        )
    if isinstance(exc, APIConnectionError):
        return ProviderUnavailableError(
            f"Connection error calling {endpoint_label}: {exc}",
            details={"retryable": True, "reason": "connection"},
        )
    if isinstance(exc, APIStatusError):
        status = int(exc.status_code)
        retryable = status == _HTTP_TOO_MANY_REQUESTS or status >= _HTTP_SERVER_ERROR_MIN
        return ProviderUnavailableError(
            f"HTTP {status} from {endpoint_label}: {exc.message}",
            details={"retryable": retryable, "status": status},
        )
    return ProviderUnavailableError(
        f"Provider error from {endpoint_label}: {exc}",
        details={"retryable": False},
    )


class OpenAICompatProvider:
    """Single OpenAI-compatible ChatProvider serving Ollama, llama.cpp, vLLM, OpenAI, and Gemini."""

    def __init__(
        self,
        profile_name: ModelProfileName,
        config: ModelProfileConfig,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._profile_name = profile_name
        self._config = config
        self._capabilities = config.capabilities()
        api_key = config.api_key.get_secret_value() or "unused"
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=config.base_url,
            timeout=config.timeout_s,
            max_retries=0,
            # openai>=3 types http_client as httpx2.AsyncClient; respx injects httpx.AsyncClient.
            http_client=cast(Any, http_client),
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Feature flags declared for this profile."""
        return self._capabilities

    @property
    def kind(self) -> ProviderKind:
        """Execution locality (local vs cloud)."""
        return self._config.kind

    def _build_kwargs(self, req: ChatRequest, *, stream: bool) -> dict[str, Any]:
        messages = cast(
            list[ChatCompletionMessageParam],
            [{"role": m.role.value, "content": m.content} for m in req.prompt.messages],
        )
        kwargs: dict[str, Any] = {
            "model": self._config.model,
            "messages": messages,
            "temperature": (
                req.temperature if req.temperature is not None else self._config.temperature
            ),
            "max_tokens": (
                req.max_tokens if req.max_tokens is not None else self._config.max_output_tokens
            ),
            "stream": stream,
        }
        if not stream and req.response_schema is not None and self._capabilities.json_schema:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": req.response_schema_name or "structured_output",
                    "schema": req.response_schema,
                    "strict": True,
                },
            }
        if stream:
            kwargs["stream_options"] = {"include_usage": True}

        extra_body: dict[str, object] = {}
        if self._config.cache_prompt:
            extra_body["cache_prompt"] = True
        if req.extra_body:
            extra_body.update(req.extra_body)
        if extra_body:
            kwargs["extra_body"] = extra_body
        return kwargs

    async def chat(self, req: ChatRequest) -> ChatResult:
        """Execute a non-streaming OpenAI-compatible chat completion."""
        kwargs = self._build_kwargs(req, stream=False)
        t0 = time.perf_counter()
        try:
            completion = await self._client.chat.completions.create(**kwargs)
        except (APITimeoutError, APIConnectionError, APIStatusError) as exc:
            raise _translate_openai_error(
                exc, endpoint_label=f"{self._profile_name.value}({self._config.model})"
            ) from exc
        latency_ms = (time.perf_counter() - t0) * 1000.0

        text = ""
        if completion.choices:
            text = completion.choices[0].message.content or ""

        extra_obj = getattr(completion, "model_extra", None)
        usage_obj = getattr(completion, "usage", None)
        prompt_tokens = int(getattr(usage_obj, "prompt_tokens", 0) or 0) if usage_obj else 0
        completion_tokens = int(getattr(usage_obj, "completion_tokens", 0) or 0) if usage_obj else 0
        cached_tokens = _extract_cached_tokens(usage_obj, extra_obj)
        load_duration_ms = _extract_load_duration_ms(extra_obj)

        return ChatResult(
            text=text,
            usage=TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cached_prompt_tokens=cached_tokens,
            ),
            model=str(getattr(completion, "model", None) or self._config.model),
            profile=req.profile,
            provider_kind=self._config.kind,
            latency_ms=latency_ms,
            load_duration_ms=load_duration_ms,
            prefix_sha256=req.prompt.prefix_sha256,
        )

    async def stream(self, req: ChatRequest) -> AsyncIterator[TokenDelta]:
        """Stream OpenAI-compatible chat completion chunks as TokenDelta events."""
        kwargs = self._build_kwargs(req, stream=True)
        try:
            stream_iter = await self._client.chat.completions.create(**kwargs)
            async for chunk in stream_iter:
                text_delta = ""
                finish_reason: str | None = None
                if chunk.choices:
                    delta = chunk.choices[0].delta
                    text_delta = delta.content or ""
                    finish_reason = chunk.choices[0].finish_reason
                usage_contract: TokenUsage | None = None
                usage_obj = getattr(chunk, "usage", None)
                if usage_obj is not None:
                    usage_contract = TokenUsage(
                        prompt_tokens=int(getattr(usage_obj, "prompt_tokens", 0) or 0),
                        completion_tokens=int(getattr(usage_obj, "completion_tokens", 0) or 0),
                        cached_prompt_tokens=_extract_cached_tokens(usage_obj, None),
                    )
                if text_delta or finish_reason is not None or usage_contract is not None:
                    yield TokenDelta(
                        text=text_delta,
                        finish_reason=finish_reason,
                        usage=usage_contract,
                    )
        except (APITimeoutError, APIConnectionError, APIStatusError) as exc:
            raise _translate_openai_error(
                exc, endpoint_label=f"{self._profile_name.value}({self._config.model})"
            ) from exc


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


class OpenAICompatEmbedder:
    """OpenAI-compatible Embedder supporting Ollama, OpenAI, and Gemini-compat endpoints."""

    def __init__(
        self,
        settings: EmbeddingSettings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._fingerprint = settings.fingerprint()
        api_key = settings.api_key.get_secret_value() or "unused"
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=settings.base_url,
            max_retries=0,
            # openai>=3 types http_client as httpx2.AsyncClient; respx injects httpx.AsyncClient.
            http_client=cast(Any, http_client),
        )

    @property
    def fingerprint(self) -> EmbeddingFingerprint:
        """Canonical embedding fingerprint configured for this embedder."""
        return self._fingerprint

    async def _embed_batch(self, inputs: list[str]) -> list[list[float]]:
        kwargs: dict[str, Any] = {
            "model": self._settings.model,
            "input": inputs,
        }
        if self._settings.provider.strip().lower() != "ollama":
            kwargs["dimensions"] = self._settings.dimensions
        try:
            response = await self._client.embeddings.create(**kwargs)
        except (APITimeoutError, APIConnectionError, APIStatusError) as exc:
            raise _translate_openai_error(
                exc, endpoint_label=f"embedding({self._settings.model})"
            ) from exc

        ordered = sorted(response.data, key=lambda item: item.index)
        vectors: list[list[float]] = []
        for item in ordered:
            vec = [float(x) for x in item.embedding]
            if len(vec) != self._fingerprint.dimensions:
                raise EmbeddingFingerprintMismatchError(
                    f"Embedder returned {len(vec)} dims, expected {self._fingerprint.dimensions} "
                    f"for {self._fingerprint.provider}/{self._fingerprint.model}"
                )
            vectors.append(_l2_normalize(vec) if self._settings.normalized else vec)
        return vectors

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed document texts with configured document_prefix in batches."""
        if not texts:
            return []
        prefixed = [f"{self._settings.document_prefix}{t}" for t in texts]
        batch_size = self._settings.batch_size
        out: list[list[float]] = []
        for start in range(0, len(prefixed), batch_size):
            batch = prefixed[start : start + batch_size]
            out.extend(await self._embed_batch(batch))
        return out

    async def embed_query(self, text: str) -> list[float]:
        """Embed a single search query with configured query_prefix."""
        vecs = await self._embed_batch([f"{self._settings.query_prefix}{text}"])
        return vecs[0]
