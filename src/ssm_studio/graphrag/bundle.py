"""Deterministic citation assignment and ContextBundle assembly helpers."""

from __future__ import annotations

from collections.abc import Sequence

from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.protocols import TokenCounter
from ssm_studio.core.contracts.retrieval import (
    ChunkHit,
    Citation,
    ContextBundle,
    ContextItem,
    GraphFact,
)


def sort_hits_deterministic(hits: Sequence[ChunkHit]) -> tuple[ChunkHit, ...]:
    """Order chunk hits stably by (doc_title, page_number, chunk_id)."""
    return tuple(sorted(hits, key=lambda h: (h.doc_title, h.page_number, h.chunk_id)))


def sort_graph_facts(facts: Sequence[GraphFact]) -> tuple[GraphFact, ...]:
    """Order traversed graph facts stably for prompt KV-cache determinism."""
    return tuple(
        sorted(
            facts,
            key=lambda f: (
                f.hop,
                f.source_name or "",
                f.via_relation.value if f.via_relation else "",
                f.entity_name,
                f.entity_id,
            ),
        )
    )


def _hit_primary_score(hit: ChunkHit) -> float:
    return float(
        hit.scores.get("fused_rrf")
        or hit.scores.get("rrf")
        or hit.scores.get("graph_evidence")
        or 0.0
    )


def assign_citations(
    hits: Sequence[ChunkHit],
    token_counter: TokenCounter,
) -> tuple[ContextItem, ...]:
    """Assign deterministic [C1]..[Cn] citations ordered by (doc_title, page, chunk_id)."""
    ordered = sort_hits_deterministic(hits)
    items: list[ContextItem] = []
    for idx, hit in enumerate(ordered, start=1):
        citation = Citation(
            ref=f"C{idx}",
            chunk_id=hit.chunk_id,
            doc_id=hit.doc_id,
            doc_title=hit.doc_title,
            page=hit.page_number,
            section=hit.section_title,
            chunk_type=hit.chunk_type,
        )
        items.append(
            ContextItem(
                citation=citation,
                text=hit.content,
                origin=hit.origin,
                score=_hit_primary_score(hit),
                token_count=token_counter.count_text(hit.content),
            )
        )
    return tuple(items)


def assemble_bundle(
    *,
    items: Sequence[ContextItem],
    facts: Sequence[GraphFact],
    raw_tokens: int,
    pruner_profile: ModelProfileName | None = None,
    degraded: Sequence[str] = (),
) -> ContextBundle:
    """Re-index citations sequentially in deterministic order and wrap into ContextBundle."""
    sorted_items = sorted(
        items,
        key=lambda item: (
            item.citation.doc_title,
            item.citation.page,
            item.citation.chunk_id,
        ),
    )
    reindexed: list[ContextItem] = []
    for idx, item in enumerate(sorted_items, start=1):
        reindexed.append(
            item.model_copy(
                update={
                    "citation": item.citation.model_copy(update={"ref": f"C{idx}"}),
                }
            )
        )
    pruned_tokens = sum(item.token_count for item in reindexed)
    return ContextBundle(
        items=tuple(reindexed),
        facts=sort_graph_facts(facts),
        raw_tokens=raw_tokens,
        pruned_tokens=pruned_tokens,
        pruner_profile=pruner_profile,
        degraded=tuple(degraded),
    )
