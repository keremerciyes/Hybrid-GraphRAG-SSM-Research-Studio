# Phase 3 — LangGraph Multi-Agent Workflow & Verifier Loop: Verification Walkthrough

## Scope delivered

### Phase 3 Core Contracts & Streaming Events
- [agents.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/agents.py) — `Intent`, `SpecialistName`, `ArtifactKind`, `VerificationIssueCode`, `VerificationSeverity`, `StudioRequest`, `TriageResult`, `CodeBlock`, `AgentArtifact`, `VerificationIssue`, `VerificationReport`, `TraceEvent`, `StudioResponse`.
- [events.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/events.py) — Discriminated `StudioEvent` union (`NodeStartedEvent`, `NodeFinishedEvent`, `TokenDeltaEvent`, `RetrievalSummaryEvent`, `VerificationResultEvent`, `FinalEvent`, `ErrorEvent`).
- [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/contracts/__init__.py) & [service.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/core/service.py) — Re-exported contracts and wired `ResearchStudioService.{run, stream, compare_papers, generate_ssm_code}`.

### Versioned Static-Prefix Prompt Templates (`src/ssm_studio/llm/prompts/templates/`)
- [triage.v1.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/templates/triage.v1.md), [comparator.v1.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/templates/comparator.v1.md), [code_architect.v1.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/templates/code_architect.v1.md), [tech_doc.v1.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/templates/tech_doc.v1.md), [verifier_critic.v1.md](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/llm/prompts/templates/verifier_critic.v1.md).

### Deterministic & Subprocess Verification (`src/ssm_studio/agents/verification/`)
- [code_checks.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/verification/code_checks.py) — `ast.parse` syntax checks, forbidden import/call policy (`subprocess`, `socket`, `eval`, `exec`, `os.system`, etc.), and `torch.nn.Module` requirement.
- [sandbox.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/verification/sandbox.py) — Optional `python -I` subprocess smoke runner with scrubbed env, temp CWD, timeout, and clean skip when `torch` is absent.
- [citation_checks.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/verification/citation_checks.py) — `[C#]` resolution, empty-retrieval refusal guard, missing-citation detection, and display LaTeX token overlap grounding.
- [mermaid_checks.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/verification/mermaid_checks.py) & [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/verification/__init__.py) — Mermaid header, bracket/quote balance, and no-HTML checks.

### LangGraph Orchestration & Nodes (`src/ssm_studio/agents/`)
- [state.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/state.py), [deps.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/deps.py), [routing.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/routing.py), [graph.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/graph.py), [__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/__init__.py).
- Nodes ([nodes/__init__.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/__init__.py)): [triage.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/triage.py), [retrieve.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/retrieve.py), [prune.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/prune.py), [comparator.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/comparator.py), [code_architect.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/code_architect.py), [tech_doc.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/tech_doc.py), [verifier.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/verifier.py), [finalize.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/src/ssm_studio/agents/nodes/finalize.py).

