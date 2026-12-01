"""Unit and Hypothesis property tests for math- and code-aware chunking."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from ssm_studio.core.contracts.documents import ChunkType, ParsedBlock, ParsedDocument
from ssm_studio.ingestion.chunking.blocks import extract_equation_labels, tokenize_markdown_blocks
from ssm_studio.ingestion.chunking.chunker import MathAwareChunker
from ssm_studio.ingestion.hashing import sha256_text


def _make_doc(blocks: tuple[ParsedBlock, ...]) -> ParsedDocument:
    markdown = "\n\n".join(b.content for b in blocks)
    return ParsedDocument(
        title="Test SSM Paper",
        source_path="papers/test.pdf",
        file_hash=sha256_text(markdown),
        markdown=markdown,
        page_count=max(b.page_number for b in blocks),
        parser_name="test",
        parser_version="v1",
        blocks=blocks,
    )


def test_tokenize_preserves_equations_tables_and_algorithms() -> None:
    md = "\n".join(
        [
            "# 2. State Space Formulations",
            "Continuous SSM maps input $u(t)$ via:",
            "$$",
            "x'(t) = A x(t) + B u(t) \\tag{3}",
            "$$",
            "| Model | Kernel | Complexity |",
            "| --- | --- | --- |",
            "| S4 | DPLR | O(N log N) |",
            "```python",
            "def scan_step(a, b, x, u):",
            "    return a * x + b * u",
            "```",
            "Algorithm 1: Selective Scan",
            "1: Compute Delta = softplus(W_x + b)",
            "2: Discretize A_bar = exp(Delta * A)",
        ]
    )
    blocks = tokenize_markdown_blocks(md, page_number=3)
    types = [b.block_type for b in blocks]
    assert ChunkType.EQUATION in types
    assert ChunkType.TABLE in types
    assert ChunkType.CODE in types
    assert ChunkType.PSEUDOCODE in types
    eq_block = next(b for b in blocks if b.block_type == ChunkType.EQUATION)
    assert eq_block.equation_labels == ("3",)
    assert eq_block.section_title == "2. State Space Formulations"
    assert extract_equation_labels("\\begin{equation} y = Cx \\label{eq:out} \\end{equation}") == (
        "eq:out",
    )


def test_oversized_equation_stays_atomic_and_standalone() -> None:
    huge_terms = " + ".join(f"A_{{{i}}} x_{{{i}}}" for i in range(120))
    eq_text = f"$$\ny(t) = {huge_terms}\n$$"
    doc = _make_doc(
        (
            ParsedBlock(block_type=ChunkType.TEXT, content="Intro sentence.", page_number=1),
            ParsedBlock(block_type=ChunkType.TEXT, content=eq_text, page_number=2),
            ParsedBlock(block_type=ChunkType.TEXT, content="Following sentence.", page_number=2),
        )
    )
    chunks = MathAwareChunker(max_tokens=80).chunk(doc)
    eq_chunks = [c for c in chunks if c.chunk_type == ChunkType.EQUATION]
    assert len(eq_chunks) == 1
    assert eq_text in eq_chunks[0].content
    assert eq_chunks[0].content.count("$$") == 2


@given(
    st.lists(
        st.tuples(
            st.integers(min_value=1, max_value=8),
            st.sampled_from(["prose", "eq_dollar", "eq_align", "table", "code"]),
            st.text(
                alphabet="abcdefghijklmnopqrstuvwxyz0123456789+-=* ",
                min_size=8,
                max_size=60,
            ),
        ),
        min_size=1,
        max_size=14,
    )
)
@settings(max_examples=60)
def test_property_atomic_blocks_never_split_and_pages_monotonic(
    items: list[tuple[int, str, str]],
) -> None:
    sorted_items = sorted(items, key=lambda x: x[0])
    blocks: list[ParsedBlock] = []
    expected_equations: list[str] = []
    expected_tables: list[str] = []

    for idx, (page, kind, body) in enumerate(sorted_items):
        safe = body.strip() or f"term_{idx}"
        if kind == "eq_dollar":
            content = f"$$\nx_{idx} = {safe}\n$$"
            expected_equations.append(content)
        elif kind == "eq_align":
            content = f"\\begin{{align}}\ny_{idx} &= {safe}\n\\end{{align}}"
            expected_equations.append(content)
        elif kind == "table":
            content = f"| ColA | ColB |\n| --- | --- |\n| r{idx} | {safe} |"
            expected_tables.append(content)
        elif kind == "code":
            content = f"```python\nx_{idx} = '{safe}'\n```"
        else:
            content = f"Paragraph {idx}: {safe} repeated enough words to pack chunks."
        blocks.append(ParsedBlock(block_type=ChunkType.TEXT, content=content, page_number=page))

    doc = _make_doc(tuple(blocks))
    chunks = MathAwareChunker(max_tokens=64).chunk(doc)
    assert chunks

    # Monotonic page numbers
    pages = [c.page_number for c in chunks]
    assert pages == sorted(pages)

    # Every $$ block and table must survive unbroken inside a single chunk
    for eq in expected_equations:
        assert any(eq in c.content for c in chunks)
    for tbl in expected_tables:
        assert any(tbl in c.content for c in chunks)

    # No chunk may have an odd number of $$ delimiters
    for chunk in chunks:
        assert chunk.content.count("$$") % 2 == 0
