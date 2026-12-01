---
name: session-handoff
description: >-
  Write or refresh docs/HANDOFF.md to preserve compact cross-session state (phase status,
  decisions, modified files, running services, and exact next-session starter prompt) before
  ending a phase or starting a fresh low-token chat.
---

# Session Handoff

Use this skill at the end of a phase or whenever handing work off to a fresh chat session to keep context overhead minimal without losing engineering state.

## Steps

1. **Gather exact verified state** (never guess from memory):
   - Latest green phase walkthrough under `docs/walkthroughs/phase-N.md`.
   - Current `git status --short` and active branch/tags.
   - Confirmed runtime decisions in `docs/implementation_plan.md`.
   - Host service caveats (e.g., whether Docker `ssm-studio-pgvector` is running, whether Ollama models are pulled / on PATH, whether `.env` has cloud keys).
2. **Write `docs/HANDOFF.md`** (overwrite cleanly; keep concise under 120 lines):
   - **Current Status:** Last green phase, test counts, coverage %, and next phase.
   - **Confirmed Decisions:** Hardware/VRAM constraints, model defaults, DB target, parser choice.
   - **Environment & Services:** Docker container status, sandbox vs host commands (`BypassSandbox` notes for `127.0.0.1:54329`), `.venv` / `python -m poethepoet` usage.
   - **Open Items / Risks:** Remaining caveats from the latest `phase-N.md` walkthrough.
   - **Next-Session Starter Prompt:** A copy-pasteable 2-sentence prompt pointing the fresh chat to `docs/implementation_plan.md`, `docs/HANDOFF.md`, and the next phase.
3. **Verify** that all file links in `docs/HANDOFF.md` resolve to real files and no secrets appear in the handoff file.