### Unit, E2E & Live Test Suites
- Unit: [test_verification.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/agents/test_verification.py), [test_routing.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/agents/test_routing.py), [test_nodes.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/unit/agents/test_nodes.py).
- E2E: [test_agents_e2e.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/e2e/test_agents_e2e.py).
- Live smoke: [test_live_agents_smoke.py](file:///c:/Users/cemer/OneDrive/Desktop/Antigr%20project/proje1/tests/integration/test_live_agents_smoke.py).

## Commands executed

1. `& "C:\Users\cemer\AppData\Local\Microsoft\WinGet\Links\uv.exe" sync --extra agents --extra llm --extra db --extra ingestion --extra pymupdf` (unsandboxed) — installed `langgraph==1.2.24`, `langchain-core==1.8.4`, and 15 dependencies.
2. `.\.venv\Scripts\python.exe -m pytest tests/unit/agents tests/e2e/test_agents_e2e.py -v` — verified unit and E2E agent suites.
3. `.\.venv\Scripts\python.exe -m pytest -m live -v` (unsandboxed) — ran opt-in live smoke suite (3 skipped cleanly with explicit reasons).
4. `.\.venv\Scripts\python.exe -m poethepoet check` (sandboxed) — `ruff check`, `ruff format --check`, `mypy --strict`, `import-linter`, and `pytest` (**86 passed, 6 skipped, 3 deselected**).
5. `.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing` (unsandboxed) — **86 passed, 6 skipped, 3 deselected, 84% total branch coverage**.

## Results

| Check / Marker | Result | Notes |
|---|---|---|
| `ruff check src tests scripts` | Passed | 0 lint errors across 120 files |
| `ruff format --check src tests scripts` | Passed | 120 files formatted |
| `mypy` (`--strict`) | Passed | `Success: no issues found in 113 source files` |
| `import-linter` | Passed | `Layered architecture KEPT` (69 files, 241 dependencies, 1 kept, 0 broken) |
| `unit` (`pytest`) | **74 passed** | Includes 14 new `tests/unit/agents/` tests (prefix hash snapshots, triage regex fallback, empty-retrieval refusal, routing, AST/policy/citation/Mermaid/sandbox checks, optional critic) |
| `contract` (`pytest`) | **7 passed** | `respx` HTTP contracts across 5 OpenAI-compatible backends + embedder |
| `e2e` (`pytest`) | **3 passed** | All 4 intents (`QA`, `PAPER_DIFF`, `CODE_GEN`, `DOC_GEN`), `StudioEvent` stream order, syntax/citation retry repair, and max-2 retry cap |
| `eval` (`pytest`) | **2 passed** | Phase 1 ingestion eval + Phase 2 30-question retrieval/pruner eval |
| `integration` (`pytest`) | **6 skipped** | Docker Desktop daemon stopped (`dockerDesktopLinuxEngine` pipe unavailable); zero DB/store code changed in Phase 3 |
| Coverage (`src/ssm_studio`) | **84 %** | 3,380 statements, 421 missed, 752 branches, 128 missed (`agents/` modules 71–100%, `verifier.py` 88%, `graph.py` 90%) |

## Eval metrics

| Metric / Behaviour | Threshold / Expected | Measured |
|---|---|---|
| Phase 2 Hybrid+Graph Recall@10 / MRR | `>= 0.85` / `>= 0.60` | **0.9333** / **0.7471** (`test_retrieval_eval.py` PASSED) |
| Phase 2 Pruner reduction / retention | `>= 0.50` / `>= 0.90` | **0.7188** / **0.9333** (`test_retrieval_eval.py` PASSED) |
| Syntax error retry repair | Fixed on `retry_count == 1` | **Passed** (`attempt == 2`, `SYNTAX_ERROR` injected in dynamic suffix) |
| Unknown `[C9]` citation repair | Fixed on `retry_count == 1` | **Passed** (`attempt == 2`, `UNKNOWN_CITATION` injected in dynamic suffix) |
| Persistent `subprocess` cap | Stops at `retry_count == 2`, `passed == False` | **Passed** (`retry_count == 2`, `verification_failed_after_max_retries` in `degraded`) |
| Prefix hash invariance (5 new templates) | Byte-identical `prefix_sha256` across queries/contexts | **Passed** (`triage.v1`, `comparator.v1`, `code_architect.v1`, `tech_doc.v1`, `verifier_critic.v1`) |

## Skipped / degraded

| Test / Feature | Reason | Follow-up |
|---|---|---|
| `tests/integration/*.py` (6 DB tests) | Docker Desktop daemon was stopped (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`); zero DB schema/store files changed in Phase 3 (all 6 passed in Phase 2) | Start Docker Desktop, run `uv run poe db-up`, and run `pytest tests/integration` |
| `tests/integration/test_live_llm_smoke.py` & `test_live_agents_smoke.py` (3 `@pytest.mark.live` tests) | Ollama (`127.0.0.1:11434`) has not pulled `-8k` models (`scripts/ollama_setup.ps1`) and `.env` / `LLM__CLOUD_STRONG__API_KEY` is unset | Run `powershell -ExecutionPolicy Bypass -File scripts\ollama_setup.ps1`, configure `.env`, and run `uv run poe test-live` |
| Subprocess `torch` smoke test (`allow_code_smoke_test=True`) | `torch` is not installed in `.venv` | Verified graceful skip (`smoke_test_skipped:torch_unavailable`); AST syntax and policy checks still run |

## Deviations from plan

- **`ResearchStudioService.__init__` signature (`PLR0913`):** Kept constructor parameters to 5 (`settings`, `pipeline`, `retriever`, `workflow`) instead of adding unused `pruner` and `gateway` fields on the facade (`StudioWorkflowRunner` owns `NodeDeps` directly).
- **Explicit `thread_id` fallback in `StudioWorkflowRunner`:** `InMemorySaver` requires a `thread_id` in `config["configurable"]`, so `StudioWorkflowRunner._runnable_config()` generates a `uuid4()` fallback when `StudioRequest.thread_id` is `None`.

## Open issues / risks

- Start Docker Desktop and re-run `uv run poe db-up` + `pytest tests/integration` before Phase 4 API/UI integration checks against live Postgres.
- Live Ollama/Cloud end-to-end runs remain unverified until `scripts/ollama_setup.ps1` and `.env` (`LLM__CLOUD_STRONG__API_KEY`) are populated.
