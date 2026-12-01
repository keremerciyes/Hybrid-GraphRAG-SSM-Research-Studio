# Phase 0 — Governance, Scaffolding & Test Harness: Verification Walkthrough

## Scope delivered

### Governance & Agent Customizations
- [GEMINI.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/GEMINI.md) — Global architecture invariants, dependency confinement, contract-first Pydantic v2 rules, KV-cache prompt structure, coding standards, Windows/PowerShell rules, and phase-gate protocol.
- [.agents/rules/01-tdd-and-verification.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.agents/rules/01-tdd-and-verification.md) — Red-green-refactor rules, test marker taxonomy, phase gate rules, and walkthrough template.
- [.agents/rules/02-llm-provider-abstraction.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.agents/rules/02-llm-provider-abstraction.md) — Profile-only model selection, SDK confinement, structured output fallback, token budgeting, and canonical embedding fingerprint guard.
- [.agents/rules/03-supabase-graph-sql.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.agents/rules/03-supabase-graph-sql.md) — Idempotent SQL migration rules, bounded recursive CTE traversal bounds, PostgREST timeout discipline, and `asyncpg` pooler/Windows rules.
- [.agents/skills/langgraph-node-builder/SKILL.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.agents/skills/langgraph-node-builder/SKILL.md), [.agents/skills/paper-ingestion-eval/SKILL.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.agents/skills/paper-ingestion-eval/SKILL.md), [.agents/skills/mcp-wrapper-generator/SKILL.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.agents/skills/mcp-wrapper-generator/SKILL.md) — Reusable workflow runbooks.

### Project Scaffolding & Tooling
- [pyproject.toml](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/pyproject.toml), [uv.lock](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/uv.lock), [.env.example](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.env.example), [.gitignore](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.gitignore), [.gitattributes](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.gitattributes), [.pre-commit-config.yaml](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.pre-commit-config.yaml), [docker-compose.yml](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/docker-compose.yml), [README.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/README.md)
- [scripts/doctor.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/scripts/doctor.py) — Stdlib-only environment pre-flight script (`--json`, `--strict`, off-PATH Windows binary detection).
- Directory placeholders: [papers/.gitkeep](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/papers/.gitkeep), [supabase/migrations/.gitkeep](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/supabase/migrations/.gitkeep), [evals/datasets/.gitkeep](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/evals/datasets/.gitkeep), [docs/walkthroughs/.gitkeep](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/docs/walkthroughs/.gitkeep).

### Core Package (`src/ssm_studio/`)
- [errors.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/errors.py) — `StudioError` hierarchy.
- [contracts/common.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/common.py) & [contracts/__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/__init__.py) — `StrictContract`, `ModelProfileName`, `ProviderKind`, `EmbeddingFingerprint`, `HealthStatus`, `ComponentHealth`, `HealthReport`.
- [config.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/config.py) — Typed `Settings` with `__` nested delimiter, `SecretStr`, token-budget validation, and `platformdirs` cache dir.
- [logs.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/logs.py) — `structlog` configured strictly to `sys.stderr`.
- [service.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/service.py) & [container.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/container.py) — `ResearchStudioService.health()` facade and `build_service()` DI helper.
- Package stubs for `llm`, `llm.providers`, `ingestion`, `ingestion.sources`, `graphrag`, `graphrag.store`, `agents`, `interfaces`.

### Test Harness, Fakes & Initial Tests
- [tests/conftest.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/conftest.py) — Auto directory markers (`unit`, `contract`, `integration`, `e2e`, `eval`), `clean_env`, `test_settings`, and `require_postgres` skip probe.
- Fakes: [tests/fakes/embedder.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/fakes/embedder.py) (`HashEmbedder`), [tests/fakes/llm.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/fakes/llm.py) (`ScriptedChatProvider`), [tests/fakes/store.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/fakes/store.py) (`InMemoryGraphStore`).
- Tests: [test_architecture.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_architecture.py), [test_config.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_config.py), [test_doctor.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_doctor.py), [test_fakes.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_fakes.py), [test_logs.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_logs.py), [test_service_smoke.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_service_smoke.py), [test_db_connectivity.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_db_connectivity.py).

## Commands executed

