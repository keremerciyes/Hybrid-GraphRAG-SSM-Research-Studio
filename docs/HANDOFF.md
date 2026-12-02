# SSM Studio — Project Handoff (Phases 0–5 Complete)

## Current Status
- **Branch / Tag:** `main` at `phase-5-green` (all planned Phases 0–5 implemented, verified, and ready for live runtime).
- **Completed Phases:**
  - **Phase 0** ([phase-0.md](walkthroughs/phase-0.md)): Governance (`GEMINI.md`, rules, skills), scaffolding, `doctor.py`, core config/errors/logs/contracts/facade (`24` unit passed, `99%` coverage).
  - **Phase 1** ([phase-1.md](walkthroughs/phase-1.md)): 6 idempotent Supabase/pgvector migrations (including `telemetry_events`), `PostgresGraphStore`, math-aware chunker, Docling/`pymupdf4llm` parsers, grounded KG extractor & resumable `IngestionPipeline` (`46` passed, `0` skipped, `85%` coverage).
  - **Phase 2** ([phase-2.md](walkthroughs/phase-2.md)): OpenAI-compatible `ModelGateway` (`Ollama`/`llama.cpp`/`vLLM`/`OpenAI`/`Gemini`), KV-cache `PromptBuilder`, `FingerprintGuardedEmbedder`, `HybridGraphRetriever`, extractive `ContextPruner` (`75` passed, `0` skipped, `87%` coverage; Recall@10=`0.9333`, MRR=`0.7471`).
  - **Phase 3** ([phase-3.md](walkthroughs/phase-3.md)): LangGraph `StateGraph` (`triage` -> `retrieve` -> `prune` -> `dispatch` -> `comparator` / `code_architect` / `tech_doc` -> `verifier` -> `route_back` / `finalize`), deterministic AST/policy/citation/equation/Mermaid + optional smoke/critic verifier, `StudioEvent` streaming runner (`86` passed, `6` DB skipped, `3` live deselected, `84%` coverage).
  - **Phase 4** ([phase-4.md](walkthroughs/phase-4.md)): FastAPI SSE routes (`/v1/*`), Chainlit `/ui` with Local/Cloud step badges & token-savings card, Postgres `telemetry_events` persistence, `ResearchStudioService.from_deps()` + `container.build_service()`, `poe report`, `poe eval-ragas` (`94` passed, `7` DB skipped, `3` live deselected, `83%` coverage).
  - **Phase 5** ([phase-5.md](walkthroughs/phase-5.md)): Thin Typer + Rich CLI (`studio`: `ingest`, `search`, `ask`, `compare`, `codegen`, `doctor`) and FastMCP server (`studio-mcp`: `search_graphrag`, `compare_papers`, `generate_ssm_code`, `papers://list` with stderr-only logging), proven with **0 lower-layer files changed since `phase-4-green`** (`99` passed, `7` DB skipped, `3` live deselected, `83%` coverage).
- **Dual-Layer Navigation Active:** Start sessions with [graphify-out/GRAPH_REPORT.md](../graphify-out/GRAPH_REPORT.md) and [docs/vault/00-Index.md](vault/00-Index.md).

## Live Runtime Checklist (When Moving to Real Papers / Cloud)
1. Copy [.env.example](../.env.example) to `.env` and populate `DATABASE__DSN` (or local Docker Postgres) and `LLM__CLOUD_STRONG__API_KEY`.
2. Start Docker Desktop and run `uv run poe db-up` + `uv run poe db-migrate`, then verify `uv run poe test` runs all `7` Postgres integration tests without skipping.
3. Pull Ollama `-8k` Modelfiles (`powershell -ExecutionPolicy Bypass -File scripts\ollama_setup.ps1`), then run `uv run poe test-live` and `studio doctor`.
4. Launch the web studio (`uv run poe serve` -> `http://127.0.0.1:8000/ui`), CLI (`studio ask "..."`), or MCP (`studio-mcp --transport stdio`).
