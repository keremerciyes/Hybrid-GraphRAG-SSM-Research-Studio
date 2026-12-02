# SSM Studio — Session Handoff (Ready for Phase 5)

## Current Status
- **Branch / Commit:** `main` at `phase-4-green` (Phase 4 completed & verified locally; not pushed to remote).
- **Completed Phases:**
  - **Phase 0** ([phase-0.md](walkthroughs/phase-0.md)): Governance (`GEMINI.md`, rules, skills), scaffolding, `doctor.py`, core config/errors/logs/contracts/facade (`24` unit passed, `99%` coverage).
  - **Phase 1** ([phase-1.md](walkthroughs/phase-1.md)): 6 idempotent Supabase/pgvector migrations (including `telemetry_events`), `PostgresGraphStore`, math-aware chunker, Docling/`pymupdf4llm` parsers, grounded KG extractor & resumable `IngestionPipeline` (`46` passed, `0` skipped, `85%` coverage).
  - **Phase 2** ([phase-2.md](walkthroughs/phase-2.md)): OpenAI-compatible `ModelGateway` (`Ollama`/`llama.cpp`/`vLLM`/`OpenAI`/`Gemini`), KV-cache `PromptBuilder`, `FingerprintGuardedEmbedder`, `HybridGraphRetriever`, extractive `ContextPruner` (`75` passed, `0` skipped, `87%` coverage; Recall@10=`0.9333`, MRR=`0.7471`).
  - **Phase 3** ([phase-3.md](walkthroughs/phase-3.md)): LangGraph `StateGraph` (`triage` -> `retrieve` -> `prune` -> `dispatch` -> `comparator` / `code_architect` / `tech_doc` -> `verifier` -> `route_back` / `finalize`), deterministic AST/policy/citation/equation/Mermaid + optional smoke/critic verifier, `StudioEvent` streaming runner (`86` passed, `6` DB skipped, `3` live deselected, `84%` coverage).
  - **Phase 4** ([phase-4.md](walkthroughs/phase-4.md)): FastAPI SSE routes (`/v1/ingest`, `/v1/search`, `/v1/run`, `/v1/run/stream`, `/v1/documents`, `/v1/health`, `/v1/telemetry/summary`), Chainlit UI mounted at `/ui` with pure step/citation/token-savings renderer, Postgres `public.telemetry_events` persistence, `ResearchStudioService.from_deps()` + `container.build_service()`, `poe report`, and `poe eval-ragas --dry-run` (`94` passed, `7` DB skipped [Docker stopped], `3` live deselected, `83%` coverage).
- **Dual-Layer Navigation Active:** Start sessions with [graphify-out/GRAPH_REPORT.md](../graphify-out/GRAPH_REPORT.md) and [docs/vault/00-Index.md](vault/00-Index.md) (see [.agents/rules/04-token-efficient-navigation.md](../.agents/rules/04-token-efficient-navigation.md)).
- **Next Phase:** **Phase 5** — Thin Typer CLI (`src/ssm_studio/interfaces/cli.py`, entrypoint `studio`) & FastMCP server (`src/ssm_studio/interfaces/mcp_server.py`, tools `search_graphrag`, `compare_papers`, `generate_ssm_code`, plus read-only MCP resources), zero changes to `core`/`agents`/`graphrag`/`llm`/`ingestion`, plus Docker/compose runtime polish.

## Confirmed Decisions ([implementation_plan.md](implementation_plan.md))
- **Layout:** `src/ssm_studio/<module>/` with `import-linter` + AST boundary enforcement (`fastapi`, `starlette`, `uvicorn`, `sse_starlette`, `chainlit`, `typer`, `fastmcp` strictly confined to `ssm_studio.interfaces`).
- **Embeddings:** Single canonical 768-d space (`nomic-embed-text` via Ollama; `search_query: ` / `search_document: ` prefixes).
- **Database:** Local `pgvector/pgvector:pg17` Docker container (`127.0.0.1:54329`) for tests + Supabase Cloud for runtime.
- **Models (6 GB VRAM AMD RX 5600M + Cloud):** `LOCAL_FAST=qwen2.5:1.5b-instruct-q4_K_M-8k`, `LOCAL_CODER=qwen2.5-coder:3b-instruct-q4_K_M-8k`, `CLOUD_STRONG=gemini-2.5-flash-lite` (Gemini OpenAI-compat endpoint).
- **Test Reports:** Per-phase markdown reports live in `docs/walkthroughs/phase-N.md` (with MOC links in `docs/vault/00-Index.md`); `poe report` generates gitignored `reports/junit.xml` and `reports/htmlcov/index.html`.

## Environment & Services
- **Docker Desktop:** Daemon was stopped (`dockerDesktopLinuxEngine` pipe unavailable) during Phase 3–4 checks; start Docker Desktop and run `uv run poe db-up` before running `tests/integration`.
- **`.env`:** Not yet created in workspace root (copy from [.env.example](../.env.example) and set `LLM__CLOUD_STRONG__API_KEY` before live cloud calls).
- **Ollama:** Running on `127.0.0.1:11434`, `0` models pulled yet. Run `powershell -ExecutionPolicy Bypass -File scripts\ollama_setup.ps1` before running `poe test-live`.
- **Windows / Sandbox Commands:**
  - Inside sandbox: run `.\.venv\Scripts\python.exe -m ...` or `.\.venv\Scripts\python.exe -m poethepoet <task>`.
  - Requires `BypassSandbox: true`: `uv` (`C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe`), `docker`, `git` writes, `graphify`, and `pytest tests/integration`.

## Open Items & Phase 5 Prerequisites
- Follow `.agents/skills/mcp-wrapper-generator/SKILL.md` for Phase 5 CLI + FastMCP wrappers.
- Sync `cli` and `mcp` optional extras (`uv sync --extra cli --extra mcp --extra api --extra ui --extra agents --extra llm --extra db --extra ingestion --extra pymupdf`) before implementing `src/ssm_studio/interfaces/cli.py` and `src/ssm_studio/interfaces/mcp_server.py`.
- Keep stdout completely clean in `mcp_server.py` (all logging strictly on `stderr`) because MCP uses stdio transport.

## Next-Session Starter Prompt
```text
Read docs/HANDOFF.md, docs/implementation_plan.md, docs/vault/00-Index.md, .agents/skills/mcp-wrapper-generator/SKILL.md, and graphify-out/GRAPH_REPORT.md, then enter plan mode to plan and execute Phase 5 (thin Typer CLI `studio` + FastMCP server `mcp_server.py` with zero changes to core/agents/graphrag/llm/ingestion, plus unit/e2e verification and Phase 5 walkthrough).
```
