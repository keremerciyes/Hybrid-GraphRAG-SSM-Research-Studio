---
name: paper-ingestion-eval
description: >-
  Procedure for ingesting SSM/Mamba academic PDFs into SSM Studio and evaluating ingestion
  quality: math-aware parse fidelity, atomic chunk integrity (equations, tables, pseudocode),
  page attribution, KG extraction grounding, idempotency, and retrieval metrics. Use this
  skill when adding papers, changing the parser/chunker/KG extractor or its prompts, bumping
  pipeline_version, or diagnosing poor retrieval quality.
---

# Paper Ingestion & Evaluation

> Commands below become available as their phase lands (ingestion: Phase 1, retrieval
> eval: Phase 2, CLI: Phase 5). Until the CLI exists use the `poe` tasks.

## 1. Prepare

1. `uv run poe doctor` — Docker, DB port and (for KG extraction) cloud keys must be OK.
2. `uv run poe db-up` then `uv run poe db-migrate`.
3. Place PDFs in `./papers/` or fetch the reference set:
   `uv run python scripts/fetch_papers.py` (HiPPO 2008.07669, S4 2111.00396, S5 2208.04933,
   H3 2212.14052, Mamba 2312.00752, Mamba-2 2405.21060). Requires network.

## 2. Ingest

- `uv run poe ingest` (parser from `INGESTION__PARSER`: `docling` default, `pymupdf4llm` fast).
- Re-run the same command: it **must** report every document as `skipped (already indexed)`.
- After changing parser/chunker/extractor/prompt versions: `uv run poe ingest -- --reindex-stale`.

## 3. Inspect parse artifacts

- Parsed Markdown is cached at `<user_cache_dir>/ssm-studio/parsed/<sha256>.md`.
- Spot-check: equations rendered as `$$...$$` LaTeX (not glyph soup), tables as Markdown
  tables, Algorithm blocks fenced, section headings preserved, page markers monotonic.

## 4. Run the evaluation suites

```powershell
uv run pytest tests/eval -m eval -v                 # deterministic, gated thresholds
uv run pytest tests/eval -m "eval and live" --live  # real papers + real models (report only)
```

| Metric | Threshold | Meaning |
|--------|-----------|---------|
| Equation block integrity | 100 % | no `$$`/`\begin{align}` block split across chunks |
| Page attribution monotonic | 100 % | chunk pages non-decreasing within a document |
| KG evidence grounding precision | ≥ 0.95 | extracted edges whose `evidence_quote` fuzzy-matches the source chunk |
| Re-ingest no-op | 100 % | second run inserts zero rows |
| Retrieval Recall@10 (hybrid) | ≥ 0.85 | gold chunk in top-10 |
| Retrieval MRR (hybrid) | ≥ 0.60 | rank quality |
| Hybrid ≥ max(vector, FTS) | must hold | ablation sanity |
| Pruner token reduction | ≥ 50 % | with gold-citation retention ≥ 0.90 |

## 5. Diagnose failures

- **Low recall, equations garbled** → switch to `docling` with formula enrichment; check
  `chunk_type='equation'` chunks exist.
- **Split equations** → add a failing Hypothesis case to `tests/unit/ingestion/test_chunker.py`.
- **Duplicate entities (Mamba-2 vs Mamba2 vs SSD)** → inspect `kg_entities.aliases`,
  tune `KG__ENTITY_MERGE_THRESHOLD`; never auto-merge below threshold.
- **Fabricated edges** → check `evidence_quote` grounding logs; tighten the extraction prompt
  and bump its template version (forces `pipeline_version` change).

## 6. Record results

Append the metrics table (measured vs threshold) to the current
`docs/walkthroughs/phase-N.md`. Never lower a threshold without documenting why.
