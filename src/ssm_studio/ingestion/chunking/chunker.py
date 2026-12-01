"""Math- and code-aware chunker preserving atomic blocks and page provenance."""

from __future__ import annotations

from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkMetadataValue,
    ChunkType,
    ParsedBlock,
    ParsedDocument,
)
from ssm_studio.ingestion.chunking.blocks import tokenize_markdown_blocks
from ssm_studio.ingestion.hashing import sha256_text

CHUNKER_VERSION = "v1"
_SPECIAL_TYPES = frozenset(
    {ChunkType.EQUATION, ChunkType.TABLE, ChunkType.CODE, ChunkType.PSEUDOCODE}
)


def estimate_tokens(text: str) -> int:
    """Deterministic lightweight token estimator."""
    return max(1, (len(text) + 3) // 4)


def _split_oversized_prose(text: str, max_tokens: int) -> list[str]:
    max_chars = max(32, max_tokens * 4)
    if len(text) <= max_chars:
        return [text]
    words = text.split()
    pieces: list[str] = []
    current: list[str] = []
    cur_len = 0
    for word in words:
        added = len(word) + (1 if current else 0)
        if current and cur_len + added > max_chars:
            pieces.append(" ".join(current))
            current = [word]
            cur_len = len(word)
        else:
            current.append(word)
            cur_len += added
    if current:
        pieces.append(" ".join(current))
    return pieces


def _buffer_chunk_type(blocks: list[ParsedBlock]) -> ChunkType:
    types = {b.block_type for b in blocks}
    for preferred in (
        ChunkType.EQUATION,
        ChunkType.PSEUDOCODE,
        ChunkType.CODE,
        ChunkType.TABLE,
    ):
        if preferred in types:
            return preferred
    return ChunkType.TEXT


class MathAwareChunker:
    """Packs atomic blocks into bounded chunks without ever splitting math/tables/code."""

    version = CHUNKER_VERSION

    def __init__(self, *, max_tokens: int = 350) -> None:
        self._max_tokens = max(64, max_tokens)

    def _expand_blocks(self, doc: ParsedDocument) -> list[ParsedBlock]:
        raw_blocks = (
            doc.blocks
            if doc.blocks
            else (
                ParsedBlock(
                    block_type=ChunkType.TEXT,
                    content=doc.markdown,
                    page_number=1,
                    page_end=doc.page_count,
                ),
            )
        )
        atomic_blocks: list[ParsedBlock] = []
        current_section: str | None = None
        for blk in raw_blocks:
            tokenized = tokenize_markdown_blocks(
                blk.content,
                page_number=blk.page_number,
                page_end=blk.page_end,
                initial_section=blk.section_title or current_section,
            )
            for item in tokenized:
                if item.section_title:
                    current_section = item.section_title
                atomic_blocks.append(item)
        return atomic_blocks

    def _build_draft(self, chunk_index: int, blocks: list[ParsedBlock]) -> ChunkDraft:
        content = "\n\n".join(b.content for b in blocks)
        eq_labels: list[str] = []
        for blk in blocks:
            for lbl in blk.equation_labels:
                if lbl not in eq_labels:
                    eq_labels.append(lbl)
        section = next((b.section_title for b in reversed(blocks) if b.section_title), None)
        page_start = blocks[0].page_number
        page_end = max(b.page_end or b.page_number for b in blocks)
        metadata: dict[str, ChunkMetadataValue] = {}
        if eq_labels:
            metadata["equation_labels"] = eq_labels
        return ChunkDraft(
            chunk_index=chunk_index,
            content=content,
            content_hash=sha256_text(content),
            page_number=page_start,
            page_end=page_end,
            section_title=section,
            chunk_type=_buffer_chunk_type(blocks),
            token_count=estimate_tokens(content),
            metadata=metadata,
        )

    def chunk(self, doc: ParsedDocument) -> list[ChunkDraft]:
        """Convert a ParsedDocument into ordered ChunkDraft objects."""
        atomic_blocks = self._expand_blocks(doc)
        drafts: list[ChunkDraft] = []
        buffer: list[ParsedBlock] = []
        buf_tokens = 0

        def flush() -> None:
            nonlocal buffer, buf_tokens
            if buffer:
                drafts.append(self._build_draft(len(drafts), buffer))
                buffer = []
                buf_tokens = 0

        for blk in atomic_blocks:
            blk_tokens = estimate_tokens(blk.content)
            if blk.block_type in _SPECIAL_TYPES and blk_tokens > self._max_tokens:
                flush()
                drafts.append(self._build_draft(len(drafts), [blk]))
                continue

            if blk.block_type == ChunkType.TEXT and blk_tokens > self._max_tokens:
                flush()
                for part in _split_oversized_prose(blk.content, self._max_tokens):
                    part_blk = blk.model_copy(update={"content": part})
                    drafts.append(self._build_draft(len(drafts), [part_blk]))
                continue

            if blk.is_heading and buffer:
                flush()

            if buffer and buf_tokens + blk_tokens > self._max_tokens:
                flush()

            buffer.append(blk)
            buf_tokens += blk_tokens

        flush()
        return drafts
