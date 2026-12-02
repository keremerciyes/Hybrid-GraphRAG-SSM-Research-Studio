# Implementation Plan: Hybrid GraphRAG & Multi-Agent SSM Research/Coding Studio

> **Status:** APPROVED — Phase 0, Phase 1, Phase 2, Phase 3, and Phase 4 complete (Phase 5 next).
> **Single source of truth:** Keep this file synchronized whenever architecture, phase scope, or runtime decisions change (never rely only on the chat artifact copy).
> **Confirmed Decisions:**
> - Package layout: `src/ssm_studio/<module>/`
> - Canonical embedding space: `nomic-embed-text` via Ollama at 768 dims (`search_query: ` / `search_document: `)
> - Database: local `pgvector/pgvector:pg17` Docker container (port `54329`) for tests + Supabase Cloud for runtime; includes `telemetry_events` observability table added in Phase 1
> - Default PDF parser: `docling` with `do_formula_enrichment=true`, `device=cpu` (`pymupdf4llm` fast dev adapter)
> - `CLOUD_STRONG`: Gemini smallest model (`gemini-2.5-flash-lite`) via Gemini OpenAI-compatible endpoint
> - QA intent: handled by `TechDocAgent` in `answer` mode
> - Hardware: AMD RX 5600M / 5600MX (6 GB VRAM) — `qwen2.5:1.5b-instruct-q4_K_M-8k` (`LOCAL_FAST`) + `qwen2.5-coder:3b-instruct-q4_K_M-8k` (`LOCAL_CODER`)
> - Tooling: `uv` installed; Ollama installed at `C:\Users\cemer\AppData\Local\Programs\Ollama\ollama.exe` (currently off-PATH)

---

## 0. Executive Summary

The system has four layers that only talk through typed interfaces:

1. **Knowledge layer:** Supabase Postgres stores pgvector embeddings, `tsvector` full-text data and a relational knowledge graph. Retrieval runs through SQL RPCs: RRF-fused hybrid search plus bounded `WITH RECURSIVE` traversal.
2. **Model layer:** one OpenAI-compatible gateway with named profiles (`LOCAL_FAST`, `LOCAL_CODER`, `CLOUD_STRONG`, plus `EMBEDDING`). Ollama, llama.cpp, vLLM and cloud backends are swapped through `.env` only.
3. **Orchestration layer:** a LangGraph `StateGraph` running Triage → Retrieve → Prune → Specialist(s) → Verifier, with a bounded retry loop.
4. **Interface layer:** a thin FastAPI + Chainlit layer (Phase 4) and thin Typer + FastMCP wrappers (Phase 5). All of them call one facade, `ResearchStudioService`.

```mermaid
flowchart LR
    subgraph Interfaces["interfaces (thin adapters)"]
        API[FastAPI]
        UI[Chainlit]
        CLI["Typer CLI (P5)"]
        MCP["FastMCP (P5)"]
    end
    subgraph Core["core"]
        SVC[ResearchStudioService]
        CON["contracts (Pydantic v2)"]
        CFG["config (pydantic-settings)"]
    end
    subgraph Agents["agents (LangGraph)"]
        G[StateGraph]
    end
    subgraph GraphRAG["graphrag"]
        RET[HybridGraphRetriever]
        PRN[ContextPruner]
        STORE["GraphStore Protocol"]
    end
    subgraph Ingestion["ingestion"]
        PARSE["Parser (docling / pymupdf4llm)"]
        CHUNK[MathAwareChunker]
        KGX[KGExtractor]
    end
    subgraph LLM["llm"]
        GW[ModelGateway]
        PB["PromptBuilder (KV-cache prefix)"]
    end
    DB[("Supabase Postgres<br/>pgvector + tsvector + KG")]
    OLL["Ollama / llama.cpp / vLLM"]
    CLOUD["OpenAI / Anthropic / Gemini"]

    API --> SVC
    UI --> SVC
    CLI --> SVC
    MCP --> SVC
    SVC --> G
    SVC --> Ingestion
    G --> RET
    G --> PRN
    G --> GW
    RET --> STORE --> DB
    PRN --> GW
    Ingestion --> GW
    Ingestion --> STORE
    GW --> OLL
    GW --> CLOUD
```

---

## 1. Architecture Risk & Edge-Case Analysis

Every row has a planned mitigation and the phase where it is verified.

### 1.1 Embeddings & Vector Store

| # | Edge case | Impact | Mitigation | Phase |
|---|-----------|--------|------------|-------|
| E1 | **Embedding dimension mismatch** between local models (e.g. `nomic-embed-text` = 768) and cloud models (`text-embedding-3-small` = 1536, `gemini-embedding-001` = 3072) | Inserts fail, or vectors from different spaces silently get mixed | **One canonical embedding space per corpus.** The default dimension is **768**, which all three providers support: nomic natively, OpenAI through the `dimensions` param, Gemini through `output_dimensionality` (Matryoshka truncation). Columns are typed `vector(768)`. | P1/P2 |
| E2 | **Same dimension, different model** (e.g. nomic 768 vs OpenAI truncated to 768) | No SQL error, but the cosine similarity is meaningless | An `embedding_spaces` registry table stores the active `(provider, model, dim, normalization)` fingerprint. Every row also stores `embedding_model`. The gateway **refuses to start** if the configured embedder ≠ the active fingerprint. Switching models requires an explicit `reembed` command. | P1/P2 |
| E3 | Asymmetric task prefixes (nomic needs `search_document:` / `search_query:`; Gemini uses `task_type`) | Recall drops by roughly 10–20% | `EmbeddingProfile.document_prefix/query_prefix` lives in config. `embed_documents()` and `embed_query()` are separate methods. | P2 |
| E4 | Local embedder offline at query time while the corpus was embedded locally | Query embeddings can't be produced | No silent fallback to a different model (that would hit E2). The system degrades to **FTS-only + graph** retrieval with a visible warning in the trace. | P2 |
| E5 | HNSW + metadata filters (`filter_doc_ids`) return fewer than k rows (post-filtering) | Missing results | Use pgvector ≥0.8 `hnsw.iterative_scan = relaxed_order`, `hnsw.ef_search` tuned per call, plus a fallback over-fetch factor. | P1 |
| E6 | `vector` type HNSW limit of 2000 dims | Can't index 3072-dim vectors | The canonical dim (768) stays far below it. `halfvec` is documented as the path for >2000. | P1 |

### 1.2 Supabase / PostgreSQL

| # | Edge case | Mitigation |
|---|-----------|------------|
| S1 | **PostgREST RPC statement timeouts** (role defaults: `anon` ≈3s, `authenticated` ≈8s). Recursive CTEs over a dense graph can exceed them. | (a) Queries are **bounded by design**: hops clamped to [1,2], per-node fan-out cap (`LATERAL … LIMIT`), global row cap, cycle prevention via a path array, `min_weight` pruning. (b) Heavy and offline work (ingestion, re-embedding, HNSW build) goes through a **direct Postgres connection**, not PostgREST. (c) Role-level `statement_timeout` is tuned in a migration. Function-level `SET statement_timeout` may not apply to the already-running outer statement, so this is **verified empirically in a P1 integration test** instead of assumed. (d) Client-side timeout + one retry with reduced `max_hops`/`fan_out`. |
| S2 | Supavisor **transaction-mode pooler (port 6543) doesn't support prepared statements** | `asyncpg` with `statement_cache_size=0` when the pooler is used. Session mode / port 5432 is used for migrations. |
| S3 | PostgREST `max_rows` (default 1000) silently truncates RPC results | All RPCs take explicit `match_count` limits ≤ 200. |
| S4 | Migrations that reference Supabase-only roles (`anon`, `authenticated`, `service_role`) or the `extensions` schema fail on a vanilla pgvector test container | Role-dependent statements are wrapped in `DO $$ … IF EXISTS (pg_roles) … $$`. A test bootstrap script creates stub roles and the `extensions` schema so the **same migrations** run on both. |
| S5 | Free-tier projects **pause after inactivity**; HNSW builds need `maintenance_work_mem` | A health endpoint detects the pause and shows a clear error. HNSW gets created *after* bulk load during the initial index, with `SET maintenance_work_mem` per session. |
| S6 | RLS enabled with no policies → every query returns 0 rows | A migration enables RLS with explicit `service_role` policies plus read-only `authenticated` policies. A test asserts the expected row visibility. |
| S7 | Concurrent ingestion of the same file (two workers) | `documents.file_hash UNIQUE` + `INSERT … ON CONFLICT DO NOTHING RETURNING` + `pg_advisory_xact_lock(hashtext(file_hash))`. |
| S8 | Partial ingestion failure (crash after chunks, before KG) | An `ingestion_runs` stage machine (`parsed → chunked → embedded → kg_extracted → done`) makes runs resumable, and each stage is idempotent. |

