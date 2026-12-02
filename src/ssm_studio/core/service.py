"""ResearchStudioService facade — the sole entrypoint for all interfaces."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from ssm_studio.agents.graph import StudioWorkflowRunner
from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.agents import Intent, StudioRequest, StudioResponse
from ssm_studio.core.contracts.common import (
    ComponentHealth,
    HealthReport,
    HealthStatus,
    ModelProfileName,
)
from ssm_studio.core.contracts.documents import IngestReport, IngestRequest
from ssm_studio.core.contracts.events import StudioEvent
from ssm_studio.core.contracts.retrieval import RetrievalResult, SearchRequest
from ssm_studio.core.errors import ConfigurationError
from ssm_studio.core.logs import get_logger
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.pipeline import IngestionPipeline


class ResearchStudioService:
    """Unified async service facade coordinating studio capabilities."""

    def __init__(
        self,
        settings: Settings,
        *,
        pipeline: IngestionPipeline | None = None,
        retriever: HybridGraphRetriever | None = None,
        workflow: StudioWorkflowRunner | None = None,
    ) -> None:
        self._settings = settings
        self._pipeline = pipeline
        self._retriever = retriever
        self._workflow = workflow
        self._logger = get_logger(__name__)

    @property
    def settings(self) -> Settings:
        """Return the configuration bound to this service."""
        return self._settings

    def _require_workflow(self) -> StudioWorkflowRunner:
        if self._workflow is None:
            raise ConfigurationError(
                "StudioWorkflowRunner is not configured on ResearchStudioService"
            )
        return self._workflow

    async def ingest(self, req: IngestRequest | None = None) -> IngestReport:
        """Run the idempotent paper ingestion pipeline."""
        if self._pipeline is None:
            raise ConfigurationError("IngestionPipeline is not configured on ResearchStudioService")
        return await self._pipeline.run(req)

    async def search_graphrag(self, req: SearchRequest) -> RetrievalResult:
        """Execute hybrid vector + full-text + bounded KG retrieval."""
        if self._retriever is None:
            raise ConfigurationError(
                "HybridGraphRetriever is not configured on ResearchStudioService"
            )
        return await self._retriever.retrieve(req.query)

    async def run(self, req: StudioRequest) -> StudioResponse:
        """Execute the verified LangGraph multi-agent workflow for a StudioRequest."""
        return await self._require_workflow().run(req)

    async def stream(self, req: StudioRequest) -> AsyncIterator[StudioEvent]:
        """Stream UI-agnostic StudioEvents across the multi-agent workflow."""
        workflow = self._require_workflow()
        async for event in workflow.stream(req):
            yield event

    async def compare_papers(
        self,
        papers: Sequence[str],
        focus: str | None = None,
    ) -> StudioResponse:
        """Compare named SSM papers via PAPER_DIFF workflow routing."""
        joined = ", ".join(papers)
        query = f"Compare {joined}" + (f" focusing on {focus}" if focus else "")
        req = StudioRequest(
            query=query,
            intent_override=Intent.PAPER_DIFF,
            target_papers=tuple(papers),
            target_entities=tuple(papers),
        )
        return await self.run(req)

    async def generate_ssm_code(
        self,
        spec: str,
        profile: ModelProfileName | None = None,
    ) -> StudioResponse:
        """Generate verified PyTorch SSM module code via CODE_GEN workflow routing."""
        req = StudioRequest(
            query=spec,
            intent_override=Intent.CODE_GEN,
            coder_profile=profile,
        )
        return await self.run(req)

    async def health(self) -> HealthReport:
        """Report readiness of configuration, canonical embedding space, and papers directory."""
        fp = self._settings.embedding.fingerprint()
        papers_dir = self._settings.ingestion.papers_dir
        papers_ok = papers_dir.exists() and papers_dir.is_dir()
        components = (
            ComponentHealth(
                name="config",
                status=HealthStatus.OK,
                detail=(
                    f"fast={self._settings.llm.local_fast.model}, "
                    f"coder={self._settings.llm.local_coder.model}, "
                    f"cloud={self._settings.llm.cloud_strong.model}"
                ),
            ),
            ComponentHealth(
                name="embedding_space",
                status=HealthStatus.OK,
                detail=f"{fp.provider}/{fp.model}@{fp.dimensions}",
            ),
            ComponentHealth(
                name="papers_dir",
                status=HealthStatus.OK if papers_ok else HealthStatus.DEGRADED,
                detail=f"{papers_dir} ({'ready' if papers_ok else 'missing'})",
            ),
        )
        overall = (
            HealthStatus.OK
            if all(item.status == HealthStatus.OK for item in components)
            else HealthStatus.DEGRADED
        )
        self._logger.debug("service.health", status=overall.value)
        return HealthReport(status=overall, components=components)
