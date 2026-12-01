"""Unit tests verifying structured logging writes strictly to stderr."""

from __future__ import annotations

import json

import pytest

from ssm_studio.core.logs import configure_logging, get_logger


def test_logs_write_to_stderr_and_never_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", json_output=True)
    logger = get_logger("ssm_studio.test")
    logger.info("hello.world", model="nomic-embed-text")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() != ""
    payload = json.loads(captured.err.strip().splitlines()[-1])
    assert payload["event"] == "hello.world"
    assert payload["model"] == "nomic-embed-text"