### 1.3 Ingestion / Parsing

| # | Edge case | Mitigation |
|---|-----------|------------|
| P1 | `pymupdf4llm` is fast but **doesn't reconstruct LaTeX**: equations come out as Unicode glyph soup. It is also **AGPL-3.0**. | A pluggable `PdfParser` Protocol with two adapters. **Docling (MIT) with `do_formula_enrichment=True`** is the high-quality default for offline indexing. `pymupdf4llm` is the fast/dev fallback. Both are optional extras (`[docling]`, `[pymupdf]`). |
| P2 | Docling is heavy (torch, ~1–2 GB of models, slow formula model on CPU) | Ingestion is offline and runs once per paper (hash-idempotent). It supports `--device cpu|cuda`, page-range batching and a parse-artifact cache (`.cache/parsed/<hash>.md`), so re-chunking never re-parses. |
| P3 | The chunker splits inside `$$…$$`, `\begin{align}`, tables, code fences or Algorithm blocks | The `MathAwareChunker` tokenizes Markdown into **atomic blocks** (equation, table, code/pseudocode, paragraph, heading) and never splits an atomic block. Oversized atomic blocks become a standalone chunk with `chunk_type` set. Covered by property-based tests (Hypothesis). |
| P4 | Page-number attribution gets lost after Markdown conversion | Docling provenance / `pymupdf4llm(page_chunks=True)` carries `page_start/page_end` per block. A test asserts monotonic page numbers. |
| P5 | Equation numbering such as "Eq. (3)" referenced elsewhere | Equation labels are extracted with a regex during chunking (`chunk.metadata.equation_labels`). The KG `Equation` entity stores `latex` + `label` + `doc_id`. |
| P6 | Scanned or image-only PDFs, password-protected PDFs | Detected as near-zero text yield and recorded as `failed` with reason `NO_TEXT_LAYER`. OCR stays opt-in (docling OCR flag). |
| P7 | **Entity aliasing**: "Mamba-2" / "Mamba2" / "SSD", "S4" / "Structured State Space" | `normalized_name` (casefold, strip punctuation) + `aliases text[]` + a resolver that does exact match → alias match → embedding similarity ≥ τ (default 0.92) → *flag for review* rather than auto-merging. `UNIQUE(normalized_name, entity_type)`. |
| P8 | Cloud KG extractor hallucinating relations | Structured output (Pydantic JSON schema) + enum-constrained types + a **required `evidence_quote`** that must fuzzy-match (≥0.9) text in the source chunk, otherwise the edge is dropped. Extraction results are cached by `(chunk_content_hash, prompt_version, model)`. |
| P9 | Cloud cost blow-up during KG indexing | `KG_MAX_USD_PER_PAPER` / `KG_MAX_TOKENS_PER_RUN` budget guard + dry-run cost estimate + only extracting from chunks with signal (skip references/acknowledgements). |
| P10 | Content changes are invisible to the file hash, but pipeline changes need a re-index | `documents.pipeline_version` (hash of parser + chunker + extractor versions + prompt version). `ingest --reindex-stale` re-processes docs whose version is behind. |

### 1.4 LLM Gateway & Local Inference

