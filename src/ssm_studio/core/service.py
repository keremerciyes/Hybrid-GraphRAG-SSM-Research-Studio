"""ResearchStudioService facade — the sole entrypoint for all interfaces."""

from __future__ import annotations

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.common import ComponentHealth, HealthReport, HealthStatus
from ssm_studio.core.contracts.documents import IngestReport, IngestRequest
from ssm_studio.core.contracts.retrieval import RetrievalResult, SearchRequest
from ssm_studio.core.errors import ConfigurationError
from ssm_studio.core.logs import get_logger
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.pipeline import IngestionPipeline
from ssm_studio.llm.gateway import ModelGateway


class ResearchStudioService:
    """Unified async service facade coordinating studio capabilities."""

    def __init__(
        self,
        settings: Settings,
        *,
        pipeline: IngestionPipeline | None = None,
        retriever: HybridGraphRetriever | None = None,
        pruner: ContextPruner | None = None,
        gateway: ModelGateway | None = None,
    ) -> None:
        self._settings = settings
        self._pipeline = pipeline
        self._retriever = retriever
        self._pruner = pruner
        self._gateway = gateway
        self._logger = get_logger(__name__)

    @property
    def settings(self) -> Settings:
        """Return the configuration bound to this service."""
        return self._settings

    @property
    def pruner(self) -> ContextPruner | None:
        """Return configured ContextPruner if available."""
        return self._pruner

    @property
    def gateway(self) -> ModelGateway | None:
        """Return configured ModelGateway if available."""
        return self._gateway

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
