"""Unit tests for KG grounding, alias/similarity resolution, budget guard, and extractor."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ssm_studio.core.contracts.documents import ChunkType, StoredChunk
from ssm_studio.core.contracts.kg import (
    KGEdgeDraft,
    KGEntityDraft,
    KGEntityRecord,
    KGEntityType,
    KGRelationType,
)
from ssm_studio.core.errors import BudgetExceededError
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.extractor import (
    BudgetTracker,
    StructuredKGExtractor,
    is_informative_chunk,
)
from ssm_studio.ingestion.kg.grounding import ground_edge
from ssm_studio.ingestion.kg.resolver import EntityResolver, normalize_entity_name
from tests.fakes.embedder import HashEmbedder
from tests.fakes.llm import ScriptedChatProvider


def _stored_chunk(
    content: str,
    *,
    section: str = "3. State Space Duality",
    chunk_type: ChunkType = ChunkType.TEXT,
) -> StoredChunk:
    return StoredChunk(
        id="c-1",
        doc_id="d-1",
        chunk_index=0,
        content=content,
        content_hash=sha256_text(content),
        page_number=4,
        section_title=section,
        chunk_type=chunk_type,
        token_count=max(1, len(content) // 4),
    )


def test_grounding_accepts_verbatim_and_whitespace_drift_drops_hallucination() -> None:
    chunk = (
        "Mamba-2 introduces the State Space Duality (SSD) framework extending selective "
        "state space models from Mamba with block-diagonal semiseparable matrices."
    )
    exact = KGEdgeDraft(
        source_name="Mamba-2",
        source_type=KGEntityType.ARCHITECTURE,
        target_name="Mamba",
        target_type=KGEntityType.ARCHITECTURE,
        relation_type=KGRelationType.EXTENDS,
        evidence_quote="State Space Duality (SSD) framework extending selective state space models",
    )
    ok_exact, score_exact = ground_edge(exact, chunk)
    assert ok_exact
    assert score_exact == 1.0

    # Minor punctuation/whitespace difference still passes >= 0.90
    noisy = exact.model_copy(
        update={
            "evidence_quote": (
                "State Space Duality SSD framework extending selective state space models"
            )
        }
    )
    ok_noisy, score_noisy = ground_edge(noisy, chunk)
    assert ok_noisy
    assert score_noisy >= 0.90

    hallucinated = exact.model_copy(
        update={"evidence_quote": "Mamba-2 completely replaces multi-head attention with FFT."}
    )
    ok_bad, score_bad = ground_edge(hallucinated, chunk)
    assert not ok_bad
    assert score_bad < 0.90


async def test_entity_resolver_handles_aliases_and_embedding_review() -> None:
    embedder = HashEmbedder(dimensions=768)
    vec_mamba2 = tuple(await embedder.embed_documents(["Mamba-2 structured state space duality"]))
    existing = [
        KGEntityRecord(
            id="e-mamba2",
            name="Mamba-2",
            normalized_name=normalize_entity_name("Mamba-2"),
            entity_type=KGEntityType.ARCHITECTURE,
            aliases=("SSD", "Mamba 2"),
            embedding=tuple(vec_mamba2[0]),
        )
    ]
    resolver = EntityResolver(merge_threshold=0.92)

    # Normalized exact match: "Mamba2" -> "mamba2"
    exact_match = resolver.resolve(
        KGEntityDraft(name="Mamba2", entity_type=KGEntityType.ARCHITECTURE),
        existing,
    )
    assert exact_match.resolution == "exact"
    assert exact_match.matched_entity is not None

    # Alias match: "SSD"
    alias_match = resolver.resolve(
        KGEntityDraft(name="SSD", entity_type=KGEntityType.ARCHITECTURE),
        existing,
    )
    assert alias_match.resolution == "alias"
    assert alias_match.matched_entity is not None

    # Embedding similarity >= threshold flags for review rather than auto-merging
    review_match = resolver.resolve(
        KGEntityDraft(name="State Space Dual Layer", entity_type=KGEntityType.ARCHITECTURE),
        existing,
        candidate_embedding=vec_mamba2[0],
    )
    assert review_match.resolution == "embedding_review"
    assert review_match.similarity >= 0.92


def test_is_informative_chunk_skips_references_and_keeps_equations() -> None:
    assert not is_informative_chunk(
        _stored_chunk("[1] Gu et al. Efficiently Modeling Long Sequences.", section="References")
    )
    assert not is_informative_chunk(_stored_chunk("Short.", section="Introduction"))
    assert is_informative_chunk(
        _stored_chunk("$$y = Cx$$", section="Method", chunk_type=ChunkType.EQUATION)
    )


def test_budget_tracker_raises_before_exceeding_limits() -> None:
    tracker = BudgetTracker(max_usd=0.01, max_tokens=100)
    tracker.check_can_spend(60)
    tracker.record(60, 20)
    with pytest.raises(BudgetExceededError):
        tracker.check_can_spend(30)


async def test_structured_kg_extractor_filters_ungrounded_and_caches(tmp_path: Path) -> None:
    chunk = _stored_chunk(
        "Mamba-2 uses the SSD algorithm which relies on the semiseparable equation Eq. (4)."
    )
    payload = json.dumps(
        {
            "entities": [
                {"name": "Mamba-2", "entity_type": "Architecture", "aliases": ["Mamba2"]},
                {"name": "SSD", "entity_type": "Algorithm", "aliases": []},
            ],
            "edges": [
                {
                    "source_name": "Mamba-2",
                    "source_type": "Architecture",
                    "target_name": "SSD",
                    "target_type": "Algorithm",
                    "relation_type": "IMPLEMENTS",
                    "weight": 0.95,
                    "evidence_quote": "Mamba-2 uses the SSD algorithm",
                },
                {
                    "source_name": "Mamba-2",
                    "source_type": "Architecture",
                    "target_name": "Transformer",
                    "target_type": "Architecture",
                    "relation_type": "REPLACES",
                    "weight": 0.9,
                    "evidence_quote": "Completely invented quote absent from paper text.",
                },
            ],
        }
    )
    fake_llm = ScriptedChatProvider([payload], model_name="gemini-2.5-flash-lite")
    extractor = StructuredKGExtractor(fake_llm, cache_root=tmp_path / "cache")

    res1 = await extractor.extract(chunk)
    res2 = await extractor.extract(chunk)

    assert len(res1.entities) == 2
    assert len(res1.accepted_edges) == 1
    assert len(res1.dropped_edges) == 1
    assert len(fake_llm.calls) == 1  # second call served from disk cache
    assert res2.accepted_edges == res1.accepted_edges