| # | Edge case | Mitigation |
|---|-----------|------------|
| L1 | **Ollama's small default context window (2k–4k depending on version), which can't be set through the OpenAI-compatible API** → silent prompt truncation that destroys the KV-cache prefix and the instructions | README + `scripts/ollama_setup.ps1` create Modelfile variants with `PARAMETER num_ctx 8192` (or set `OLLAMA_CONTEXT_LENGTH`). The gateway runs a **pre-flight token count** against `profile.context_window` and raises `ContextOverflowError` instead of truncating silently. |
| L2 | **VRAM thrash** when `LOCAL_FAST` and `LOCAL_CODER` are different models (model swap = seconds of load time on every switch) | Documented `OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_KEEP_ALIVE`. The config allows `LOCAL_FAST == LOCAL_CODER` (a single `qwen2.5-coder:7b-instruct-q4_K_M` serves both). Telemetry records `load_duration` so swaps show up. |
| L3 | Small Q4 models produce **invalid JSON / wrong enums** (router, pruner) | (1) JSON-schema-constrained decoding (`response_format: json_schema` is supported by Ollama, llama.cpp and vLLM). (2) Pydantic validation. (3) One repair retry with the validation error. (4) A **deterministic fallback** (keyword/regex router; score-based pruner). The workflow never hard-fails on a router parse error. |
| L4 | Provider differences in the "OpenAI-compatible" surface (Anthropic's compat layer has no prompt-caching control; Gemini compat has partial parameter support) | `OpenAICompatProvider` is the single default path. `ProviderCapabilities` flags (`json_schema`, `prompt_cache_control`, `usage_cached_tokens`) are declared per profile. There's an **optional native Anthropic adapter** behind the same `ChatProvider` Protocol in case explicit `cache_control` is needed. |
| L5 | vLLM migration | Only `LOCAL_*_BASE_URL`, `*_MODEL` and `*_API_KEY` change. A contract test runs the same provider test suite against a recorded vLLM-style response fixture. Prefix caching is on by default in the vLLM V1 engine. |
| L6 | Token counts differ per model/tokenizer | `TokenCounter` Protocol: `tiktoken` for OpenAI, HF tokenizer when available, and a calibrated char heuristic as fallback. Provider-reported `usage` is ground truth for telemetry, and estimates are used only for budgeting. |
| L7 | Cloud rate limits / transient 5xx | `tenacity` exponential backoff with jitter on 429/5xx only, plus per-profile concurrency semaphores. |
| L8 | KV-cache prefix invalidated by dynamic bytes (timestamps, request IDs, unordered JSON, tool lists in varying order) | The `PromptBuilder` enforces a **static prefix → cache boundary → dynamic suffix** structure with deterministic serialization (`sort_keys`, stable ordering). A snapshot test asserts **byte-identical prefixes across different queries**. |

### 1.5 Agents / Verification

| # | Edge case | Mitigation |
|---|-----------|------------|
| A1 | List reducers (`operator.add`) **accumulate stale drafts across retries** | Artifacts use a custom `merge_by_key` reducer (replace by `specialist` key). Only `trace` is append-only. |
| A2 | Infinite verifier loop | `retry_count` lives in state, the max comes from config (default 2), and `recursion_limit` is set on graph invocation. After max retries, the output is finalized with `verification.passed=False` + issues surfaced to the user (fail-open with a warning, never silently). |
| A3 | Executing LLM-generated code | Off by default. `ast.parse` + an AST policy (forbid `subprocess`, `os.system`, `eval/exec`, socket, `shutil.rmtree`, etc.) always runs. The optional smoke test runs in a **separate `python -I` subprocess with timeout, a temp CWD and a scrubbed env**. It's documented as *not a security sandbox*, and a Docker sandbox is the recommended upgrade path. |
| A4 | Fabricated citations | Every citation must use the `[C<n>]` refs from the context bundle. The verifier resolves them → unknown refs fail. Each factual paragraph/equation should carry ≥1 citation (heuristic). LaTeX in the output is checked against LaTeX present in the cited chunks (normalized token overlap). |
| A5 | Retrieval returns nothing relevant | The router's target entities aren't found → `RetrievalResult.empty=True` → specialists are told to answer "insufficient evidence" instead of hallucinating. Tested. |
| A6 | Torch not installed locally for code smoke tests | The smoke test is skipped with a recorded reason. `ast` + policy checks still run. |

### 1.6 Windows / PowerShell / Environment

| # | Edge case | Mitigation |
|---|-----------|------------|
| W1 | **Project lives under OneDrive with a space in the path** (`Antigr project`) → OneDrive syncs and locks `.venv`, `__pycache__`, parse caches and model files; unquoted paths break scripts | Recommended: put the venv outside OneDrive (`UV_PROJECT_ENVIRONMENT=%LOCALAPPDATA%\ssm-studio\.venv`) or mark the folder "Always keep on this device". All caches go to `%LOCALAPPDATA%` via `platformdirs`. All scripts quote paths, and `pathlib` is used everywhere. |
| W2 | **Windows PowerShell 5.1 doesn't support `&&` / `\|\|`**; `>` redirection writes UTF-16 | All tasks are defined as **`poethepoet` tasks in `pyproject.toml`** (cross-platform Python) instead of Makefile/bash. Commands in docs use `;` or PS7-compatible syntax. |
| W3 | Console encoding (cp1252) mangles LaTeX/Unicode (σ, Δ, ∈) | `PYTHONUTF8=1` in `.env.example` and the poe env. All file I/O uses `encoding="utf-8"` explicitly (enforced by ruff rule `PLW1514`). |
| W4 | **`psycopg` async doesn't work with Windows' default `ProactorEventLoop`** | Use **`asyncpg`** (Proactor-compatible) + `pgvector.asyncpg` codec. No event-loop policy hacks are needed, so uvicorn and Chainlit work unchanged. |
| W5 | CRLF line endings break SQL `$$` bodies in some tools and shell scripts in Docker | `.gitattributes`: `* text=auto eol=lf`, `*.ps1 eol=crlf`. |
| W6 | HF hub symlink warnings / MAX_PATH for Docling model cache | `HF_HUB_DISABLE_SYMLINKS_WARNING=1`, cache under `%LOCALAPPDATA%`. Long Paths enablement is documented. |
| W7 | Docker Desktop bind mounts from OneDrive paths are slow/flaky; container → host Ollama | Named volumes for Postgres data. Containers reach the host via `host.docker.internal:11434`. |
| W8 | `~/.docker/config.json` access denied (seen during inspection) | Documented. It doesn't block `docker compose` for public images, but I'll ask you to fix the ACL if pulls fail. |
| W9 | `uv`, `ollama` and the `supabase` CLI aren't on PATH | Phase 0 pre-flight script (`scripts/doctor.py`) reports missing tools. Install commands go in the README (`winget install astral-sh.uv`, `winget install Ollama.Ollama`, Supabase CLI via `scoop` or `npx supabase`). |
| W10 | FastMCP **stdio transport breaks if anything writes to stdout** | Logging is configured to **stderr** in the MCP entrypoint. A test asserts no stdout writes during tool calls. |

---

## 2. Repository Layout

> [!IMPORTANT]
> **Proposed deviation (needs your OK):** I recommend a proper src-layout package, `src/ssm_studio/<module>/`, instead of bare `src/<module>/`, so that `src` is never an importable top-level package (avoids `import src.x` anti-patterns and name collisions like a generic `ingestion` package). Your module names (`core`, `llm`, `ingestion`, `graphrag`, `agents`, `interfaces`) stay the same, one level down.

```
proje1/
├── GEMINI.md                          # Global invariants (Phase 0)
├── README.md                          # Setup, Windows notes, KV-cache tuning docs
├── pyproject.toml / uv.lock           # uv-managed; extras: docling, pymupdf, ui, cli, mcp, dev
├── .env.example  .gitignore  .gitattributes  .pre-commit-config.yaml
├── docker-compose.yml                 # pgvector Postgres (tests) [+ optional ollama profile]
├── .agents/
│   ├── rules/
│   │   ├── 01-tdd-and-verification.md
│   │   ├── 02-llm-provider-abstraction.md
│   │   └── 03-supabase-graph-sql.md
│   └── skills/
│       ├── langgraph-node-builder/SKILL.md
│       ├── paper-ingestion-eval/SKILL.md
│       └── mcp-wrapper-generator/SKILL.md
├── supabase/
│   ├── config.toml                    # only if Supabase CLI local stack is used
│   ├── seed.sql
│   └── migrations/
│       ├── 20261121000100_extensions_enums.sql
│       ├── 20261121000200_documents_chunks.sql
│       ├── 20261121000300_knowledge_graph.sql
│       ├── 20261121000400_hybrid_search_rpcs.sql
│       ├── 20261121000500_graph_traversal_rpcs.sql
│       └── 20261121000600_rls_policies_timeouts.sql
├── papers/                            # gitignored PDFs (+ .gitkeep)
├── scripts/
│   ├── doctor.py                      # env pre-flight (tools, ports, VRAM hints)
│   ├── fetch_papers.py                # arXiv: HiPPO, S4, S5, H3, Mamba, Mamba-2
│   ├── apply_migrations.py            # applies supabase/migrations to any PG URL
│   └── ollama_setup.ps1               # Modelfiles w/ num_ctx, KV-cache env vars
├── src/ssm_studio/
│   ├── core/
│   │   ├── config.py                  # pydantic-settings: Settings, ModelProfile, EmbeddingProfile
│   │   ├── errors.py                  # typed error hierarchy
│   │   ├── contracts/                 # *** frozen interface layer (Pydantic v2) ***
│   │   │   ├── documents.py  retrieval.py  kg.py  llm.py  agents.py  events.py
│   │   ├── container.py               # DI wiring (builds gateway, store, graph)
│   │   └── service.py                 # ResearchStudioService facade
│   ├── llm/
│   │   ├── gateway.py                 # ModelGateway: profile → provider
│   │   ├── providers/openai_compat.py  providers/anthropic_native.py (optional)  providers/fake.py
│   │   ├── embeddings.py              # Embedder w/ fingerprint guard
│   │   ├── tokens.py  telemetry.py  retry.py
│   │   └── prompts/builder.py  prompts/templates/*.md
│   ├── ingestion/
│   │   ├── sources/local.py  sources/supabase_storage.py
│   │   ├── parsers/base.py  parsers/docling_parser.py  parsers/pymupdf4llm_parser.py
│   │   ├── chunking/blocks.py  chunking/chunker.py
│   │   ├── kg/schema.py  kg/extractor.py  kg/resolver.py  kg/grounding.py
│   │   ├── hashing.py  pipeline.py    # IngestionPipeline (stage machine)
│   ├── graphrag/
│   │   ├── store/base.py              # GraphStore Protocol
│   │   ├── store/postgres.py          # asyncpg implementation (primary)
│   │   ├── store/supabase_rpc.py      # supabase-py PostgREST implementation (optional)
│   │   ├── retriever.py               # HybridGraphRetriever
│   │   ├── pruner.py                  # ContextPruner (dedup → MMR → LLM extractive select)
│   │   └── bundle.py                  # ContextBundle assembly + [C#] citation refs
│   ├── agents/
│   │   ├── state.py  graph.py  deps.py  routing.py
│   │   ├── nodes/triage.py retrieve.py prune.py comparator.py code_architect.py tech_doc.py verifier.py finalize.py
│   │   └── verification/code_checks.py citation_checks.py mermaid_checks.py sandbox.py
│   └── interfaces/
│       ├── api/app.py routes.py sse.py   # Phase 4
│       ├── ui/chainlit_app.py            # Phase 4
│       ├── cli.py                        # Phase 5
│       └── mcp_server.py                 # Phase 5
├── tests/
│   ├── conftest.py  fixtures/ (generated PDFs, markdown, recorded LLM responses)
│   ├── unit/  integration/  e2e/  eval/  contract/
├── evals/datasets/retrieval_gold.jsonl  pruner_gold.jsonl
└── docs/walkthroughs/phase-0.md … phase-5.md
```

### 2.1 Enforced Dependency Boundaries (`import-linter`, run in CI and pre-commit)

```mermaid
flowchart TD
    I[interfaces] --> S[core.service / core.container]
    S --> A[agents]
    S --> ING[ingestion]
    A --> GR[graphrag]
    A --> L[llm]
    ING --> GR
    ING --> L
    GR --> L
    L --> C[core.contracts / core.config / core.errors]
    GR --> C
    A --> C
    ING --> C
```

Contracts:
1. **Layers** contract, exactly as drawn above. No upward imports.
2. **Forbidden**: `fastapi`, `starlette`, `chainlit`, `typer`, `fastmcp`, `uvicorn` may only be imported from `ssm_studio.interfaces`.
3. **Forbidden**: `openai`, `anthropic` SDKs only inside `ssm_studio.llm.providers`.
4. **Forbidden**: `asyncpg`, `supabase` only inside `ssm_studio.graphrag.store` (+ `ingestion.sources.supabase_storage`).
5. **Independence**: `core.contracts` imports nothing from `ssm_studio` except `core.errors`.

---

## 3. Database Schema (Phase 1)

```mermaid
erDiagram
    documents ||--o{ chunks : contains
    documents ||--o{ ingestion_runs : tracks
    chunks ||--o{ kg_entity_mentions : mentions
    kg_entities ||--o{ kg_entity_mentions : "mentioned in"
    kg_entities ||--o{ kg_edges : source
    kg_entities ||--o{ kg_edges : target
    chunks ||--o{ kg_edges : evidence
    embedding_spaces ||--o{ chunks : "fingerprint"
    documents { uuid id PK; text title; char64 file_hash UK; text storage_path; text source; jsonb metadata; text pipeline_version; timestamptz created_at }
    chunks { uuid id PK; uuid doc_id FK; int chunk_index; text content; char64 content_hash; int page_number; int page_end; text section_title; text chunk_type; int token_count; vector768 embedding; text embedding_model; tsvector fts }
    kg_entities { uuid id PK; text name; text normalized_name; kg_entity_type entity_type; text description; text_arr aliases; jsonb attributes; vector768 embedding; text embedding_model }
    kg_edges { uuid id PK; uuid source_entity_id FK; uuid target_entity_id FK; kg_relation_type relation_type; real weight; uuid source_chunk_id FK; text evidence_quote; text extractor_model }
    kg_entity_mentions { uuid entity_id PK; uuid chunk_id PK; real confidence }
    ingestion_runs { uuid id PK; uuid doc_id FK; text stage; text status; text error; timestamptz started_at; timestamptz finished_at }
    embedding_spaces { int id PK; text provider; text model; int dimensions; bool is_active }
```

> [!NOTE]
> **Additive tables beyond your spec** (proposed): `kg_entity_mentions` (needed to jump from seed chunks → entities and from graph entities → evidence chunks), `ingestion_runs` (resumable idempotent stages), `embedding_spaces` (dimension/model fingerprint guard). The four required tables keep exactly the columns you specified, plus a few extra ones.

### 3.1 Key DDL (sketch, finalized in Phase 1)

```sql
-- 000100
create extension if not exists vector with schema extensions;
create type public.kg_entity_type   as enum ('Paper','Architecture','Equation','Algorithm','CodeModule','Hyperparameter');
create type public.kg_relation_type as enum ('EXTENDS','REPLACES','IMPLEMENTS','USES_EQUATION','COMPARED_TO');

-- 000200
create table public.documents (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  file_hash char(64) not null unique,            -- sha256 of PDF bytes
  storage_path text,
  source text not null check (source in ('local','supabase_storage')),
  metadata jsonb not null default '{}'::jsonb,   -- arxiv_id, authors, year, parser
  pipeline_version text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.chunks (
  id uuid primary key default gen_random_uuid(),
  doc_id uuid not null references public.documents(id) on delete cascade,
  chunk_index int not null,
  content text not null,
  content_hash char(64) not null,
  page_number int not null,
  page_end int,
  section_title text,
  chunk_type text not null default 'text'
    check (chunk_type in ('text','equation','table','code','pseudocode')),
  token_count int not null,
  embedding extensions.vector(768),
  embedding_model text,
  metadata jsonb not null default '{}'::jsonb,   -- equation_labels, latex blocks
  fts tsvector generated always as (
     setweight(to_tsvector('english', coalesce(section_title,'')), 'A') ||
     setweight(to_tsvector('english', content), 'B')) stored,
  unique (doc_id, chunk_index)
);
create index chunks_embedding_hnsw on public.chunks
  using hnsw (embedding extensions.vector_cosine_ops) with (m = 16, ef_construction = 64);
create index chunks_fts_gin on public.chunks using gin (fts);
create index chunks_doc_idx on public.chunks (doc_id);

-- 000300
create table public.kg_entities (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  normalized_name text not null,
  entity_type public.kg_entity_type not null,
  description text,
  aliases text[] not null default '{}',
  attributes jsonb not null default '{}'::jsonb, -- e.g. {"latex": "...", "label": "(3)", "doc_id": "..."}
  embedding extensions.vector(768),
  embedding_model text,
  unique (normalized_name, entity_type)
);
create table public.kg_edges (
  id uuid primary key default gen_random_uuid(),
  source_entity_id uuid not null references public.kg_entities(id) on delete cascade,
  target_entity_id uuid not null references public.kg_entities(id) on delete cascade,
  relation_type public.kg_relation_type not null,
  weight real not null default 1.0 check (weight between 0 and 1),
  source_chunk_id uuid references public.chunks(id) on delete set null,
  evidence_quote text,
  extractor_model text,
  check (source_entity_id <> target_entity_id),
  unique nulls not distinct (source_entity_id, target_entity_id, relation_type, source_chunk_id)
);
create index kg_edges_src on public.kg_edges (source_entity_id, weight desc);
create index kg_edges_tgt on public.kg_edges (target_entity_id, weight desc);
-- + kg_entity_mentions, ingestion_runs, embedding_spaces, HNSW + trigram index on kg_entities
```

### 3.2 RPC Functions

| RPC | Signature (abridged) | Behavior |
|-----|----------------------|----------|
| `hybrid_search_chunks` | `(query_embedding vector(768), query_text text, match_count int=20, semantic_weight float=1, full_text_weight float=1, rrf_k int=60, filter_doc_ids uuid[]=null)` → `(chunk_id, doc_id, content, page_number, section_title, chunk_type, similarity, fts_rank, rrf_score)` | Two CTEs (HNSW top-N by cosine; GIN top-N by `ts_rank_cd` on `websearch_to_tsquery`) → **Reciprocal Rank Fusion** with `full outer join`. `stable`, `security invoker`. |
| `match_entities` | `(query_embedding, query_text, match_count=10, entity_types kg_entity_type[]=null)` | Vector + trigram/alias match over `kg_entities`, fused with RRF. |
| `entities_for_chunks` | `(chunk_ids uuid[])` | Seed chunks → mentioned entities (via `kg_entity_mentions`). |
| `graph_neighborhood` | `(seed_entity_ids uuid[], max_hops int=2, relation_types kg_relation_type[]=null, max_fanout int=15, min_weight real=0.0, max_rows int=200)` → `(entity_id, name, entity_type, hop, path uuid[], via_relation, direction, edge_weight, source_chunk_id)` | **`WITH RECURSIVE`** over a bidirectional edge view. `max_hops` is clamped to [1,2]. Cycles are prevented with `not (next_id = any(path))`, fan-out is capped per node with `LATERAL (… order by weight desc limit max_fanout)`, and the result goes through a final `distinct on (entity_id)` with minimum hop. |
| `evidence_chunks_for_entities` | `(entity_ids uuid[], per_entity int=2)` | Graph entities → their best evidence chunks (edges' `source_chunk_id` + mentions). |

Traversal sketch:

```sql
with recursive walk as (
  select s.id as entity_id, 0 as hop, array[s.id] as path,
         null::kg_relation_type as via_relation, null::text as direction,
         1.0::real as edge_weight, null::uuid as source_chunk_id
  from unnest(seed_entity_ids) as s(id)
  union all
  select nb.next_id, w.hop + 1, w.path || nb.next_id, nb.relation_type,
         nb.direction, nb.weight, nb.source_chunk_id
  from walk w
  cross join lateral (
      select e.next_id, e.relation_type, e.direction, e.weight, e.source_chunk_id
      from public.kg_edges_bidir e
      where e.from_id = w.entity_id
        and e.weight >= min_weight
        and (relation_types is null or e.relation_type = any(relation_types))
        and not (e.next_id = any(w.path))
      order by e.weight desc
      limit max_fanout) nb
  where w.hop < least(greatest(max_hops,1),2)
)
select distinct on (w.entity_id) ... order by w.entity_id, w.hop, w.edge_weight desc
limit max_rows;
```

> [!NOTE]
> Retrieval composition (seed → entities → neighborhood → evidence) is done **in Python by default** as 3–4 small bounded RPCs. Each one can be timed, tested and retried on its own. Phase 2 measured `33.37 ms` total end-to-end retrieval against Postgres (`hybrid=11.73 ms`, `seed=9.50 ms`, `walk=8.65 ms`, `evidence=3.06 ms`), so a single composite `graphrag_context()` jsonb RPC remains unnecessary unless cloud Supabase RTT later warrants it.

---

## 4. Core Contracts (frozen before parallel work)

All of these are Pydantic v2 models (`model_config = ConfigDict(frozen=True, extra="forbid")` where sensible). Abridged:

```python
# core/contracts/llm.py
class ModelProfileName(StrEnum): LOCAL_FAST = "LOCAL_FAST"; LOCAL_CODER = "LOCAL_CODER"; CLOUD_STRONG = "CLOUD_STRONG"
class ProviderKind(StrEnum): LOCAL = "local"; CLOUD = "cloud"
class ChatMessage(BaseModel): role: Literal["system","user","assistant"]; content: str
class PromptParts(BaseModel):            # produced by PromptBuilder
    static_prefix: list[ChatMessage]     # system + invariants + schema + few-shot  (cacheable)
    dynamic_suffix: list[ChatMessage]    # context bundle + feedback + user query
    prefix_sha256: str
class ChatRequest(BaseModel): profile: ModelProfileName; prompt: PromptParts; response_schema: type[BaseModel] | None; temperature: float = 0.0; max_tokens: int | None
class TokenUsage(BaseModel): prompt_tokens: int; completion_tokens: int; cached_prompt_tokens: int | None = None
class ChatResult(BaseModel): text: str; parsed: BaseModel | None; usage: TokenUsage; model: str; profile: ModelProfileName; provider_kind: ProviderKind; latency_ms: float

# core/contracts/retrieval.py
class RetrievalQuery(BaseModel): text: str; target_entities: list[str] = []; doc_filter: list[UUID] | None = None; max_hops: Literal[1,2] = 2; top_k: int = 20
class ChunkHit(BaseModel): chunk_id: UUID; doc_id: UUID; doc_title: str; content: str; page_number: int; section_title: str | None; chunk_type: str; scores: dict[str, float]; origin: Literal["vector","fts","hybrid","graph"]
class GraphFact(BaseModel): source: str; relation: str; target: str; hop: int; weight: float; evidence_chunk_id: UUID | None
class RetrievalResult(BaseModel): hits: list[ChunkHit]; facts: list[GraphFact]; degraded: list[str] = []; empty: bool
class Citation(BaseModel): ref: str; chunk_id: UUID; doc_title: str; page: int; section: str | None   # ref like "C3"
class ContextBundle(BaseModel): items: list[tuple[Citation, str]]; facts: list[GraphFact]; raw_tokens: int; pruned_tokens: int; pruner_profile: ModelProfileName | None
```

### 4.1 Gateway, Store & Service Protocols

```python
class ChatProvider(Protocol):
    capabilities: ProviderCapabilities
    async def chat(self, req: ChatRequest) -> ChatResult: ...
    def stream(self, req: ChatRequest) -> AsyncIterator[TokenDelta]: ...

class Embedder(Protocol):
    fingerprint: EmbeddingFingerprint
    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...
    async def embed_query(self, text: str) -> list[float]: ...

class GraphStore(Protocol):
    async def hybrid_search_chunks(...) -> list[ChunkHit]: ...
    async def match_entities(...) -> list[EntityHit]: ...
    async def graph_neighborhood(...) -> list[GraphFact]: ...
    async def upsert_document(...) -> DocumentRecord | None: ...   # None = already indexed
    ...

class ResearchStudioService:          # the ONLY entrypoint used by interfaces
    async def ingest(self, req: IngestRequest) -> IngestReport
    async def search_graphrag(self, req: SearchRequest) -> RetrievalResult
    async def run(self, req: StudioRequest) -> StudioResponse              # full graph
    def stream(self, req: StudioRequest) -> AsyncIterator[StudioEvent]     # node/token events
    async def compare_papers(self, papers: list[str], focus: str | None) -> StudioResponse
    async def generate_ssm_code(self, spec: str, profile: ModelProfileName | None) -> StudioResponse
    async def health(self) -> HealthReport
```

`StudioEvent` is a UI-agnostic discriminated union: `NodeStarted | NodeFinished | TokenDelta | RetrievalSummary | VerificationResult | Final | Error`. Every event carries `node`, `profile`, `provider_kind` and `usage`. FastAPI SSE, Chainlit steps, Typer Rich output and MCP tool results are all just **renderers of this stream**. That's what makes Phase 5 a zero-refactor phase.

---

## 5. LLM Gateway & KV-Cache Prompt Design (Phase 2)

### 5.1 Configuration (`.env` → `pydantic-settings`, nested delimiter `__`)

```dotenv
# --- Local fast router / pruner (Ollama OpenAI-compat endpoint) ---
LLM__LOCAL_FAST__BASE_URL=http://localhost:11434/v1
LLM__LOCAL_FAST__MODEL=qwen2.5:3b-instruct-q4_K_M-8k     # Modelfile variant w/ num_ctx 8192
LLM__LOCAL_FAST__API_KEY=ollama
LLM__LOCAL_FAST__KIND=local
LLM__LOCAL_FAST__CONTEXT_WINDOW=8192
# --- Local coder ---
LLM__LOCAL_CODER__BASE_URL=http://localhost:11434/v1
LLM__LOCAL_CODER__MODEL=qwen2.5-coder:7b-instruct-q4_K_M-8k
# --- Cloud strong (any OpenAI-compatible endpoint) ---
LLM__CLOUD_STRONG__BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM__CLOUD_STRONG__MODEL=gemini-2.5-pro
LLM__CLOUD_STRONG__API_KEY=...
LLM__CLOUD_STRONG__KIND=cloud
# --- vLLM later: change only these two lines ---
# LLM__LOCAL_CODER__BASE_URL=http://gpu-box:8000/v1
# LLM__LOCAL_CODER__MODEL=Qwen/Qwen2.5-Coder-7B-Instruct-AWQ
# --- Embeddings (canonical space) ---
EMBEDDING__BASE_URL=http://localhost:11434/v1
EMBEDDING__MODEL=nomic-embed-text
EMBEDDING__DIMENSIONS=768
EMBEDDING__QUERY_PREFIX="search_query: "
EMBEDDING__DOCUMENT_PREFIX="search_document: "
# --- Routing policy ---
AGENTS__CODER_PROFILE=LOCAL_CODER          # or CLOUD_STRONG
AGENTS__SYNTHESIS_PROFILE=CLOUD_STRONG
AGENTS__MAX_VERIFY_RETRIES=2
KG__EXTRACTION_PROFILE=CLOUD_STRONG
KG__MAX_USD_PER_PAPER=0.50
DATABASE__URL=postgresql://postgres:postgres@localhost:54322/postgres
DATABASE__USE_POOLER=false
PYTHONUTF8=1
```

### 5.2 Prompt Structure Invariant (enforced by `PromptBuilder`)

```
┌──────────── STATIC PREFIX (byte-identical across requests → KV/prompt cache hit) ────────────┐
│ 1. System role + agent persona            (versioned template, no dates/IDs)                  │
│ 2. Global invariants (citation format [C#], refusal policy, output language)                  │
│ 3. Output JSON schema (model_json_schema(), sort_keys=True)                                    │
│ 4. Few-shot examples (static, deterministic order)                                             │
├──────────────────────────────── CACHE BOUNDARY ────────────────────────────────────────────────┤
│ 5. Retrieved context bundle  [C1]…[Cn] (deterministic order: doc, page, chunk_index)           │
│ 6. Graph facts (sorted)                                                                         │
│ 7. Verifier feedback (only on retry)                                                            │
│ 8. User query (last)                                                                            │
└─────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- A **snapshot test** asserts `prefix_sha256` is identical for N different queries per agent, and a lint test forbids `{now}`, `{uuid}` and `{request_id}` placeholders in prefix templates.
- README section: Ollama `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0` (or `q4_0`), `OLLAMA_KEEP_ALIVE`, `OLLAMA_NUM_PARALLEL`; llama.cpp `-fa --cache-type-k q8_0 --cache-type-v q8_0 --cache-reuse 256` and `cache_prompt: true`; vLLM `--enable-prefix-caching`. Cloud: OpenAI automatic caching (≥1024-token prefixes), Gemini implicit caching, Anthropic `cache_control` through the native adapter.

### 5.3 Retriever & Pruner Pipeline

```mermaid
flowchart LR
    Q[rewritten query + targets] --> E[embed_query]
    E --> H[hybrid_search_chunks RRF]
    Q --> ME[match_entities]
    H --> EC[entities_for_chunks]
    EC --> SEED[seed entity set]
    ME --> SEED
    SEED --> GN["graph_neighborhood (1-2 hops)"]
    GN --> EV[evidence_chunks_for_entities]
    H --> MERGE[merge + dedupe by chunk_id/content_hash]
    EV --> MERGE
    MERGE --> MMR["deterministic: near-dup removal (cosine>0.95) + MMR + token budget"]
    MMR --> LLMP["LOCAL_FAST extractive select: returns chunk refs + keep-spans (no rewriting)"]
    LLMP --> B["ContextBundle with [C#] citations + raw vs pruned token telemetry"]
```

The pruner is **extractive**: the small model chooses chunk IDs and sentence spans and doesn't paraphrase, so citations and LaTeX stay verbatim. If the local model is unavailable or gives invalid output, the deterministic MMR result is used and `degraded` is noted.

---

## 6. LangGraph Workflow (Phase 3)

### 6.1 `AgentState`

```python
class Intent(StrEnum): QA="QA"; PAPER_DIFF="PAPER_DIFF"; CODE_GEN="CODE_GEN"; DOC_GEN="DOC_GEN"
class SpecialistName(StrEnum): COMPARATOR="comparator"; CODE_ARCHITECT="code_architect"; TECH_DOC="tech_doc"

class TriageResult(BaseModel):
    intent: Intent
    confidence: float = Field(ge=0, le=1)
    target_papers: list[str] = []
    target_entities: list[str] = []
    rewritten_query: str
    used_fallback: bool = False

class AgentArtifact(BaseModel):
    specialist: SpecialistName
    kind: Literal["answer","comparison","code","doc"]
    markdown: str
    code_blocks: list[CodeBlock] = []
    citations_used: list[str] = []          # ["C1","C4"]
    attempt: int

class VerificationIssue(BaseModel):
    code: Literal["SYNTAX_ERROR","FORBIDDEN_CONSTRUCT","SMOKE_TEST_FAILED","UNKNOWN_CITATION",
                  "MISSING_CITATION","UNGROUNDED_EQUATION","MERMAID_INVALID","EMPTY_OUTPUT"]
    specialist: SpecialistName
    message: str
    location: str | None = None
    severity: Literal["error","warning"] = "error"

class VerificationReport(BaseModel):
    passed: bool
    issues: list[VerificationIssue]
    attempt: int

class TraceEvent(BaseModel):
    node: str
    profile: ModelProfileName | None
    model: str | None
    provider_kind: ProviderKind | None
    latency_ms: float
    usage: TokenUsage | None
    note: str | None = None

def merge_artifacts(old: dict[SpecialistName, AgentArtifact], new: dict[SpecialistName, AgentArtifact]):
    return {**old, **new}                     # replace-by-key: retries overwrite stale drafts

class AgentState(BaseModel):
    request: StudioRequest                                   # query, options, intent_override, coder_profile
    triage: TriageResult | None = None
    retrieval: RetrievalResult | None = None
    context: ContextBundle | None = None
    plan: list[SpecialistName] = []                          # sequential specialist queue
    cursor: int = 0                                          # index into plan
    artifacts: Annotated[dict[SpecialistName, AgentArtifact], merge_artifacts] = {}
    verification: VerificationReport | None = None
    retry_count: int = 0
    trace: Annotated[list[TraceEvent], operator.add] = []
    final: StudioResponse | None = None
```

### 6.2 Intent → Specialist Plan

| Intent | Plan (sequential) | Default profile |
|--------|-------------------|-----------------|
| `QA` | `tech_doc` (mode=`answer`: concise, cited) | `CLOUD_STRONG`, or `LOCAL_CODER` when the bundle is small and `prefer_local=true` |
| `PAPER_DIFF` | `comparator` → `tech_doc` (mode=`format`) | `CLOUD_STRONG` |
| `CODE_GEN` | `code_architect` | `AGENTS__CODER_PROFILE` (`LOCAL_CODER` \| `CLOUD_STRONG`) |
| `DOC_GEN` | `comparator` → `code_architect` → `tech_doc` | mixed |

### 6.3 Graph

```mermaid
flowchart TD
    START([START]) --> T["triage (LOCAL_FAST, JSON schema, regex fallback)"]
    T --> R["retrieve (Python: hybrid + graph RPCs)"]
    R --> P["prune (deterministic + LOCAL_FAST extractive)"]
    P --> D{dispatch: plan cursor}
    D -->|comparator| C["PaperComparatorAgent"]
    D -->|code_architect| K["SSMCodeArchitectAgent"]
    D -->|tech_doc| W["TechDocAgent"]
    C --> D
    K --> D
    W --> D
    D -->|plan exhausted| V["verifier (ast + policy + citations + mermaid [+ LLM critic])"]
    V -->|passed| F[finalize]
    V -->|"failed & retry_count < 2"| RB["route_back: reset cursor to first failing specialist, inject feedback"]
    RB --> D
    V -->|"failed & retry_count >= 2"| F
    F --> END([END])
```

- Node dependencies (gateway, retriever, prompt registry, settings) are injected through `config["configurable"]["deps"]` (a `NodeDeps` dataclass), so every node is a pure async function `(state, config) -> partial update`. They can be unit-tested with fakes.
- Streaming uses `graph.astream(..., stream_mode=["updates","messages","custom"])` mapped to `StudioEvent`.
- Checkpointing: `InMemorySaver` in dev/tests. `langgraph-checkpoint-postgres` against Supabase is an optional Phase 4 toggle.

### 6.4 Verifier Checks

| Check | Type | Applies to |
|-------|------|-----------|
| `ast.parse` on every python code block | deterministic | code_architect, tech_doc |
| AST policy (forbidden imports/calls, must define `nn.Module` subclass when the spec says so) | deterministic | code_architect |
| Optional smoke test: subprocess `python -I`, timeout 20s, instantiate the module + forward a random tensor of declared shape | deterministic, opt-in | code_architect |
| Citation resolution: all `[C#]` exist in the bundle; ≥1 citation per section/equation | deterministic | all |
| Equation grounding: LaTeX in the output overlaps LaTeX in the cited chunks | deterministic heuristic | comparator, tech_doc |
| Mermaid sanity: allowed header, balanced brackets, no HTML | deterministic | tech_doc |
| LLM critic (LOCAL_FAST): "is claim X supported by [C#]?" for a sampled subset | optional LLM | comparator, tech_doc |

---

## 7. Phased Roadmap

> [!IMPORTANT]
> **Gate rule for every phase:** `poe check` (ruff + mypy --strict + import-linter + pytest non-live suites) must be green, and `docs/walkthroughs/phase-N.md` (mirrored into the `walkthrough.md` artifact) must record the commands run, the test counts, the eval metrics and any skipped live tests with reasons. I stop and ask for your approval before starting the next phase.

### Test Taxonomy (pytest markers)

| Marker | Needs | Runs by default |
|--------|-------|-----------------|
| `unit` | nothing (fakes: `ScriptedChatProvider`, `HashEmbedder`, `InMemoryGraphStore`) | ✅ |
| `contract` | recorded HTTP fixtures (`respx`) for Ollama / llama.cpp / vLLM / OpenAI / Gemini response shapes | ✅ |
| `integration` | Docker `pgvector/pgvector:pg17` container (via `docker compose`) | ✅ if Docker is up, otherwise **skipped with an explicit reason** |
| `eval` | integration DB + fixture corpus; asserts metric thresholds | ✅ (deterministic embeddings) |
| `live` | running Ollama and/or cloud API keys | ❌ opt-in: `poe test-live` |

---

### Phase 0: Governance, Scaffolding, Test Harness

**Deliverables**
1. `GEMINI.md`: architecture invariants (layer diagram, forbidden imports), Pydantic v2 contract-first rule, async-first I/O, no silent fallbacks (every degradation shows up in the trace), KV-cache prompt rules (static prefix / dynamic suffix, deterministic serialization, no volatile tokens in the prefix), coding standards (ruff, mypy strict, `pathlib`, explicit UTF-8, no `print` in library code, structured logging), Windows/PowerShell rules, the phase-gate protocol and the subagent delegation protocol.
2. `.agents/rules/01-tdd-and-verification.md`: red→green→refactor, test markers, gate commands, walkthrough template, "never delete or weaken a test to make it pass".
3. `.agents/rules/02-llm-provider-abstraction.md`: no SDK imports outside `llm.providers`, profile-only model selection, JSON-schema output + validation + fallback, token telemetry is mandatory, prompt template versioning.
4. `.agents/rules/03-supabase-graph-sql.md`: migration naming, idempotent DDL, enum types, bounded recursive CTEs (hop clamp, fan-out cap, cycle guard, row cap), `security invoker`, RLS policies, the timeout policy, the dimension-change procedure, and that every RPC needs an integration test plus an `EXPLAIN` check.
5. `.agents/skills/langgraph-node-builder/SKILL.md`: a step-by-step recipe for adding a node (contract → prompt template → pure async node → state update → routing → unit test with fakes → trace event).
6. `.agents/skills/paper-ingestion-eval/SKILL.md`: ingest a paper, inspect parse artifacts, run the chunk-integrity + KG-grounding + retrieval eval, and interpret the metrics.
7. `.agents/skills/mcp-wrapper-generator/SKILL.md`: wrap a `ResearchStudioService` method as a FastMCP tool / Typer command with zero core changes, stderr logging, an in-memory client test.
8. Scaffolding: `pyproject.toml` (uv, hatchling, extras), `.env.example`, `.gitignore`, `.gitattributes`, `.pre-commit-config.yaml`, `docker-compose.yml` (pgvector PG17 + optional `ollama` profile), `scripts/doctor.py`, poe tasks (`check`, `test`, `test-live`, `db-up`, `db-migrate`, `lint-imports`), `README.md` skeleton.
9. Test harness: `tests/conftest.py` with the fakes, Docker-availability skip logic, an async test config (`pytest-asyncio` auto mode), and an import-linter config with an initially passing empty-package contract.

**Verification:** `poe check` green. A smoke test imports the package and validates `Settings` loading from `.env.example`. A config test checks the profile parsing. `lint-imports` passes. `doctor.py` output goes into the walkthrough.

---

### Phase 1: Database, Math-Aware Ingestion, KG Extraction

**Step 1a (me, sequential): freeze contracts** `core/contracts/{documents,retrieval,kg}.py` + `GraphStore` / `PdfParser` / `KGExtractor` Protocols.

**Step 1b (parallel subagents, disjoint directories):**

| Subagent | Owns | Done when |
|----------|------|-----------|
| **SQL/Store** | `supabase/migrations/*`, `scripts/apply_migrations.py`, `graphrag/store/postgres.py` | Migrations apply cleanly twice (idempotency) on the pgvector container. Each RPC has integration tests on a seeded mini-graph: RRF ordering, hop clamp, cycle safety (A→B→A), fan-out cap, `relation_types` filter, timeout behavior, RLS visibility. |
| **Parser/Chunker** | `ingestion/parsers/*`, `ingestion/chunking/*`, `ingestion/hashing.py`, `ingestion/sources/*` | Fixture PDFs (generated with known equations, tables and an Algorithm block) parse to Markdown. Atomic blocks are never split (Hypothesis property tests). Page numbers are monotonic. The hash is stable. |
| **KG Extractor** | `ingestion/kg/*` | Structured-output extraction runs against the scripted fake + recorded cloud fixture. Evidence-quote grounding drops fabricated edges. Alias resolver tests (Mamba-2/Mamba2/SSD). Budget guard. |

**Step 1c (me): integrate** `ingestion/pipeline.py` (stage machine, advisory lock, `ON CONFLICT`, resumability), then an end-to-end integration test: ingest fixture PDF → re-ingest is a no-op → simulated crash mid-stage → resume completes.

**Eval (paper-ingestion-eval skill):** chunk integrity = 100% of `$$` blocks intact. Extraction grounding precision ≥ 0.95 on the recorded fixture. Optional `live` run on the real S4/Mamba/Mamba-2 PDFs (`scripts/fetch_papers.py`), with metrics reported but not gated.

---

### Phase 2: LLM Gateway, Prompt Builder, Retriever & Pruner

**Parallel subagents:**

| Subagent | Owns | Done when |
|----------|------|-----------|
| **Gateway** | `llm/*` | Profile resolution from `.env`. Contract tests against recorded Ollama, llama.cpp, **vLLM**, OpenAI and Gemini-compat responses using the *same* provider class (proves zero-code vLLM swap). JSON-schema + repair + fallback paths. Retry policy. Context-overflow guard. Embedder fingerprint guard (mismatch → startup error). Prefix-hash snapshot tests. |
| **Retriever/Pruner** | `graphrag/retriever.py`, `pruner.py`, `bundle.py` | Composition over `InMemoryGraphStore` (unit) and the real DB (integration). Dedup/MMR determinism. Extractive pruner keeps citations verbatim. Degraded modes (no embedder → FTS+graph). Telemetry of raw vs pruned tokens. |

**Eval suite (`tests/eval/`, gated):** a ~30-question gold set over the fixture corpus (+ optional live corpus):
- Retrieval **Recall@10 ≥ 0.85**, **MRR ≥ 0.6** (hybrid) and **hybrid ≥ max(vector-only, fts-only)** (ablation asserted).
- Graph contribution: 2-hop questions (e.g. "which equation does Mamba-2's SSD layer reuse from S4?") answered only when graph expansion is on.
- Pruner: **token reduction ≥ 50%** while **gold-citation retention ≥ 0.9**.

These thresholds are initial targets. I'll recalibrate them with you after the first measurement instead of quietly lowering them.

---

### Phase 3: LangGraph Multi-Agent Graph

- `agents/state.py`, `graph.py`, `routing.py`, all nodes, `verification/*`, prompt templates per agent (static prefixes).
- **Unit:** each node with fakes. Routing table for all 4 intents. The router fallback triggers on invalid JSON. `merge_artifacts` replace semantics.
- **Verifier tests:** syntax error → feedback → corrected on retry 1 (scripted). Persistent failure → stops at exactly 2 retries with `passed=False`. Unknown `[C9]` caught. Forbidden `subprocess` caught.
- **E2E mocked:** the full graph for each intent with `ScriptedChatProvider` + `InMemoryGraphStore`, asserting the trace order, profile per node and the final citations.
- **Live smoke (`live`):** one QA and one CODE_GEN run against local Ollama (+ cloud if keys are set). The output passes `ast.parse`, and latency/tokens are recorded in the walkthrough.

---

### Phase 4: FastAPI + Chainlit UI

- `interfaces/api`: `POST /v1/ingest`, `POST /v1/search`, `POST /v1/run`, `POST /v1/run/stream` (SSE of `StudioEvent`), `GET /v1/documents`, `GET /v1/health` (DB, embedding fingerprint, each profile's reachability), `GET /v1/telemetry/summary` (aggregated Postgres analytics over `public.telemetry_events`).
- `interfaces/ui/chainlit_app.py`, mounted on FastAPI (`/ui`): one `cl.Step` per node with a **Local 🖥 / Cloud ☁ badge**, model name, latency, tokens; a retrieval panel with citations (doc, page, section) shown as clickable source elements; a **token-savings card** (raw vs pruned tokens, cached prompt tokens, estimated cloud cost avoided); verifier issues and retries shown as nested steps.
- **Supabase Postgres Telemetry Persistence:** Persist per-node `TraceEvent` metrics (`run_id`, `node`, `profile`, `model`, `provider_kind`, `latency_ms`, `prompt_tokens`, `completion_tokens`, `cached_prompt_tokens`, `raw_tokens`, `pruned_tokens`) into `public.telemetry_events` (table created in migration `000200`) for persistent analytics (local vs. cloud ratio, token savings, p95 latency per node, estimated cost).
- **Optional RAGAS Offline Evaluation (`poe eval-ragas`):** Add an opt-in offline evaluation script (`uv run poe eval-ragas`, separate from the deterministic `poe check` CI gate) computing RAGAS faithfulness, answer relevancy, context precision, and context recall over the gold set using `gemini-2.5-flash-lite` as LLM-as-a-judge.
- **Verification:** FastAPI `TestClient`/`httpx.AsyncClient` E2E with fakes (sync + SSE event order + telemetry persistence). The Chainlit renderer is unit-tested as a pure `StudioEvent → step spec` mapping, plus a manual/browser smoke screenshot in the walkthrough. `lint-imports` proves no framework leaked into core.

---

### Phase 5: Extension Blueprint (Typer CLI + FastMCP)

- `interfaces/cli.py`: `studio ingest ./papers [--reindex-stale]`, `studio search "…"`, `studio ask "…" [--coder cloud]`, `studio compare S4 Mamba-2`, `studio codegen "selective scan block"`, `studio doctor`. Rich rendering of the `StudioEvent` stream.
- `interfaces/mcp_server.py`: FastMCP tools `search_graphrag`, `compare_papers`, `generate_ssm_code` (+ resource `papers://list`). Stdio and streamable HTTP transports, stderr-only logging.
- **Verification:** Typer `CliRunner` tests. FastMCP in-memory `Client` tests per tool. A test that **`git diff` of `src/ssm_studio/{core,agents,graphrag,llm,ingestion}` is empty** relative to the Phase 4 tag (the zero-refactor proof).

---

## 8. Multi-Agent Execution Protocol

1. **Contract freeze first:** I author the `core/contracts` + Protocols for the phase and commit them (`git tag phase-N-contracts`).
2. **Parallel subagents** each get a disjoint directory, the frozen contracts, the relevant `.agents/rules/*` and a "done when" checklist. They may not edit `core/contracts`. If a contract change is needed, they request it from me.
3. **Integration by me:** merge, run the full suite, fix the seams, write the walkthrough.
4. **Commits:** one conventional commit per completed unit (`feat(graphrag): …`), and a tag per green phase (`phase-N-green`). Nothing is pushed to a remote unless you ask.

---

## 9. Key Dependencies (pinned in `uv.lock`)

| Area | Packages |
|------|----------|
| Core | `pydantic>=2`, `pydantic-settings`, `structlog`, `tenacity`, `platformdirs`, `anyio` |
| LLM | `openai` (async client for all OpenAI-compatible backends), `tiktoken`; optional `anthropic` |
| Agents | `langgraph`, `langchain-core` (only what LangGraph needs) |
| DB | `asyncpg`, `pgvector`; optional `supabase` (Storage sync + PostgREST store) |
| Ingestion | extras `docling` / `pymupdf4llm`, `rapidfuzz` (grounding/alias matching) |
| Interfaces | `fastapi`, `uvicorn`, `sse-starlette`, `chainlit`; Phase 5: `typer`, `rich`, `fastmcp` |
| Dev | `pytest`, `pytest-asyncio`, `pytest-cov`, `hypothesis`, `respx`, `ruff`, `mypy`, `import-linter`, `poethepoet`, `pre-commit` |

---

## 10. Open Questions (please answer along with your approval)

1. **Package layout:** OK with `src/ssm_studio/<module>/` (recommended), or do you want literally `src/<module>/`?
2. **Canonical embedding space:** `nomic-embed-text` via Ollama at **768-d** (local, free; recommended), or a cloud embedder (`text-embedding-3-small@768` / `gemini-embedding-001@768`)?
3. **Database target:** (a) a lightweight `pgvector` Docker container for tests + **Supabase Cloud** project for runtime (recommended for RAM), (b) the full Supabase CLI local stack (~2–3 GB RAM, needs the CLI), or (c) cloud only?
4. **Default parser:** Docling with formula enrichment (best LaTeX fidelity, heavy, MIT; recommended for offline indexing), or pymupdf4llm (fast, AGPL, weak math)?
5. **`CLOUD_STRONG` provider:** Gemini, OpenAI or Anthropic? (This affects which prompt-caching path gets first-class support.)
6. **QA intent:** OK to handle `QA` with `TechDocAgent` in `answer` mode instead of adding a fourth specialist?
7. **Hardware:** GPU model / VRAM amount? (This decides between one shared 7B model vs separate 3B router + 7B coder, and the default `num_ctx`.)
8. **Tooling installs:** may I install `uv` (via `winget`) in Phase 0? Is Ollama installed but just not on PATH?
