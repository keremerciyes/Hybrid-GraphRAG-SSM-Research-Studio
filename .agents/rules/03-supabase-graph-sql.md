---
trigger: model_decision
description: Apply when writing or changing SQL migrations, PostgreSQL RPC functions, pgvector/tsvector indexes, knowledge-graph tables, recursive CTE traversals, or GraphStore implementations under src/ssm_studio/graphrag/store/.
---

# 03 — Supabase, pgvector & Graph SQL

## Migrations

- Location: `supabase/migrations/<YYYYMMDDHHMMSS>_<snake_name>.sql`. Append-only: never
  edit an applied migration — add a new one.
- Idempotent DDL: `create extension if not exists`, `create table if not exists`,
  `create or replace function`, enum creation guarded with `do $$ ... exception when
  duplicate_object then null; end $$`.
- Must run unchanged on **Supabase** and on the plain **`pgvector/pgvector:pg17`** test
  container. Supabase-only roles (`anon`, `authenticated`, `service_role`) are referenced
  only inside `do $$ begin if exists (select 1 from pg_roles where rolname = '...') ...`.
- Extensions live in schema `extensions`; reference types as `extensions.vector(768)`.
- Every migration is covered by an integration test that applies all migrations **twice**
  (idempotency) on a fresh database.

## Schema conventions

- `uuid` primary keys (`gen_random_uuid()`), `timestamptz` timestamps, `jsonb` metadata
  defaulting to `'{}'::jsonb`.
- Closed vocabularies are Postgres enums mirrored by Python `StrEnum`s
  (`kg_entity_type`, `kg_relation_type`). A test asserts the two stay in sync.
- Embedding columns use the canonical dimension (768). Changing the dimension requires a
  new migration **and** a full re-embed run; never `alter` the column in place while data
  from another model exists.
- Indexes: HNSW (`vector_cosine_ops`, `m=16`, `ef_construction=64`) for embeddings, GIN for
  `tsvector`, B-tree on every foreign key, `(source_entity_id, weight desc)` and
  `(target_entity_id, weight desc)` on edges.
- Enable RLS on every table and add explicit policies (`service_role` full access,
  `authenticated` read-only). A test asserts row visibility.

## RPC functions

- `language sql` or `plpgsql`, `stable` when read-only, `security invoker`, explicit
  `set search_path = public, extensions`.
- Every RPC takes an explicit result limit (`match_count`, `max_rows`), capped server-side
  (≤ 200) to stay below PostgREST `max_rows`.
- Hybrid search fuses vector and full-text ranks with **Reciprocal Rank Fusion**
  (`1 / (rrf_k + rank)`), never by adding raw scores of different scales.
- Use `websearch_to_tsquery('english', ...)` for user text (never `to_tsquery` on raw input).

## Recursive graph traversal (mandatory bounds)

Every `WITH RECURSIVE` traversal must include **all** of:

1. **Hop clamp** — `least(greatest(max_hops, 1), 2)`.
2. **Cycle guard** — carry a `path uuid[]` and require `not (next_id = any(path))`.
3. **Per-node fan-out cap** — `cross join lateral (... order by weight desc limit max_fanout)`.
4. **Weight floor** — `weight >= min_weight`.
5. **Global row cap** — final `limit max_rows`.
6. **Dedup** — `distinct on (entity_id)` keeping the minimum hop.

Traverse a bidirectional view (`kg_edges_bidir`) and expose `direction` so callers know
whether an edge was followed forwards or backwards.

## Timeouts & connections

- PostgREST role timeouts are short (≈3 s `anon`, ≈8 s `authenticated`). Online RPCs must
  stay well below that on the target corpus; verify with `EXPLAIN (ANALYZE, BUFFERS)` in an
  integration test.
- Function-level `set statement_timeout` is **not assumed** to override the timer of the
  calling statement; behaviour is verified by test, role-level settings live in migrations.
- Bulk/offline work (ingestion, re-embedding, index builds) uses a direct `asyncpg`
  connection, not PostgREST. With the Supavisor transaction pooler (port 6543) set
  `statement_cache_size=0`.
- Build HNSW indexes after bulk loads; raise `maintenance_work_mem` per session only.

## Idempotency & concurrency

- `documents.file_hash` is `unique`; inserts use `on conflict do nothing returning id`.
- Serialize per-document work with `pg_advisory_xact_lock(hashtext(file_hash))`.
- `ingestion_runs` records stage progress so interrupted runs resume, not restart.
