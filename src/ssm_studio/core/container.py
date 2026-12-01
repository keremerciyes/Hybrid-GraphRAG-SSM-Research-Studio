"""Dependency injection container wiring settings into ResearchStudioService."""

from __future__ import annotations

from ssm_studio.core.config import Settings, get_settings
from ssm_studio.core.logs import configure_logging
from ssm_studio.core.service import ResearchStudioService


def build_service(settings: Settings | None = None) -> ResearchStudioService:
    """Construct a fully configured ResearchStudioService instance."""
    resolved = settings or get_settings()
    configure_logging(resolved.log_level)
    return ResearchStudioService(settings=resolved)
