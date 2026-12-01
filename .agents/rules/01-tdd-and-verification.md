---
trigger: always_on
description: Test-driven development, test taxonomy, phase gates, and walkthrough evidence requirements for SSM Studio.
---

# 01 — TDD & Verification

## Red → Green → Refactor

1. Write (or extend) a failing test that captures the requirement or bug.
2. Implement the minimum code to pass it.
3. Refactor with the suite green. Run the **relevant** suite after every refactor and the
   **full gate** before declaring any task complete.
4. Bug fixes always ship with a regression test that fails without the fix.

## Test Taxonomy

| Marker | Location | Requires | Default run |
|--------|----------|----------|-------------|
| `unit` | `tests/unit/` | nothing — fakes only (`tests/fakes/`) | yes |
| `contract` | `tests/contract/` | recorded HTTP fixtures (`respx`) for Ollama, llama.cpp, vLLM, OpenAI, Gemini | yes |
| `integration` | `tests/integration/` | Docker `pgvector` DB (`uv run poe db-up`) | yes — auto-skips with a reason if DB unreachable |
| `e2e` | `tests/e2e/` | fakes wired through real graph / API | yes |
| `eval` | `tests/eval/` | fixture corpus + deterministic embeddings; asserts metric thresholds | yes |
| `live` | any, explicitly marked | running Ollama and/or cloud API keys | **no** — `uv run poe test-live` |

Markers for `unit`/`contract`/`integration`/`e2e`/`eval` are applied automatically from
the directory; `live` must be applied explicitly with `@pytest.mark.live`.

## Rules

- Tests are hermetic: no reliance on the developer's `.env`, network, GPU, or wall clock.
  Construct settings with `Settings(_env_file=None)` and use the `clean_env` fixture.
- LLM calls in non-live tests go through `ScriptedChatProvider`; embeddings through
  `HashEmbedder`; storage through `InMemoryGraphStore` or the integration DB.
- Property-based tests (Hypothesis) for parsers/chunkers and any invariant-heavy logic.
- Eval thresholds are recorded in the test file; changing a threshold requires a note in
  the phase walkthrough explaining why. **Never lower a threshold silently.**
- Never delete, skip, or `xfail` an existing test to get green. If a test is wrong, fix it
  and explain the change in the walkthrough.
- Integration tests that skip must state *why* in the skip reason.

## Phase Gate

A phase is complete only when all of the following hold:

1. `uv run poe check` is green (ruff lint, ruff format check, mypy strict, import-linter,
   pytest without `live`).
2. Integration and eval suites actually **ran** (not skipped) at least once for the phase.
3. Live smoke tests were run when the phase introduces live-model behaviour, or their skip
   is documented.
4. `docs/walkthroughs/phase-N.md` exists and the user has approved moving on.

## Walkthrough Template (`docs/walkthroughs/phase-N.md`)

```markdown
# Phase N — <title>: Verification Walkthrough
## Scope delivered      (files/modules, linked)
## Commands executed    (exact commands, in order)
## Results              (pass/fail/skip counts per marker, coverage %)
## Eval metrics         (metric | threshold | measured)
## Skipped / degraded   (test or feature | reason | follow-up)
## Deviations from plan (what changed and why)
## Open issues / risks
```
