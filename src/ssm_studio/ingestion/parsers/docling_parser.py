"""Docling PDF parser with formula enrichment and parse artifact caching."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal, Protocol, cast

import anyio

from ssm_studio.core.config import cache_dir
from ssm_studio.core.contracts.documents import ChunkType, ParsedBlock, ParsedDocument
from ssm_studio.core.errors import ConfigurationError, ParseError

_MIN_TEXT_CHARS = 20


class _DoclingExportable(Protocol):
    def export_to_markdown(self) -> str: ...


class _DoclingResult(Protocol):
    @property
    def document(self) -> _DoclingExportable: ...


class DoclingConverter(Protocol):
    """Minimal structural protocol over docling.document_converter.DocumentConverter."""

    def convert(self, source: str) -> _DoclingResult: ...


def _split_pages_from_markdown(markdown: str) -> tuple[ParsedBlock, ...]:
    lines = markdown.replace("\r\n", "\n").splitlines()
    if not lines:
        return ()
    return (
        ParsedBlock(
            block_type=ChunkType.TEXT,
            content="\n".join(lines),
            page_number=1,
            page_end=1,
        ),
    )


class DoclingParser:
    """High-fidelity MIT-licensed PDF parser with optional LaTeX formula enrichment."""

    name = "docling"
    version = "v1"

    def __init__(
        self,
        *,
        device: Literal["cpu", "cuda"] = "cpu",
        do_formula_enrichment: bool = True,
        cache_root: Path | None = None,
        converter_factory: Callable[[], DoclingConverter] | None = None,
    ) -> None:
        self._device = device
        self._do_formula_enrichment = do_formula_enrichment
        self._cache_root = cache_root or cache_dir()
        self._converter_factory = converter_factory

    def _cache_file(self, file_hash: str) -> Path:
        return self._cache_root / "parsed" / f"{file_hash}.{self.name}.{self.version}.json"

    def _build_converter(self) -> DoclingConverter:
        if self._converter_factory is not None:
            return self._converter_factory()
        try:
            from docling.datamodel.accelerator_options import AcceleratorOptions  # noqa: PLC0415
            from docling.datamodel.base_models import InputFormat  # noqa: PLC0415
            from docling.datamodel.pipeline_options import PdfPipelineOptions  # noqa: PLC0415
            from docling.document_converter import (  # noqa: PLC0415
                DocumentConverter,
                PdfFormatOption,
            )
        except ImportError as exc:
            raise ConfigurationError(
                "Docling is not installed. Run 'uv sync --extra docling' or set "
                "INGESTION__PARSER=pymupdf4llm in .env."
            ) from exc

        pipeline_opts = PdfPipelineOptions()
        pipeline_opts.do_formula_enrichment = self._do_formula_enrichment
        pipeline_opts.accelerator_options = AcceleratorOptions(device=self._device)
        return cast(
            DoclingConverter,
            DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_opts)}
            ),
        )

    def _parse_blocking(self, pdf_path: Path, file_hash: str) -> ParsedDocument:
        cache_file = self._cache_file(file_hash)
        if cache_file.exists():
            return ParsedDocument.model_validate_json(cache_file.read_text(encoding="utf-8"))

        converter = self._build_converter()
        try:
            result = converter.convert(str(pdf_path))
            markdown = result.document.export_to_markdown().replace("\r\n", "\n").strip()
        except Exception as exc:
            raise ParseError(f"Docling failed to parse {pdf_path.name}: {exc}") from exc

        if len(markdown) < _MIN_TEXT_CHARS:
            raise ParseError(f"NO_TEXT_LAYER: {pdf_path.name} yielded negligible text")

        doc = ParsedDocument(
            title=pdf_path.stem.replace("_", " ").strip() or pdf_path.name,
            source_path=str(pdf_path),
            file_hash=file_hash,
            markdown=markdown,
            page_count=1,
            parser_name=self.name,
            parser_version=self.version,
            blocks=_split_pages_from_markdown(markdown),
            metadata={"device": self._device, "formula_enrichment": self._do_formula_enrichment},
        )
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
        return doc

    async def parse(self, pdf_path: Path, *, file_hash: str) -> ParsedDocument:
        """Parse pdf_path in a worker thread with parse-artifact caching."""
        return await anyio.to_thread.run_sync(self._parse_blocking, pdf_path, file_hash)
