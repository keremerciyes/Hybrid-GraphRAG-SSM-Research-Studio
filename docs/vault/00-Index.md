---
title: "SSM Studio Knowledge Vault — Index"
type: "index"
status: "active"
tags: [index, graphrag, ssm, architecture]
summary: "Map of Content linking the Graphify AST structural map, governance docs, ADRs, SSM paper notes, walkthroughs, and bug postmortems."
updated: "2026-12-02"
---

# SSM Studio — Knowledge Vault (`docs/vault/`)

Entry point for declarative architectural memory, research synthesis, and verification records. Read this index and note YAML `summary` lines before opening full notes.

## Structural Code Map (Graphify)

- **AST Architecture Report:** [GRAPH_REPORT.md](../../graphify-out/GRAPH_REPORT.md) — Auto-generated structural code graph (`1690` nodes, `5314` edges, `96` communities; zero LLM tokens).
- **Queryable Graph JSON:** `graphify-out/graph.json` — Query via `graphify query "<topic>"`, `graphify path "<A>" "<B>"`, or `graphify explain "<symbol>"` before opening source files.
- **Navigation Rule:** [.agents/rules/04-token-efficient-navigation.md](../../.agents/rules/04-token-efficient-navigation.md)

## Governance & Master Plan

- [GEMINI.md](../../GEMINI.md) — Global architecture invariants, layer boundaries, contract-first typing, KV-cache prompt layout, and phase-gate protocol.
- [implementation_plan.md](../implementation_plan.md) — Single source of truth for phases, edge cases, schema, and confirmed hardware/runtime decisions.
- [Phase 0 Walkthrough](../walkthroughs/phase-0.md) — Governance, scaffolding, and test harness verification (`24` unit passed, `99%` coverage).
- [Phase 1 Walkthrough](../walkthroughs/phase-1.md) — Supabase SQL migrations, math-aware ingestion, and KG extraction verification (`46` passed, `85%` coverage).
- [Phase 2 Walkthrough](../walkthroughs/phase-2.md) — Hybrid LLM gateway, KV-cache `PromptBuilder`, `HybridGraphRetriever`, and extractive `ContextPruner` verification (`75` passed, `87%` coverage).
- [Phase 3 Walkthrough](../walkthroughs/phase-3.md) — LangGraph multi-agent `StateGraph`, specialist nodes, and AST/citation/Mermaid verifier loop (`86` passed, `6` DB integration skipped [Docker stopped], `84%` coverage).
- [Phase 4 Walkthrough](../walkthroughs/phase-4.md) — FastAPI SSE API, Chainlit `/ui` with Local/Cloud badges and token-savings card, telemetry persistence, and opt-in `poe eval-ragas` (`94` passed, `7` DB integration skipped [Docker stopped], `83%` coverage).
- [Phase 5 Walkthrough](../walkthroughs/phase-5.md) — Thin Typer CLI (`studio`) & FastMCP server (`studio-mcp`) with zero lower-layer refactor (`99` passed, `7` DB skipped [Docker stopped], `83%` coverage).

---

## Map of Content (Progressive Disclosure)

### Architecture Decision Records (`adrs/`)

- [[ADR-001-supabase-pgvector-graphrag]] — Single-store Supabase Postgres + `pgvector` HNSW + `tsvector` RRF + bounded `WITH RECURSIVE` CTEs chosen over Neo4j.
- [[ADR-002-hybrid-local-cloud-llm-gateway]] — Named-profile OpenAI-compatible gateway + quantized local Q4 models + vLLM readiness + byte-identical KV-cache prefix ordering.

### Walkthroughs (`walkthroughs/`)

- [[2026-12-01-dual-layer-context-setup]] — Setup and verification of the Graphify structural code graph and Obsidian-compatible `docs/vault/` memory layer.
- [[2026-12-01-phase-2-gateway-retriever-pruner]] — Phase 2 verification summary: OpenAI-compatible `ModelGateway`, byte-identical `PromptBuilder`, `HybridGraphRetriever`, and `ContextPruner` eval metrics.
- [[2026-12-02-phase-3-langgraph-multi-agent-verifier]] — Phase 3 verification summary: LangGraph `StateGraph`, specialist nodes, deterministic/sandboxed verifier loop, and `StudioEvent` streaming.
- [[2026-12-02-phase-4-fastapi-chainlit-telemetry]] — Phase 4 verification summary: FastAPI SSE endpoints, Chainlit UI renderer, Postgres telemetry analytics, and opt-in RAGAS eval.
- [[2026-12-02-phase-5-cli-fastmcp]] — Phase 5 verification summary: thin Typer CLI (`studio`), FastMCP server (`studio-mcp`), and zero-refactor proof against `phase-4-green`.

### SSM & Mamba Paper Notes (`papers/`)

- _No distilled paper notes yet._ Add notes using `.agents/skills/vault-memory-updater/SKILL.md` as HiPPO, S4, S5, H3, Mamba, and Mamba-2 papers are ingested.

### Bug Postmortems (`bugs/`)

- _No bug postmortems recorded yet._ Add non-obvious root causes, Windows/asyncpg/pgvector quirks, and regression test links here.
