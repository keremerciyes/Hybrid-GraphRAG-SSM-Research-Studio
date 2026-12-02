"""ResearchStudioService facade — the sole entrypoint for all interfaces."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Sequence
from dataclasses import dataclass
from typing import cast
from uuid import uuid4

from ssm_studio.agents.graph import StudioWorkflowRunner
from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.agents import Intent, StudioRequest, StudioResponse
from ssm_studio.core.contracts.common import (
    ComponentHealth,
    HealthReport,
    HealthStatus,
    ModelProfileName,
)
from ssm_studio.core.contracts.documents import DocumentRecord, IngestReport, IngestRequest
from ssm_studio.core.contracts.events import FinalEvent, StudioEvent
from ssm_studio.core.contracts.protocols import GraphStore
from ssm_studio.core.contracts.retrieval import RetrievalResult, SearchRequest
from ssm_studio.core.contracts.telemetry import TelemetryEventRecord, TelemetrySummary
from ssm_studio.core.errors import ConfigurationError, DatabaseError
from ssm_studio.core.logs import get_logger
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.pipeline import IngestionPipeline


@dataclass(frozen=True)
class ServiceDeps:
    """Bundled runtime collaborators injected into ResearchStudioService."""

    pipeline: IngestionPipeline | None = None
    retriever: HybridGraphRetriever | None = None
    workflow: StudioWorkflowRunner | None = None
    store: GraphStore | None = None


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
        self._store: GraphStore | None = self._infer_store(retriever=retriever, workflow=workflow)
        self._logger = get_logger(__name__)

    @classmethod
    def from_deps(cls, settings: Settings, deps: ServiceDeps) -> ResearchStudioService:
        """Construct ResearchStudioService from a ServiceDeps bundle."""
        instance = cls(
            settings,
            pipeline=deps.pipeline,
            retriever=deps.retriever,
            workflow=deps.workflow,
        )
        if deps.store is not None:
            instance._store = deps.store
        return instance

    @staticmethod
    def _infer_store(
        *,
        retriever: HybridGraphRetriever | None,
        workflow: StudioWorkflowRunner | None,
    ) -> GraphStore | None:
        if retriever is not None:
            return retriever.store
        if workflow is not None:
            return workflow.deps.retriever.store
        return None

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

    def _require_store(self) -> GraphStore:
        if self._store is None:
            raise ConfigurationError("GraphStore is not configured on ResearchStudioService")
        return self._store

    async def startup(self) -> None:
        """Initialize underlying database connections if configured."""
        if self._store is None:
            return
        connect_fn = getattr(self._store, "connect", None)
        if callable(connect_fn):
            await cast(Awaitable[None], connect_fn())

    async def shutdown(self) -> None:
        """Close underlying database connections cleanly."""
        if self._store is None:
            return
        close_fn = getattr(self._store, "close", None)
        if callable(close_fn):
            await cast(Awaitable[None], close_fn())

    async def _persist_response_telemetry(self, response: StudioResponse) -> None:
        if self._store is None or not response.trace:
            return
        run_id = str(uuid4())
        records: list[TelemetryEventRecord] = []
        for event in response.trace:
            usage = event.usage
            is_prune = event.node == "prune"
            records.append(
                TelemetryEventRecord(
                    run_id=run_id,
                    node=event.node,
                    profile=event.profile,
                    model=event.model,
                    provider_kind=event.provider_kind,
                    latency_ms=event.latency_ms,
                    prompt_tokens=usage.prompt_tokens if usage is not None else 0,
                    completion_tokens=usage.completion_tokens if usage is not None else 0,
                    cached_prompt_tokens=(
                        usage.cached_prompt_tokens if usage is not None else None
                    ),
                    raw_tokens=response.raw_tokens if is_prune else None,
                    pruned_tokens=response.pruned_tokens if is_prune else None,
                )
            )
        try:
            await self._store.record_telemetry_events(records)
        except DatabaseError as exc:
            self._logger.warning("service.telemetry_persist_failed", error=str(exc))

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
        """Execute the verified LangGraph multi-agent workflow and persist telemetry."""
        response = await self._require_workflow().run(req)
        await self._persist_response_telemetry(response)
        return response

    async def stream(self, req: StudioRequest) -> AsyncIterator[StudioEvent]:
        """Stream UI-agnostic StudioEvents across the multi-agent workflow."""
        workflow = self._require_workflow()
        async for event in workflow.stream(req):
            if isinstance(event, FinalEvent):
                await self._persist_response_telemetry(event.response)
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

    async def list_documents(self, *, limit: int = 100) -> list[DocumentRecord]:
        """List ingested documents stored in GraphStore."""
        return await self._require_store().list_documents(limit=limit)

    async def telemetry_summary(self) -> TelemetrySummary:
        """Return aggregated telemetry analytics across persisted workflow runs."""
        return await self._require_store().get_telemetry_summary()

    async def health(self) -> HealthReport:
        """Report readiness of config, embedding space, papers dir, and database."""
        fp = self._settings.embedding.fingerprint()
        papers_dir = self._settings.ingestion.papers_dir
        papers_ok = papers_dir.exists() and papers_dir.is_dir()
        components: list[ComponentHealth] = [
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
        ]
        if self._store is not None and getattr(self._store, "is_connected", True):
            try:
                ok = await self._store.ping()
                components.append(
                    ComponentHealth(
                        name="database",
                        status=HealthStatus.OK if ok else HealthStatus.DOWN,
                        detail="connected" if ok else "ping returned false",
                    )
                )
            except DatabaseError as exc:
                components.append(
                    ComponentHealth(
                        name="database",
                        status=HealthStatus.DOWN,
                        detail=str(exc),
                    )
                )

        if any(item.status == HealthStatus.DOWN for item in components):
            overall = HealthStatus.DOWN
        elif all(item.status == HealthStatus.OK for item in components):
            overall = HealthStatus.OK
        else:
            overall = HealthStatus.DEGRADED

        self._logger.debug("service.health", status=overall.value)
        return HealthReport(status=overall, components=tuple(components))
