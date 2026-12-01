"""Unit tests for Docling and PyMuPDF4LLM PDF parsers with real fixture PDFs."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, cast

import pymupdf
import pytest

from ssm_studio.core.errors import ParseError
from ssm_studio.ingestion.hashing import sha256_file
from ssm_studio.ingestion.parsers.docling_parser import DoclingParser
from ssm_studio.ingestion.parsers.pymupdf4llm_parser import PyMuPDF4LLMParser


class _PageProto(Protocol):
    def insert_text(self, point: tuple[float, float], text: str) -> object: ...


class _DocProto(Protocol):
    def new_page(self) -> _PageProto: ...
    def save(self, filename: str) -> None: ...
    def close(self) -> None: ...


class _PyMuPdfProto(Protocol):
    def open(self) -> _DocProto: ...


def _write_sample_pdf(path: Path) -> None:
    doc = cast(_PyMuPdfProto, pymupdf).open()
    page1 = doc.new_page()
    page1.insert_text(
        (72, 72),
        "# 1. Structured State Space\n\n"
        "S4 parameterizes the state matrix via HiPPO.\n\n"
        "$$x'(t) = A x(t) + B u(t)$$",
    )
    page2 = doc.new_page()
    page2.insert_text(
        (72, 72),
        "# 2. Selective Scan\n\n"
        "Algorithm 1: Selective Scan\n"
        "1: Discretize parameters per token.\n"
        "| Layer | Complexity |\n| --- | --- |\n| Mamba | O(L) |",
    )
    doc.save(str(path))
    doc.close()


def _write_empty_pdf(path: Path) -> None:
    doc = cast(_PyMuPdfProto, pymupdf).open()
    doc.new_page()
    doc.save(str(path))
    doc.close()


async def test_pymupdf4llm_parser_extracts_pages_and_caches(tmp_path: Path) -> None:
    pdf_path = tmp_path / "s4_fixture.pdf"
    _write_sample_pdf(pdf_path)
    file_hash = sha256_file(pdf_path)

    cache_root = tmp_path / "cache"
    parser = PyMuPDF4LLMParser(cache_root=cache_root)
    parsed = await parser.parse(pdf_path, file_hash=file_hash)

    assert parsed.page_count == 2
    assert parsed.file_hash == file_hash
    assert "HiPPO" in parsed.markdown
    assert len(parsed.blocks) == 2
    assert [b.page_number for b in parsed.blocks] == [1, 2]

    # Cache file written; second parse reads from cache even if original PDF deleted
    pdf_path.unlink()
    cached = await parser.parse(pdf_path, file_hash=file_hash)
    assert cached == parsed


async def test_pymupdf4llm_raises_no_text_layer_on_blank_pdf(tmp_path: Path) -> None:
    empty_pdf = tmp_path / "blank.pdf"
    _write_empty_pdf(empty_pdf)
    parser = PyMuPDF4LLMParser(cache_root=tmp_path / "cache")
    with pytest.raises(ParseError, match="NO_TEXT_LAYER"):
        await parser.parse(empty_pdf, file_hash=sha256_file(empty_pdf))


async def test_docling_parser_with_fake_converter_and_cache(tmp_path: Path) -> None:
    pdf_path = tmp_path / "mamba2.pdf"
    _write_sample_pdf(pdf_path)
    file_hash = sha256_file(pdf_path)
    calls = 0

    class _Doc:
        def export_to_markdown(self) -> str:
            return "# Mamba-2\n\n$$Y = (L \\circ (Q K^T)) V$$"

    class _Res:
        document = _Doc()

    class _Converter:
        def convert(self, source: str) -> _Res:
            nonlocal calls
            _ = source
            calls += 1
            return _Res()

    parser = DoclingParser(cache_root=tmp_path / "cache", converter_factory=_Converter)
    doc1 = await parser.parse(pdf_path, file_hash=file_hash)
    doc2 = await parser.parse(pdf_path, file_hash=file_hash)

    assert calls == 1
    assert doc1 == doc2
    assert "Mamba-2" in doc1.markdown
