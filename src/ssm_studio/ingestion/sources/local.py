"""Local filesystem PDF paper discovery."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ssm_studio.core.errors import IngestionError


class LocalPaperSource:
    """Discovers PDF papers from local paths or a configured directory."""

    def __init__(self, papers_dir: Path) -> None:
        self._papers_dir = papers_dir

    def discover(self, explicit_paths: Sequence[Path] = ()) -> list[Path]:
        """Return sorted list of existing local PDF paths."""
        if explicit_paths:
            resolved: list[Path] = []
            for path in explicit_paths:
                if not path.exists():
                    raise IngestionError(f"Paper path does not exist: {path}")
                if path.is_dir():
                    resolved.extend(
                        p
                        for p in sorted(path.iterdir())
                        if p.is_file() and p.suffix.lower() == ".pdf"
                    )
                elif path.suffix.lower() == ".pdf":
                    resolved.append(path)
                else:
                    raise IngestionError(f"Expected PDF file or directory, got: {path}")
            return sorted(set(resolved))

        if not self._papers_dir.exists():
            return []
        return sorted(
            p for p in self._papers_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"
        )
