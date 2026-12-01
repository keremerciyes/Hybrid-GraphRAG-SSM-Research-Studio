"""Atomic block tokenizer preserving equations, tables, code, and pseudocode."""

from __future__ import annotations

import re

from ssm_studio.core.contracts.documents import ChunkType, ParsedBlock

_FENCE_RE = re.compile(r"^\s*(```|~~~)(.*)$")
_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*$")
_BEGIN_MATH_ENV_RE = re.compile(
    r"^\s*\\begin\{(align\*?|equation\*?|gather\*?|multline\*?|eqnarray\*?)\}"
)
_ALGO_START_RE = re.compile(r"^\s*(?:\*\*)?Algorithm\s+\d+\b", re.IGNORECASE)
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_EQ_LABEL_RE = re.compile(
    r"(?:\\tag\{([^}]+)\}|\\label\{([^}]+)\}|\((\d+(?:\.\d+)?)\)\s*$)",
    re.MULTILINE,
)


def extract_equation_labels(text: str) -> tuple[str, ...]:
    """Extract LaTeX \\tag, \\label, or trailing (N) equation identifiers."""
    labels: list[str] = []
    for match in _EQ_LABEL_RE.finditer(text):
        label = match.group(1) or match.group(2) or match.group(3)
        if label and label not in labels:
            labels.append(label.strip())
    return tuple(labels)


def _is_special_start(line: str, next_line: str | None) -> bool:
    stripped = line.lstrip()
    if _FENCE_RE.match(line) or _HEADING_RE.match(line):
        return True
    if stripped.startswith("$$") or _BEGIN_MATH_ENV_RE.match(line):
        return True
    if _ALGO_START_RE.match(line):
        return True
    return bool(
        _TABLE_ROW_RE.match(line) and next_line is not None and _TABLE_ROW_RE.match(next_line)
    )


def _consume_fence(lines: list[str], start: int, marker: str, info: str) -> tuple[ParsedBlock, int]:
    idx = start + 1
    while idx < len(lines):
        if lines[idx].lstrip().startswith(marker):
            idx += 1
            break
        idx += 1
    content = "\n".join(lines[start:idx])
    info_lower = info.lower()
    is_pseudo = (
        "pseudo" in info_lower or "algorithm" in info_lower or bool(_ALGO_START_RE.search(content))
    )
    block_type = ChunkType.PSEUDOCODE if is_pseudo else ChunkType.CODE
    return ParsedBlock(block_type=block_type, content=content, page_number=1), idx


_INLINE_DISPLAY_MARKERS = 2
_MIN_INLINE_DISPLAY_LEN = 4


def _consume_dollar_math(lines: list[str], start: int) -> tuple[ParsedBlock, int]:
    first = lines[start].strip()
    if first.count("$$") >= _INLINE_DISPLAY_MARKERS and len(first) > _MIN_INLINE_DISPLAY_LEN:
        content = lines[start]
        return (
            ParsedBlock(
                block_type=ChunkType.EQUATION,
                content=content,
                page_number=1,
                equation_labels=extract_equation_labels(content),
            ),
            start + 1,
        )
    idx = start + 1
    while idx < len(lines):
        if "$$" in lines[idx]:
            idx += 1
            break
        idx += 1
    content = "\n".join(lines[start:idx])
    return (
        ParsedBlock(
            block_type=ChunkType.EQUATION,
            content=content,
            page_number=1,
            equation_labels=extract_equation_labels(content),
        ),
        idx,
    )


def _consume_math_env(lines: list[str], start: int, env_name: str) -> tuple[ParsedBlock, int]:
    end_marker = f"\\end{{{env_name}}}"
    idx = start
    while idx < len(lines):
        if end_marker in lines[idx]:
            idx += 1
            break
        idx += 1
    content = "\n".join(lines[start:idx])
    return (
        ParsedBlock(
            block_type=ChunkType.EQUATION,
            content=content,
            page_number=1,
            equation_labels=extract_equation_labels(content),
        ),
        idx,
    )


def _consume_contiguous(
    lines: list[str],
    start: int,
    *,
    block_type: ChunkType,
    stop_on_special: bool = False,
) -> tuple[ParsedBlock, int]:
    idx = start
    while idx < len(lines):
        if not lines[idx].strip():
            break
        if stop_on_special and idx > start:
            nxt = lines[idx + 1] if idx + 1 < len(lines) else None
            if _is_special_start(lines[idx], nxt):
                break
        if block_type == ChunkType.TABLE and not _TABLE_ROW_RE.match(lines[idx]):
            break
        idx += 1
    content = "\n".join(lines[start:idx])
    return ParsedBlock(block_type=block_type, content=content, page_number=1), idx


def tokenize_markdown_blocks(
    markdown: str,
    *,
    page_number: int = 1,
    page_end: int | None = None,
    initial_section: str | None = None,
) -> list[ParsedBlock]:
    """Tokenize Markdown into atomic blocks without splitting math, tables, or code."""
    lines = markdown.replace("\r\n", "\n").splitlines()
    blocks: list[ParsedBlock] = []
    current_section = initial_section
    idx = 0
    resolved_page_end = page_end if page_end is not None else page_number

    while idx < len(lines):
        line = lines[idx]
        if not line.strip():
            idx += 1
            continue

        fence_match = _FENCE_RE.match(line)
        heading_match = _HEADING_RE.match(line)
        env_match = _BEGIN_MATH_ENV_RE.match(line)
        nxt = lines[idx + 1] if idx + 1 < len(lines) else None

        if fence_match:
            blk, idx = _consume_fence(lines, idx, fence_match.group(1), fence_match.group(2))
        elif heading_match:
            current_section = heading_match.group(2).strip()
            blk = ParsedBlock(
                block_type=ChunkType.TEXT,
                content=line.strip(),
                page_number=page_number,
                page_end=resolved_page_end,
                section_title=current_section,
                is_heading=True,
            )
            idx += 1
        elif line.lstrip().startswith("$$"):
            blk, idx = _consume_dollar_math(lines, idx)
        elif env_match:
            blk, idx = _consume_math_env(lines, idx, env_match.group(1))
        elif _ALGO_START_RE.match(line):
            blk, idx = _consume_contiguous(lines, idx, block_type=ChunkType.PSEUDOCODE)
        elif _TABLE_ROW_RE.match(line) and nxt is not None and _TABLE_ROW_RE.match(nxt):
            blk, idx = _consume_contiguous(lines, idx, block_type=ChunkType.TABLE)
        else:
            blk, idx = _consume_contiguous(
                lines,
                idx,
                block_type=ChunkType.TEXT,
                stop_on_special=True,
            )

        blocks.append(
            blk.model_copy(
                update={
                    "page_number": page_number,
                    "page_end": resolved_page_end,
                    "section_title": blk.section_title or current_section,
                }
            )
        )

    return blocks
