---
title: "Dual-Layer Context Architecture Setup (Graphify + Obsidian Vault)"
type: "walkthrough"
status: "active"
tags: [walkthrough, graphify, vault, governance, context-architecture]
summary: "Installed graphifyy v0.9.124, generated zero-LLM AST graph (822 nodes, 2033 edges), installed Git hooks, seeded docs/vault/, and wired Antigravity navigation rules and skills."
updated: "2026-12-01"
---

# Dual-Layer Context Architecture Setup — Verification Walkthrough

## Scope Delivered

- **Graphify Structural Code Map (`graphify-out/`):**
  - Installed `graphifyy==0.9.124` via `uv tool install graphifyy` (`C:\Users\cemer\.local\bin\graphify.exe`).
  - Integrated Antigravity rules and workflows via `graphify antigravity install` (`.agents/rules/graphify.md`, `.agents/workflows/graphify.md`).
  - Generated zero-LLM AST code graph (`graphify extract . --code-only --no-cluster` followed by `graphify cluster-only . --no-label --no-viz` to emit `graphify-out/GRAPH_REPORT.md` and `graphify-out/graph.json`).
  - Installed Git hooks (`graphify hook install`) and updated `.gitignore` to ignore `graphify-out/cache/` while keeping `graphify-out/graph.json` and `graphify-out/GRAPH_REPORT.md` tracked.
- **Obsidian-Compatible Vault (`docs/vault/`):**
  - Created `00-Index.md`, `adrs/ADR-001-supabase-pgvector-graphrag.md`, `adrs/ADR-002-hybrid-local-cloud-llm-gateway.md`, `walkthroughs/2026-12-01-dual-layer-context-setup.md`, `papers/.gitkeep`, and `bugs/.gitkeep`.
- **Governance & Skills:**
  - Added `.agents/rules/04-token-efficient-navigation.md` and `.agents/skills/vault-memory-updater/SKILL.md`, and updated `GEMINI.md` repository map and command cheat sheet.

## Verification Commands & Results

| Check | Command | Result |
|---|---|---|
| CLI help | `graphify --help` (unsandboxed) | Exit `0` (`graphifyy==0.9.124`) |
| AST extraction & report | `graphify extract . --code-only --no-cluster`; `graphify cluster-only . --no-label --no-viz` | Exit `0`; `822` nodes, `2033` edges, `66` communities, `0` input/output LLM tokens |
| Graph queries | `graphify query "PostgresGraphStore"`; `graphify query "ResearchStudioService"` | Exit `0`; `221` nodes found for `PostgresGraphStore` (top 58 shown within 2000-token budget) |
| Git hooks | `graphify hook install`; `graphify hook status` | Exit `0`; `post-commit`, `post-checkout`, `post-merge`, `post-rewrite`, and `merge driver` installed |
| `.gitignore` check | `git check-ignore -v graphify-out/cache/test` / `graph.json` / `GRAPH_REPORT.md` | `cache/` ignored (exit `0`); `graph.json` & `GRAPH_REPORT.md` not ignored (exit `1`) |
| Vault schema & links | Python validator (`validate_vault.py`) | `4/4` notes valid (LF, UTF-8, 6-key YAML frontmatter, resolved Obsidian wikilinks) |
| Repo quality gate | `.\.venv\Scripts\python.exe -m poethepoet check` | `ruff check`, `ruff format --check`, `mypy --strict` (65 files), `import-linter` (`1 kept, 0 broken`), `pytest` (`41 passed, 5 integration skipped` inside sandbox) |

## Caveats / Open Risks

- `graphify` (`uv tool`) must be invoked with `BypassSandbox: true` inside the Windows agent sandbox because `%APPDATA%\uv\tools\graphifyy` sits outside the sandbox read root (`uv trampoline failed to canonicalize script path`).
- `tree_sitter_sql` is not bundled in base `graphifyy==0.9.124`, so the `6` SQL migration files under `supabase/migrations/` were skipped during AST extraction (`pip install "graphifyy[sql]"` optional if SQL AST nodes are desired later).

## Related

- [[00-Index]]
- [[ADR-001-supabase-pgvector-graphrag]]
- [[ADR-002-hybrid-local-cloud-llm-gateway]]
