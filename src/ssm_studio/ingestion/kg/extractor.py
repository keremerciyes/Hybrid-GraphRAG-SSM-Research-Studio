"""Structured offline Knowledge Graph extractor with budget guard and caching."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from ssm_studio.core.config import cache_dir
from ssm_studio.core.contracts.documents import ChunkType, StoredChunk
from ssm_studio.core.contracts.kg import (
    GroundedKGExtraction,
    KGEdgeDraft,
    KGExtractionOutput,
)
from ssm_studio.core.contracts.protocols import JsonCompleter
from ssm_studio.core.errors import BudgetExceededError, StructuredOutputError
from ssm_studio.ingestion.kg.grounding import DEFAULT_MIN_GROUNDING_SCORE, ground_edge

KG_PROMPT_VERSION = "kg_extract.v1"

_SKIP_SECTION_PREFIXES = (
    "references",
    "bibliography",
    "acknowledgment",
    "acknowledgement",
    "funding",
    "broader impact",
)

_MIN_INFORMATIVE_CHARS = 40

_STATIC_SYSTEM_PROMPT = """You are an academic Knowledge Graph extractor for State Space Model (SSM)
papers. Extract ONLY entities and directed relationships explicitly stated in the provided chunk.
Allowed entity_type: Paper, Architecture, Equation, Algorithm, CodeModule, Hyperparameter.
Allowed relation_type: EXTENDS, REPLACES, IMPLEMENTS, USES_EQUATION, COMPARED_TO.
For EVERY edge, supply an exact verbatim `evidence_quote` copied from the chunk text.
Do not invent entities, equations, or relations that are not supported by the chunk."""


def is_informative_chunk(chunk: StoredChunk) -> bool:
    """Return True if chunk carries signal worth KG extraction."""
    section = (chunk.section_title or "").strip().casefold()
    if any(section.startswith(prefix) for prefix in _SKIP_SECTION_PREFIXES):
        return False
    if chunk.chunk_type == ChunkType.EQUATION:
        return True
    return len(chunk.content.strip()) >= _MIN_INFORMATIVE_CHARS


class BudgetTracker:
    """Tracks token and estimated USD spend across a KG extraction run."""

    def __init__(
        self,
        *,
        max_usd: float = 0.50,
        max_tokens: int = 500_000,
        input_usd_per_1m: float = 0.10,
        output_usd_per_1m: float = 0.40,
    ) -> None:
        self._max_usd = max_usd
        self._max_tokens = max_tokens
        self._input_rate = input_usd_per_1m / 1_000_000.0
        self._output_rate = output_usd_per_1m / 1_000_000.0
        self.tokens_used = 0
        self.usd_spent = 0.0

    def check_can_spend(self, estimated_prompt_tokens: int) -> None:
        """Raise BudgetExceededError before an LLM call if budget would be exceeded."""
        if self.tokens_used + estimated_prompt_tokens > self._max_tokens:
            raise BudgetExceededError(
                f"KG token budget exceeded: used={self.tokens_used}, "
                f"next={estimated_prompt_tokens}, max={self._max_tokens}"
            )
        if self._max_usd > 0 and self.usd_spent >= self._max_usd:
            raise BudgetExceededError(
                f"KG USD budget exceeded: spent=${self.usd_spent:.4f}, max=${self._max_usd:.4f}"
            )

    def record(self, prompt_tokens: int, completion_tokens: int) -> float:
        """Record actual usage and return incremental USD cost."""
        self.tokens_used += max(0, prompt_tokens) + max(0, completion_tokens)
        cost = (prompt_tokens * self._input_rate) + (completion_tokens * self._output_rate)
        self.usd_spent += cost
        return cost


class StructuredKGExtractor:
    """Extracts schema-validated, evidence-grounded KG facts from chunks."""

    prompt_version = KG_PROMPT_VERSION

    def __init__(
        self,
        completer: JsonCompleter,
        *,
        budget: BudgetTracker | None = None,
        cache_root: Path | None = None,
        min_grounding_score: float = DEFAULT_MIN_GROUNDING_SCORE,
    ) -> None:
        self._completer = completer
        self._budget = budget or BudgetTracker()
        self._cache_root = cache_root or cache_dir()
        self._min_grounding_score = min_grounding_score
        self._schema: dict[str, object] = json.loads(
            json.dumps(KGExtractionOutput.model_json_schema(), sort_keys=True)
        )

    def _cache_file(self, content_hash: str) -> Path:
        safe_model = self._completer.model_name.replace("/", "_").replace(":", "_")
        return (
            self._cache_root
            / "kg_cache"
            / f"{content_hash}.{self.prompt_version}.{safe_model}.json"
        )

    async def extract(self, chunk: StoredChunk) -> GroundedKGExtraction:
        """Extract and ground entities and edges for one StoredChunk."""
        cache_file = self._cache_file(chunk.content_hash)
        if cache_file.exists():
            cached = GroundedKGExtraction.model_validate_json(
                cache_file.read_text(encoding="utf-8")
            )
            return cached.model_copy(update={"chunk_id": chunk.id})

        self._budget.check_can_spend(chunk.token_count + 256)
        user_prompt = (
            f"Section: {chunk.section_title or 'Unknown'}\n"
            f"Page: {chunk.page_number}\n"
            f"ChunkType: {chunk.chunk_type.value}\n"
            f"Content:\n{chunk.content}"
        )
        raw_json, prompt_tokens, completion_tokens = await self._completer.complete_json(
            system_prompt=_STATIC_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=self._schema,
        )
        cost = self._budget.record(prompt_tokens, completion_tokens)

        try:
            parsed = KGExtractionOutput.model_validate_json(raw_json)
        except ValidationError as exc:
            raise StructuredOutputError(f"Invalid KG extraction JSON: {exc}") from exc

        accepted: list[KGEdgeDraft] = []
        dropped: list[KGEdgeDraft] = []
        for edge in parsed.edges:
            ok, _ = ground_edge(
                edge,
                chunk.content,
                min_score=self._min_grounding_score,
            )
            if ok:
                accepted.append(edge)
            else:
                dropped.append(edge)

        result = GroundedKGExtraction(
            chunk_id=chunk.id,
            entities=parsed.entities,
            accepted_edges=tuple(accepted),
            dropped_edges=tuple(dropped),
            extractor_model=self._completer.model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_usd=cost,
        )
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        return result
