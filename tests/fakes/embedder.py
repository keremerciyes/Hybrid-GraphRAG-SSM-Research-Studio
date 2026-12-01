"""Deterministic in-memory fake embedders for hermetic unit, integration, and eval tests."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence

from ssm_studio.core.contracts.common import MAX_EMBEDDING_DIMENSIONS, EmbeddingFingerprint
from ssm_studio.core.errors import ProviderUnavailableError

_SSM_CONCEPT_GROUPS: tuple[tuple[str, ...], ...] = (
    ("hippo", "polynomial", "legendre", "laguerre", "memory", "projection", "measure"),
    ("s4", "dplr", "diagonal", "low-rank", "cauchy", "kernel", "vandermonde", "fourier"),
    ("s5", "mimo", "multi-input", "parallel", "scan", "blelloch", "diagonalized"),
    ("h3", "hungry", "shift", "multiplicative", "gating", "induction", "recall"),
    ("mamba", "selective", "input-dependent", "time-varying", "hardware-aware", "s6"),
    ("mamba-2", "mamba2", "ssd", "duality", "semiseparable", "structured", "tensor"),
    ("discretization", "zoh", "bilinear", "trapezoidal", "step", "delta", "continuous"),
    ("complexity", "linear", "subquadratic", "quadratic", "attention", "transformer"),
    ("stability", "eigenvalue", "hurwitz", "decay", "initialization", "norm"),
    ("sram", "hbm", "hardware", "fusion", "fused", "materialization", "overhead"),
    ("code", "pytorch", "module", "forward", "recurrent", "convolution", "fft"),
)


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


class ConceptSemanticEmbedder:
    """Deterministic 768-d semantic + lexical projection embedder for retrieval evals."""

    def __init__(
        self,
        dimensions: int = 768,
        *,
        provider: str = "fake",
        model: str = "concept-semantic-v1",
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
        """Return canonical embedding fingerprint."""
        return self._fingerprint

    def _project(self, text: str) -> list[float]:
        dims = self._fingerprint.dimensions
        vec = [0.0] * dims
        tokens = re.findall(r"[a-z0-9\-]+", text.casefold())
        # Reserve first 64 dims for domain concept buckets so paraphrases align strongly.
        for g_idx, group in enumerate(_SSM_CONCEPT_GROUPS):
            hits = sum(1 for tok in tokens if any(stem in tok for stem in group))
            if hits > 0:
                base = (g_idx * 4) % 64
                for offset in range(4):
                    vec[base + offset] += 3.0 * min(hits, 3)

        # Remaining dimensions hold hashed token + character trigram features.
        spread = max(1, dims - 64)
        for tok in tokens:
            h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest(), "big")
            vec[64 + (h % spread)] += 1.0
            if len(tok) >= 3:
                for i in range(len(tok) - 2):
                    tri = tok[i : i + 3]
                    th = int.from_bytes(
                        hashlib.blake2b(tri.encode("utf-8"), digest_size=4).digest(), "big"
                    )
                    vec[64 + (th % spread)] += 0.35

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed documents cleanly while tagging with document prefix."""
        out: list[list[float]] = []
        for text in texts:
            _ = self._document_prefix
            out.append(self._project(text))
        return out

    async def embed_query(self, text: str) -> list[float]:
        """Embed query into the same canonical concept space."""
        _ = self._query_prefix
        return self._project(text)


class FailingEmbedder:
    """Embedder test double simulating an offline local embedding endpoint."""

    def __init__(
        self,
        *,
        provider: str = "ollama",
        model: str = "nomic-embed-text",
        dimensions: int = 768,
    ) -> None:
        self._fingerprint = EmbeddingFingerprint(
            provider=provider,
            model=model,
            dimensions=dimensions,
            normalized=True,
        )

    @property
    def fingerprint(self) -> EmbeddingFingerprint:
        """Return canonical embedding fingerprint."""
        return self._fingerprint

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Raise ProviderUnavailableError to simulate offline embedder."""
        _ = texts
        raise ProviderUnavailableError("Embedding endpoint offline")

    async def embed_query(self, text: str) -> list[float]:
        """Raise ProviderUnavailableError to simulate offline embedder."""
        _ = text
        raise ProviderUnavailableError("Embedding endpoint offline")
