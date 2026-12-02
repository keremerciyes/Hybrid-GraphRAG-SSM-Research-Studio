"""Zero-refactor proof verifying Phase 5 added interfaces with zero lower-layer changes."""

from __future__ import annotations

import shutil
import subprocess

import pytest

_PROTECTED_PATHS = (
    "src/ssm_studio/core",
    "src/ssm_studio/agents",
    "src/ssm_studio/graphrag",
    "src/ssm_studio/llm",
    "src/ssm_studio/ingestion",
)


def test_zero_refactor_since_phase_4_tag() -> None:
    git_exe = shutil.which("git")
    if git_exe is None:
        pytest.skip("git executable unavailable")

    tag_check = subprocess.run(  # noqa: S603
        [git_exe, "rev-parse", "--verify", "phase-4-green"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if tag_check.returncode != 0:
        pytest.skip("phase-4-green git tag not present in this checkout")

    diff = subprocess.run(  # noqa: S603
        [git_exe, "diff", "--name-only", "phase-4-green", "--", *_PROTECTED_PATHS],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    changed = [line.strip() for line in diff.stdout.splitlines() if line.strip()]
    assert changed == [], f"Lower-layer files changed after phase-4-green: {changed}"
