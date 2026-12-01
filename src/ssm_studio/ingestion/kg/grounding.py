"""Evidence-quote grounding verifying extracted KG edges against source chunks."""

from __future__ import annotations

from rapidfuzz import fuzz

from ssm_studio.core.contracts.kg import KGEdgeDraft

DEFAULT_MIN_GROUNDING_SCORE = 90.0
_MIN_FUZZY_QUOTE_LEN = 6


def _normalize_text(text: str) -> str:
    collapsed = " ".join(text.split())
    return collapsed.strip("`\"' ").casefold()


def ground_edge(
    edge: KGEdgeDraft,
    chunk_content: str,
    *,
    min_score: float = DEFAULT_MIN_GROUNDING_SCORE,
) -> tuple[bool, float]:
    """Return (accepted, score_0_to_1) verifying edge.evidence_quote exists in chunk_content."""
    norm_quote = _normalize_text(edge.evidence_quote)
    norm_chunk = _normalize_text(chunk_content)
    if not norm_quote or not norm_chunk:
        return False, 0.0
    if norm_quote in norm_chunk:
        return True, 1.0
    if len(norm_quote) < _MIN_FUZZY_QUOTE_LEN:
        return False, 0.0
    score = float(fuzz.partial_ratio(norm_quote, norm_chunk))
    return score >= min_score, score / 100.0
