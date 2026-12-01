"""Two-stage extractive ContextPruner: deterministic dedup + MMR + LOCAL_FAST verbatim select."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence

from pydantic import Field

from ssm_studio.core.contracts.common import ModelProfileName, StrictContract
from ssm_studio.core.contracts.protocols import TokenCounter
from ssm_studio.core.contracts.retrieval import (
    ChunkHit,
    ContextBundle,
    ContextItem,
    RetrievalResult,
)
from ssm_studio.core.errors import LLMError
from ssm_studio.core.logs import get_logger
from ssm_studio.graphrag.bundle import assemble_bundle, assign_citations, sort_graph_facts
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder, PromptBuildInput

_TOKEN_RE = re.compile(r"[a-z0-9_\\]+")
_WS_RE = re.compile(r"\s+")
_ATOMIC_PATTERN = re.compile(
    r"(\$\$.*?\$\$|\\begin\{(?:align\*?|equation\*?|gather\*?)\}.*?\\end\{(?:align\*?|equation\*?|gather\*?)\}|```.*?```)",
    re.DOTALL,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9$\\])")
_DEFAULT_DEDUP_THRESHOLD = 0.95
_DEFAULT_MMR_LAMBDA = 0.7


class PrunerConfig(StrictContract):
    """Configuration for deterministic dedup/MMR and extractive LLM selection."""

    profile: ModelProfileName = ModelProfileName.LOCAL_FAST
    dedup_threshold: float = Field(default=_DEFAULT_DEDUP_THRESHOLD, gt=0.0, le=1.0)
    mmr_lambda: float = Field(default=_DEFAULT_MMR_LAMBDA, ge=0.0, le=1.0)
    mmr_candidate_limit: int = Field(default=12, ge=1, le=50)


class SelectedSpan(StrictContract):
    """Single citation selection emitted by LOCAL_FAST extractive pruner."""

    ref: str = Field(min_length=2)
    keep_all: bool = False
    verbatim_spans: tuple[str, ...] = ()


class ExtractivePruneSelection(StrictContract):
    """Structured output schema for extractive pruning (no paraphrasing allowed)."""

    selections: tuple[SelectedSpan, ...] = ()


def _bow_vector(text: str) -> Counter[str]:
    return Counter(_TOKEN_RE.findall(text.casefold()))


def _cosine_bow(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _deduplicate_hits(hits: Sequence[ChunkHit], *, threshold: float) -> list[ChunkHit]:
    kept: list[ChunkHit] = []
    kept_vecs: list[Counter[str]] = []
    for hit in hits:
        vec = _bow_vector(hit.content)
        if any(_cosine_bow(vec, prev) > threshold for prev in kept_vecs):
            continue
        kept.append(hit)
        kept_vecs.append(vec)
    return kept


def _mmr_select(
    hits: Sequence[ChunkHit],
    *,
    query_text: str,
    mmr_lambda: float,
    limit: int,
) -> list[ChunkHit]:
    if len(hits) <= limit:
        return list(hits)
    q_vec = _bow_vector(query_text)
    hit_vecs = [_bow_vector(h.content) for h in hits]
    base_rel = [
        float(h.scores.get("fused_rrf") or h.scores.get("rrf") or 0.0)
        + (0.15 * _cosine_bow(q_vec, vec))
        for h, vec in zip(hits, hit_vecs, strict=True)
    ]

    selected_idx: list[int] = []
    remaining = list(range(len(hits)))
    while remaining and len(selected_idx) < limit:
        best_idx = remaining[0]
        best_score = -float("inf")
        for idx in remaining:
            div_penalty = (
                max(_cosine_bow(hit_vecs[idx], hit_vecs[s]) for s in selected_idx)
                if selected_idx
                else 0.0
            )
            mmr = (mmr_lambda * base_rel[idx]) - ((1.0 - mmr_lambda) * div_penalty)
            if mmr > best_score:
                best_score = mmr
                best_idx = idx
        selected_idx.append(best_idx)
        remaining.remove(best_idx)
    return [hits[idx] for idx in selected_idx]


def _split_extractive_units(text: str) -> list[str]:
    """Split chunk into verbatim units while keeping equations and code fences atomic."""
    units: list[str] = []
    pos = 0
    for match in _ATOMIC_PATTERN.finditer(text):
        prose = text[pos : match.start()].strip()
        if prose:
            units.extend(s.strip() for s in _SENTENCE_SPLIT_RE.split(prose) if s.strip())
        atomic = match.group(0).strip()
        if atomic:
            units.append(atomic)
        pos = match.end()
    tail = text[pos:].strip()
    if tail:
        units.extend(s.strip() for s in _SENTENCE_SPLIT_RE.split(tail) if s.strip())
    return units or ([text.strip()] if text.strip() else [])


def _find_verbatim_match(candidate: str, source: str) -> str | None:
    """Return exact verbatim span from source if candidate matches strictly or modulo whitespace."""
    cleaned = candidate.strip()
    if not cleaned:
        return None
    if cleaned in source:
        return cleaned
    norm_source = _WS_RE.sub(" ", source)
    norm_cand = _WS_RE.sub(" ", cleaned)
    if norm_cand in norm_source:
        # Allow flexible whitespace inside source so returned text stays verbatim.
        escaped = r"\s+".join(re.escape(part) for part in cleaned.split())
        match = re.search(escaped, source)
        if match is not None:
            return match.group(0)
    return None


def _score_unit(unit: str, *, query_tokens: set[str], parent_score: float) -> float:
    unit_tokens = set(_TOKEN_RE.findall(unit.casefold()))
    overlap = len(query_tokens & unit_tokens) / max(1, len(query_tokens))
    math_bonus = 0.25 if ("$$" in unit or "\\begin{" in unit or "```" in unit) else 0.0
    return overlap + math_bonus + (0.2 * parent_score)


class ContextPruner:
    """Reduces retrieved context tokens while preserving citations and equations verbatim."""

    def __init__(
        self,
        *,
        token_counter: TokenCounter,
        gateway: ModelGateway | None = None,
        prompt_builder: PromptBuilder | None = None,
        config: PrunerConfig | None = None,
    ) -> None:
        self._token_counter = token_counter
        self._gateway = gateway
        self._prompt_builder = prompt_builder or PromptBuilder()
        self._config = config or PrunerConfig()
        self._logger = get_logger(__name__)

    def _deterministic_extractive(
        self,
        *,
        query_text: str,
        candidates: Sequence[ContextItem],
        max_tokens: int,
    ) -> list[ContextItem]:
        query_tokens = set(_TOKEN_RE.findall(query_text.casefold()))
        prioritized = sorted(
            candidates,
            key=lambda item: (-item.score, item.citation.chunk_id),
        )
        chosen_spans: dict[str, list[str]] = {c.citation.chunk_id: [] for c in prioritized}
        used_tokens = 0

        # Pass 1: pick the single highest-scoring verbatim unit per candidate in relevance order
        # so top-ranked gold citations stay represented before lower-ranked chunks spend budget.
        ranked_by_item: list[tuple[ContextItem, list[tuple[float, str]]]] = []
        for item in prioritized:
            units = _split_extractive_units(item.text)
            scored = sorted(
                (
                    (_score_unit(u, query_tokens=query_tokens, parent_score=item.score), u)
                    for u in units
                ),
                key=lambda pair: pair[0],
                reverse=True,
            )
            ranked_by_item.append((item, scored))

        for item, scored_units in ranked_by_item:
            if not scored_units:
                continue
            top_unit = scored_units[0][1]
            tok = self._token_counter.count_text(top_unit)
            if used_tokens + tok <= max_tokens or used_tokens == 0:
                chosen_spans[item.citation.chunk_id].append(top_unit)
                used_tokens += tok

        # Pass 2: greedily add remaining high-scoring units if budget remains.
        extras: list[tuple[float, ContextItem, str]] = []
        for item, scored_units in ranked_by_item:
            for score, unit in scored_units[1:]:
                extras.append((score, item, unit))
        extras.sort(key=lambda entry: entry[0], reverse=True)
        for _, item, unit in extras:
            tok = self._token_counter.count_text(unit)
            if used_tokens + tok > max_tokens:
                continue
            chosen_spans[item.citation.chunk_id].append(unit)
            used_tokens += tok

        out: list[ContextItem] = []
        for item in candidates:
            spans = chosen_spans[item.citation.chunk_id]
            if not spans:
                continue
            joined = "\n".join(spans)
            out.append(
                item.model_copy(
                    update={
                        "text": joined,
                        "token_count": self._token_counter.count_text(joined),
                    }
                )
            )
        return out

    def _apply_llm_selections(
        self,
        *,
        selections: ExtractivePruneSelection,
        temp_by_ref: dict[str, ContextItem],
        max_tokens: int,
    ) -> list[ContextItem]:
        out: list[ContextItem] = []
        used_tokens = 0
        seen_refs: set[str] = set()
        for sel in selections.selections:
            ref_key = sel.ref.strip().lstrip("[").rstrip("]")
            if ref_key in seen_refs or ref_key not in temp_by_ref:
                continue
            item = temp_by_ref[ref_key]
            if sel.keep_all:
                tok = item.token_count
                if used_tokens + tok <= max_tokens or not out:
                    out.append(item)
                    used_tokens += tok
                    seen_refs.add(ref_key)
                continue

            verified: list[str] = []
            for span in sel.verbatim_spans:
                matched = _find_verbatim_match(span, item.text)
                if matched is not None and matched not in verified:
                    verified.append(matched)
            if not verified:
                continue
            joined = "\n".join(verified)
            tok = self._token_counter.count_text(joined)
            if used_tokens + tok > max_tokens and out:
                continue
            out.append(item.model_copy(update={"text": joined, "token_count": tok}))
            used_tokens += tok
            seen_refs.add(ref_key)
        return out

    async def prune(
        self,
        query_text: str,
        retrieval: RetrievalResult,
        *,
        max_tokens: int = 1500,
    ) -> ContextBundle:
        """Prune retrieval hits into a compact verbatim ContextBundle under max_tokens."""
        degraded = list(retrieval.degraded)
        raw_tokens = sum(self._token_counter.count_text(hit.content) for hit in retrieval.hits)
        if not retrieval.hits:
            return assemble_bundle(
                items=(),
                facts=retrieval.facts,
                raw_tokens=0,
                pruner_profile=None,
                degraded=degraded,
            )

        deduped = _deduplicate_hits(retrieval.hits, threshold=self._config.dedup_threshold)
        mmr_hits = _mmr_select(
            deduped,
            query_text=query_text,
            mmr_lambda=self._config.mmr_lambda,
            limit=self._config.mmr_candidate_limit,
        )
        temp_items = assign_citations(mmr_hits, self._token_counter)
        temp_by_ref = {item.citation.ref: item for item in temp_items}

        if self._gateway is None:
            degraded.append("pruner_deterministic_only")
            selected = self._deterministic_extractive(
                query_text=query_text,
                candidates=temp_items,
                max_tokens=max_tokens,
            )
            return assemble_bundle(
                items=selected,
                facts=retrieval.facts,
                raw_tokens=raw_tokens,
                pruner_profile=None,
                degraded=tuple(dict.fromkeys(degraded)),
            )

        schema = ExtractivePruneSelection.model_json_schema()
        prompt = self._prompt_builder.build(
            PromptBuildInput(
                template_name="pruner.v1",
                user_query=query_text,
                output_schema=schema,
                context_items=temp_items,
                graph_facts=sort_graph_facts(retrieval.facts),
            )
        )
        try:
            selection, result = await self._gateway.chat_structured(
                profile=self._config.profile,
                prompt=prompt,
                response_model=ExtractivePruneSelection,
            )
            degraded.extend(result.degraded)
            applied = self._apply_llm_selections(
                selections=selection,
                temp_by_ref=temp_by_ref,
                max_tokens=max_tokens,
            )
            if not applied:
                degraded.append("pruner_llm_empty_fallback")
                applied = self._deterministic_extractive(
                    query_text=query_text,
                    candidates=temp_items,
                    max_tokens=max_tokens,
                )
                return assemble_bundle(
                    items=applied,
                    facts=retrieval.facts,
                    raw_tokens=raw_tokens,
                    pruner_profile=None,
                    degraded=tuple(dict.fromkeys(degraded)),
                )
            return assemble_bundle(
                items=applied,
                facts=retrieval.facts,
                raw_tokens=raw_tokens,
                pruner_profile=self._config.profile,
                degraded=tuple(dict.fromkeys(degraded)),
            )
        except LLMError as exc:
            self._logger.warning("pruner.llm_fallback", code=exc.code, error=str(exc))
            degraded.append(f"pruner_llm_fallback:{exc.code}")
            fallback_items = self._deterministic_extractive(
                query_text=query_text,
                candidates=temp_items,
                max_tokens=max_tokens,
            )
            return assemble_bundle(
                items=fallback_items,
                facts=retrieval.facts,
                raw_tokens=raw_tokens,
                pruner_profile=None,
                degraded=tuple(dict.fromkeys(degraded)),
            )
