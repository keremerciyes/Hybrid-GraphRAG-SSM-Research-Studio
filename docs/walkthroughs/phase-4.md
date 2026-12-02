# Phase 4 — FastAPI SSE, Chainlit UI & Telemetry Observability: Verification Walkthrough

## Scope delivered

### Telemetry Persistence Contracts, Store & Facade Wiring
- [telemetry.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/telemetry.py) & [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/__init__.py) — Frozen Pydantic v2 contracts `TelemetryEventRecord`, `NodeTelemetryStats`, and `TelemetrySummary`.
- [protocols.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/protocols.py), [postgres.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/graphrag/store/postgres.py), & [store.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/fakes/store.py) — Extended `GraphStore` (`ping`, `list_documents`, `record_telemetry_events`, `get_telemetry_summary` with SQL `percentile_cont(0.95)`) and kept `InMemoryGraphStore` in parity.
- [retriever.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/graphrag/retriever.py), [graph.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/graph.py), [service.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/service.py), & [container.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/container.py) — Added `ServiceDeps`, `ResearchStudioService.from_deps()`, `startup()`, `shutdown()`, `list_documents()`, `telemetry_summary()`, `_persist_response_telemetry()`, `health()` DB ping (when connected), and full `build_service()` composition.

### Thin FastAPI SSE Interface (`src/ssm_studio/interfaces/api/`)
- [app.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/interfaces/api/app.py), [routes.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/interfaces/api/routes.py), [sse.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/interfaces/api/sse.py), & [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/interfaces/api/__init__.py) — Endpoints `/v1/ingest`, `/v1/search`, `/v1/run`, `/v1/run/stream`, `/v1/documents`, `/v1/health`, and `/v1/telemetry/summary`; `StudioError` status mapping; lifespan startup/shutdown; optional Chainlit mount at `/ui`; `get_app()` uvicorn factory.

### Thin Chainlit UI & Pure Renderer (`src/ssm_studio/interfaces/ui/`)
- [renderer.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/interfaces/ui/renderer.py), [chainlit_app.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/interfaces/ui/chainlit_app.py), & [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/interfaces/ui/__init__.py) — Framework-free `StepSpec` / `SourceElementSpec` mappers (`Local 🖥`, `Cloud ☁`, `System ⚙`), nested verifier issue steps, inline clickable `[C#]` `cl.Text` attachments, and context-pruning token savings card.

### Reports, Developer Tasks & Opt-In RAGAS Eval
- [eval_ragas.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/scripts/eval_ragas.py), [pyproject.toml](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/pyproject.toml), & [.gitignore](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/.gitignore) — Added `poe report` (writes `reports/junit.xml` + `reports/htmlcov/index.html`), `poe serve`, `poe eval-ragas` (`--dry-run` offline check and live `ragas` evaluation against `gemini-2.5-flash-lite`), and mypy override `disallow_untyped_calls = false` scoped to `chainlit_app`.
- Tests added: [test_api_e2e.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/e2e/test_api_e2e.py), [test_chainlit_renderer.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/interfaces/test_chainlit_renderer.py), [test_eval_ragas_script.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/test_eval_ragas_script.py), and [test_telemetry_integration.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_telemetry_integration.py).

## Commands executed

1. `& "C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe" sync --extra api --extra ui --extra agents --extra llm --extra db --extra ingestion --extra pymupdf` (unsandboxed) — installed `fastapi==0.165.0`, `chainlit==2.12.0`, `sse-starlette==3.7.0`, `uvicorn==0.54.0`.
2. `docker compose up -d --wait postgres` (unsandboxed) — probed Docker Postgres (`dockerDesktopLinuxEngine` pipe unavailable because Docker Desktop daemon is stopped).
3. `.\.venv\Scripts\python.exe scripts/eval_ragas.py --dry-run --limit 5` — offline gold-dataset check (`dataset_rows=5`, `judge_model="gemini-2.5-flash-lite"`, exit 0).
4. `.\.venv\Scripts\python.exe -m ruff check src tests scripts` — passed across 134 files.
5. `.\.venv\Scripts\python.exe -m ruff format --check src tests scripts` — `134 files already formatted`.
6. `.\.venv\Scripts\python.exe -m mypy` — `Success: no issues found in 127 source files`.
7. `.\.venv\Scripts\python.exe -c "import sys, importlinter.cli; sys.exit(importlinter.cli.lint_imports())"` — `Analyzed 77 files, 285 dependencies. Layered architecture KEPT (Contracts: 1 kept, 0 broken.)`.
8. `.\.venv\Scripts\python.exe -m pytest --junitxml=reports/junit.xml --cov --cov-report=html:reports/htmlcov --cov-report=term-missing` — **94 passed, 7 skipped, 3 deselected, 83% total coverage**; generated `reports/junit.xml` and `reports/htmlcov/index.html`.

