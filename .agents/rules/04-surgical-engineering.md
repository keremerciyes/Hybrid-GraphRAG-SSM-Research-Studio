---
trigger: always_on
description: Surgical engineering discipline adapted from Andrej Karpathy coding principles — think before coding, simplicity first, surgical diffs, and goal-driven verification.
---

# 04 — Surgical Engineering Discipline

Apply these four guardrails on every task alongside `GEMINI.md`:

1. **Think Before Coding:** Do not assume silently or paper over ambiguity. If a requirement, edge case, or contract seam has multiple valid interpretations, surface the trade-offs and ask or clarify before writing code.
2. **Simplicity First:** Write the minimum clean implementation that satisfies the current phase and contracts. Reject speculative configurability, premature plugin systems, or abstractions created for a single caller.
3. **Surgical Changes:** Modify only the files and lines required by the task. Do not perform unrequested "drive-by" refactors, style rewrites on untouched modules, or leave orphaned helpers/imports behind.
4. **Goal-Driven Execution:** Translate every change into an explicit, verifiable target (failing unit/integration/eval test first, then minimal code, then green `poe check`) and loop until all checks actually pass.
