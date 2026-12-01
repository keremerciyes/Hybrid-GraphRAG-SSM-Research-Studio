---
name: code-review
description: >-
  Dual-axis engineering code review checklist covering phase spec compliance, GEMINI.md
  architecture boundaries, strict typing, and security/reliability hygiene. Use before
  marking a phase gate green, merging changes, or when the user asks for a review.
---

# Dual-Axis Code & Architecture Review

Review every changed file along two axes before closing a phase or PR.

## Axis 1 — Specification & Architecture Compliance

1. **Phase Scope (`docs/implementation_plan.md`):**
   - Deliverables match the current phase only (no speculative Phase N+1 features).
   - `docs/implementation_plan.md` updated if any architecture or model choice changed.
2. **Layering & Confinement (`GEMINI.md` §2):**
   - Imports flow strictly downward; `agents` and `ingestion` remain independent siblings.
   - `openai`/`anthropic` confined to `llm.providers`, `langgraph` to `agents`, `asyncpg`/`pgvector` to `graphrag.store`, web/CLI/MCP frameworks to `interfaces`.
   - `core.contracts` imports only stdlib, `pydantic`, and `core.errors` (frozen, `extra="forbid"`).
3. **LLM & Prompt Discipline (`.agents/rules/02-llm-provider-abstraction.md`):**
   - Model selection uses `ModelProfileName`, never hardcoded model strings.
   - Prompts built via `PromptBuilder` with byte-identical static prefix and `prefix_sha256` snapshot tests.
   - No silent degradation: every fallback updates `trace` / `degraded`.

## Axis 2 — Security, Reliability & Python Hygiene

1. **Secrets & Logging:**
   - API keys and DB URLs use `SecretStr`; never logged or echoed to `stdout`.
   - Library logs go strictly to `stderr` via `ssm_studio.core.logs.get_logger`.
2. **SQL & Data Safety (`.agents/rules/03-supabase-graph-sql.md`):**
   - Parameterized queries only (no f-string interpolation into SQL values).
   - Recursive graph CTEs enforce hop clamp `[1, 2]`, cycle guard, fan-out cap, and global row cap.
   - All file/subprocess text I/O specifies `encoding="utf-8"`.
3. **Verification:**
   - New behavior and bug fixes have failing-first tests (with fakes, Hypothesis where applicable).
   - Full gate (`ruff check`, `ruff format --check`, `mypy --strict`, `import-linter`, `pytest`) run after final edit.

## Output Format

Report findings grouped by severity with clickable `file://` links:
- **Blocker:** Must fix before gate/merge (correctness, security, boundary leak, broken test).
- **Should fix:** Maintainability, missing edge-case test, or silent degradation risk.
- **Nit:** Minor polish.