1. `winget install --id astral-sh.uv -e --accept-source-agreements --accept-package-agreements` (unsandboxed) — installed `uv 0.13.9`.
2. `& "C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe" sync` (unsandboxed) — resolved 320 packages, installed 51 packages into `.venv`, generated `uv.lock`.
3. `.\.venv\Scripts\ruff.exe format src tests scripts` (sandboxed) — formatted 2 files, 31 unchanged.
4. `.\.venv\Scripts\python.exe -m poethepoet doctor` (sandboxed) — pre-flight check passed (`[ok]` for python 3.12, git, docker, `PYTHONUTF8=1`; `[warn]` for off-PATH `uv`/`ollama`, stopped services/containers, missing optional `supabase` CLI, and OneDrive/space path hygiene).
5. `.\.venv\Scripts\python.exe -m poethepoet check` (sandboxed) — ran `ruff check`, `ruff format --check`, `python -m mypy`, `import-linter`, and `python -m pytest`.
6. `.\.venv\Scripts\python.exe -m poethepoet cov` (sandboxed) — collected statement + branch coverage.

## Results

| Check / Marker | Result | Notes |
|---|---|---|
| `ruff check src tests scripts` | Passed | 0 lint errors across 33 files |
| `ruff format --check src tests scripts` | Passed | 33 files formatted |
| `mypy` (`--strict`) | Passed | `Success: no issues found in 33 source files` |
| `import-linter` | Passed | `Layered architecture KEPT` (17 files, 8 dependencies, 1 kept, 0 broken) |
| `unit` (`pytest`) | **24 passed** | Architecture AST + negative tests, config/secret/env swap, doctor, fakes, stderr logging, service health |
| `integration` (`pytest`) | **1 skipped** | `test_db_connectivity.py` auto-skipped (DB unreachable at `127.0.0.1:54329`) |
| Coverage (`src/ssm_studio`) | **99 %** | 206 stmts, 3 missed, 2 branches, 0 missed |

## Eval metrics

Not applicable in Phase 0 (no parser, KG extraction, or retriever logic yet; evaluation suites are introduced in Phases 1 and 2).

## Skipped / degraded

| Test / Check | Reason | Follow-up |
|---|---|---|
| `tests/integration/test_db_connectivity.py` | Test `pgvector` container not yet started on `127.0.0.1:54329` (`docker_daemon` pipe also blocked inside sandbox) | Start Docker Desktop and run `uv run poe db-up` before Phase 1 integration tests |
| `doctor` `tool:uv` & `tool:ollama` `[warn]` | Found on disk (`WinGet\Links\uv.exe`, `Programs\Ollama\ollama.exe`) but not on current shell `PATH` | Restart shell for `uv`; add `%LOCALAPPDATA%\Programs\Ollama` to User `PATH` and pull models before Phase 2 |
| `doctor` `gpu` `[warn]` | No `nvidia-smi` (user has AMD RX 5600M/5600MX 6 GB VRAM) and CIM access blocked inside sandbox | Configure `OLLAMA_VULKAN=1` on host as needed and keep `INGESTION__DEVICE=cpu` |

## Deviations from plan

- **6 GB VRAM & Gemini defaults:** Updated `.env.example` and `Settings` defaults per user confirmation (`LOCAL_FAST=qwen2.5:1.5b-instruct-q4_K_M-8k`, `LOCAL_CODER=qwen2.5-coder:3b-instruct-q4_K_M-8k`, `CLOUD_STRONG=gemini-2.5-flash-lite` via Gemini OpenAI-compatible endpoint).
- **Windows sandbox trampoline workaround:** Running `.venv\Scripts\poe.exe` or `.venv\Scripts\pytest.exe` inside the sandbox failed with `error: uv trampoline failed to canonicalize script path`. Switched `[tool.poe.tasks]` for Python tools (`mypy`, `importlinter.cli`, `pytest`) to `python -m ...` / `python -c ...` and ran poe via `.\.venv\Scripts\python.exe -m poethepoet ...`, which works identically both inside the sandbox and via `uv run poe ...` in normal PowerShell.
- **`pytest-asyncio` fixture loop scope:** Set `asyncio_default_fixture_loop_scope = "function"` in `pyproject.toml` to eliminate the `pytest-asyncio` deprecation warning.
- **`doctor.py` `uv` fallback check:** Added `_default_uv_fallbacks()` alongside Ollama fallback detection so `doctor.py` identifies a freshly winget-installed `uv.exe` even before `PATH` refreshes.

## Open issues / risks

- Repository and `.venv` currently reside inside OneDrive (`C:\Users\cemer\OneDrive\Desktop\Antigr project\proje1`); setting `UV_PROJECT_ENVIRONMENT` outside OneDrive is documented in `README.md` if file-locking occurs during heavy syncing.
- Docker daemon pipe access failed inside the sandbox and `open C:\Users\cemer\.docker\config.json: Access is denied` appeared on host Docker CLI invocation; verify Docker Desktop is running and check ACLs on `~/.docker/config.json` before starting `pgvector` in Phase 1.
