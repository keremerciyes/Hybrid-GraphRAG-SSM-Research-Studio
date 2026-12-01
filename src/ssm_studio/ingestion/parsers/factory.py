"""Factory selecting configured PdfParser implementation."""

from __future__ import annotations

from pathlib import Path

from ssm_studio.core.config import IngestionSettings
from ssm_studio.core.contracts.protocols import PdfParser
from ssm_studio.ingestion.parsers.docling_parser import DoclingParser
from ssm_studio.ingestion.parsers.pymupdf4llm_parser import PyMuPDF4LLMParser


def build_parser(
    settings: IngestionSettings,
    *,
    cache_root: Path | None = None,
) -> PdfParser:
    """Instantiate the configured PdfParser adapter."""
    if settings.parser == "pymupdf4llm":
        return PyMuPDF4LLMParser(cache_root=cache_root)
    return DoclingParser(
        device=settings.device,
        do_formula_enrichment=settings.do_formula_enrichment,
        cache_root=cache_root,
    )
