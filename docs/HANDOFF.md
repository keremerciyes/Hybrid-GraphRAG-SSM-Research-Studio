# SSM Studio — Session Handoff (Ready for Phase 4)

## Current Status
- **Branch / Commit:** `main` at `phase-3-green` (Phase 3 completed & verified locally; not pushed to remote).
- **Completed Phases:**
  - **Phase 0** ([phase-0.md](walkthroughs/phase-0.md)): Governance (`GEMINI.md`, rules, skills), scaffolding, `doctor.py`, core config/errors/logs/contracts/facade (`24` unit passed, `99%` coverage).
  - **Phase 1** ([phase-1.md](walkthroughs/phase-1.md)): 6 idempotent Supabase/pgvector migrations (including `telemetry_events`), `PostgresGraphStore`, math-aware chunker, Docling/`pymupdf4llm` parsers, grounded KG extractor & resumable `IngestionPipeline` (`46` passed, `0` skipped, `85%` coverage).
  - **Phase 2** ([phase-2.md](walkthroughs/phase-2.md)): OpenAI-compatible `ModelGateway` (`Ollama`/`llama.cpp`/`vLLM`/`OpenAI`/`Gemini`), KV-cache `PromptBuilder`, `FingerprintGuardedEmbedder`, `HybridGraphRetriever`, extractive `ContextPruner` (`75` passed, `0` skipped, `87%` coverage; Recall@10=`0.9333`, MRR=`0.7471`).
  - **Phase 3** ([phase-3.md](walkthroughs/phase-3.md)): LangGraph `StateGraph` (`triage` -> `retrieve` -> `prune` -> `dispatch` -> `comparator` / `code_architect` / `tech_doc` -> `verifier` -> `route_back` / `finalize`), deterministic AST/policy/citation/equation/Mermaid + optional smoke/critic verifier, `StudioEvent` streaming runner, `ResearchStudioService.{run,stream,compare_papers,generate_ssm_code}` (`86 passed, 6 skipped [Docker stopped], 3 live deselected, 84% coverage`).
- **Dual-Layer Navigation Active:** Start sessions with [graphify-out/GRAPH_REPORT.md](../graphify-out/GRAPH_REPORT.md) and [docs/vault/00-Index.md](vault/00-Index.md) (see [.agents/rules/04-token-efficient-navigation.md](../.agents/rules/04-token-efficient-navigation.md)).
- **Next Phase:** **Phase 4** — FastAPI SSE + Chainlit UI (`interfaces/api/`, `interfaces/ui/chainlit_app.py`), Postgres `telemetry_events` persistence (`GET /v1/telemetry/summary`), and opt-in `poe eval-ragas`.

## Confirmed Decisions ([implementation_plan.md](implementation_plan.md))
- **Layout:** `src/ssm_studio/<module>/` with `import-linter` + AST boundary enforcement (`langgraph`/`langchain_core` strictly confined to `ssm_studio.agents`).
- **Embeddings:** Single canonical 768-d space (`nomic-embed-text` via Ollama; `search_query: ` / `search_document: ` prefixes).
- **Database:** Local `pgvector/pgvector:pg17` Docker container (`127.0.0.1:54329`) for tests + Supabase Cloud for runtime.
- **Models (6 GB VRAM AMD RX 5600M + Cloud):** `LOCAL_FAST=qwen2.5:1.5b-instruct-q4_K_M-8k`, `LOCAL_CODER=qwen2.5-coder:3b-instruct-q4_K_M-8k`, `CLOUD_STRONG=gemini-2.5-flash-lite` (Gemini OpenAI-compat endpoint). `QA` uses `TechDocAgent` answer mode.
- **Phase 4 Scope:** Persist per-node `TraceEvent` metrics to `public.telemetry_events` (`GET /v1/telemetry/summary`) and add opt-in `uv run poe eval-ragas`.

## Environment & Services
- **Docker Desktop:** Daemon was stopped after host restart (`dockerDesktopLinuxEngine` pipe unavailable) during Phase 3 verification; start Docker Desktop and run `uv run poe db-up` before running `tests/integration`.
- **`.env`:** Not yet created in workspace root (copy from [.env.example](../.env.example) and set `LLM__CLOUD_STRONG__API_KEY` before live cloud calls).
- **Ollama:** Running on `127.0.0.1:11434`, `0` models pulled yet. Run `powershell -ExecutionPolicy Bypass -File scripts\ollama_setup.ps1` before running `poe test-live`.
- **Windows / Sandbox Commands:**
  - Inside sandbox: run `.\.venv\Scripts\python.exe -m poethepoet <task>`.
  - Requires `BypassSandbox: true`: `uv` (`C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe`), `docker`, `git` writes, `graphify`, and `pytest tests/integration` (TCP to `127.0.0.1:54329`).

## Open Items & Phase 4 Prerequisites
- Sync Phase 4 dependencies (`uv sync --extra api --extra ui --extra agents --extra llm --extra db --extra ingestion --extra pymupdf`) before building `src/ssm_studio/interfaces/`.
- Wire `build_service()` in `src/ssm_studio/core/container.py` so FastAPI/Chainlit/CLI/MCP construct a ready `ResearchStudioService` (with `PostgresGraphStore`, `HybridGraphRetriever`, `ContextPruner`, `ModelGateway`, `StudioWorkflowRunner`, `IngestionPipeline`).

## Next-Session Starter Prompt
```text
Read docs/HANDOFF.md, docs/implementation_plan.md, docs/vault/00-Index.md, and graphify-out/GRAPH_REPORT.md, then enter plan mode to plan and execute Phase 4 (FastAPI routes + SSE StudioEvent stream, Chainlit UI mounted at /ui with Local/Cloud badges and token-savings card, telemetry_events persistence + GET /v1/telemetry/summary, container wiring, opt-in poe eval-ragas, and E2E/unit verification). Do not proceed to Phase 5 without my explicit approval after the Phase 4 gate is green.
```
