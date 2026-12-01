"""Canonical embedding space guard and Embedder builder."""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from ssm_studio.core.config import EmbeddingSettings
from ssm_studio.core.contracts.common import EmbeddingFingerprint
from ssm_studio.core.contracts.protocols import Embedder, GraphStore
from ssm_studio.llm.providers.openai_compat import OpenAICompatEmbedder


class FingerprintGuardedEmbedder:
    """Wraps any Embedder and verifies its fingerprint against GraphStore before embedding."""

    def __init__(self, inner: Embedder, store: GraphStore) -> None:
        self._inner = inner
        self._store = store
        self._verified = False

    @property
    def fingerprint(self) -> EmbeddingFingerprint:
        """Return canonical embedding fingerprint of the inner embedder."""
        return self._inner.fingerprint

    async def verify_startup(self) -> None:
        """Verify active corpus embedding space matches this embedder's fingerprint."""
        await self._store.ensure_embedding_space(self._inner.fingerprint)
        self._verified = True

    async def _ensure_verified(self) -> None:
        if not self._verified:
            await self.verify_startup()

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Verify embedding space fingerprint once, then embed documents."""
        await self._ensure_verified()
        return await self._inner.embed_documents(texts)

    async def embed_query(self, text: str) -> list[float]:
        """Verify embedding space fingerprint once, then embed query."""
        await self._ensure_verified()
        return await self._inner.embed_query(text)


def build_embedder(
    settings: EmbeddingSettings,
    *,
    store: GraphStore | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> Embedder:
    """Construct the configured OpenAICompatEmbedder, optionally guarded by GraphStore."""
    inner = OpenAICompatEmbedder(settings, http_client=http_client)
    if store is not None:
        return FingerprintGuardedEmbedder(inner, store)
    return inner
