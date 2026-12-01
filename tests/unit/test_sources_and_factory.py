"""Unit tests for paper sources and parser factory selection."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from ssm_studio.core.config import IngestionSettings, SupabaseSettings
from ssm_studio.core.errors import ConfigurationError, IngestionError
from ssm_studio.ingestion.parsers.docling_parser import DoclingParser
from ssm_studio.ingestion.parsers.factory import build_parser
from ssm_studio.ingestion.parsers.pymupdf4llm_parser import PyMuPDF4LLMParser
from ssm_studio.ingestion.sources.local import LocalPaperSource
from ssm_studio.ingestion.sources.supabase_storage import SupabaseStorageSource


def test_local_paper_source_discovers_and_validates_paths(tmp_path: Path) -> None:
    papers = tmp_path / "papers"
    papers.mkdir()
    pdf_a = papers / "a.pdf"
    pdf_b = papers / "b.pdf"
    txt = papers / "notes.txt"
    pdf_a.write_bytes(b"%PDF-1.4 A")
    pdf_b.write_bytes(b"%PDF-1.4 B")
    txt.write_text("ignore", encoding="utf-8")

    src = LocalPaperSource(papers)
    found = src.discover()
    assert found == [pdf_a, pdf_b]

    explicit = src.discover((pdf_b,))
    assert explicit == [pdf_b]

    dir_explicit = src.discover((papers,))
    assert dir_explicit == [pdf_a, pdf_b]

    with pytest.raises(IngestionError, match="PDF"):
        src.discover((txt,))

    with pytest.raises(IngestionError, match="does not exist"):
        src.discover((tmp_path / "missing.pdf",))

    missing_src = LocalPaperSource(tmp_path / "does_not_exist")
    assert missing_src.discover() == []


def test_parser_factory_selects_configured_adapter() -> None:
    p_docling = build_parser(IngestionSettings(parser="docling", device="cpu"))
    assert isinstance(p_docling, DoclingParser)

    p_pymu = build_parser(IngestionSettings(parser="pymupdf4llm"))
    assert isinstance(p_pymu, PyMuPDF4LLMParser)


async def test_supabase_storage_source_requires_config_and_syncs_mocked(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    unconfigured = SupabaseStorageSource(SupabaseSettings(url=""))
    with pytest.raises(ConfigurationError):
        await unconfigured.sync_pdfs()

    bucket_mock = MagicMock()
    bucket_mock.list.return_value = [
        {"name": "s4.pdf"},
        {"name": "readme.md"},
    ]
    bucket_mock.download.return_value = b"%PDF-1.4 downloaded"
    client_mock = MagicMock()
    client_mock.storage.from_.return_value = bucket_mock

    fake_supa_mod = types.SimpleNamespace(create_client=lambda url, key: client_mock)
    monkeypatch.setitem(sys.modules, "supabase", fake_supa_mod)

    from pydantic import SecretStr

    src = SupabaseStorageSource(
        SupabaseSettings(
            url="https://example.supabase.co",
            service_role_key=SecretStr("service-key"),
            storage_bucket="papers",
        ),
        download_dir=tmp_path / "dl",
    )
    synced = await src.sync_pdfs()
    assert len(synced) == 1
    assert synced[0].read_bytes() == b"%PDF-1.4 downloaded"
