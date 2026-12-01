---
name: vault-memory-updater
description: >-
  Checklist and strict templates for creating or updating Obsidian-compatible ADR, paper,
  bug, and walkthrough notes inside docs/vault/ with valid YAML frontmatter, [[wikilinks]],
  00-Index.md synchronization, and Graphify freshness.
---

# Vault Memory Updater (`docs/vault/`)

Use this skill whenever distilling an architectural decision, SSM/Mamba paper synthesis, non-obvious bug fix, or phase walkthrough into `docs/vault/`.

## 1. Target Directories & Naming Conventions

| Note Type | Directory | Filename Pattern |
|---|---|---|
| Index (MOC) | `docs/vault/` | `00-Index.md` |
| Architecture Decision Record | `docs/vault/adrs/` | `ADR-NNN-kebab-case-title.md` (e.g., `ADR-003-langgraph-retry-bounds.md`) |
| SSM Paper Note | `docs/vault/papers/` | `<paper-slug>.md` (e.g., `mamba-2-ssd.md`, `s4-hippo.md`) |
| Phase / Task Walkthrough | `docs/vault/walkthroughs/` | `YYYY-MM-DD-kebab-case-title.md` or `phase-N-summary.md` |
| Bug Postmortem | `docs/vault/bugs/` | `YYYY-MM-DD-kebab-case-bug.md` |

## 2. Mandatory YAML Frontmatter (Strict)

Every `.md` file inside `docs/vault/` MUST start on line 1 with this exact 6-key schema (UTF-8, LF line endings):

```yaml
---
title: "<Short Descriptive Title>"
type: "adr"          # one of: adr | paper | walkthrough | bug | index
status: "active"     # one of: active | draft | deprecated
tags: [graphrag, ssm]
summary: "<Single-sentence dense summary for fast agent triage>"
updated: "YYYY-MM-DD"
---
```

Rules:
- Keep `summary` to **one dense sentence** (< 200 chars) so agents triaging frontmatter get full signal without reading the body.
- Use lowercase kebab-case tags in `tags` (e.g., `[adr, graphrag, supabase, pgvector]`).
- Never leave placeholder values like `"adr | paper | ..."` — pick the exact single value.

## 3. Section Skeletons by Type

- **ADR (`type: "adr"`):** `## Context` → `## Decision` → `## Alternatives Considered` → `## Consequences & Guardrails` → `## Related`
- **Paper (`type: "paper"`):** `## Core Equations & State Dynamics` → `## Architectural Comparison` → `## Implementation Mapping in SSM Studio` → `## Related`
- **Bug (`type: "bug"`):** `## Symptom` → `## Root Cause` → `## Permanent Fix & Regression Test` → `## Related`
- **Walkthrough (`type: "walkthrough"`):** `## Scope Delivered` → `## Verification Commands & Results` → `## Caveats / Open Risks` → `## Related`

## 4. `[[wikilinks]]` & Index Synchronization

1. Every note MUST include `[[00-Index]]` in its `## Related` section (plus relevant peer `[[wikilinks]]` like `[[ADR-001-supabase-pgvector-graphrag]]`).
2. Add or update the note's entry in `docs/vault/00-Index.md` using `[[note-stem]]` followed by a 1-line summary.
3. Verify every `[[wikilink]]` target resolves to an existing `.md` file stem in `docs/vault/` (no dangling links).

## 5. Post-Update Checklist

- [ ] Strict 6-key YAML frontmatter present on every modified/added vault note.
- [ ] `docs/vault/00-Index.md` updated (`updated` date + `[[wikilink]]` + 1-line summary).
- [ ] No secrets, tokens, or `.env` values included.
- [ ] Line endings are LF and encoding is UTF-8.
- [ ] If code files also changed in the session, run `graphify update .` (or `graphify extract . --code-only` + `graphify cluster-only . --no-label --no-viz`) so `graphify-out/` stays current.
