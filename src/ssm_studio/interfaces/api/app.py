"""FastAPI application factory, error mapping, lifespan, and optional Chainlit mount."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ssm_studio.core.container import build_service
from ssm_studio.core.errors import (
    BudgetExceededError,
    ConfigurationError,
    ContextOverflowError,
    DatabaseError,
    IngestionError,
    ProviderUnavailableError,
    StructuredOutputError,
    StudioError,
)
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.interfaces.api.routes import build_router

_mount_chainlit: Callable[..., Any] | None
try:
    from chainlit.utils import mount_chainlit as _imported_mount_chainlit

    _mount_chainlit = _imported_mount_chainlit
except ImportError:  # pragma: no cover - UI extra is optional when serving API only
    _mount_chainlit = None

_ERROR_STATUS_MAP: tuple[tuple[type[StudioError], int], ...] = (
    (ContextOverflowError, 413),
    (BudgetExceededError, 402),
    (ConfigurationError, 503),
    (ProviderUnavailableError, 503),
    (DatabaseError, 503),
    (StructuredOutputError, 502),
    (IngestionError, 400),
)


def _status_for_error(exc: StudioError) -> int:
    for err_cls, status_code in _ERROR_STATUS_MAP:
        if isinstance(exc, err_cls):
            return status_code
    return 500


def create_app(
    *,
    service: ResearchStudioService | None = None,
    mount_ui: bool = False,
) -> FastAPI:
    """Create the FastAPI application wired strictly to ResearchStudioService."""
    active_service = service or build_service()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await active_service.startup()
        try:
            yield
        finally:
            await active_service.shutdown()

    app = FastAPI(
        title="SSM Studio API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.service = active_service
    app.include_router(build_router(active_service))

    @app.exception_handler(StudioError)
    async def _studio_error_handler(_request: Request, exc: StudioError) -> JSONResponse:
        return JSONResponse(
            status_code=_status_for_error(exc),
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    if mount_ui:
        if _mount_chainlit is None:
            raise ConfigurationError(
                "Chainlit is not installed; install the 'ui' extra to mount /ui"
            )
        target = Path(__file__).resolve().parents[1] / "ui" / "chainlit_app.py"
        _mount_chainlit(app=app, target=str(target), path="/ui")

    return app


def get_app() -> FastAPI:
    """Default ASGI factory entrypoint for `uvicorn ssm_studio.interfaces.api.app:get_app`."""
    return create_app(mount_ui=True)
