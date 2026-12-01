---
trigger: always_on
description: Mandatory token-efficient navigation protocol combining Graphify structural code maps (graphify-out/) and the Obsidian-compatible knowledge vault (docs/vault/).
---

# 04 — Token-Efficient Navigation & Dual-Layer Memory

This repository uses a dual-layer context architecture to minimize token burn and prevent redundant file scans:
- **Structural Code Graph:** `graphify-out/` (`GRAPH_REPORT.md` + `graph.json`, generated via zero-LLM AST extraction)
- **Declarative Decision & Research Vault:** `docs/vault/` (`00-Index.md` + ADRs, papers, walkthroughs, and bug notes)

## 1. Session Start Protocol (Mandatory)

Before scanning folders (`find_by_name`, `Get-ChildItem`) or running broad `grep`/`rg` searches:
1. Read `graphify-out/GRAPH_REPORT.md` (or inspect its hubs/communities) for structural orientation.
2. Read `docs/vault/00-Index.md` for architectural decisions, past bug root causes, and phase status.
3. Also consult `docs/implementation_plan.md` when scoping upcoming phase work.

## 2. Blast-Radius Lookup via Graphify

- Before opening raw source files, query the AST graph to identify exact target files, symbols, and call/import neighbors:
  - `graphify query "<topic>"` (BFS subgraph within token budget)
  - `graphify path "<NodeA>" "<NodeB>"` (shortest dependency/call path)
  - `graphify explain "<SymbolOrModule>"` (node neighborhood & connections)
- **Only open full source files** (or bounded line ranges per `read_file`) that you actually need to edit or inspect line-by-line.
- *Windows Sandbox note:* `graphify` installed via `uv tool install graphifyy` resolves outside the sandbox (`%USERPROFILE%\.local\bin\graphify.exe`). Run `graphify` CLI commands with `BypassSandbox: true` if sandboxed `uv` trampoline canonicalization fails.

## 3. Frontmatter-First Vault Reading

- Every note in `docs/vault/` begins with dense 6-key YAML frontmatter (`title`, `type`, `status`, `tags`, `summary`, `updated`).
- Read `docs/vault/00-Index.md` (or only the YAML frontmatter `StartLine: 1, EndLine: 10` of candidate notes) to triage relevance via `summary` and `tags`.
- Only read the full body of vault notes directly relevant to the current task.

## 4. End-of-Phase Memory Distillation

At the end of every completed phase or major refactor:
1. Distill non-obvious architectural decisions, paper insights/equations, resolved bugs, and verification walkthroughs into `docs/vault/` using `.agents/skills/vault-memory-updater/SKILL.md`.
2. Update `docs/vault/00-Index.md` with 1-line summaries and `[[wikilinks]]` for any new or modified notes.
3. Confirm `graphify-out/` is synchronized with the latest code (`graphify update .` or `graphify extract . --code-only` + `graphify cluster-only . --no-label --no-viz`).
