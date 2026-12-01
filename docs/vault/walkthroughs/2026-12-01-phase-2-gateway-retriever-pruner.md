---
title: "Phase 2 Verification Walkthrough — Hybrid LLM Gateway, KV-Cache PromptBuilder & GraphRAG Retriever/Pruner"
type: "walkthrough"
status: "active"
tags: [walkthrough, phase-2, llm-gateway, kv-cache, graphrag, pruner, eval]
summary: "Phase 2 delivered OpenAICompatProvider/ModelGateway, byte-identical PromptBuilder, HybridGraphRetriever, and extractive ContextPruner with 75/75 tests passing (87% coverage) and 0.9333 Recall@10."
updated: "2026-12-01"
---

# Phase 2 Walkthrough — Hybrid LLM Gateway, PromptBuilder, Retriever & Pruner

## Scope Delivered

- **Frozen Phase 2 Contracts & Config:** Added `src/ssm_studio/core/contracts/llm.py`, extended `retrieval.py`, `protocols.py`, `__init__.py`, `config.py`, and `ResearchStudioService.search_graphrag()`.
- **Hybrid LLM Gateway (`src/ssm_studio/llm/`):** `OpenAICompatProvider` + `OpenAICompatEmbedder` (serving Ollama, llama.cpp, vLLM, OpenAI, Gemini via `.env`), `ModelGateway` (profile routing, concurrency semaphores, pre-flight `ContextOverflowError`, tenacity retries, 1-shot structured output repair & fallback), `CalibratedTokenCounter` (offline-safe), `TelemetryRecorder`, `FingerprintGuardedEmbedder`, and KV-cache `PromptBuilder` (`pruner.v1.md`, `kg_extract.v1.md`).
- **GraphRAG Retriever & Pruner (`src/ssm_studio/graphrag/`):** `HybridGraphRetriever` (RRF hybrid search + bounded 1–2 hop KG expansion, explicit `target_entities` seed priority, embedder-offline FTS+graph degradation, reduced-bounds timeout retry), deterministic `[C#]` citation `bundle.py`, and two-stage extractive `ContextPruner` (cosine `> 0.95` dedup + MMR + `LOCAL_FAST` verbatim span selection with priority-ordered deterministic fallback).

## Verification Commands & Results

- `.\.venv\Scripts\python.exe -m poethepoet check`: `ruff check`, `ruff format --check` (88 files), `mypy --strict` (86 files), `import-linter` (49 files, 128 deps, `Layered architecture KEPT`), and `pytest` (`69 passed, 6 skipped` in sandbox).
- `.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing` (unsandboxed with Docker `pgvector/pgvector:pg17`): **75 passed, 0 skipped, 87% total branch coverage** (`60` unit, `7` `respx` backend contract, `6` Postgres integration, `2` gated evals).
- **Phase 2 Retrieval & Pruner Eval (`tests/eval/test_retrieval_eval.py`, 30-question gold set):** `Recall@10 = 0.9333` (`>= 0.85`), `MRR = 0.7471` (`>= 0.60`), beating vector-only (`0.7333` / `0.6875`) and FTS-only (`0.7667` / `0.7204`), 2-hop graph lift `0.8000` ON vs `0.4000` OFF, pruner token reduction `0.7188` (`>= 0.50`) and gold-citation retention `0.9333` (`>= 0.90`).
- **Real Postgres RPC Latency (`tests/integration/test_retriever_integration.py`):** `33.37 ms` total (`hybrid=11.73 ms`, `seed=9.50 ms`, `walk=8.65 ms`, `evidence=3.06 ms`), confirming Python RPC composition suffices without a composite RPC.

## Caveats / Open Risks

- `@pytest.mark.live` smoke tests (`tests/integration/test_live_llm_smoke.py`) skipped cleanly because Ollama (`127.0.0.1:11434`) has no pulled `-8k` models yet (`scripts/ollama_setup.ps1`) and `.env` has no `LLM__CLOUD_STRONG__API_KEY`.

## Related

- [[00-Index]]
- [[ADR-001-supabase-pgvector-graphrag]]
- [[ADR-002-hybrid-local-cloud-llm-gateway]]
