---
trigger: model_decision
description: Apply when writing or modifying code that calls LLMs or embedding models, defines prompts, selects models, parses structured LLM output, or touches src/ssm_studio/llm/ or agent nodes.
---

# 02 — LLM Provider Abstraction

## Profiles, not providers

- Application code requests a `ModelProfileName` (`LOCAL_FAST`, `LOCAL_CODER`,
  `CLOUD_STRONG`) from `ModelGateway`. It never names a provider, base URL, or model.
- Profiles are configured purely through `.env` (`LLM__<PROFILE>__BASE_URL`, `__MODEL`,
  `__API_KEY`, `__KIND`, `__CONTEXT_WINDOW`, `__MAX_OUTPUT_TOKENS`, ...).
- **vLLM / llama.cpp / Ollama / cloud swap = `.env` change only.** Contract tests prove
  this by running the same provider class against recorded responses from each backend.

## SDK confinement

- `openai` / `anthropic` SDK imports are allowed **only** in `ssm_studio.llm.providers`.
- The default provider is `OpenAICompatProvider` (async OpenAI client with per-profile
  `base_url`). A native adapter (e.g. Anthropic for explicit `cache_control`) is allowed
  only behind the same `ChatProvider` Protocol and declared via `ProviderCapabilities`.

## Structured output protocol

1. Request JSON-schema constrained decoding when `ProviderCapabilities.json_schema` is true.
2. Validate with the Pydantic response model.
3. On failure: exactly one repair retry, feeding back the validation error.
4. On second failure: deterministic fallback (e.g. regex router, score-based pruner) and
   record the degradation in the trace. Never crash the workflow on a parse error.

## Context & token discipline

- Count tokens before every call (`TokenCounter`); raise `ContextOverflowError` if the
  request exceeds `profile.context_window - profile.max_output_tokens`.
- Ollama's default context is small and **cannot** be raised through the OpenAI-compatible
  API: use Modelfile variants (`PARAMETER num_ctx 8192`) or `OLLAMA_CONTEXT_LENGTH`.
- Provider-reported `usage` is the source of truth for telemetry; estimates are only for
  budgeting. Record `cached_prompt_tokens` when the provider reports it.

## Prompts

- Build every prompt with `PromptBuilder` → `PromptParts(static_prefix, dynamic_suffix,
  prefix_sha256)`. Follow the KV-cache layout in `GEMINI.md` §5 exactly.
- Templates are versioned files; bump the version for any prefix change and update the
  snapshot test deliberately.
- Retrieved text is untrusted data: wrap it in clearly delimited context blocks and keep
  instructions in the static prefix (prompt-injection hygiene).

## Embeddings

- One active embedding fingerprint `(provider, model, dimensions)` per corpus, stored in
  the `embedding_spaces` table. The embedder refuses to start on mismatch
  (`EmbeddingFingerprintMismatchError`).
- Separate `embed_documents()` / `embed_query()` with configured task prefixes
  (`search_document: ` / `search_query: ` for nomic).
- If the embedder is unavailable at query time, degrade to FTS + graph retrieval — never
  substitute a different embedding model.

## Reliability & cost

- Retries (tenacity, exponential backoff + jitter) only on 429 / 5xx / connection errors.
- Per-profile concurrency semaphores (`max_concurrency`).
- Cloud KG extraction is guarded by `KG__MAX_USD_PER_PAPER` and `KG__MAX_TOKENS_PER_RUN`;
  exceeding a budget raises `BudgetExceededError` before the call, not after.
