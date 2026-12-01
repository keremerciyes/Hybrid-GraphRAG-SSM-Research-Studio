"""Optional Supabase Storage paper sync source."""

from __future__ import annotations

import importlib
from pathlib import Path

import anyio

from ssm_studio.core.config import SupabaseSettings, cache_dir
from ssm_studio.core.errors import ConfigurationError, IngestionError


class SupabaseStorageSource:
    """Downloads PDFs from a configured Supabase Storage bucket to a local cache."""

    def __init__(self, settings: SupabaseSettings, *, download_dir: Path | None = None) -> None:
        self._settings = settings
        self._download_dir = download_dir or (cache_dir() / "supabase_papers")

    async def sync_pdfs(self) -> list[Path]:
        """Download all *.pdf objects from the configured bucket and return local paths."""
        if not self._settings.url or not self._settings.service_role_key.get_secret_value():
            raise ConfigurationError(
                "Supabase Storage sync requires SUPABASE__URL and SUPABASE__SERVICE_ROLE_KEY"
            )
        return await anyio.to_thread.run_sync(self._sync_blocking)

    def _sync_blocking(self) -> list[Path]:
        try:
            supabase_mod = importlib.import_module("supabase")
        except ImportError as exc:
            raise ConfigurationError(
                "supabase package is not installed; run 'uv sync --extra supabase'"
            ) from exc

        create_client = getattr(supabase_mod, "create_client", None)
        if create_client is None:
            raise ConfigurationError(
                "supabase package is missing create_client; run 'uv sync --extra supabase'"
            )
        client = create_client(
            self._settings.url,
            self._settings.service_role_key.get_secret_value(),
        )
        bucket = client.storage.from_(self._settings.storage_bucket)
        try:
            objects = bucket.list()
        except Exception as exc:
            raise IngestionError(f"Failed listing Supabase bucket: {exc}") from exc

        self._download_dir.mkdir(parents=True, exist_ok=True)
        paths: list[Path] = []
        for entry in objects:
            name = str(entry.get("name", ""))
            if not name.lower().endswith(".pdf"):
                continue
            target = self._download_dir / Path(name).name
            data = bucket.download(name)
            target.write_bytes(data)
            paths.append(target)
        return sorted(paths)
