"""Opt-in isolated subprocess smoke test runner for generated Python/PyTorch code.

Note: `python -I` in a temporary directory with a scrubbed environment provides basic
process isolation for developer smoke testing, NOT a security sandbox. Use Docker/container
isolation before executing untrusted third-party code.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Literal

from ssm_studio.agents.verification.code_checks import check_python_syntax_and_policy
from ssm_studio.core.contracts.agents import CodeBlock, SpecialistName
from ssm_studio.core.contracts.common import StrictContract


class SmokeTestOutcome(StrictContract):
    """Result of optional Python subprocess smoke execution."""

    status: Literal["passed", "failed", "skipped"]
    detail: str


def run_code_smoke_test(
    code: str,
    *,
    timeout_s: float = 20.0,
    require_torch: bool = True,
) -> SmokeTestOutcome:
    """Run AST-vetted Python code in an isolated `python -I` subprocess with timeout."""
    policy_issues = check_python_syntax_and_policy(
        (CodeBlock(language="python", code=code),),
        specialist=SpecialistName.CODE_ARCHITECT,
        require_nn_module=False,
    )
    if policy_issues:
        joined = "; ".join(issue.message for issue in policy_issues)
        return SmokeTestOutcome(status="failed", detail=joined)

    if require_torch and importlib.util.find_spec("torch") is None:
        return SmokeTestOutcome(
            status="skipped",
            detail="torch is not installed locally; AST and policy checks still ran",
        )

    with tempfile.TemporaryDirectory(prefix="ssm_smoke_") as tmp_dir:
        script_path = Path(tmp_dir) / "smoke_check.py"
        script_path.write_text(code, encoding="utf-8")
        scrubbed_env = {
            "PYTHONUTF8": "1",
            "TEMP": tmp_dir,
            "TMP": tmp_dir,
        }
        try:
            # Arguments are fixed literals (`sys.executable -I <temp_script>`) after AST vetting.
            proc = subprocess.run(  # noqa: S603
                [sys.executable, "-I", str(script_path)],
                cwd=tmp_dir,
                env=scrubbed_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return SmokeTestOutcome(
                status="failed",
                detail=f"Smoke test timed out after {timeout_s:.1f}s",
            )

        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
            return SmokeTestOutcome(status="failed", detail=err[:400])
        return SmokeTestOutcome(status="passed", detail="Subprocess smoke test succeeded")
