"""Environment pre-flight checks for SSM Studio (stdlib-only)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

Status = Literal["ok", "warn", "fail"]

MIN_PYTHON: tuple[int, int] = (3, 12)
POSTGRES_PORT = 54329
OLLAMA_PORT = 11434
DOCKER_TIMEOUT_S = 15.0
TCP_TIMEOUT_S = 1.0
OLLAMA_HTTP_TIMEOUT_S = 2.0
GPU_TIMEOUT_S = 5.0
EXPECTED_OLLAMA_MODEL_PREFIXES: tuple[str, ...] = (
    "qwen2.5:1.5b",
    "qwen2.5-coder:3b",
    "nomic-embed-text",
)


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Result of a single environment pre-flight check."""

    name: str
    status: Status
    detail: str


def _default_ollama_fallbacks() -> tuple[Path, ...]:
    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe")
    program_files = os.environ.get("PROGRAMFILES")
    if program_files:
        candidates.append(Path(program_files) / "Ollama" / "ollama.exe")
    return tuple(candidates)


def _default_uv_fallbacks() -> tuple[Path, ...]:
    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / "uv.exe")
    user_profile = os.environ.get("USERPROFILE")
    if user_profile:
        candidates.append(Path(user_profile) / ".local" / "bin" / "uv.exe")
    return tuple(candidates)


def check_python(version: tuple[int, int] | None = None) -> CheckResult:
    """Verify Python runtime meets the minimum supported major.minor version."""
    actual = version if version is not None else (sys.version_info.major, sys.version_info.minor)
    ver_str = f"{actual[0]}.{actual[1]}"
    req_str = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    if actual >= MIN_PYTHON:
        return CheckResult(name="python", status="ok", detail=f"Python {ver_str} (>= {req_str})")
    return CheckResult(name="python", status="fail", detail=f"Python {ver_str} (< {req_str})")


def check_tool(
    name: str,
    missing_status: Status,
    hint: str,
    which: Callable[[str], str | None] = shutil.which,
    fallback_paths: tuple[Path, ...] = (),
) -> CheckResult:
    """Check whether a CLI binary exists on PATH or known Windows fallback locations."""
    found = which(name)
    if found is not None:
        return CheckResult(name=f"tool:{name}", status="ok", detail=found)
    for candidate in fallback_paths:
        if candidate.exists():
            return CheckResult(
                name=f"tool:{name}",
                status="warn",
                detail=f"found at {candidate} (not on PATH); {hint}",
            )
    return CheckResult(
        name=f"tool:{name}",
        status=missing_status,
        detail=f"not found on PATH; {hint}",
    )


