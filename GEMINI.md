# SSM Studio — Global Engineering Invariants

> Hybrid GraphRAG & Multi-Agent Research/Coding Studio for State Space Model papers
> (HiPPO, S4, S5, H3, Mamba, Mamba-2). These rules apply to **every** change in this
> repository, by humans and agents alike. Scoped rules live in `.agents/rules/`, reusable
> procedures in `.agents/skills/`.

---

## 1. Repository Map

| Path | Responsibility |
|------|----------------|
| `src/ssm_studio/core/contracts/` | Frozen Pydantic v2 interface layer. The *only* shared vocabulary between modules. |
| `src/ssm_studio/core/config.py` | `pydantic-settings` configuration (`.env` → typed `Settings`). |
| `src/ssm_studio/core/errors.py` | Typed error hierarchy (`StudioError` root). |
| `src/ssm_studio/core/service.py` | `ResearchStudioService` facade — the single entrypoint for all interfaces. |
| `src/ssm_studio/core/container.py` | Dependency wiring (gateway, stores, graph). |
| `src/ssm_studio/llm/` | OpenAI-compatible model gateway, providers, embeddings, prompt builder, token telemetry. |
| `src/ssm_studio/ingestion/` | PDF sources, math-aware parsing, chunking, offline KG extraction, idempotent pipeline. |
| `src/ssm_studio/graphrag/` | `GraphStore` implementations, hybrid + graph retriever, context pruner, citation bundles. |
| `src/ssm_studio/agents/` | LangGraph `AgentState`, nodes, routing, verifier. |
| `src/ssm_studio/interfaces/` | FastAPI, Chainlit, Typer CLI, FastMCP — **thin adapters only**. |
| `supabase/migrations/` | Ordered, idempotent SQL migrations (pgvector + KG + RPCs). |
| `tests/` | `unit/`, `contract/`, `integration/`, `e2e/`, `eval/` + shared `fakes/` and `support/`. |
| `docs/walkthroughs/` | Per-phase verification evidence (`phase-N.md`). |
| `docs/vault/` | Obsidian-compatible declarative memory vault (ADRs, papers, bugs, walkthroughs; start at `docs/vault/00-Index.md`). |
| `graphify-out/` | Automated AST structural code graph (`GRAPH_REPORT.md`, `graph.json`; query via `graphify query` / `graphify path`). |

> **Token-Efficient Navigation:** Follow `.agents/rules/04-token-efficient-navigation.md` — read `graphify-out/GRAPH_REPORT.md` and `docs/vault/00-Index.md` before scanning directories or grepping broadly.

---

## 2. Architecture Invariants (non-negotiable)

### 2.1 Layering

```
interfaces  →  core.service / core.container  →  agents | ingestion  →  graphrag  →  llm
                                                                  ↘          ↘       ↘
                                       core.config / core.logs  →  core.contracts  →  core.errors
```

- Imports flow **downward only**. `agents` and `ingestion` are independent siblings.
- Enforced by `import-linter` (`poe imports`) **and** AST boundary tests
  (`tests/unit/test_architecture.py`). A boundary violation is a failing build, never a warning.

### 2.2 Confined dependencies

| Third-party package | May only be imported from |
|---------------------|---------------------------|
| `fastapi`, `starlette`, `uvicorn`, `sse_starlette`, `chainlit`, `typer`, `fastmcp` | `ssm_studio.interfaces` |
| `openai`, `anthropic` | `ssm_studio.llm.providers` |
| `langgraph`, `langchain_core` | `ssm_studio.agents` |
| `asyncpg`, `psycopg`, `supabase`, `pgvector` | `ssm_studio.graphrag.store`, `ssm_studio.ingestion.sources.supabase_storage` |

`core.contracts` may import only stdlib, `pydantic`, and `ssm_studio.core.errors`.

### 2.3 Facade & events

- Every interface (API, UI, CLI, MCP) calls **only** `ResearchStudioService`.
- Streaming is expressed as a UI-agnostic `StudioEvent` discriminated union. Interfaces are
  renderers of that stream; they never reach into LangGraph, the gateway, or the database.
