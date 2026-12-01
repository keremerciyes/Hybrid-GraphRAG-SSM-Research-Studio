---
title: "ADR-002: Hybrid Local/Cloud LLM Gateway, Q4 Profiles, vLLM Readiness & KV-Cache Ordering"
type: "adr"
status: "active"
tags: [adr, llm, gateway, kv-cache, ollama, vllm, q4]
summary: "Route LLM calls by logical profile over a single OpenAI-compatible gateway with .env-only backend swapping (Ollama/llama.cpp/vLLM/cloud), Q4 structured-output repair/fallback, and byte-identical KV-cache static prefixes."
updated: "2026-12-01"
---

# ADR-002: Hybrid Local/Cloud LLM Gateway & KV-Cache Prefix Architecture

## Context

SSM Studio targets local developer hardware with **6 GB VRAM** (AMD RX 5600M / 5600MX) alongside optional cloud reasoning models:
- Local quantized Q4 models (`qwen2.5:1.5b-instruct-q4_K_M-8k` for fast routing/pruning, `qwen2.5-coder:3b-instruct-q4_K_M-8k` for code synthesis, `nomic-embed-text` at `768` dims) keep routine orchestration free and private, but Q4 models can emit malformed JSON or suffer silent truncation under Ollama's small default `num_ctx`.
- Cloud models (`CLOUD_STRONG`, defaulting to `gemini-2.5-flash-lite` via Gemini's OpenAI-compatible endpoint) handle deep synthesis and high-precision KG extraction under explicit cost budgets (`KG__MAX_USD_PER_PAPER`).
- Moving to **vLLM** or **llama.cpp** later must require zero application code changes.

## Decision

1. **Profile-Based Routing & `.env`-Only Swapping:**
   - Application and agent code request a logical `ModelProfileName` (`LOCAL_FAST`, `LOCAL_CODER`, `CLOUD_STRONG`) configured in `src/ssm_studio/core/config.py` via nested env vars (`LLM__<PROFILE>__BASE_URL`, `__MODEL`, `__API_KEY`, `__KIND`, `__CONTEXT_WINDOW`, `__MAX_OUTPUT_TOKENS`).
   - `OpenAICompatProvider` is the single default `ChatProvider` implementation (`openai` SDK imports are confined to `ssm_studio.llm.providers`). Swapping Ollama ↔ llama.cpp ↔ vLLM ↔ cloud endpoints is an `.env` change only, verified by contract tests (`respx` fixtures). An optional native Anthropic adapter sits behind the same `ChatProvider` Protocol if explicit `cache_control` headers are needed.
2. **Small-Q4 Structured Output Resilience:**
   - Every structured call follows a 4-stage pipeline: JSON-schema constrained decoding (`response_format: json_schema` when `ProviderCapabilities.json_schema` is true) → Pydantic v2 validation → **1 repair retry** passing back the validation error → **deterministic fallback** (keyword/regex router or score-based MMR pruner) with explicit degradation recorded in the trace.
3. **KV-Cache-Friendly Prompt Ordering (`PromptBuilder`):**
   - Hand-assembled message lists are banned in agent code. `ssm_studio.llm.prompts.PromptBuilder` produces `PromptParts(static_prefix, dynamic_suffix, prefix_sha256)` with a strict cache boundary:
     - *Static prefix (byte-identical across requests):* versioned persona template (`prompts/templates/<agent>.v<N>.md`) → global invariants (`[C#]` citation rules, refusal policy) → deterministic JSON schema (`sort_keys=True`) → fixed few-shot examples.
     - *Dynamic suffix (after cache boundary):* deterministically sorted retrieved chunks `[C1]..[Cn]` → sorted graph facts → verifier retry feedback → user query last.
   - Volatile values (`now`, UUIDs, request IDs) are forbidden in the prefix and guarded by per-agent `prefix_sha256` snapshot tests.
4. **Pre-Flight Budgeting & Canonical Embeddings:**
   - `TokenCounter` checks `context_window - max_output_tokens` pre-flight and raises `ContextOverflowError` rather than relying on silent server truncation (Ollama Modelfiles explicitly set `PARAMETER num_ctx 8192`, plus `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`).
   - One active `EmbeddingFingerprint` (`provider`, `model`, `dimensions`) is enforced per corpus (`embedding_spaces` table); query-time embedder outages degrade to FTS + graph retrieval rather than mixing vector spaces.

## Alternatives Considered

- **Direct provider SDK calls inside LangGraph nodes:** Rejected; couples orchestration to vendor APIs and breaks zero-code vLLM migration.
- **Unstructured / cloud-only routing and prompt assembly:** Rejected; burns cloud tokens on triage/pruning and invalidates prefix KV caches whenever timestamps or unsorted JSON appear early in the prompt.

## Consequences & Guardrails

- Every LLM call logs `TokenUsage` (`prompt_tokens`, `completion_tokens`, `cached_prompt_tokens`), latency, profile, model, and `ProviderKind` into `trace` / `telemetry_events`.
- Non-live tests remain completely hermetic via `ScriptedChatProvider` and `HashEmbedder` (`Settings(_env_file=None)`).

## Related

- [[00-Index]]
- [[ADR-001-supabase-pgvector-graphrag]]
