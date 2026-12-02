"""Opt-in offline / cloud RAGAS evaluation script over the SSM Studio gold retrieval dataset."""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ssm_studio.core.config import Settings
from ssm_studio.core.container import build_service
from ssm_studio.core.contracts.agents import StudioRequest
from ssm_studio.core.errors import ConfigurationError

_DEFAULT_DATASET = Path("evals/datasets/retrieval_gold.jsonl")


@dataclass(frozen=True)
class GoldEvalRow:
    """Single row parsed from retrieval_gold.jsonl."""

    row_id: str
    category: str
    query: str
    target_entities: tuple[str, ...]
    gold_chunk_keys: tuple[str, ...]


def load_gold_rows(dataset_path: Path, limit: int) -> list[GoldEvalRow]:
    """Load up to `limit` gold evaluation queries from a UTF-8 JSONL dataset."""
    if not dataset_path.exists():
        raise ConfigurationError(f"Evaluation dataset not found: {dataset_path}")

    rows: list[GoldEvalRow] = []
    for raw_line in dataset_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        payload = json.loads(line)
        rows.append(
            GoldEvalRow(
                row_id=str(payload["id"]),
                category=str(payload.get("category", "general")),
                query=str(payload["query"]),
                target_entities=tuple(str(x) for x in payload.get("target_entities", [])),
                gold_chunk_keys=tuple(str(x) for x in payload.get("gold_chunk_keys", [])),
            )
        )
        if len(rows) >= limit:
            break
    return rows


def run_dry_run_eval(rows: list[GoldEvalRow], settings: Settings) -> dict[str, Any]:
    """Run an offline deterministic summary over loaded dataset rows (zero API calls)."""
    categories = Counter(row.category for row in rows)
    return {
        "mode": "dry_run",
        "judge_model": settings.llm.cloud_strong.model,
        "judge_profile": "CLOUD_STRONG",
        "dataset_rows": len(rows),
        "categories": dict(sorted(categories.items())),
        "metrics": {
            "faithfulness": None,
            "context_precision": None,
            "answer_relevancy": None,
        },
        "sample_ids": [row.row_id for row in rows],
    }


async def run_live_ragas_eval(rows: list[GoldEvalRow], settings: Settings) -> dict[str, Any]:
    """Evaluate Faithfulness, Context Precision, and Answer Relevancy via optional `ragas`."""
    try:
        ragas = importlib.import_module("ragas")
        ragas_metrics = importlib.import_module("ragas.metrics")
    except ImportError as exc:
        raise ConfigurationError(
            "Optional 'ragas' package is not installed; "
            "run `uv pip install ragas` or pass --dry-run"
        ) from exc

    service = build_service(settings)
    await service.startup()
    records: list[dict[str, Any]] = []
    try:
        for row in rows:
            response = await service.run(
                StudioRequest(query=row.query, target_entities=row.target_entities)
            )
            contexts = [f"[{c.ref}] {c.doc_title} (p. {c.page})" for c in response.citations] or [
                "no context retrieved"
            ]
            records.append(
                {
                    "user_input": row.query,
                    "response": response.markdown,
                    "retrieved_contexts": contexts,
                    "reference": ", ".join(row.gold_chunk_keys),
                }
            )
    finally:
        await service.shutdown()

    dataset = ragas.EvaluationDataset.from_list(records)
    result = ragas.evaluate(
        dataset=dataset,
        metrics=[
            ragas_metrics.faithfulness,
            ragas_metrics.context_precision,
            ragas_metrics.answer_relevancy,
        ],
    )
    return {
        "mode": "live_ragas",
        "judge_model": settings.llm.cloud_strong.model,
        "dataset_rows": len(records),
        "scores": dict(result),
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run opt-in RAGAS evaluation over SSM Studio gold queries."
    )
    parser.add_argument("--dataset", type=Path, default=_DEFAULT_DATASET)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, *, settings: Settings | None = None) -> int:
    """CLI entrypoint for offline or cloud-judged RAGAS evaluation."""
    args = _parse_args(argv)
    resolved_settings = settings or Settings()
    rows = load_gold_rows(args.dataset, limit=max(1, int(args.limit)))

    if args.dry_run:
        summary = run_dry_run_eval(rows, resolved_settings)
    else:
        summary = asyncio.run(run_live_ragas_eval(rows, resolved_settings))

    rendered = json.dumps(summary, indent=2, sort_keys=True)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