- Adding a new interface must require **zero** changes in `core`, `agents`, `graphrag`,
  `llm`, or `ingestion`.

### 2.4 No silent degradation

Every fallback (router regex fallback, FTS-only retrieval, deterministic pruner, skipped
smoke test) **must** be recorded in the state trace / `degraded` list and surfaced to the
user. Silent truncation, silent model substitution, and swallowed exceptions are bugs.

---

## 3. Contract-First Typing (Pydantic v2)

1. Cross-module data is a Pydantic v2 model defined in `core/contracts/`. No raw `dict`
   payloads across module boundaries.
2. Contracts default to `ConfigDict(frozen=True, extra="forbid")`. Mutability needs a reason.
3. Use `StrEnum` for closed vocabularies (intents, entity types, relation types, profiles).
4. Behavioural seams are `typing.Protocol`s (`ChatProvider`, `Embedder`, `GraphStore`,
   `PdfParser`, `KGExtractor`) so every dependency has an in-memory fake in `tests/fakes/`.
5. Contract changes during a phase are made **only by the coordinator** and announced to
   all subagents before they continue.
6. `mypy --strict` passes on `src/`, `tests/`, and `scripts/`. No bare `Any` in public
   signatures; `# type: ignore` needs an error code and a justification comment.

---

## 4. LLM Usage Rules (summary — details in `.agents/rules/02-llm-provider-abstraction.md`)

- Code selects models by **profile name** (`LOCAL_FAST`, `LOCAL_CODER`, `CLOUD_STRONG`),
  never by provider or model string.
- Switching a profile from Ollama / llama.cpp to vLLM or a cloud endpoint is an `.env`
  change only. If a change requires code edits to swap backends, the abstraction is broken.
- Structured outputs: JSON-schema constrained decoding → Pydantic validation → one repair
  retry → deterministic fallback. Small Q4 models are assumed to be unreliable.
- Every call records `TokenUsage`, latency, profile, model, and `ProviderKind` in the trace.
- The embedding space is a **single fingerprint** (`provider, model, dimensions`). Never
  mix embeddings from different models, even when dimensions match.

---

## 5. KV-Cache-Friendly Prompt Structure (mandatory for every agent prompt)

All prompts are built by `ssm_studio.llm.prompts.PromptBuilder`. Hand-assembled message
lists are not allowed in agent code.

```
┌──────── STATIC PREFIX (byte-identical across requests) ────────┐
│ 1. System role / persona           (versioned template)        │
│ 2. Global invariants (citation format [C#], refusal policy)    │
│ 3. Output JSON schema              (json.dumps sort_keys=True) │
│ 4. Few-shot examples               (fixed order)               │
├────────────────────── CACHE BOUNDARY ──────────────────────────┤
│ 5. Retrieved context [C1]..[Cn]    (sorted: doc, page, index)  │
│ 6. Graph facts                     (sorted)                    │
│ 7. Verifier feedback               (retries only)              │
│ 8. User query                      (always last)               │
└────────────────────────────────────────────────────────────────┘
```

Rules:
1. **Nothing volatile in the prefix**: no timestamps, request IDs, UUIDs, user names,
   random few-shot sampling, or environment-dependent text.
2. **Deterministic serialization**: `sort_keys=True`, stable list ordering, normalized
   whitespace, `\n` line endings.
3. Prompt templates are versioned files (`prompts/templates/<agent>.v<N>.md`); the version
   participates in cache keys and in `documents.pipeline_version` for extraction prompts.
4. Each agent has a snapshot test asserting `prefix_sha256` is identical across different
   queries. A changed prefix hash requires a deliberate template version bump.
5. Never exceed a profile's `context_window`: count tokens before sending and raise
   `ContextOverflowError` rather than relying on server-side truncation.

---

## 6. Data & SQL Invariants (summary — details in `.agents/rules/03-supabase-graph-sql.md`)

- Supabase Postgres is the single store for vectors, full-text, and the knowledge graph.
- Migrations are append-only, timestamp-ordered, idempotent, and run unchanged on both
  Supabase and the plain `pgvector/pgvector` test container.
- Graph traversal RPCs are always **bounded**: hop clamp `[1, 2]`, per-node fan-out cap,
  cycle guard, global row cap.
