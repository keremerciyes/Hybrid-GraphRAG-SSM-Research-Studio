"""Unit tests for deterministic hashing and pipeline version generation."""

from __future__ import annotations

from pathlib import Path

from ssm_studio.ingestion.hashing import (
    compute_pipeline_version,
    sha256_bytes,
    sha256_file,
    sha256_text,
)


def test_sha256_helpers_are_deterministic(tmp_path: Path) -> None:
    payload = b"HiPPO -> S4 -> Mamba -> Mamba-2"
    file_path = tmp_path / "sample.bin"
    file_path.write_bytes(payload)

    assert sha256_bytes(payload) == sha256_file(file_path)
    assert len(sha256_file(file_path)) == 64
    assert sha256_text("a\r\nb\r\n") == sha256_text("a\nb\n")


def test_pipeline_version_changes_when_component_changes() -> None:
    v1 = compute_pipeline_version(
        parser_name="docling",
        parser_version="v1",
        chunker_version="v1",
        kg_prompt_version="kg_extract.v1",
    )
    v2 = compute_pipeline_version(
        parser_name="docling",
        parser_version="v1",
        chunker_version="v1",
        kg_prompt_version="kg_extract.v2",
    )
    assert v1 != v2
    assert v1.startswith("docling-v1:v1:kg_extract.v1:")
