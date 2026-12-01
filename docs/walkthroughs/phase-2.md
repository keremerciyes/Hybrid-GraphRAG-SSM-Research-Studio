# Phase 2 — Hybrid LLM Gateway, KV-Cache PromptBuilder, Retriever & Pruner: Verification Walkthrough

## Scope delivered

### Phase 2 Core Contracts, Config & Fakes
- [llm.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/llm.py) — `ChatRole`, `ProviderCapabilities`, `ChatMessage`, `PromptParts`, `TokenUsage`, `TokenDelta`, `ChatRequest`, `ChatResult`, `LLMCallTelemetry`.
- [retrieval.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/retrieval.py) — `RetrievalQuery`, `RetrievalResult`, `Citation`, `ContextItem`, `ContextBundle`, `SearchRequest`.
- [protocols.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/protocols.py) & [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/__init__.py) — `ChatProvider` and `TokenCounter` Protocols.
- [config.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/config.py) & [service.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/service.py) — Profile capability flags (`supports_json_schema`, `supports_usage_cached_tokens`, `cache_prompt`) and `ResearchStudioService.search_graphrag()`.
- [llm.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/fakes/llm.py) & [embedder.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/fakes/embedder.py) — `ChatProvider`-compliant `ScriptedChatProvider`, `ConceptSemanticEmbedder`, and `FailingEmbedder`.

### OpenAI-Compatible Hybrid LLM Gateway & KV-Cache Prompts (`src/ssm_studio/llm/`)
- [openai_compat.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/providers/openai_compat.py) — Single `OpenAICompatProvider` + `OpenAICompatEmbedder` serving Ollama, llama.cpp, vLLM, OpenAI, and Gemini-compat endpoints (`openai` SDK strictly confined here).
- [gateway.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/gateway.py) — `ModelGateway` (profile resolution, per-profile concurrency semaphores, pre-flight `ContextOverflowError` guard, `tenacity` retries, 1-shot structured output repair + deterministic fallback, `GatewayJsonCompleter`).
- [builder.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/builder.py), [pruner.v1.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/templates/pruner.v1.md), [kg_extract.v1.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/templates/kg_extract.v1.md) — Byte-identical static prefix (`prefix_sha256`), volatile-placeholder lint, sorted schema/context/facts, untrusted-data delimiters.
- [tokens.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/tokens.py), [retry.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/retry.py), [telemetry.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/telemetry.py), [embeddings.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/embeddings.py) (`FingerprintGuardedEmbedder`).
- [ollama_setup.ps1](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/scripts/ollama_setup.ps1) — Windows PowerShell setup for `-8k` Ollama Modelfile variants and quantized KV-cache environment variables.

### HybridGraphRetriever, Extractive ContextPruner & Bundle (`src/ssm_studio/graphrag/`)
- [bundle.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/graphrag/bundle.py) — Deterministic `(doc_title, page_number, chunk_id)` `[C1]..[Cn]` citation assignment and `ContextBundle` assembly.
- [retriever.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/graphrag/retriever.py) — `HybridGraphRetriever` composing vector + FTS + bounded 1–2 hop KG expansion with RRF fusion, embedder-offline FTS+graph degradation, and timeout retry with reduced bounds.
- [pruner.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/graphrag/pruner.py) — Two-stage `ContextPruner` (cosine `> 0.95` dedup + MMR `lambda = 0.7` + `LOCAL_FAST` extractive span selection with strict verbatim match guard and deterministic fallback).

### Test & Eval Suites
- Unit: [test_prompt_builder.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_prompt_builder.py), [test_llm_gateway.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_llm_gateway.py), [test_retriever_pruner.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_retriever_pruner.py), [test_sources_and_factory.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_sources_and_factory.py).
- Contract: [test_openai_compat_contract.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/contract/test_openai_compat_contract.py) + [llm_responses.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/contract/fixtures/llm_responses.py).
- Integration: [test_retriever_integration.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_retriever_integration.py) + [test_live_llm_smoke.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_live_llm_smoke.py).
- Eval: [retrieval_gold.jsonl](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/evals/datasets/retrieval_gold.jsonl) (30 questions) + [test_retrieval_eval.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/eval/test_retrieval_eval.py).

## Commands executed

1. `& "C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe" sync --extra llm --extra db --extra ingestion --extra pymupdf` (unsandboxed) — installed `openai==3.57.0`, `tiktoken==1.14.0`, and transitive dependencies.
2. `docker compose up -d --wait postgres` (unsandboxed) — started `pgvector/pgvector:pg17` container (`ssm-studio-pgvector`, Healthy on `127.0.0.1:54329`).
3. `.\.venv\Scripts\python.exe -m pytest tests/eval/test_retrieval_eval.py -s -v` — verified gated 30-question retrieval & pruner metrics.
4. `.\.venv\Scripts\python.exe -m pytest tests/integration -v -s` (unsandboxed) — verified all 6 Postgres integration tests and measured RPC latency (`total_ms=33.37`).
5. `.\.venv\Scripts\python.exe -m pytest -m live -v` (unsandboxed) — checked live Ollama/cloud smoke tests (both skipped cleanly with explicit reasons).
6. `.\.venv\Scripts\python.exe -m poethepoet check` (sandboxed) — `ruff check`, `ruff format --check`, `mypy --strict`, `import-linter`, and `pytest` (`69 passed, 6 skipped` due to sandbox localhost block, `2 deselected`).
7. `.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing` (unsandboxed) — **75 passed, 0 skipped, 2 live deselected, 87% total branch coverage**.

