"""Deterministic in-memory fake embedder for hermetic unit and eval tests."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence

from ssm_studio.core.contracts.common import MAX_EMBEDDING_DIMENSIONS, EmbeddingFingerprint


class HashEmbedder:
    """Deterministic SHA-256 hash embedder producing L2-normalized vectors."""

    def __init__(
        self,
        dimensions: int = 768,
        *,
        provider: str = "fake",
        model: str = "hash-embed-v1",
        query_prefix: str = "search_query: ",
        document_prefix: str = "search_document: ",
    ) -> None:
        if not 0 < dimensions <= MAX_EMBEDDING_DIMENSIONS:
            msg = f"dimensions must be in 1..{MAX_EMBEDDING_DIMENSIONS}, got {dimensions}"
            raise ValueError(msg)
        self._fingerprint = EmbeddingFingerprint(
            provider=provider,
            model=model,
            dimensions=dimensions,
            normalized=True,
        )
        self._query_prefix = query_prefix
        self._document_prefix = document_prefix

    @property
    def fingerprint(self) -> EmbeddingFingerprint:
        """Return canonical embedding fingerprint for this fake."""
        return self._fingerprint

    def _embed_text(self, text: str) -> list[float]:
        dims = self._fingerprint.dimensions
        raw: list[float] = []
        counter = 0
        while len(raw) < dims:
            digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
            for idx in range(0, len(digest), 2):
                if len(raw) >= dims:
                    break
                value = int.from_bytes(digest[idx : idx + 2], "big", signed=False)
                raw.append((value / 32767.5) - 1.0)
            counter += 1
        norm = math.sqrt(sum(v * v for v in raw)) or 1.0
        return [v / norm for v in raw]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed document chunks with the configured document prefix."""
        return [self._embed_text(f"{self._document_prefix}{text}") for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        """Embed a search query with the configured query prefix."""
        return self._embed_text(f"{self._query_prefix}{text}")
