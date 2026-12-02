# SSM Studio

Hybrid GraphRAG and Multi-Agent Research/Coding Studio for State Space Model (SSM) academic papers (`HiPPO`, `S4`, `S5`, `H3`, `Mamba`, `Mamba-2`). Combines Supabase PostgreSQL (`pgvector` + `tsvector` + recursive Knowledge Graph RPCs), math- and code-aware PDF ingestion, an OpenAI-compatible hybrid local/cloud LLM gateway, and a verified LangGraph workflow behind a single `ResearchStudioService` facade.

| Phase | Scope | Status |
|---|---|---|
| Phase 0 | Governance (`GEMINI.md`, rules, skills), scaffolding, test harness | Complete |
| Phase 1 | Supabase SQL migrations, math-aware ingestion, offline KG extraction | Complete |
| Phase 2 | OpenAI-compatible Hybrid LLM Gateway, KV-cache PromptBuilder, Retriever & Pruner | Complete |
| Phase 3 | LangGraph Multi-Agent workflow & deterministic/LLM Verifier loop | Complete |
| Phase 4 | FastAPI SSE + Chainlit UI (agent trace, local/cloud routing, token savings) | Complete |
| Phase 5 | Thin Typer CLI (`studio`) & FastMCP server wrappers | Complete |

---

## Architecture at a Glance

```mermaid
flowchart LR
    subgraph Interfaces["interfaces (thin adapters)"]
        API["FastAPI (P4)"]
        UI["Chainlit (P4)"]
        CLI["Typer CLI (P5)"]
        MCP["FastMCP (P5)"]
    end
    subgraph Core["core"]
        SVC["ResearchStudioService"]
        CON["contracts (Pydantic v2)"]
    end
    subgraph Agents["agents (LangGraph)"]
        G["StateGraph + Verifier"]
    end
    subgraph GraphRAG["graphrag"]
        RET["HybridGraphRetriever + Pruner"]
        STORE["GraphStore Protocol"]
    end
    subgraph Ingestion["ingestion"]
        ING["Docling / pymupdf4llm + KG Extractor"]
    end
    subgraph LLM["llm"]
        GW["ModelGateway + PromptBuilder"]
    end
    DB[("Supabase Postgres<br/>pgvector + tsvector + KG")]
    LOC["Ollama / llama.cpp / vLLM"]
    CLD["Gemini / OpenAI / Anthropic"]

    API --> SVC
    UI --> SVC
    CLI --> SVC
    MCP --> SVC
    SVC --> G
    SVC --> ING
    G --> RET
    G --> GW
    RET --> STORE --> DB
    ING --> STORE
    ING --> GW
    GW --> LOC
    GW --> CLD
```

Imports flow **strictly downward** (`interfaces -> core.container -> core.service -> agents | ingestion -> graphrag -> llm -> core.config | core.logs -> core.contracts -> core.errors`) and are enforced by `import-linter` and AST tests. See [GEMINI.md](GEMINI.md) for all invariants.

---

## Repository Layout

```text
proje1/
├── GEMINI.md                     # Global architecture and engineering invariants
├── pyproject.toml                # uv dependencies, ruff, mypy --strict, import-linter, poe tasks
├── .env.example                  # Profile and database configuration template
├── docker-compose.yml            # Local pgvector/pgvector:pg17 test DB (+ optional ollama)
├── papers/                       # Drop SSM PDF papers here (gitignored)
├── supabase/migrations/          # Ordered, idempotent SQL migrations (Phase 1)
├── scripts/doctor.py             # Stdlib-only environment pre-flight check
├── src/ssm_studio/
│   ├── core/                     # contracts/, config.py, errors.py, logs.py, service.py, container.py
│   ├── llm/                      # ModelGateway, providers/, embeddings, PromptBuilder
│   ├── ingestion/                # sources/, parsers/, chunking/, kg/, pipeline.py
│   ├── graphrag/                 # store/, retriever.py, pruner.py, bundle.py
│   ├── agents/                   # state.py, graph.py, routing.py, nodes/, verification/
│   └── interfaces/               # api/, ui/, cli.py, mcp_server.py
├── tests/                        # unit/, contract/, integration/, e2e/, eval/, fakes/
├── docs/walkthroughs/            # Per-phase verification evidence (phase-0.md .. phase-5.md)
└── .agents/                      # Scoped rules and reusable agent skills
```

---

## Prerequisites (Windows)

- **Python 3.12+**
- **uv**: `winget install --id astral-sh.uv -e`
- **Docker Desktop** (for local `pgvector` integration tests)
- **Ollama**: `winget install --id Ollama.Ollama -e` (if already installed under `%LOCALAPPDATA%\Programs\Ollama`, add that folder to your User `PATH` so `ollama` works in new terminals)
- **Optional Supabase CLI**: `scoop install supabase` or `npx supabase`

---

## Quickstart (PowerShell)

PowerShell 5.1 does not support `&&`; run each command on its own line or join with `;`.

