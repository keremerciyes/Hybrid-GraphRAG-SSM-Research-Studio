---
title: "ADR-001: Single-Store Supabase Postgres + pgvector + Recursive CTEs over Neo4j"
type: "adr"
status: "active"
tags: [adr, graphrag, supabase, pgvector, postgres, sql]
summary: "Consolidate dense vector search, tsvector FTS, and bounded 1-2 hop knowledge-graph traversal into Supabase Postgres with asyncpg instead of running a separate Neo4j graph store."
updated: "2026-12-01"
---

# ADR-001: Supabase Postgres + `pgvector` + Recursive CTEs over Neo4j

## Context

SSM Studio needs hybrid retrieval combining:
1. Dense semantic search over paper chunks (`768`-dim embeddings via `nomic-embed-text`).
2. Lexical full-text search over LaTeX/technical terms (`tsvector` + GIN).
3. Multi-hop (`1–2` hops) knowledge-graph traversal across SSM concepts (`kg_entity_type`: `Paper`, `Architecture`, `Equation`, `Algorithm`, `CodeModule`, `Hyperparameter`; `kg_relation_type`: `EXTENDS`, `REPLACES`, `IMPLEMENTS`, `USES_EQUATION`, `COMPARED_TO`) with evidence provenance back to source chunks.

On Windows (our primary dev environment) and Supabase Cloud, the stack must support idempotent ingestion (`sha256` file hash + `pipeline_version`), strict embedding-space fingerprint checks, RLS policies, and low-latency RPCs without operational sprawl.

## Decision

Use **Supabase Postgres** as the single unified store for vectors, full-text search, relational metadata, and the knowledge graph (`supabase/migrations/20261128000100..000600`):

- **Vectors & FTS:** `extensions.vector(768)` columns with HNSW (`vector_cosine_ops`, `m = 16`, `ef_construction = 64`), stored generated `tsvector` GIN indexes queried with `websearch_to_tsquery('english', ...)`, and SQL Reciprocal Rank Fusion (`1 / (rrf_k + rank)`) inside `hybrid_search_chunks`.
- **Relational Knowledge Graph:** `kg_entities` (with `normalized_name`, `aliases text[]`, HNSW, and `pg_trgm` indexes), `kg_edges` (typed relations + `evidence_quote` + `source_chunk_id`), `kg_entity_mentions`, and the bidirectional view `kg_edges_bidir`.
- **Bounded Graph Traversal:** `graph_neighborhood` uses `WITH RECURSIVE` over `kg_edges_bidir` with six mandatory safeguards: hop clamp `least(greatest(max_hops, 1), 2)`, cycle prevention `not (next_id = any(path))`, per-node fan-out cap via `CROSS JOIN LATERAL (... order by weight desc limit max_fanout)`, `weight >= min_weight` pruning, `distinct on (entity_id)` min-hop deduplication, and global `limit max_rows <= 200`.
- **Driver & Portability:** `PostgresGraphStore` (`src/ssm_studio/graphrag/store/postgres.py`) uses `asyncpg` + `pgvector.asyncpg` (compatible with Windows' default `ProactorEventLoop`, with `statement_cache_size=0` support for Supavisor port `6543`). Migrations guard Supabase-only roles (`anon`, `authenticated`, `service_role`) in `DO $$` blocks so the exact same SQL runs on both Supabase Cloud and the local `pgvector/pgvector:pg17` Docker test container.

## Alternatives Considered

- **Neo4j (or dedicated graph DB) alongside Postgres/pgvector:**
  - *Rejected:* Adds a second database runtime, separate Docker/cloud hosting, cross-store distributed transaction and partial-failure handling (harder to keep `documents.file_hash`, `pg_advisory_xact_lock`, `ingestion_runs`, and `kg_entity_mentions` atomic), and separate auth/RLS/backup surfaces. For a bounded `1–2` hop academic paper graph, Postgres `WITH RECURSIVE` + covering `(source_entity_id, weight desc)` / `(target_entity_id, weight desc)` indexes deliver sub-second queries with zero extra infrastructure.

## Consequences & Guardrails

- **Single transaction boundary:** Document upsert, chunk storage, embedding fingerprint validation (`embedding_spaces`), and grounded KG edge insertion share one ACID Postgres database.
- **Strict module confinement:** `asyncpg` and `pgvector` imports are forbidden outside `ssm_studio.graphrag.store` (enforced by `import-linter` and `tests/unit/test_architecture.py`). Higher layers depend only on the `GraphStore` Protocol.
- **Timeout vigilance:** PostgREST role timeouts (`~3s` `anon`, `~8s` `authenticated`) are respected via bounded RPCs and verified empirically with `EXPLAIN (ANALYZE, BUFFERS)` in integration tests (`tests/integration/test_graph_store_rpcs.py`).

## Related

- [[00-Index]]
- [[ADR-002-hybrid-local-cloud-llm-gateway]]
