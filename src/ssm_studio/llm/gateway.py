"""Profile-routed ModelGateway with pre-flight budget check, retries, and Q4 repair/fallback."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ssm_studio.core.config import LLMSettings, ModelProfileConfig, Settings
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.llm import (
    ChatMessage,
    ChatRequest,
    ChatResult,
    ChatRole,
    LLMCallTelemetry,
    PromptParts,
    TokenDelta,
    TokenUsage,
)
from ssm_studio.core.contracts.protocols import ChatProvider, TokenCounter
from ssm_studio.core.errors import ConfigurationError, ContextOverflowError, StructuredOutputError
from ssm_studio.llm.providers.openai_compat import OpenAICompatProvider
from ssm_studio.llm.retry import RetryPolicy, build_retrying
from ssm_studio.llm.telemetry import TelemetryRecorder
from ssm_studio.llm.tokens import CalibratedTokenCounter

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class GatewayOptions:
    """Optional runtime dependencies and retry policy for ModelGateway."""

    token_counter: TokenCounter = field(default_factory=CalibratedTokenCounter)
    telemetry: TelemetryRecorder = field(default_factory=TelemetryRecorder)
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)


def _strip_json_fences(raw: str) -> str:
    stripped = raw.strip()
    match = _CODE_FENCE_RE.match(stripped)
    if match is not None:
        return match.group(1).strip()
    return stripped


def _to_telemetry(result: ChatResult) -> LLMCallTelemetry:
    return LLMCallTelemetry(
        profile=result.profile,
        model=result.model,
        provider_kind=result.provider_kind,
        latency_ms=result.latency_ms,
        load_duration_ms=result.load_duration_ms,
        usage=result.usage,
        prefix_sha256=result.prefix_sha256,
        repaired=result.repaired,
        degraded=result.degraded,
    )


class ModelGateway:
    """Routes LLM calls by logical ModelProfileName with budgets, retries, and telemetry."""

    def __init__(
        self,
        llm_settings: LLMSettings,
        *,
        providers: Mapping[ModelProfileName, ChatProvider],
        options: GatewayOptions | None = None,
    ) -> None:
        resolved = options or GatewayOptions()
        self._settings = llm_settings
        self._providers = dict(providers)
        self._token_counter = resolved.token_counter
        self._telemetry = resolved.telemetry
        self._retry_policy = resolved.retry_policy
        self._semaphores: dict[ModelProfileName, asyncio.Semaphore] = {
            name: asyncio.Semaphore(self._profile_config(name).max_concurrency)
            for name in self._providers
        }

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        http_clients: Mapping[ModelProfileName, httpx.AsyncClient] | None = None,
        options: GatewayOptions | None = None,
    ) -> ModelGateway:
        """Build a ModelGateway wired with OpenAICompatProvider for all three profiles."""
        clients = http_clients or {}
        providers: dict[ModelProfileName, ChatProvider] = {
            profile: OpenAICompatProvider(
                profile,
                settings.llm.profile(profile),
                http_client=clients.get(profile),
            )
            for profile in ModelProfileName
        }
        return cls(
            settings.llm,
            providers=providers,
            options=options,
        )

    @property
    def telemetry(self) -> TelemetryRecorder:
        """Return the TelemetryRecorder attached to this gateway."""
        return self._telemetry

    def _profile_config(self, profile: ModelProfileName) -> ModelProfileConfig:
        return self._settings.profile(profile)

    def _resolve_provider(self, profile: ModelProfileName) -> ChatProvider:
        provider = self._providers.get(profile)
        if provider is None:
            raise ConfigurationError(f"No ChatProvider registered for profile '{profile.value}'")
        return provider

    def _check_context_budget(self, req: ChatRequest) -> None:
        cfg = self._profile_config(req.profile)
        reserved_out = req.max_tokens if req.max_tokens is not None else cfg.max_output_tokens
        input_budget = cfg.context_window - reserved_out
        estimated = self._token_counter.count_messages(req.prompt.messages, model=cfg.model)
        if estimated > input_budget:
            raise ContextOverflowError(
                f"Prompt ({estimated} tokens) exceeds {req.profile.value} input budget "
                f"({input_budget} = {cfg.context_window} - {reserved_out})"
            )

    async def chat(self, req: ChatRequest, *, record_telemetry: bool = True) -> ChatResult:
        """Execute a budgeted, concurrency-limited, retry-protected chat completion."""
        provider = self._resolve_provider(req.profile)
        self._check_context_budget(req)
        sem = self._semaphores[req.profile]
        retrying = build_retrying(
            max_attempts=self._retry_policy.max_attempts,
            min_wait_s=self._retry_policy.min_wait_s,
            max_wait_s=self._retry_policy.max_wait_s,
        )

        async def _call_once() -> ChatResult:
            async with sem:
                return await provider.chat(req)

        result: ChatResult | None = None
        async for attempt in retrying:
            with attempt:
                result = await _call_once()
        if result is None:  # pragma: no cover - defensive guard
            raise StructuredOutputError("Gateway call did not produce a ChatResult")
        if record_telemetry:
            self._telemetry.record(_to_telemetry(result))
        return result

    async def stream(self, req: ChatRequest) -> AsyncIterator[TokenDelta]:
        """Stream chat completion deltas with pre-flight context check and telemetry."""
        provider = self._resolve_provider(req.profile)
        self._check_context_budget(req)
        cfg = self._profile_config(req.profile)
        sem = self._semaphores[req.profile]

        t0 = time.perf_counter()
        final_usage = TokenUsage(prompt_tokens=0, completion_tokens=0)
        accumulated: list[str] = []
        async with sem:
            async for delta in provider.stream(req):
                if delta.text:
                    accumulated.append(delta.text)
                if delta.usage is not None:
                    final_usage = delta.usage
                yield delta
        latency_ms = (time.perf_counter() - t0) * 1000.0
        if final_usage.prompt_tokens == 0 and final_usage.completion_tokens == 0:
            final_usage = TokenUsage(
                prompt_tokens=self._token_counter.count_messages(
                    req.prompt.messages, model=cfg.model
                ),
                completion_tokens=self._token_counter.count_text(
                    "".join(accumulated), model=cfg.model
                ),
            )
        self._telemetry.record(
            LLMCallTelemetry(
                profile=req.profile,
                model=cfg.model,
                provider_kind=cfg.kind,
                latency_ms=latency_ms,
                usage=final_usage,
                prefix_sha256=req.prompt.prefix_sha256,
            )
        )

    async def chat_structured(
        self,
        *,
        profile: ModelProfileName,
        prompt: PromptParts,
        response_model: type[T],
        fallback: Callable[[str], T] | None = None,
    ) -> tuple[T, ChatResult]:
        """Request schema-validated output with 1 repair retry and optional fallback."""
        canonical_schema = json.loads(
            json.dumps(response_model.model_json_schema(), sort_keys=True)
        )
        req = ChatRequest(
            profile=profile,
            prompt=prompt,
            response_schema=canonical_schema,
            response_schema_name=response_model.__name__,
        )
        first_result = await self.chat(req)
        cleaned = _strip_json_fences(first_result.text)
        try:
            parsed = response_model.model_validate_json(cleaned)
            return parsed, first_result
        except ValidationError as first_err:
            repair_prompt = prompt.model_copy(
                update={
                    "dynamic_suffix": (
                        *prompt.dynamic_suffix,
                        ChatMessage(role=ChatRole.ASSISTANT, content=first_result.text),
                        ChatMessage(
                            role=ChatRole.USER,
                            content=(
                                "Your previous response failed JSON schema validation:\n"
                                f"{first_err}\n"
                                "Return ONLY a valid JSON object matching the schema."
                            ),
                        ),
                    )
                }
            )
            repair_req = req.model_copy(update={"prompt": repair_prompt})
            second_result = await self.chat(repair_req, record_telemetry=False)
            second_cleaned = _strip_json_fences(second_result.text)
            try:
                parsed = response_model.model_validate_json(second_cleaned)
                repaired_result = second_result.model_copy(update={"repaired": True})
                self._telemetry.record(_to_telemetry(repaired_result))
                return parsed, repaired_result
            except ValidationError as second_err:
                if fallback is not None:
                    fallback_val = fallback(second_result.text)
                    degraded = (*second_result.degraded, "structured_output_fallback")
                    degraded_result = second_result.model_copy(
                        update={"repaired": True, "degraded": degraded}
                    )
                    self._telemetry.record(_to_telemetry(degraded_result))
                    return fallback_val, degraded_result
                self._telemetry.record(
                    _to_telemetry(second_result.model_copy(update={"repaired": True}))
                )
                raise StructuredOutputError(
                    f"Structured output validation failed after 1 repair retry: {second_err}"
                ) from second_err


class GatewayJsonCompleter:
    """Adapter exposing ModelGateway as a Phase 1 JsonCompleter for StructuredKGExtractor."""

    def __init__(
        self,
        gateway: ModelGateway,
        *,
        profile: ModelProfileName,
        model_name: str,
    ) -> None:
        self._gateway = gateway
        self._profile = profile
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        """Model identifier used for provenance and KG cache keys."""
        return self._model_name

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, object],
    ) -> tuple[str, int, int]:
        """Execute JSON completion through ModelGateway."""
        prefix_msg = ChatMessage(role=ChatRole.SYSTEM, content=system_prompt)
        prefix_sha = hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()
        parts = PromptParts(
            template_id="kg_extract.v1",
            static_prefix=(prefix_msg,),
            dynamic_suffix=(ChatMessage(role=ChatRole.USER, content=user_prompt),),
            prefix_sha256=prefix_sha,
        )
        res = await self._gateway.chat(
            ChatRequest(
                profile=self._profile,
                prompt=parts,
                response_schema=schema,
                response_schema_name="KGExtractionOutput",
            )
        )
        return _strip_json_fences(res.text), res.usage.prompt_tokens, res.usage.completion_tokens