```powershell
# Recommended on OneDrive: store the virtualenv outside OneDrive
$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\ssm-studio\.venv"
# Optional: persist across future sessions
# [Environment]::SetEnvironmentVariable("UV_PROJECT_ENVIRONMENT", "$env:LOCALAPPDATA\ssm-studio\.venv", "User")

uv sync
Copy-Item .env.example .env
uv run poe doctor
uv run poe check
uv run poe db-up
```

`pyproject.toml` sets `link-mode = "copy"` under `[tool.uv]` to avoid hardlink failures across OneDrive and separate volumes.

---

## Configuration

Settings load from `.env` using `__` as the nested delimiter (`LLM__<PROFILE>__<KEY>`).

- `LLM__LOCAL_FAST__*`: low-latency local router and extractive pruner
- `LLM__LOCAL_CODER__*`: local PyTorch code drafting
- `LLM__CLOUD_STRONG__*`: Gemini smallest model (`gemini-2.5-flash-lite`) via `https://generativelanguage.googleapis.com/v1beta/openai/` by default
- `EMBEDDING__*`: single canonical 768-d space (`nomic-embed-text` via Ollama with `search_query: ` / `search_document: ` prefixes)
- `AGENTS__*`: default coder/synthesis profiles and verifier retry cap (`MAX_VERIFY_RETRIES=2`)
- `INGESTION__*`: `docling` parser with `DO_FORMULA_ENRICHMENT=true`, `DEVICE=cpu`, reading PDFs from `./papers/`
- `KG__*`: offline KG extraction budget guards (`MAX_USD_PER_PAPER=0.50`, `ENTITY_MERGE_THRESHOLD=0.92`)
- `DATABASE__URL`: defaults to `postgresql://postgres:postgres@localhost:54329/ssm_studio` for the Docker test container; override for Supabase Cloud

### Switching to vLLM (Zero Code Changes)

Because every profile uses the OpenAI-compatible client, moving `LOCAL_CODER` from Ollama to a remote vLLM server requires changing only two lines in `.env`:

```dotenv
LLM__LOCAL_CODER__BASE_URL=http://gpu-box:8000/v1
LLM__LOCAL_CODER__MODEL=Qwen/Qwen2.5-Coder-7B-Instruct-AWQ
```

---

## Local Models & 6 GB VRAM Setup (AMD RX 5600M / RX 5600MX)

The default `.env.example` profiles are sized to fit cleanly within **6 GB VRAM** alongside an 8k quantized KV cache:

- `LOCAL_FAST`: `qwen2.5:1.5b-instruct-q4_K_M` (~1.1 GB weights)
- `LOCAL_CODER`: `qwen2.5-coder:3b-instruct-q4_K_M` (~2.0 GB weights)
- `EMBEDDING`: `nomic-embed-text` (~0.3 GB weights)

If you prefer higher coding quality from a single 7B model (`qwen2.5-coder:7b-instruct-q4_K_M`, ~4.7 GB), point both `LOCAL_FAST` and `LOCAL_CODER` at that same model with `OLLAMA_MAX_LOADED_MODELS=1` and `OLLAMA_KEEP_ALIVE=30m` to prevent model-swap thrashing. For AMD RDNA1 GPUs on Windows, check whether enabling `OLLAMA_VULKAN=1` improves GPU offload on your Ollama version; keep `INGESTION__DEVICE=cpu` so Docling does not compete for VRAM.

```powershell
ollama pull qwen2.5:1.5b-instruct-q4_K_M
ollama pull qwen2.5-coder:3b-instruct-q4_K_M
ollama pull nomic-embed-text
```

> [!IMPORTANT]
> **Ollama context-window caveat:** Ollama's default `num_ctx` is smaller than 8k and **cannot** be overridden via the OpenAI-compatible `/v1` API. Create `-8k` Modelfile variants with `PARAMETER num_ctx 8192` (`ollama create qwen2.5-coder:3b-instruct-q4_K_M-8k -f Modelfile.coder`) or set `OLLAMA_CONTEXT_LENGTH=8192`. `scripts/ollama_setup.ps1` will automate this in Phase 2.

---

## KV-Cache Optimization

All agent prompts are assembled by `PromptBuilder` with a strictly byte-identical static prefix above a cache boundary:

```text
+--- STATIC PREFIX (byte-identical across requests -> KV/prompt cache hit) ---+
| 1. System role & versioned persona template (no dates, UUIDs, request IDs)  |
| 2. Global invariants ([C#] citation format, refusal policy)                 |
| 3. Sorted output JSON schema (sort_keys=True)                               |
| 4. Static few-shot examples                                                 |
+------------------------------- CACHE BOUNDARY ------------------------------+
| 5. Deterministic retrieved context [C1]..[Cn] + sorted graph facts          |
| 6. Verifier feedback (retries only) + User query (always last)              |
+-----------------------------------------------------------------------------+
```

### Backend KV-Cache Settings

- **Ollama (Windows user env vars, then restart Ollama):**
  ```powershell
  [Environment]::SetEnvironmentVariable("OLLAMA_FLASH_ATTENTION", "1", "User")
  [Environment]::SetEnvironmentVariable("OLLAMA_KV_CACHE_TYPE", "q8_0", "User")
  [Environment]::SetEnvironmentVariable("OLLAMA_NUM_PARALLEL", "1", "User")
  ```
  Flash Attention is required for quantized KV caches. Keeping `OLLAMA_NUM_PARALLEL=1` avoids multiplying KV memory per parallel slot on 6 GB VRAM.
