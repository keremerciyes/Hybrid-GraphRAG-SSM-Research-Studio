"""Opt-in live smoke tests against local Ollama and/or configured cloud endpoint."""

from __future__ import annotations

import os

import httpx
import pytest

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.llm import ChatRequest
from ssm_studio.llm.embeddings import build_embedder
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder, PromptBuildInput

pytestmark = pytest.mark.live


def _ollama_models() -> set[str] | None:
    try:
        resp = httpx.get("http://127.0.0.1:11434/api/tags", timeout=1.5)
        if resp.status_code != 200:
            return None
        return {str(m.get("name", "")) for m in resp.json().get("models", [])}
    except httpx.HTTPError:
        return None


async def test_live_ollama_fast_and_embedder() -> None:
    pulled = _ollama_models()
    if pulled is None:
        pytest.skip("Ollama not reachable on 127.0.0.1:11434")

    settings = Settings()
    fast_model = settings.llm.local_fast.model
    if fast_model not in pulled:
        pytest.skip(f"Ollama model '{fast_model}' not pulled yet — run scripts/ollama_setup.ps1")

    gateway = ModelGateway.from_settings(settings)
    prompt = PromptBuilder().build(
        PromptBuildInput(
            template_name="pruner.v1",
            user_query='Return JSON {"ok": true} with no extra text.',
        )
    )
    res = await gateway.chat(ChatRequest(profile=ModelProfileName.LOCAL_FAST, prompt=prompt))
    assert res.text.strip()

    emb_model = settings.embedding.model
    if emb_model not in pulled and f"{emb_model}:latest" not in pulled:
        pytest.skip(
            f"Ollama embedding model '{emb_model}' not pulled yet — run scripts/ollama_setup.ps1"
        )
    embedder = build_embedder(settings.embedding)
    vec = await embedder.embed_query("State Space Duality")
    assert len(vec) == settings.embedding.dimensions


async def test_live_cloud_strong_smoke() -> None:
    settings = Settings()
    key = settings.llm.cloud_strong.api_key.get_secret_value().strip()
    if not key or key == "your-gemini-api-key" or os.environ.get("RUN_LIVE_CLOUD", "") != "1":
        pytest.skip("CLOUD_STRONG API key not configured or RUN_LIVE_CLOUD!=1")

    gateway = ModelGateway.from_settings(settings)
    prompt = PromptBuilder().build(
        PromptBuildInput(template_name="pruner.v1", user_query="Reply with OK.")
    )
    res = await gateway.chat(ChatRequest(profile=ModelProfileName.CLOUD_STRONG, prompt=prompt))
    assert res.text.strip()
