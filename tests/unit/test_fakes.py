"""Unit tests for Phase 0 test doubles."""

from __future__ import annotations

import math

import pytest

from ssm_studio.core.contracts.documents import DocumentRecord, DocumentSource
from ssm_studio.core.errors import StructuredOutputError
from tests.fakes.embedder import HashEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore


async def test_hash_embedder_deterministic_and_normalized() -> None:
    embedder = HashEmbedder(dimensions=768)
    vec1 = await embedder.embed_query("selective state space")
    vec2 = await embedder.embed_query("selective state space")
    doc_vecs = await embedder.embed_documents(["selective state space"])

    assert len(vec1) == 768
    assert vec1 == vec2
    assert vec1 != doc_vecs[0]  # query vs document prefix differentiates vectors
    norm = math.sqrt(sum(x * x for x in vec1))
    assert math.isclose(norm, 1.0, rel_tol=1e-6)
    assert embedder.fingerprint.dimensions == 768


async def test_scripted_chat_provider_records_and_exhausts() -> None:
    provider = ScriptedChatProvider(["first", "second"])
    assert await provider.complete("p1") == "first"
    assert await provider.complete("p2") == "second"
    assert provider.calls == ["p1", "p2"]
    with pytest.raises(StructuredOutputError):
        await provider.complete("p3")


def test_in_memory_graph_store_clear() -> None:
    store = InMemoryGraphStore()
    store.documents["d1"] = DocumentRecord(
        id="d1",
        title="Mamba",
        file_hash="a" * 64,
        source=DocumentSource.LOCAL,
        pipeline_version="v1",
    )
    assert "d1" in store.documents
    store.clear()
    assert store.documents == {}