- **llama.cpp server** (`http://localhost:8080/v1`, verify exact flags with `llama-server --help`):
  `llama-server -m model.gguf -c 8192 -fa --cache-type-k q8_0 --cache-type-v q8_0 --cache-reuse 256 --parallel 1 --port 8080`
  Pass `cache_prompt: true` on requests to reuse matching prefixes.
- **vLLM:**
  `vllm serve <model> --enable-prefix-caching --max-model-len 8192 --gpu-memory-utilization 0.9 --kv-cache-dtype fp8`
  (Prefix caching is enabled by default in vLLM's V1 engine; see vLLM docs for hardware support of `--kv-cache-dtype fp8`.)
- **Cloud providers:** OpenAI performs automatic prompt caching for long stable prefixes (>= 1024 tokens); Gemini supports implicit caching on repeated prefixes; Anthropic explicit `cache_control` breakpoints are supported via the optional native adapter (see provider documentation for exact model minimums).

| KV Cache Type | Relative Memory vs FP16 | Quality Trade-off |
|---|---|---|
| `f16` | 1.0x | Reference baseline |
| `q8_0` | ~0.5x | Recommended default; minimal quality impact |
| `q4_0` | ~0.25x | Highest memory savings; slight quality degradation |

---

## Windows Notes

- **OneDrive & Spaces:** Always quote paths (`"...\Antigr project\proje1"`). Prefer `UV_PROJECT_ENVIRONMENT` outside OneDrive so `.venv` syncing does not lock files.
- **PowerShell 5.1:** All workflows are `poe` tasks (`uv run poe <task>`) instead of bash scripts or Makefiles.
- **UTF-8 & Math Symbols:** `PYTHONUTF8=1` is set in `.env.example` and `[tool.poe.env]`. All text I/O specifies `encoding="utf-8"`.
- **Async Postgres Driver:** Uses `asyncpg` because `psycopg` async does not support Windows' default `ProactorEventLoop`.
- **Line Endings:** Enforced via `.gitattributes` (LF everywhere except CRLF for `.ps1`/`.bat`/`.cmd`).
- **Docker:** Containers reach host Ollama at `http://host.docker.internal:11434`. If Docker prints an access-denied warning for `~/.docker/config.json`, verify file permissions on `%USERPROFILE%\.docker\config.json` (run `icacls "$env:USERPROFILE\.docker\config.json"`).

---

## Development Workflow

Work follows **Red -> Green -> Refactor** and strict phase gates (`uv run poe check` + walkthrough evidence under `docs/walkthroughs/`).

| Marker | Location | Requires | Default `poe test` |
|---|---|---|---|
| `unit` | `tests/unit/` | Fakes only | Yes |
| `contract` | `tests/contract/` | Recorded `respx` HTTP fixtures | Yes |
| `integration` | `tests/integration/` | Docker `pgvector` (`uv run poe db-up`) | Yes (auto-skips if unreachable) |
| `e2e` | `tests/e2e/` | Fakes wired through graph/API | Yes |
| `eval` | `tests/eval/` | Corpus fixtures + threshold assertions | Yes |
| `live` | `@pytest.mark.live` | Running Ollama and/or cloud keys | No (`uv run poe test-live`) |

```powershell
uv run poe check      # ruff lint + format check + mypy --strict + import-linter + pytest
uv run poe cov        # pytest with branch coverage
uv run poe report     # write reports/junit.xml and reports/htmlcov/index.html
uv run poe serve      # start FastAPI + mounted Chainlit UI (/ui) on 127.0.0.1:8000
uv run poe mcp        # run FastMCP stdio server (or studio-mcp / studio --help)
uv run poe eval-ragas --dry-run  # offline check over evals/datasets/retrieval_gold.jsonl
uv run poe db-down    # stop test pgvector container
```

---

## CLI & FastMCP Usage (Phase 5)

Console scripts installed in the environment (`[project.scripts]`):

- **CLI (`studio`):** `studio ingest`, `studio search "..."`, `studio ask "..." --coder cloud`, `studio compare S4 Mamba-2`, `studio codegen "..." --coder local`, `studio doctor`.
- **FastMCP (`studio-mcp`):** Exposes tools `search_graphrag`, `compare_papers`, `generate_ssm_code`, and resource `papers://list` over `stdio` (default, stderr-only logs) or `streamable-http` (`studio-mcp --transport streamable-http --port 8001`).

---

## Walkthrough & Test Reports

Per-phase verification reports live under `docs/walkthroughs/phase-0.md` through `docs/walkthroughs/phase-5.md` (indexed in `docs/vault/00-Index.md`). Running `uv run poe report` writes JUnit XML (`reports/junit.xml`) and HTML coverage (`reports/htmlcov/index.html`).

---

## License

TBD. Note that the default `docling` parser extra is MIT-licensed, while the optional fast fallback extra `pymupdf4llm` is licensed under AGPL-3.0.
