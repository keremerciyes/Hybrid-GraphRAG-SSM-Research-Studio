# Phase 1 — Supabase SQL Migrations, Math-Aware Ingestion & KG Extraction: Verification Walkthrough

## Scope delivered

### Phase 1 Contracts & Protocols
- [documents.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/documents.py) — `DocumentSource`, `ChunkType`, `IngestionStage`, `IngestionStatus`, `ParsedBlock`, `ParsedDocument`, `ChunkDraft`, `EmbeddedChunk`, `DocumentUpsert`, `DocumentRecord`, `StoredChunk`, `IngestRequest`, `DocumentIngestOutcome`, `IngestReport`.
- [kg.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/kg.py) — `KGEntityType`, `KGRelationType`, `KGEntityDraft`, `KGEdgeDraft`, `KGExtractionOutput`, `GroundedKGExtraction`, `KGEntityUpsert`, `KGEntityRecord`, `KGEdgeInsert`, `EntityMatchCandidate`.
- [retrieval.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/retrieval.py) — `ChunkOrigin`, `HybridSearchParams`, `EntitySearchParams`, `GraphNeighborhoodParams`, `ChunkHit`, `EntityHit`, `GraphFact`.
- [protocols.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/protocols.py) & [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/__init__.py) — `Embedder`, `PdfParser`, `JsonCompleter`, `KGExtractor`, `GraphStore` Protocols.

### Database Schema, Migrations & Store
- [20261128000100_extensions_enums.sql](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/supabase/migrations/20261128000100_extensions_enums.sql) — `extensions` schema (`vector`, `pg_trgm`, `pgcrypto`), `kg_entity_type`, `kg_relation_type`, and single-active `embedding_spaces` registry.
- [20261128000200_documents_chunks.sql](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/supabase/migrations/20261128000200_documents_chunks.sql) — `documents`, `ingestion_runs`, `chunks` (`vector(768)` HNSW + generated `fts` GIN), and `telemetry_events`.
- [20261128000300_knowledge_graph.sql](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/supabase/migrations/20261128000300_knowledge_graph.sql) — `kg_entities` (HNSW + `pg_trgm` + aliases GIN), `kg_edges`, `kg_entity_mentions`, and `kg_edges_bidir` view.
- [20261128000400_hybrid_search_rpcs.sql](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/supabase/migrations/20261128000400_hybrid_search_rpcs.sql) — RRF `hybrid_search_chunks`, `match_entities`, and `entities_for_chunks`.
- [20261128000500_graph_traversal_rpcs.sql](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/supabase/migrations/20261128000500_graph_traversal_rpcs.sql) — Bounded `WITH RECURSIVE` `graph_neighborhood` (hop clamp `[1, 2]`, cycle guard, lateral fan-out cap, weight floor, min-hop dedup, row cap `<= 200`) and `evidence_chunks_for_entities`.
- [20261128000600_rls_policies_timeouts.sql](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/supabase/migrations/20261128000600_rls_policies_timeouts.sql) — RLS enabled on all 8 tables, role-guarded `service_role` / `authenticated` policies, and role statement timeouts.
- [apply_migrations.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/scripts/apply_migrations.py), [postgres.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/graphrag/store/postgres.py), and [store.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/fakes/store.py).

### Math-Aware Ingestion & KG Extraction (`src/ssm_studio/ingestion/`)
- [hashing.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/hashing.py), [local.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/sources/local.py), [supabase_storage.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/sources/supabase_storage.py)
- [docling_parser.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/parsers/docling_parser.py), [pymupdf4llm_parser.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/parsers/pymupdf4llm_parser.py), [factory.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/parsers/factory.py)
- [blocks.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/chunking/blocks.py), [chunker.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/chunking/chunker.py)
- [grounding.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/kg/grounding.py), [resolver.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/kg/resolver.py), [extractor.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/kg/extractor.py)
- [pipeline.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/ingestion/pipeline.py), [service.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/service.py), and [docs/implementation_plan.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/docs/implementation_plan.md).

### Test Suites
- Unit: [test_hashing.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_hashing.py), [test_chunker.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_chunker.py), [test_parsers.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_parsers.py), [test_kg.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_kg.py), [test_pipeline.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_pipeline.py)
- Eval: [test_ingestion_eval.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/eval/test_ingestion_eval.py)
- Integration: [test_migrations_and_schema.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_migrations_and_schema.py), [test_graph_store_rpcs.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_graph_store_rpcs.py), [test_pipeline_integration.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_pipeline_integration.py)

## Commands executed

