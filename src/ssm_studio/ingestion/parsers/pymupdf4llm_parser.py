"""Fast pymupdf4llm PDF parser adapter with page provenance and parse caching."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, Self, cast

import anyio

from ssm_studio.core.config import cache_dir
from ssm_studio.core.contracts.documents import ChunkType, ParsedBlock, ParsedDocument
from ssm_studio.core.errors import ConfigurationError, ParseError

_MIN_TEXT_CHARS = 15


class _FitDoc(Protocol):
    is_encrypted: bool

    def __len__(self) -> int: ...
    def __enter__(self) -> Self: ...
    def __exit__(self, *args: object) -> None: ...


class _FitMod(Protocol):
    def open(self, filename: str) -> _FitDoc: ...


class PyMuPDF4LLMParser:
    """Fast dev/fallback PDF parser powered by pymupdf4llm (AGPL-3.0 extra)."""

    name = "pymupdf4llm"
    version = "v1"

    def __init__(self, *, cache_root: Path | None = None) -> None:
        self._cache_root = cache_root or cache_dir()

    def _cache_file(self, file_hash: str) -> Path:
        return self._cache_root / "parsed" / f"{file_hash}.{self.name}.{self.version}.json"

    def _parse_blocking(self, pdf_path: Path, file_hash: str) -> ParsedDocument:
        cache_file = self._cache_file(file_hash)
        if cache_file.exists():
            return ParsedDocument.model_validate_json(cache_file.read_text(encoding="utf-8"))

        try:
            import pymupdf  # noqa: PLC0415
            import pymupdf4llm  # noqa: PLC0415
        except ImportError as exc:
            raise ConfigurationError(
                "pymupdf4llm is not installed; run 'uv sync --extra pymupdf'"
            ) from exc

        try:
            fit_mod = cast(_FitMod, pymupdf)
            with fit_mod.open(str(pdf_path)) as pdf_doc:
                if pdf_doc.is_encrypted:
                    raise ParseError(f"NO_TEXT_LAYER: {pdf_path.name} is encrypted")
                page_count = max(1, len(pdf_doc))
            raw_pages = pymupdf4llm.to_markdown(str(pdf_path), page_chunks=True)
        except ParseError:
            raise
        except Exception as exc:
            raise ParseError(f"pymupdf4llm failed on {pdf_path.name}: {exc}") from exc

        blocks: list[ParsedBlock] = []
        markdown_parts: list[str] = []
        for idx, page_obj in enumerate(raw_pages):
            if not isinstance(page_obj, dict):
                continue
            text = str(page_obj.get("text", "")).replace("\r\n", "\n").strip()
            meta = page_obj.get("metadata", {})
            raw_page_num = (
                meta.get("page") or meta.get("page_number") or (idx + 1)
                if isinstance(meta, dict)
                else (idx + 1)
            )
            page_num = max(1, int(raw_page_num))
            if not text:
                continue
            blocks.append(
                ParsedBlock(
                    block_type=ChunkType.TEXT,
                    content=text,
                    page_number=page_num,
                    page_end=page_num,
                )
            )
            markdown_parts.append(text)

        full_markdown = "\n\n".join(markdown_parts).strip()
        if len(full_markdown) < _MIN_TEXT_CHARS:
            raise ParseError(f"NO_TEXT_LAYER: {pdf_path.name} has no extractable text")

        doc = ParsedDocument(
            title=pdf_path.stem.replace("_", " ").strip() or pdf_path.name,
            source_path=str(pdf_path),
            file_hash=file_hash,
            markdown=full_markdown,
            page_count=page_count,
            parser_name=self.name,
            parser_version=self.version,
            blocks=tuple(blocks),
            metadata={"page_chunks": True},
        )
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
        return doc

    async def parse(self, pdf_path: Path, *, file_hash: str) -> ParsedDocument:
        """Parse pdf_path in a worker thread with parse-artifact caching."""
        return await anyio.to_thread.run_sync(self._parse_blocking, pdf_path, file_hash)
