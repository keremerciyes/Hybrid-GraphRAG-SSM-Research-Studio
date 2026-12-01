"""Smoke tests for package import and ResearchStudioService facade."""

from __future__ import annotations

from pathlib import Path

import ssm_studio
from ssm_studio.core.config import IngestionSettings, Settings
from ssm_studio.core.container import build_service
from ssm_studio.core.contracts.common import HealthStatus


async def test_service_health_ok(test_settings: Settings, tmp_path: Path) -> None:
    assert ssm_studio.__version__ == "0.1.0"
    papers = tmp_path / "papers"
    papers.mkdir()
    settings = test_settings.model_copy(
        update={"ingestion": IngestionSettings(papers_dir=papers)},
    )
    service = build_service(settings)
    report = await service.health()
    assert report.status == HealthStatus.OK
    names = {c.name for c in report.components}
    assert names == {"config", "embedding_space", "papers_dir"}
    fp_component = next(c for c in report.components if c.name == "embedding_space")
    assert "nomic-embed-text@768" in fp_component.detail


async def test_service_health_degraded_when_papers_dir_missing(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    missing = tmp_path / "does_not_exist"
    settings = test_settings.model_copy(
        update={"ingestion": IngestionSettings(papers_dir=missing)},
    )
    report = await build_service(settings).health()
    assert report.status == HealthStatus.DEGRADED
