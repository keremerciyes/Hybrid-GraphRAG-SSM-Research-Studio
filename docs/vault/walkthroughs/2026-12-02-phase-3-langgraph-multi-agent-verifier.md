---
title: "Phase 3 Verification Walkthrough — LangGraph Multi-Agent Workflow & Verifier Loop"
type: "walkthrough"
status: "active"
tags: [walkthrough, phase-3, langgraph, agents, verifier, streaming]
summary: "Phase 3 delivered the typed LangGraph StateGraph, specialist nodes, deterministic/sandboxed verifier loop, StudioEvent streaming, and service wiring with 86 non-live tests passing and 84% branch coverage."
updated: "2026-12-02"
---

# Phase 3 Walkthrough — LangGraph Multi-Agent Workflow & Verifier Loop

## Scope Delivered

- **Frozen Phase 3 Contracts & Events:** Added `src/ssm_studio/core/contracts/agents.py` (`Intent`, `SpecialistName`, `StudioRequest`, `TriageResult`, `AgentArtifact`, `VerificationReport`, `TraceEvent`, `StudioResponse`) and `events.py` (`StudioEvent` discriminated union), plus wired `ResearchStudioService.{run, stream, compare_papers, generate_ssm_code}` in `src/ssm_studio/core/service.py`.
- **Static-Prefix Agent Templates:** Added `triage.v1.md`, `comparator.v1.md`, `code_architect.v1.md`, `tech_doc.v1.md`, and `verifier_critic.v1.md` under `src/ssm_studio/llm/prompts/templates/` with query-invariant `prefix_sha256` snapshot tests.
- **Deterministic & Sandboxed Verifier (`src/ssm_studio/agents/verification/`):** Implemented `code_checks.py` (`ast.parse`, forbidden import/call policy, `nn.Module` check), `sandbox.py` (`python -I` subprocess smoke runner skipping cleanly if `torch` is missing), `citation_checks.py` (`[C#]` resolution, empty-retrieval refusal, display LaTeX symbol overlap), and `mermaid_checks.py`.
- **LangGraph StateGraph & Nodes (`src/ssm_studio/agents/`):** Implemented `AgentState` (`merge_artifacts` replace-by-key reducer), `NodeDeps`, `routing.py`, `graph.py` (`StudioWorkflowRunner` with `InMemorySaver` and `StudioEvent` streaming), and nodes (`triage`, `retrieve`, `prune`, `comparator`, `code_architect`, `tech_doc`, `verifier`, `route_back`, `finalize`).

## Verification Commands & Results

- `.\.venv\Scripts\python.exe -m poethepoet check`: `ruff check`, `ruff format --check` (120 files), `mypy --strict` (113 files), `import-linter` (69 files, 241 deps, `Layered architecture KEPT`), and `pytest` (**86 passed, 6 skipped, 3 deselected**).
- `.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term-missing`: **86 passed, 6 skipped, 3 deselected, 84% total branch coverage** (`74` unit including 14 new `tests/unit/agents/` tests, `7` contract, `3` E2E in `tests/e2e/test_agents_e2e.py`, `2` eval).
- E2E tests verified all 4 intents (`QA`, `PAPER_DIFF`, `CODE_GEN`, `DOC_GEN`), `StudioEvent` stream ordering, syntax-error and `[C9]` retry repair on attempt 1, and exact `retry_count == 2` cap with `verification_failed_after_max_retries` surfaced on persistent forbidden constructs.

## Caveats / Open Risks

- The 6 existing Postgres integration tests skipped cleanly (`Integration DB unreachable at 127.0.0.1:54329`) because Docker Desktop was stopped after host restart; zero DB/store files changed in Phase 3.
- All 3 `@pytest.mark.live` smoke tests skipped cleanly until `scripts/ollama_setup.ps1` pulls `-8k` models and `.env` configures `LLM__CLOUD_STRONG__API_KEY`.

## Related

- [[00-Index]]
- [[ADR-001-supabase-pgvector-graphrag]]
- [[ADR-002-hybrid-local-cloud-llm-gateway]]
