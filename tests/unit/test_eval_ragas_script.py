"""Unit tests for the opt-in RAGAS evaluation script."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts.eval_ragas import main

from ssm_studio.core.config import Settings
from ssm_studio.core.errors import ConfigurationError


def test_eval_ragas_dry_run_writes_deterministic_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    test_settings: Settings,
) -> None:
    out_file = tmp_path / "ragas_dry.json"
    code = main(
        [
            "--dataset",
            "evals/datasets/retrieval_gold.jsonl",
            "--limit",
            "5",
            "--output",
            str(out_file),
            "--dry-run",
        ],
        settings=test_settings,
    )
    assert code == 0

    stdout_payload = json.loads(capsys.readouterr().out)
    file_payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert stdout_payload == file_payload
    assert stdout_payload["mode"] == "dry_run"
    assert stdout_payload["dataset_rows"] == 5
    assert stdout_payload["judge_model"] == "gemini-2.5-flash-lite"


def test_eval_ragas_missing_dataset_raises_configuration_error(
    tmp_path: Path,
    test_settings: Settings,
) -> None:
    with pytest.raises(ConfigurationError):
        main(
            ["--dataset", str(tmp_path / "missing.jsonl"), "--dry-run"],
            settings=test_settings,
        )
