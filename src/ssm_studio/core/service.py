"""ResearchStudioService facade — the sole entrypoint for all interfaces."""

from __future__ import annotations

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.common import ComponentHealth, HealthReport, HealthStatus
from ssm_studio.core.contracts.documents import IngestReport, IngestRequest
from ssm_studio.core.errors import ConfigurationError
from ssm_studio.core.logs import get_logger
from ssm_studio.ingestion.pipeline import IngestionPipeline


class ResearchStudioService:
    """Unified async service facade coordinating studio capabilities."""

    def __init__(
        self,
        settings: Settings,
        *,
        pipeline: IngestionPipeline | None = None,
    ) -> None:
        self._settings = settings
        self._pipeline = pipeline
        self._logger = get_logger(__name__)

    @property
    def settings(self) -> Settings:
        """Return the configuration bound to this service."""
        return self._settings

    async def ingest(self, req: IngestRequest | None = None) -> IngestReport:
        """Run the idempotent paper ingestion pipeline."""
        if self._pipeline is None:
            raise ConfigurationError("IngestionPipeline is not configured on ResearchStudioService")
        return await self._pipeline.run(req)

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