- Ingestion is idempotent by `sha256(file bytes)` plus `pipeline_version`.

---

## 7. Coding Standards

- **Python 3.12**, `src/` layout, absolute imports only (relative imports are banned).
- **Async-first I/O** (`async def` for network/DB/LLM). CPU-heavy parsing runs in worker
  threads/processes, never blocking the event loop.
- `pathlib.Path` everywhere; explicit `encoding="utf-8"` on every text I/O call.
- No `print` in library code. Use `ssm_studio.core.logs.get_logger`; logs go to **stderr**
  (stdout is reserved for CLI output and the MCP stdio transport).
- Raise subclasses of `StudioError`; never `raise Exception`. Catch narrowly.
- Public functions/classes get concise docstrings stating behaviour and failure modes.
- Formatting and linting: `ruff format` + `ruff check` (config in `pyproject.toml`).
- Secrets are `SecretStr`, never logged, never committed. `.env` is git-ignored.
- Keep functions small and pure where possible; inject dependencies (no module-level
  singletons except `get_settings()` cache).

---

## 8. Windows / PowerShell Compatibility

- The repo may live under OneDrive and in a path with spaces: **always quote paths**, keep
  caches in `platformdirs` user cache dirs, and prefer a venv outside OneDrive
  (`UV_PROJECT_ENVIRONMENT`).
- Windows PowerShell 5.1 has no `&&`/`||`: all developer workflows are `poe` tasks
  (`uv run poe <task>`), never Makefiles or bash scripts.
- Set `PYTHONUTF8=1`. LaTeX/Unicode (σ, Δ, ∈) must round-trip without mojibake.
- Use `asyncpg` (works with the Proactor event loop); do not add `psycopg` async paths.
- Line endings are LF (enforced by `.gitattributes`), except `*.ps1` (CRLF).

---

## 9. Testing & Phase Gates (summary — details in `.agents/rules/01-tdd-and-verification.md`)

- Test-first: write or update the failing test, then the code.
- Gate command for every phase and every non-trivial change: **`uv run poe check`**
  (ruff, format check, mypy strict, import-linter, pytest excluding `live`).
- A phase is complete only when the gate is green **and** `docs/walkthroughs/phase-N.md`
  records commands, results, metrics, and skipped tests with reasons.
- Never weaken, skip, or delete a test to make a build pass. Never move to the next phase
  without explicit user approval.

---

## 10. Multi-Agent Delegation Protocol

1. Coordinator freezes the phase contracts in `core/contracts/` first.
2. Subagents receive: the frozen contracts, the relevant `.agents/rules/*`, a disjoint
   directory they own, and an explicit "done when" checklist.
3. Subagents must not edit `core/contracts/`, `pyproject.toml`, or another subagent's
   directory; they request changes from the coordinator.
4. Coordinator integrates, runs the full gate, and writes the walkthrough.
5. Commits: conventional commits (`feat(graphrag): …`); tag `phase-N-green` after a gate.
   No pushes to remotes unless the user asks.

---

## 11. Definition of Done (any change)

- [ ] Tests added/updated first and passing; no existing test broken or weakened.
- [ ] `uv run poe check` green.
- [ ] Boundaries respected (import-linter + architecture tests).
- [ ] Degradations visible in trace; no silent fallbacks.
- [ ] Prompt prefix hashes unchanged, or template version bumped deliberately.
- [ ] Docs/walkthrough updated when behaviour or interfaces change.
- [ ] `docs/implementation_plan.md` updated in the same change whenever architecture, phase scope, or decisions change (single source of truth across chats).

---

## 12. Command Cheat Sheet

```powershell
uv sync                      # install deps (dev group included)
uv run poe doctor            # environment pre-flight
uv run poe check             # full gate
uv run poe test              # pytest (no live tests)
uv run poe test-live         # live tests (Ollama / cloud keys required)
uv run poe db-up             # start pgvector test database (Docker)
graphify query "<topic>"     # blast-radius / subgraph lookup before opening files
graphify path "<A>" "<B>"    # shortest dependency/call path in AST graph
graphify update .            # refresh AST graph after code changes (zero LLM tokens)
```
