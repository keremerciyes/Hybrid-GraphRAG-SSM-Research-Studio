"""Deterministic hashing and pipeline version calculation."""

from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_bytes(data: bytes) -> str:
    """Return lowercase 64-char SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file using chunked reads."""
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(65_536):
            hasher.update(block)
    return hasher.hexdigest()


def sha256_text(text: str) -> str:
    """Compute SHA-256 of LF-normalized UTF-8 text."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def compute_pipeline_version(
    *,
    parser_name: str,
    parser_version: str,
    chunker_version: str,
    kg_prompt_version: str,
) -> str:
    """Compute deterministic composite pipeline version identifier."""
    payload = "|".join([parser_name, parser_version, chunker_version, kg_prompt_version])
    short_hash = sha256_text(payload)[:12]
    return f"{parser_name}-{parser_version}:{chunker_version}:{kg_prompt_version}:{short_hash}"