## Results

| Check / Marker | Result | Notes |
|---|---|---|
| `ruff check src tests scripts` | Passed | 0 errors across 88 files |
| `ruff format --check src tests scripts` | Passed | 88 files formatted |
| `mypy` (`--strict`) | Passed | `Success: no issues found in 86 source files` |
| `import-linter` | Passed | `Layered architecture KEPT` (49 files, 128 dependencies, 1 kept, 0 broken) |
| `unit` (`pytest`) | **60 passed** | Architecture AST, config, doctor, fakes, hashing, chunker, KG, parsers, pipeline, sources/factory, prompt builder, LLM gateway, retriever/pruner, service |
| `contract` (`pytest`) | **7 passed** | `respx` HTTP contracts across Ollama, llama.cpp, vLLM, OpenAI, Gemini-compat, SSE streaming, retries, and embedder prefix/dim guard |
| `integration` (`pytest`) | **6 passed** | Migrations, schema/RLS, RPC bounds/`EXPLAIN`, pipeline E2E, plus real-Postgres `HybridGraphRetriever` + `FingerprintGuardedEmbedder` + `FailingEmbedder` + `ContextPruner` (`total_ms=33.37`) |
| `eval` (`pytest`) | **2 passed** | `test_ingestion_eval.py` + `test_retrieval_eval.py` (30-question gold set + ablations + pruner) |
| Coverage (`src/ssm_studio`) | **87 %** | 2,491 statements, 233 missed, 532 branches, 104 missed (`75 passed, 0 skipped`) |

## Eval metrics

| Metric | Threshold | Measured |
|---|---|---|
| Hybrid+Graph Recall@10 (30-q gold set) | `>= 0.85` | **0.9333** |
| Hybrid+Graph MRR (30-q gold set) | `>= 0.60` | **0.7471** |
| Ablation: Hybrid >= max(Vector-only, FTS-only) Recall@10 | `>= 0.7667` | **0.9333** (`vec=0.7333`, `fts=0.7667`) |
| Ablation: Hybrid >= max(Vector-only, FTS-only) MRR | `>= 0.7204` | **0.7471** (`vec=0.6875`, `fts=0.7204`) |
| 2-hop graph contribution (10 `two_hop_graph` questions) | `ON > OFF` | **0.8000** (graph ON) vs **0.4000** (graph OFF) |
| Pruner token reduction ratio | `>= 0.50` | **0.7188** (deterministic); scripted `LOCAL_FAST` also `>= 0.50` |
| Pruner gold-citation retention | `>= 0.90` | **0.9333** (100% of retrieved gold hits retained) |
| Real Postgres end-to-end retriever latency | `< 3000 ms` | **33.37 ms** (`hybrid=11.73`, `seed=9.50`, `walk=8.65`, `evidence=3.06`) |

## Skipped / degraded

| Test / Feature | Reason | Follow-up |
|---|---|---|
| `test_live_ollama_fast_and_embedder` (`@pytest.mark.live`) | Ollama daemon is running on `127.0.0.1:11434` (`200 []`), but `-8k` Modelfile variants and `nomic-embed-text` are not pulled yet | Run `powershell -ExecutionPolicy Bypass -File scripts\ollama_setup.ps1` and re-run `uv run poe test-live` |
| `test_live_cloud_strong_smoke` (`@pytest.mark.live`) | `.env` / `LLM__CLOUD_STRONG__API_KEY` not configured (`RUN_LIVE_CLOUD!=1`) | Copy `.env.example` to `.env`, set `LLM__CLOUD_STRONG__API_KEY`, and run with `RUN_LIVE_CLOUD=1` |

## Deviations from plan

- **`openai>=3` `httpx2` type compatibility:** `openai==3.57.0` annotates `http_client` with `httpx2.AsyncClient` while `respx` injects `httpx.AsyncClient`; handled via `cast(Any, http_client)` with inline justification at the two `AsyncOpenAI(...)` call sites in `openai_compat.py`.
- **`PLR0913` parameter-count compliance:** Grouped `ModelGateway` optional dependencies/retry policy into `GatewayOptions` / `RetryPolicy`, `ContextPruner` tuning into `PrunerConfig`, and eval helper flags into `_ModeSpec`.
- **Composite `graphrag_context()` RPC deferred:** Measured Python multi-RPC retrieval latency against local Postgres was `33.37 ms`; kept Python composition per plan §3.2 unless cloud Supabase round-trip latency warrants a composite RPC later.

## Open issues / risks

- Live Ollama and Gemini smoke tests remain skipped until `scripts/ollama_setup.ps1` is run and `.env` has `LLM__CLOUD_STRONG__API_KEY`.
- `ContextPruner` branch coverage is `76%` (`pruner.py`) and `FingerprintGuardedEmbedder` is `69%` (`embeddings.py`); safe to cover edge cases further during Phase 3 integration if desired.
