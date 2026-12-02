"""Deterministic Mermaid diagram header, bracket-balance, and HTML-tag checks."""

from __future__ import annotations

import re

from ssm_studio.core.contracts.agents import (
    SpecialistName,
    VerificationIssue,
    VerificationIssueCode,
)

_MERMAID_FENCE_RE = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_ALLOWED_HEADER_RE = re.compile(
    r"^(?:flowchart\s+(?:TD|TB|BT|RL|LR)|graph\s+(?:TD|TB|BT|RL|LR)|"
    r"sequenceDiagram|stateDiagram(?:-v2)?|classDiagram|erDiagram|xychart-beta)\b"
)
_HTML_TAG_RE = re.compile(r"<[a-zA-Z/][^>]*>")
_BRACKET_PAIRS = {"[": "]", "(": ")", "{": "}"}
_CLOSING_TO_OPENING = {v: k for k, v in _BRACKET_PAIRS.items()}


def _has_balanced_brackets(diagram: str) -> bool:
    stack: list[str] = []
    in_quotes = False
    escaped = False
    for ch in diagram:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            continue
        if in_quotes:
            continue
        if ch in _BRACKET_PAIRS:
            stack.append(ch)
        elif ch in _CLOSING_TO_OPENING:
            if not stack or stack[-1] != _CLOSING_TO_OPENING[ch]:
                return False
            stack.pop()
    return not stack and not in_quotes


def check_mermaid_blocks(
    markdown: str,
    *,
    specialist: SpecialistName,
) -> list[VerificationIssue]:
    """Validate every fenced ```mermaid block for allowed header, balance, and zero HTML."""
    issues: list[VerificationIssue] = []
    for idx, match in enumerate(_MERMAID_FENCE_RE.finditer(markdown), start=1):
        body = match.group(1).strip()
        loc = f"mermaid_{idx}"
        if not body:
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.MERMAID_INVALID,
                    specialist=specialist,
                    message="Empty Mermaid diagram block",
                    location=loc,
                )
            )
            continue

        content_lines = [
            line.strip()
            for line in body.splitlines()
            if line.strip() and not line.strip().startswith("%%")
        ]
        if not content_lines or _ALLOWED_HEADER_RE.match(content_lines[0]) is None:
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.MERMAID_INVALID,
                    specialist=specialist,
                    message=f"Unsupported or missing Mermaid diagram header in {loc}",
                    location=loc,
                )
            )
        if _HTML_TAG_RE.search(body):
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.MERMAID_INVALID,
                    specialist=specialist,
                    message=f"HTML tags are forbidden inside Mermaid labels ({loc})",
                    location=loc,
                )
            )
        if not _has_balanced_brackets(body):
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.MERMAID_INVALID,
                    specialist=specialist,
                    message=f"Unbalanced brackets or quotes in Mermaid diagram ({loc})",
                    location=loc,
                )
            )
    return issues
