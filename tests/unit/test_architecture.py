"""AST architecture boundary enforcement tests (complementing import-linter)."""

from __future__ import annotations

import ast
from pathlib import Path

_CONFINED_PACKAGES: dict[str, tuple[str, ...]] = {
    "fastapi": ("ssm_studio.interfaces",),
    "starlette": ("ssm_studio.interfaces",),
    "uvicorn": ("ssm_studio.interfaces",),
    "sse_starlette": ("ssm_studio.interfaces",),
    "chainlit": ("ssm_studio.interfaces",),
    "typer": ("ssm_studio.interfaces",),
    "fastmcp": ("ssm_studio.interfaces",),
    "openai": ("ssm_studio.llm.providers",),
    "anthropic": ("ssm_studio.llm.providers",),
    "langgraph": ("ssm_studio.agents",),
    "langchain_core": ("ssm_studio.agents",),
    "asyncpg": ("ssm_studio.graphrag.store",),
    "psycopg": ("ssm_studio.graphrag.store",),
    "pgvector": ("ssm_studio.graphrag.store",),
    "supabase": ("ssm_studio.graphrag.store", "ssm_studio.ingestion.sources.supabase_storage"),
}

_CONTRACTS_ALLOWED_SSM_PREFIXES = ("ssm_studio.core.contracts", "ssm_studio.core.errors")
_CONTRACTS_ALLOWED_THIRD_PARTY = {"pydantic"}


def _is_allowed_prefix(module_name: str, prefixes: tuple[str, ...]) -> bool:
    return any(module_name == p or module_name.startswith(f"{p}.") for p in prefixes)


def check_module_ast(module_name: str, source: str) -> list[str]:
    """Return architecture invariant violations found in a Python module source."""
    tree = ast.parse(source)
    violations: list[str] = []
    is_contract = _is_allowed_prefix(module_name, ("ssm_studio.core.contracts",))

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level > 0:
                violations.append(f"{module_name}: relative import forbidden (level={node.level})")
            if node.module:
                _check_imported_root(module_name, node.module, is_contract, violations)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                _check_imported_root(module_name, alias.name, is_contract, violations)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
        ):
            violations.append(f"{module_name}: print() is forbidden in library code")

    return violations


def _check_imported_root(
    module_name: str,
    imported: str,
    is_contract: bool,
    violations: list[str],
) -> None:
    root = imported.split(".", maxsplit=1)[0]
    if root in _CONFINED_PACKAGES and not _is_allowed_prefix(module_name, _CONFINED_PACKAGES[root]):
        violations.append(
            f"{module_name}: confined package '{root}' imported outside allowed scope"
        )
    if (
        is_contract
        and root == "ssm_studio"
        and not _is_allowed_prefix(imported, _CONTRACTS_ALLOWED_SSM_PREFIXES)
    ):
        violations.append(f"{module_name}: contracts may not import '{imported}'")
    if is_contract and root in _CONFINED_PACKAGES and root not in _CONTRACTS_ALLOWED_THIRD_PARTY:
        violations.append(f"{module_name}: contracts may not import third-party '{root}'")


def test_all_source_modules_respect_architecture_invariants() -> None:
    src_root = Path(__file__).resolve().parents[2] / "src" / "ssm_studio"
    py_files = sorted(src_root.rglob("*.py"))
    assert py_files, "expected source files under src/ssm_studio"
    all_violations: list[str] = []
    for file_path in py_files:
        rel = file_path.relative_to(src_root.parent).with_suffix("")
        parts = rel.parts[:-1] if rel.parts[-1] == "__init__" else rel.parts
        module_name = ".".join(parts)
        source = file_path.read_text(encoding="utf-8")
        all_violations.extend(check_module_ast(module_name, source))
    assert not all_violations, "\n".join(all_violations)


def test_ast_checker_catches_confined_package_violation() -> None:
    bad = "import openai\n"
    violations = check_module_ast("ssm_studio.agents.bad", bad)
    assert any("confined package 'openai'" in item for item in violations)


def test_ast_checker_catches_contract_impurity() -> None:
    bad = "from ssm_studio.core.config import Settings\n"
    violations = check_module_ast("ssm_studio.core.contracts.bad", bad)
    assert any("contracts may not import" in item for item in violations)


def test_ast_checker_catches_relative_import_and_print() -> None:
    bad = "from .errors import StudioError\nprint('hi')\n"
    violations = check_module_ast("ssm_studio.core.bad", bad)
    assert len(violations) == 2
