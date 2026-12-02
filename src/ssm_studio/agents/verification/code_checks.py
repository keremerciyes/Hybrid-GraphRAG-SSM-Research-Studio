"""Deterministic AST syntax and security-policy verification for generated Python code."""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence

from ssm_studio.core.contracts.agents import (
    CodeBlock,
    SpecialistName,
    VerificationIssue,
    VerificationIssueCode,
)

_PYTHON_FENCE_RE = re.compile(
    r"```(?:python|py)\s*\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)

_FORBIDDEN_MODULE_ROOTS = frozenset(
    {
        "subprocess",
        "socket",
        "shutil",
        "ctypes",
        "multiprocessing",
        "http",
        "urllib",
        "requests",
        "httpx",
        "pty",
        "webbrowser",
    }
)

_FORBIDDEN_BUILTIN_CALLS = frozenset({"eval", "exec", "compile", "__import__"})
_FORBIDDEN_DOTTED_CALLS = frozenset(
    {
        "os.system",
        "os.popen",
        "os.remove",
        "os.unlink",
        "os.rmdir",
        "shutil.rmtree",
    }
)


def extract_code_blocks(markdown: str) -> tuple[CodeBlock, ...]:
    """Extract fenced Python blocks from Markdown output."""
    blocks: list[CodeBlock] = []
    for match in _PYTHON_FENCE_RE.finditer(markdown):
        code = match.group(1).strip()
        if code:
            blocks.append(CodeBlock(language="python", code=code))
    return tuple(blocks)


def _dotted_name(node: ast.AST) -> str | None:
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def _defines_nn_module(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for base in node.bases:
            name = _dotted_name(base)
            if name in {"nn.Module", "torch.nn.Module", "Module"}:
                return True
    return False


def _check_ast_node_policy(
    tree: ast.Module,
    *,
    specialist: SpecialistName,
    loc: str,
) -> list[VerificationIssue]:
    issues: list[VerificationIssue] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", maxsplit=1)[0]
                if root in _FORBIDDEN_MODULE_ROOTS:
                    issues.append(
                        VerificationIssue(
                            code=VerificationIssueCode.FORBIDDEN_CONSTRUCT,
                            specialist=specialist,
                            message=f"Forbidden import '{alias.name}' in generated code",
                            location=loc,
                        )
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".", maxsplit=1)[0]
            if root in _FORBIDDEN_MODULE_ROOTS:
                issues.append(
                    VerificationIssue(
                        code=VerificationIssueCode.FORBIDDEN_CONSTRUCT,
                        specialist=specialist,
                        message=f"Forbidden import from '{node.module}' in generated code",
                        location=loc,
                    )
                )
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_BUILTIN_CALLS:
                issues.append(
                    VerificationIssue(
                        code=VerificationIssueCode.FORBIDDEN_CONSTRUCT,
                        specialist=specialist,
                        message=f"Forbidden call '{node.func.id}()' in generated code",
                        location=loc,
                    )
                )
            else:
                dotted = _dotted_name(node.func)
                if dotted in _FORBIDDEN_DOTTED_CALLS:
                    issues.append(
                        VerificationIssue(
                            code=VerificationIssueCode.FORBIDDEN_CONSTRUCT,
                            specialist=specialist,
                            message=f"Forbidden call '{dotted}()' in generated code",
                            location=loc,
                        )
                    )
    return issues


def check_python_syntax_and_policy(
    blocks: Sequence[CodeBlock],
    *,
    specialist: SpecialistName,
    require_nn_module: bool = False,
) -> list[VerificationIssue]:
    """Validate Python AST syntax, forbidden imports/calls, and optional nn.Module requirement."""
    issues: list[VerificationIssue] = []
    has_nn_module = False

    for idx, block in enumerate(blocks, start=1):
        if block.language.lower() not in {"python", "py"}:
            continue
        loc = f"code_block_{idx}"
        try:
            tree = ast.parse(block.code)
        except SyntaxError as exc:
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.SYNTAX_ERROR,
                    specialist=specialist,
                    message=f"Python syntax error at line {exc.lineno}: {exc.msg}",
                    location=loc,
                )
            )
            continue

        if _defines_nn_module(tree):
            has_nn_module = True
        issues.extend(_check_ast_node_policy(tree, specialist=specialist, loc=loc))

    if require_nn_module and blocks and not has_nn_module:
        issues.append(
            VerificationIssue(
                code=VerificationIssueCode.FORBIDDEN_CONSTRUCT,
                specialist=specialist,
                message="Generated PyTorch code must define a torch.nn.Module subclass",
                location="code_blocks",
            )
        )
    return issues
