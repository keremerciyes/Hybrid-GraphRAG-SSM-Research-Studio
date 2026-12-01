"""Entity canonicalization, alias matching, and similarity-based review flagging."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from ssm_studio.core.contracts.kg import (
    EntityMatchCandidate,
    KGEntityDraft,
    KGEntityRecord,
)

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_entity_name(name: str) -> str:
    """Canonicalize entity name across hyphens, spaces, and casing (e.g. Mamba-2 -> mamba2)."""
    stripped = _NON_ALNUM_RE.sub("", name.casefold())
    if stripped:
        return stripped
    return " ".join(name.casefold().split())


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class EntityResolver:
    """Resolves extracted entity candidates against existing KG entities."""

    def __init__(self, *, merge_threshold: float = 0.92) -> None:
        self._merge_threshold = merge_threshold

    def resolve(
        self,
        candidate: KGEntityDraft,
        existing: Sequence[KGEntityRecord],
        *,
        candidate_embedding: Sequence[float] | None = None,
    ) -> EntityMatchCandidate:
        """Resolve by exact normalized name, alias overlap, or similarity review flag."""
        cand_norm = normalize_entity_name(candidate.name)
        cand_aliases = {normalize_entity_name(a) for a in candidate.aliases}
        same_type = [ent for ent in existing if ent.entity_type == candidate.entity_type]

        for ent in same_type:
            if ent.normalized_name == cand_norm:
                return EntityMatchCandidate(
                    matched_entity=ent,
                    resolution="exact",
                    similarity=1.0,
                )

        for ent in same_type:
            ent_aliases = {normalize_entity_name(a) for a in ent.aliases}
            if (
                cand_norm in ent_aliases
                or ent.normalized_name in cand_aliases
                or bool(cand_aliases & ent_aliases)
            ):
                return EntityMatchCandidate(
                    matched_entity=ent,
                    resolution="alias",
                    similarity=1.0,
                )

        best_ent: KGEntityRecord | None = None
        best_sim = 0.0
        if candidate_embedding is not None:
            for ent in same_type:
                if ent.embedding is None:
                    continue
                sim = cosine_similarity(candidate_embedding, ent.embedding)
                if sim > best_sim:
                    best_sim = sim
                    best_ent = ent

        if best_ent is not None and best_sim >= self._merge_threshold:
            return EntityMatchCandidate(
                matched_entity=best_ent,
                resolution="embedding_review",
                similarity=best_sim,
            )

        return EntityMatchCandidate(
            matched_entity=None,
            resolution="new",
            similarity=best_sim,
        )
