# SSM Studio — Session Handoff (Ready for Phase 3)

## Current Status
- **Branch / Commit:** `main` at `phase-2-green` (Phase 2 completed & verified locally; not pushed to remote).
- **Completed Phases:**
  - **Phase 0** ([phase-0.md](walkthroughs/phase-0.md)): Governance (`GEMINI.md`, `.agents/rules/`, `.agents/skills/`), scaffolding, `doctor.py`, core config/errors/logs/contracts/facade (`24` unit passed, `99%` coverage).
  - **Phase 1** ([phase-1.md](walkthroughs/phase-1.md)): 6 idempotent Supabase/pgvector migrations (including `telemetry_events`), `PostgresGraphStore`, math-aware chunker, Docling/`pymupdf4llm` parsers, grounded KG extractor & resumable `IngestionPipeline` (`46` passed, `0` skipped, `85%` coverage).
  - **Phase 2** ([phase-2.md](walkthroughs/phase-2.md)): OpenAI-compatible `ModelGateway` (`Ollama`/`llama.cpp`/`vLLM`/`OpenAI`/`Gemini` contract-verified), KV-cache `PromptBuilder` (`prefix_sha256` snapshot tests), `FingerprintGuardedEmbedder`, `HybridGraphRetriever` (RRF + bounded 1–2 hop KG), extractive `ContextPruner` (`75 passed, 0 skipped, 87% coverage`; Recall@10=`0.9333`, MRR=`0.7471`, 2-hop lift `0.80 vs 0.40`, token reduction=`0.7188`, gold retention=`0.9333`, Postgres RPC total=`33.37 ms`).
- **Dual-Layer Navigation Active:** Start sessions with [graphify-out/GRAPH_REPORT.md](../graphify-out/GRAPH_REPORT.md) and [docs/vault/00-Index.md](vault/00-Index.md) (see [.agents/rules/04-token-efficient-navigation.md](../.agents/rules/04-token-efficient-navigation.md)).
- **Next Phase:** **Phase 3** — LangGraph Multi-Agent workflow (`triage` -> `retrieve` -> `prune` -> `comparator` / `code_architect` / `tech_doc` -> `verifier` loop -> `finalize`) + deterministic/LLM verifier checks.

## Confirmed Decisions ([implementation_plan.md](implementation_plan.md))
- **Layout:** `src/ssm_studio/<module>/` with `import-linter` + AST boundary enforcement.
- **Embeddings:** Single canonical 768-d space (`nomic-embed-text` via Ollama; `search_query: ` / `search_document: ` prefixes).
- **Database:** Local `pgvector/pgvector:pg17` Docker container (`127.0.0.1:54329`) for tests + Supabase Cloud for runtime. Python multi-RPC composition measured `33.37 ms` in Phase 2 (no composite RPC needed).
- **Models (6 GB VRAM AMD RX 5600M + Cloud):** `LOCAL_FAST=qwen2.5:1.5b-instruct-q4_K_M-8k`, `LOCAL_CODER=qwen2.5-coder:3b-instruct-q4_K_M-8k`, `CLOUD_STRONG=gemini-2.5-flash-lite` (Gemini OpenAI-compat endpoint). `QA` uses `TechDocAgent` answer mode.
- **Phase 4 Additions Planned:** Persist `TraceEvent` to `public.telemetry_events` (`GET /v1/telemetry/summary`) and add opt-in `poe eval-ragas`.

## Environment & Services
- **Papers Folder:** `21` PDFs present in `papers/` (gitignored).
- **`.env`:** Not yet created in workspace root (copy from [.env.example](../.env.example) and set `LLM__CLOUD_STRONG__API_KEY` before live cloud calls).
- **Ollama:** Running on `127.0.0.1:11434`, `0` models pulled yet. Run `powershell -ExecutionPolicy Bypass -File scripts\ollama_setup.ps1` before running `poe test-live` in Phase 3.
- **Windows / Sandbox Commands:**
  - Inside sandbox: run `.\.venv\Scripts\python.exe -m poethepoet <task>`.
  - Requires `BypassSandbox: true`: `uv` (`C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe`), `docker`, `git` writes, `graphify`, and `pytest tests/integration` (TCP to `127.0.0.1:54329`).

## Open Items & Phase 3 Prerequisites
- Sync Phase 3 LangGraph dependencies (`uv sync --extra agents --extra llm --extra db --extra ingestion --extra pymupdf`) before implementing `src/ssm_studio/agents/`.
- Read `.agents/skills/langgraph-node-builder/SKILL.md` before adding LangGraph state, nodes, and routing.

## Next-Session Starter Prompt
```text
Read docs/HANDOFF.md, docs/implementation_plan.md, docs/vault/00-Index.md, graphify-out/GRAPH_REPORT.md, and .agents/skills/langgraph-node-builder/SKILL.md, then enter plan mode to plan and execute Phase 3 (LangGraph Multi-Agent state graph, Triage/Retrieve/Prune/Comparator/CodeArchitect/TechDoc/Verifier/Finalize nodes, AST/policy/citation/equation/Mermaid verifier checks, unit + mocked E2E tests, and live smoke if models are configured). Do not proceed to Phase 4 without my explicit approval after the Phase 3 gate is green.
```
