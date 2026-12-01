"""Recorded HTTP response fixtures for OpenAI-compatible backends (contract tests)."""

from __future__ import annotations


def openai_chat_response(
    *,
    model: str = "gpt-4o-mini",
    content: str = '{"ok": true}',
    prompt_tokens: int = 128,
    completion_tokens: int = 16,
    cached_tokens: int | None = 96,
) -> dict[str, object]:
    usage: dict[str, object] = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }
    if cached_tokens is not None:
        usage["prompt_tokens_details"] = {"cached_tokens": cached_tokens}
    return {
        "id": "chatcmpl-test-001",
        "object": "chat.completion",
        "created": 1730000000,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": usage,
    }


def ollama_chat_response(
    *,
    model: str = "qwen2.5:1.5b-instruct-q4_K_M-8k",
    content: str = '{"intent": "QA", "confidence": 0.9}',
) -> dict[str, object]:
    payload = openai_chat_response(
        model=model,
        content=content,
        prompt_tokens=90,
        completion_tokens=14,
        cached_tokens=64,
    )
    payload["load_duration"] = 12_500_000  # 12.5 ms in nanoseconds
    return payload


def llamacpp_chat_response(
    *,
    model: str = "qwen2.5-coder-3b-q4_k_m.gguf",
    content: str = "class S4Block(nn.Module): pass",
) -> dict[str, object]:
    payload = openai_chat_response(
        model=model,
        content=content,
        prompt_tokens=140,
        completion_tokens=20,
        cached_tokens=None,
    )
    payload["timings"] = {"cache_n": 112, "prompt_n": 28, "predicted_n": 20}
    return payload


def vllm_chat_response(
    *,
    model: str = "Qwen/Qwen2.5-Coder-7B-Instruct-AWQ",
    content: str = '{"intent": "CODE_GEN", "confidence": 0.97}',
) -> dict[str, object]:
    return openai_chat_response(
        model=model,
        content=content,
        prompt_tokens=256,
        completion_tokens=18,
        cached_tokens=192,
    )


def gemini_compat_chat_response(
    *,
    model: str = "gemini-2.5-flash-lite",
    content: str = "Mamba-2 connects SSMs and linear attention via SSD [C1].",
) -> dict[str, object]:
    return openai_chat_response(
        model=model,
        content=content,
        prompt_tokens=310,
        completion_tokens=24,
        cached_tokens=240,
    )


def sse_stream_payload(*, model: str, tokens: list[str]) -> str:
    lines: list[str] = []
    for idx, tok in enumerate(tokens):
        chunk = (
            f'{{"id":"chatcmpl-stream","object":"chat.completion.chunk","created":1730000000,'
            f'"model":"{model}","choices":[{{"index":0,"delta":{{"content":"{tok}"}},'
            f'"finish_reason":null}}]}}'
        )
        lines.append(f"data: {chunk}\n\n")
        if idx == len(tokens) - 1:
            end_chunk = (
                f'{{"id":"chatcmpl-stream","object":"chat.completion.chunk","created":1730000000,'
                f'"model":"{model}","choices":[{{"index":0,"delta":{{}},"finish_reason":"stop"}}],'
                f'"usage":{{"prompt_tokens":50,"completion_tokens":{len(tokens)},'
                f'"total_tokens":{50 + len(tokens)}}}}}'
            )
            lines.append(f"data: {end_chunk}\n\n")
    lines.append("data: [DONE]\n\n")
    return "".join(lines)


def embeddings_response(*, model: str, dims: int, count: int) -> dict[str, object]:
    vec = [1.0 / (dims**0.5)] * dims
    return {
        "object": "list",
        "data": [{"object": "embedding", "index": i, "embedding": vec} for i in range(count)],
        "model": model,
        "usage": {"prompt_tokens": 12 * count, "total_tokens": 12 * count},
    }