1. `& "C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe" sync --extra db --extra ingestion --extra pymupdf` (unsandboxed) — installed 14 Phase 1 packages (`asyncpg`, `pgvector`, `pymupdf`, `pymupdf4llm`, `rapidfuzz`, etc.).
2. `docker info --format "{{.ServerVersion}}"` (unsandboxed) — verified Docker Engine `29.1.3` running.
3. `docker compose up -d --wait postgres` (unsandboxed) — pulled `pgvector/pgvector:pg17` and waited until container `ssm-studio-pgvector` reported `Healthy`.
4. `.\.venv\Scripts\python.exe -m pytest tests/integration -v` (unsandboxed for `127.0.0.1:54329` TCP) — **5 passed**.
5. `.\.venv\Scripts\python.exe -m poethepoet check` (sandboxed) — `ruff check`, `ruff format --check`, `mypy --strict`, `import-linter`, `pytest` (41 unit+eval passed, 5 integration skipped inside sandbox).
6. `.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing` (unsandboxed for DB reachability) — **46 passed, 0 skipped, 85% total coverage**.

## Results

| Check / Marker | Result | Notes |
|---|---|---|
| `ruff check src tests scripts` | Passed | 0 lint errors across 65 files |
| `ruff format --check src tests scripts` | Passed | 65 files formatted |
| `mypy` (`--strict`) | Passed | `Success: no issues found in 65 source files` |
| `import-linter` | Passed | `Layered architecture KEPT` (37 files, 67 dependencies, 1 kept, 0 broken) |
| `unit` (`pytest`) | **40 passed** | Architecture AST, config, doctor, fakes, hashing, Hypothesis chunker, parsers, KG grounding/resolver/budget/extractor, pipeline idempotency & crash-resume, service smoke |
| `eval` (`pytest`) | **1 passed** | `test_ingestion_eval.py` threshold assertions |
| `integration` (`pytest`) | **5 passed** | Migration idempotency, enum sync, RLS read/write checks, fingerprint mismatch, RRF hybrid search, FTS-only fallback, 1-2 hop traversal, cycle safety, fan-out cap, `EXPLAIN (ANALYZE, BUFFERS)`, empirical `statement_timeout`, and PDF -> Postgres E2E |
| Coverage (`src/ssm_studio`) | **85 %** | 1,433 statements, 168 missed, 292 branches, 52 missed (all 46 tests run) |

## Eval metrics

| Metric | Threshold | Measured |
|---|---|---|
| Equation block integrity (`$$` & `\begin{align}`) | `1.00` | **1.00** (100% intact across fixture + 60 Hypothesis cases) |
| Monotonic page attribution | `1.00` | **1.00** |
| KG evidence grounding precision (recorded fixture) | `>= 0.95` | **1.00** (1 valid edge kept, 1 fabricated edge dropped) |
| Re-ingest idempotency no-op rate | `1.00` | **1.00** (0 duplicate chunks/edges) |

## Skipped / degraded

| Test / Feature | Reason | Follow-up |
|---|---|---|
| `docling` optional extra (`uv sync --extra docling`) | Not installed in default dev sync (`DoclingParser` verified via injectable converter fake + parse cache; `PyMuPDF4LLMParser` verified against real multi-page PDFs) | Install `uv sync --extra docling` when running high-fidelity formula enrichment on real SSM papers in `./papers/` |
| Live paper ingestion (`@pytest.mark.live` on real arXiv PDFs) | `./papers/` contains only `.gitkeep` and no cloud API key configured yet | Drop PDFs into `papers/` or run `scripts/fetch_papers.py` in Phase 2/live eval |

## Deviations from plan

- **Asyncpg `pgvector` schema registration:** Registered `pgvector` codec with `schema="extensions"` (with fallback to `public`) in `PostgresGraphStore._init_connection`, and added `_vector_to_tuple` using `pgvector.Vector.to_list()` because `Vector` objects are not directly iterable.
- **Additive observability table:** Added `public.telemetry_events` in migration `000200` to support token/latency persistence discussed prior to Phase 1.
- **`scripts/__init__.py` & `PLR0913` parameter contracts:** Added `scripts/__init__.py` for `mypy` module-resolution consistency and grouped store RPC arguments into frozen Pydantic parameter models (`DocumentUpsert`, `KGEntityUpsert`, `KGEdgeInsert`, `HybridSearchParams`, `EntitySearchParams`, `GraphNeighborhoodParams`).

## Open issues / risks

- Integration tests require host network access (`BypassSandbox: true` in agent tool calls) because the Windows sandbox blocks localhost TCP to Docker `127.0.0.1:54329`.
- `LocalPaperSource` and `SupabaseStorageSource` have low direct unit coverage (38% and 21%) and `parsers/factory.py` is 0% tested in unit tests; add dedicated unit tests for source edge cases and parser factory selection in Phase 2 cleanup.