## Results

| Check / Marker | Result | Notes |
|---|---|---|
| `ruff check src tests scripts` | Passed | 0 lint errors |
| `ruff format --check src tests scripts` | Passed | 134 files formatted |
| `mypy` (`--strict`) | Passed | `Success: no issues found in 127 source files` |
| `import-linter` | Passed | `Layered architecture KEPT` (77 files, 285 deps, 1 kept, 0 broken) |
| `unit` (`pytest`) | **80 passed** | Includes 4 `test_chainlit_renderer.py` tests and 2 `test_eval_ragas_script.py` tests |
| `contract` (`pytest`) | **7 passed** | `respx` OpenAI-compat + embedder contracts |
| `e2e` (`pytest`) | **5 passed** | Includes 2 new FastAPI SSE + telemetry persistence + error-mapping tests in `test_api_e2e.py` |
| `eval` (`pytest`) | **2 passed** | Phase 1 ingestion eval + Phase 2 retrieval/pruner eval |
| `integration` (`pytest`) | **7 skipped** | 6 existing + `test_telemetry_integration.py` skipped cleanly (`Integration DB unreachable at 127.0.0.1:54329`) |
| Coverage (`src/ssm_studio`) | **83 %** | 3,804 statements, 530 missed, 844 branches, 141 partial (`routes.py` 100%, `sse.py` 100%, `renderer.py` 92%) |

## Eval metrics

| Metric / Behaviour | Threshold / Expected | Measured |
|---|---|---|
| `eval_ragas.py --dry-run --limit 5` | Exit 0, deterministic JSON (`gemini-2.5-flash-lite`) | **Passed** (`dataset_rows: 5`, `sample_ids: sem-01..sem-05`) |
| `POST /v1/run` + `POST /v1/run/stream` SSE order | Emits `node_started` -> `retrieval_summary` -> `verification_result` -> `final` and persists telemetry | **Passed** (`tests/e2e/test_api_e2e.py`) |
| `GET /v1/telemetry/summary` | Aggregates `total_runs == 2`, `local_calls >= 2`, `cloud_calls >= 2` | **Passed** (`tests/e2e/test_api_e2e.py`) |
| `StudioError` HTTP mapping | `ConfigurationError` maps to HTTP `503` `{code, message, details}` | **Passed** (`tests/e2e/test_api_e2e.py`) |

## Skipped / degraded

| Test / Feature | Reason | Follow-up |
|---|---|---|
| `tests/integration/*.py` (7 DB tests incl. `test_telemetry_integration.py`) | Docker Desktop daemon stopped (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`) | Start Docker Desktop, run `uv run poe db-up`, and run `pytest tests/integration` |
| `tests/integration/test_live_*.py` (3 `@pytest.mark.live` tests) | Ollama `-8k` models not pulled and `LLM__CLOUD_STRONG__API_KEY` not configured | Run `scripts/ollama_setup.ps1`, configure `.env`, and run `uv run poe test-live` |
| Live `ragas` evaluation (`scripts/eval_ragas.py` without `--dry-run`) | Opt-in external `ragas` dependency + cloud judge API key | Run `uv run poe eval-ragas` once `.env` and `ragas` are installed |

## Deviations from plan

- **Test reports task added (`poe report` + `reports/`):** Added `--junitxml=reports/junit.xml --cov --cov-report=html:reports/htmlcov --cov-report=term-missing` to `pyproject.toml` and gitignored `reports/` so machine-readable JUnit XML and HTML coverage reports can be generated alongside `docs/walkthroughs/phase-N.md`.
- **Health DB ping guard (`ResearchStudioService.health()`):** Guarded DB `ping()` on `getattr(self._store, "is_connected", True)` so existing unit smoke tests run without connecting Postgres while live/lifespan services include `"database"` health status.
- **Scoped mypy override on `chainlit_app`:** Added `disallow_untyped_calls = false` specifically for `ssm_studio.interfaces.ui.chainlit_app` in `pyproject.toml` because upstream `chainlit` ships untyped `.send()` / `.get()` / `.set()` coroutines.

## Open issues / risks

- Live `Chainlit` websocket UI rendering (`chainlit_app.py` runtime coroutines) and `PostgresGraphStore.get_telemetry_summary` (`percentile_cont(0.95)`) against live Docker Postgres should be exercised once Docker Desktop is started.
