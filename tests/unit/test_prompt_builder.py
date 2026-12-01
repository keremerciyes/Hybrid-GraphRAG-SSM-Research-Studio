"""Unit tests for KV-cache-friendly PromptBuilder, prefix hash invariants, and template lints."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from ssm_studio.core.contracts.documents import ChunkType
from ssm_studio.core.contracts.kg import KGEntityType, KGRelationType
from ssm_studio.core.contracts.retrieval import (
    ChunkHit,
    ChunkOrigin,
    Citation,
    ContextItem,
    GraphFact,
)
from ssm_studio.core.errors import ConfigurationError
from ssm_studio.llm.prompts.builder import PromptBuilder, PromptBuildInput
from ssm_studio.llm.tokens import CalibratedTokenCounter


class _SampleOutput(BaseModel):
    selected_refs: list[str]
    reason: str


def _make_context_items() -> tuple[ContextItem, ContextItem]:
    c1 = ContextItem(
        citation=Citation(
            ref="C1",
            chunk_id="chunk-b",
            doc_id="doc-2",
            doc_title="S4 Paper",
            page=4,
            section="3. DPLR",
            chunk_type=ChunkType.EQUATION,
        ),
        text="$$\\dot{x}(t) = A x(t) + B u(t)$$",
        origin=ChunkOrigin.HYBRID,
        score=0.9,
        token_count=12,
    )
    c2 = ContextItem(
        citation=Citation(
            ref="C2",
            chunk_id="chunk-a",
            doc_id="doc-1",
            doc_title="HiPPO Paper",
            page=2,
            section="2. Projections",
            chunk_type=ChunkType.TEXT,
        ),
        text="HiPPO projects continuous history onto Legendre polynomials.",
        origin=ChunkOrigin.GRAPH,
        score=0.8,
        token_count=10,
    )
    return c1, c2


def test_prefix_sha256_identical_across_different_queries_and_contexts() -> None:
    builder = PromptBuilder()
    schema = _SampleOutput.model_json_schema()
    c1, c2 = _make_context_items()
    facts = (
        GraphFact(
            entity_id="e2",
            entity_name="HiPPO-LegS",
            entity_type=KGEntityType.EQUATION,
            hop=2,
            via_relation=KGRelationType.USES_EQUATION,
            direction="out",
            edge_weight=0.9,
            source_name="S4",
        ),
        GraphFact(
            entity_id="e1",
            entity_name="S4",
            entity_type=KGEntityType.ARCHITECTURE,
            hop=1,
            via_relation=KGRelationType.EXTENDS,
            direction="out",
            edge_weight=0.95,
            source_name="Mamba",
        ),
    )

    parts_a = builder.build(
        PromptBuildInput(
            template_name="pruner.v1",
            user_query="Explain HiPPO polynomial projection.",
            output_schema=schema,
            few_shot_examples=(("Example input", '{"selected_refs": ["C1"]}'),),
            context_items=(c1, c2),
            graph_facts=facts,
        )
    )
    parts_b = builder.build(
        PromptBuildInput(
            template_name="pruner.v1",
            user_query="Compare Mamba-2 SSD and S4 DPLR complexity.",
            output_schema=schema,
            few_shot_examples=(("Example input", '{"selected_refs": ["C1"]}'),),
            context_items=(c2,),
            graph_facts=(),
            verifier_feedback="Add missing citation [C1].",
        )
    )

    assert parts_a.prefix_sha256 == parts_b.prefix_sha256
    assert parts_a.static_prefix == parts_b.static_prefix
    assert parts_a.dynamic_suffix != parts_b.dynamic_suffix
    # Context items sorted deterministically: HiPPO Paper (page 2) before S4 Paper (page 4)
    suffix_text = "\n".join(m.content for m in parts_a.dynamic_suffix)
    assert suffix_text.index("HiPPO Paper") < suffix_text.index("S4 Paper")
    # Untrusted data delimiters & query last
    assert "<retrieved_context>" in suffix_text
    assert "<graph_facts>" in suffix_text
    assert parts_a.dynamic_suffix[-1].content.endswith("Explain HiPPO polynomial projection.")
    assert parts_b.dynamic_suffix[-1].content.endswith(
        "Compare Mamba-2 SSD and S4 DPLR complexity."
    )


def test_prefix_changes_when_schema_or_template_changes() -> None:
    builder = PromptBuilder()
    p1 = builder.build(
        PromptBuildInput(
            template_name="pruner.v1",
            user_query="Query 1",
            output_schema=_SampleOutput.model_json_schema(),
        )
    )
    p2 = builder.build(
        PromptBuildInput(
            template_name="kg_extract.v1",
            user_query="Query 1",
            output_schema=_SampleOutput.model_json_schema(),
        )
    )
    assert p1.prefix_sha256 != p2.prefix_sha256


def test_volatile_placeholders_forbidden_in_templates(tmp_path: Path) -> None:
    bad_template = tmp_path / "bad.v1.md"
    bad_template.write_text("Current date is {now}. Request {request_id}.", encoding="utf-8")
    builder = PromptBuilder(templates_dir=tmp_path)
    with pytest.raises(ConfigurationError, match="volatile"):
        builder.build(PromptBuildInput(template_name="bad.v1", user_query="hi"))


def test_all_shipped_templates_pass_volatile_token_lint() -> None:
    builder = PromptBuilder()
    templates = list(builder.templates_dir.glob("*.md"))
    assert templates, "expected versioned prompt templates"
    for tpl in templates:
        parts = builder.build(PromptBuildInput(template_name=tpl.stem, user_query="smoke"))
        assert len(parts.prefix_sha256) == 64


def test_calibrated_token_counter_never_fails_offline() -> None:
    counter = CalibratedTokenCounter()
    tokens = counter.count_text("State Space Duality $$Y = (L \\circ Q K^T) V$$", model="unknown-x")
    assert tokens > 0
    _ = ChunkHit