def check_docker_daemon(
    timeout: float = DOCKER_TIMEOUT_S,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> CheckResult:
    """Probe Docker daemon availability via `docker info`."""
    try:
        proc = runner(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        return CheckResult(name="docker_daemon", status="warn", detail="docker CLI not found")
    except subprocess.TimeoutExpired:
        return CheckResult(
            name="docker_daemon",
            status="warn",
            detail=f"docker info timed out after {timeout:.0f}s",
        )

    if proc.returncode == 0 and proc.stdout.strip():
        return CheckResult(
            name="docker_daemon",
            status="ok",
            detail=f"Docker Engine {proc.stdout.strip()}",
        )
    lines = [line.strip() for line in proc.stderr.splitlines() if line.strip()]
    detail = lines[-1] if lines else f"docker info exited with code {proc.returncode}"
    return CheckResult(name="docker_daemon", status="warn", detail=detail)


def check_tcp(
    name: str,
    host: str,
    port: int,
    timeout: float = TCP_TIMEOUT_S,
) -> CheckResult:
    """Check whether a local TCP service port accepts connections."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return CheckResult(name=name, status="ok", detail=f"reachable at {host}:{port}")
    except OSError as exc:
        return CheckResult(
            name=name,
            status="warn",
            detail=f"unreachable at {host}:{port} ({exc})",
        )


def _fetch_bytes(url: str, timeout: float) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return bytes(resp.read())


def check_ollama_models(
    base_url: str = "http://localhost:11434",
    timeout: float = OLLAMA_HTTP_TIMEOUT_S,
    expected_prefixes: tuple[str, ...] = EXPECTED_OLLAMA_MODEL_PREFIXES,
    fetcher: Callable[[str, float], bytes] = _fetch_bytes,
) -> CheckResult:
    """Query Ollama `/api/tags` and report whether expected local models are pulled."""
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        raw = fetcher(url, timeout)
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        return CheckResult(name="ollama_models", status="warn", detail=f"unreachable ({exc})")

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return CheckResult(name="ollama_models", status="warn", detail=f"invalid JSON ({exc})")

    raw_models = payload.get("models", []) if isinstance(payload, dict) else []
    models = sorted(
        str(item["name"])
        for item in raw_models
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    )
    if not models:
        return CheckResult(
            name="ollama_models",
            status="warn",
            detail="no models pulled; expected qwen2.5:1.5b, qwen2.5-coder:3b, nomic-embed-text",
        )

    matched = [m for m in models if any(m.startswith(prefix) for prefix in expected_prefixes)]
    if not matched:
        return CheckResult(
            name="ollama_models",
            status="warn",
            detail=f"pulled={', '.join(models)} (none match expected prefixes)",
        )
    return CheckResult(name="ollama_models", status="ok", detail=", ".join(models))


def check_path_hygiene(path: Path) -> list[CheckResult]:
    """Warn if repository path is inside OneDrive or contains spaces."""
    results: list[CheckResult] = []
    text = str(path)
    if "onedrive" in text.lower():
        results.append(
            CheckResult(
                name="path_onedrive",
                status="warn",
                detail=(
                    "repo is inside OneDrive; set UV_PROJECT_ENVIRONMENT outside OneDrive "
                    "or mark folder 'Always keep on this device'"
                ),
            )
        )
    if " " in text:
        results.append(
            CheckResult(
                name="path_spaces",
                status="warn",
                detail=f"path contains spaces ({text}); always quote paths in commands",
            )
        )
    if not results:
        results.append(CheckResult(name="path_hygiene", status="ok", detail=text))
    return results


def check_venv_location(prefix: Path | None = None) -> CheckResult:
    """Warn if the active Python environment lives inside OneDrive."""
    resolved = prefix if prefix is not None else Path(sys.prefix)
    if "onedrive" in str(resolved).lower():
        return CheckResult(
            name="venv_location",
            status="warn",
            detail=f"environment inside OneDrive ({resolved}); prefer UV_PROJECT_ENVIRONMENT",
        )
    return CheckResult(name="venv_location", status="ok", detail=str(resolved))


def check_utf8_mode(utf8_mode: int | None = None) -> CheckResult:
    """Check whether Python UTF-8 mode is active."""
    mode = sys.flags.utf8_mode if utf8_mode is None else utf8_mode
    if mode == 1:
        return CheckResult(name="utf8_mode", status="ok", detail="PYTHONUTF8=1 active")
    return CheckResult(
        name="utf8_mode",
        status="warn",
        detail="UTF-8 mode inactive; set PYTHONUTF8=1 for LaTeX/Unicode safety",
    )


def check_gpu(
    which: Callable[[str], str | None] = shutil.which,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    platform: str = sys.platform,
) -> CheckResult:
    """Probe GPU availability via nvidia-smi or Windows WMI fallback."""
    if which("nvidia-smi") is not None:
        try:
            proc = runner(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=GPU_TIMEOUT_S,
                check=False,
            )
            lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            if proc.returncode == 0 and lines:
                return CheckResult(name="gpu", status="ok", detail="; ".join(lines))
        except (OSError, subprocess.SubprocessError):
            pass

    if platform == "win32":
        try:
            proc = runner(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Get-CimInstance Win32_VideoController | "
                    'ForEach-Object { "$($_.Name) ($($_.AdapterRAM))" }',
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=GPU_TIMEOUT_S,
                check=False,
            )
            lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            if proc.returncode == 0 and lines:
                return CheckResult(
                    name="gpu",
                    status="warn",
                    detail=f"WMI adapter(s): {'; '.join(lines)} (no CUDA nvidia-smi)",
                )
        except (OSError, subprocess.SubprocessError):
            pass

    return CheckResult(
        name="gpu",
        status="warn",
        detail="nvidia-smi not found (use Ollama Vulkan/CPU or cloud profiles)",
    )


def run_all(project_root: Path) -> list[CheckResult]:
    """Execute all environment pre-flight checks and return ordered results."""
    ollama_fallbacks = _default_ollama_fallbacks()
    uv_fallbacks = _default_uv_fallbacks()
    results: list[CheckResult] = [
        check_python(),
        check_tool(
            "uv",
            "fail",
            "install via: winget install --id astral-sh.uv -e",
            fallback_paths=uv_fallbacks,
        ),
        check_tool("git", "fail", "install Git for Windows"),
        check_tool("docker", "warn", "needed for integration DB (uv run poe db-up)"),
        check_tool(
            "ollama",
            "warn",
            "install via: winget install --id Ollama.Ollama -e (or add to PATH)",
            fallback_paths=ollama_fallbacks,
        ),
        check_tool("supabase", "warn", "optional: scoop install supabase or npx supabase"),
        check_docker_daemon(),
        check_tcp("tcp:postgres_test", "127.0.0.1", POSTGRES_PORT),
        check_tcp("tcp:ollama", "127.0.0.1", OLLAMA_PORT),
        check_ollama_models(),
        check_gpu(),
        check_venv_location(),
        check_utf8_mode(),
    ]
    results.extend(check_path_hygiene(project_root))
    return results


def render_table(results: Sequence[CheckResult]) -> str:
    """Format check results using ASCII status tags safe for cp1252 consoles."""
    tag_map: dict[Status, str] = {"ok": "[ok]  ", "warn": "[warn]", "fail": "[FAIL]"}
    width = max((len(item.name) for item in results), default=12)
    lines = [f"{tag_map[item.status]} {item.name.ljust(width)}  {item.detail}" for item in results]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for SSM Studio environment doctor."""
    parser = argparse.ArgumentParser(description="SSM Studio environment pre-flight check")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON output")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any check reports fail",
    )
    args = parser.parse_args(argv)

    project_root = Path(__file__).resolve().parents[1]
    results = run_all(project_root)

    if args.as_json:
        print(json.dumps([asdict(item) for item in results], indent=2))
    else:
        print(render_table(results))

    if args.strict and any(item.status == "fail" for item in results):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
