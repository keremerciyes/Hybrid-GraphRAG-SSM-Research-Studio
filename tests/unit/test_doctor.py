"""Unit tests for scripts/doctor.py environment pre-flight checks."""

from __future__ import annotations

import importlib.util
import json
import socket
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest


def _load_doctor() -> ModuleType:
    if "ssm_doctor" in sys.modules:
        return sys.modules["ssm_doctor"]
    repo_root = Path(__file__).resolve().parents[2]
    script_path = repo_root / "scripts" / "doctor.py"
    spec = importlib.util.spec_from_file_location("ssm_doctor", script_path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ssm_doctor"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_check_python_ok_and_fail() -> None:
    doc = _load_doctor()
    assert doc.check_python((3, 12)).status == "ok"
    assert doc.check_python((3, 11)).status == "fail"


def test_check_tool_found_fallback_and_missing(tmp_path: Path) -> None:
    doc = _load_doctor()
    ok_res = doc.check_tool("uv", "fail", "install uv", which=lambda _: "C:/bin/uv.exe")
    assert ok_res.status == "ok"

    fake_ollama = tmp_path / "ollama.exe"
    fake_ollama.write_text("", encoding="utf-8")
    warn_res = doc.check_tool(
        "ollama",
        "warn",
        "add to PATH",
        which=lambda _: None,
        fallback_paths=(fake_ollama,),
    )
    assert warn_res.status == "warn"
    assert "not on PATH" in warn_res.detail

    fail_res = doc.check_tool("uv", "fail", "install uv", which=lambda _: None)
    assert fail_res.status == "fail"


def test_check_path_hygiene_and_venv() -> None:
    doc = _load_doctor()
    bad = doc.check_path_hygiene(Path("C:/Users/me/OneDrive/Antigr project/repo"))
    names = {item.name for item in bad}
    assert names == {"path_onedrive", "path_spaces"}

    good = doc.check_path_hygiene(Path("C:/dev/ssm-studio"))
    assert len(good) == 1
    assert good[0].status == "ok"

    assert doc.check_venv_location(Path("C:/Users/me/OneDrive/.venv")).status == "warn"
    assert doc.check_venv_location(Path("C:/local/venv")).status == "ok"


def test_check_tcp_unused_port_warns() -> None:
    doc = _load_doctor()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    unused_port = int(sock.getsockname()[1])
    sock.close()
    res = doc.check_tcp("tcp:unused", "127.0.0.1", unused_port, timeout=0.2)
    assert res.status == "warn"


def test_check_utf8_mode() -> None:
    doc = _load_doctor()
    assert doc.check_utf8_mode(1).status == "ok"
    assert doc.check_utf8_mode(0).status == "warn"


def test_check_gpu_paths() -> None:
    doc = _load_doctor()
    warn_res = doc.check_gpu(which=lambda _: None, platform="linux")
    assert warn_res.status == "warn"

    def _fake_runner(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=["nvidia-smi"],
            returncode=0,
            stdout="NVIDIA RTX 3060, 12288 MiB\n",
            stderr="",
        )

    ok_res = doc.check_gpu(
        which=lambda _: "C:/Windows/System32/nvidia-smi.exe",
        runner=_fake_runner,
        platform="win32",
    )
    assert ok_res.status == "ok"
    assert "12288" in ok_res.detail


def test_check_ollama_models_with_fake_fetcher() -> None:
    doc = _load_doctor()
    payload = json.dumps(
        {
            "models": [
                {"name": "nomic-embed-text:latest"},
                {"name": "qwen2.5:1.5b-instruct-q4_K_M"},
            ]
        }
    ).encode("utf-8")
    res = doc.check_ollama_models(fetcher=lambda _u, _t: payload)
    assert res.status == "ok"
    assert "nomic-embed-text" in res.detail


def test_render_table_and_cli_flags(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    doc = _load_doctor()
    fake_results = [
        doc.CheckResult("python", "ok", "Python 3.12"),
        doc.CheckResult("tool:uv", "fail", "missing"),
    ]
    table = doc.render_table(fake_results)
    assert "[ok]" in table
    assert "[FAIL]" in table

    monkeypatch.setattr(doc, "run_all", lambda _root: fake_results)
    assert doc.main(["--json"]) == 0
    out = capsys.readouterr().out
    decoded = json.loads(out)
    assert len(decoded) == 2
    assert doc.main(["--strict"]) == 1
