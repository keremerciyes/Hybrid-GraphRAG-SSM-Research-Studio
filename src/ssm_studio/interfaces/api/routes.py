"""Thin FastAPI router delegating all HTTP endpoints to ResearchStudioService."""

from __future__ import annotations

from fastapi import APIRouter, Query
from sse_starlette.sse import EventSourceResponse

from ssm_studio.core.contracts.agents import StudioRequest, StudioResponse
from ssm_studio.core.contracts.common import HealthReport
from ssm_studio.core.contracts.documents import DocumentRecord, IngestReport, IngestRequest
from ssm_studio.core.contracts.retrieval import RetrievalResult, SearchRequest
from ssm_studio.core.contracts.telemetry import TelemetrySummary
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.interfaces.api.sse import stream_studio_events


def build_router(service: ResearchStudioService) -> APIRouter:
    """Build the /v1 API router over ResearchStudioService."""
    router = APIRouter(prefix="/v1", tags=["studio"])

    @router.post("/ingest", response_model=IngestReport)
    async def ingest_papers(req: IngestRequest | None = None) -> IngestReport:
        return await service.ingest(req)

    @router.post("/search", response_model=RetrievalResult)
    async def search_graphrag(req: SearchRequest) -> RetrievalResult:
        return await service.search_graphrag(req)

    @router.post("/run", response_model=StudioResponse)
    async def run_workflow(req: StudioRequest) -> StudioResponse:
        return await service.run(req)

    @router.post("/run/stream")
    async def stream_workflow(req: StudioRequest) -> EventSourceResponse:
        return EventSourceResponse(stream_studio_events(service.stream(req)))

    @router.get("/documents", response_model=list[DocumentRecord])
    async def list_documents(limit: int = Query(default=100, ge=1, le=200)) -> list[DocumentRecord]:
        return await service.list_documents(limit=limit)

    @router.get("/health", response_model=HealthReport)
    async def health() -> HealthReport:
        return await service.health()

    @router.get("/telemetry/summary", response_model=TelemetrySummary)
    async def telemetry_summary() -> TelemetrySummary:
        return await service.telemetry_summary()

    return router
