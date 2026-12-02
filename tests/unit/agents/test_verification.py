"""Unit tests for deterministic verifier checks (AST, policy, citations, Mermaid, sandbox)."""

from __future__ import annotations

import pytest

from ssm_studio.agents.verification.citation_checks import (
    check_citations_and_equations,
    extract_citation_refs,
)
from ssm_studio.agents.verification.code_checks import (
    check_python_syntax_and_policy,
    extract_code_blocks,
)
from ssm_studio.agents.verification.mermaid_checks import check_mermaid_blocks
from ssm_studio.agents.verification.sandbox import run_code_smoke_test
from ssm_studio.core.contracts.agents import (
    AgentArtifact,
    ArtifactKind,
    CodeBlock,
    SpecialistName,
    VerificationIssueCode,
)
from ssm_studio.core.contracts.documents import ChunkType
from ssm_studio.core.contracts.retrieval import ChunkOrigin, Citation, ContextBundle, ContextItem


def _sample_bundle() -> ContextBundle:
    return ContextBundle(
        items=(
            ContextItem(
                citation=Citation(
                    ref="C1",
                    chunk_id="chunk-1",
                    doc_id="doc-1",
                    doc_title="S4 Paper",
                    page=3,
                    section="3. DPLR",
                    chunk_type=ChunkType.EQUATION,
                ),
                text=(
                    "S4 uses DPLR parameterization.\n$$\n\\dot{x}(t) = A x(t) + B u(t) \\tag{1}\n$$"
                ),
                origin=ChunkOrigin.HYBRID,
                score=0.95,
                token_count=24,
            ),
        ),
        facts=(),
        raw_tokens=50,
        pruned_tokens=24,
    )


def test_code_checks_catch_syntax_error_forbidden_construct_and_missing_nn_module() -> None:
    bad_syntax = extract_code_blocks("```python\ndef broken(:\n    pass\n```")
    assert len(bad_syntax) == 1
    issues_syn = check_python_syntax_and_policy(
        bad_syntax, specialist=SpecialistName.CODE_ARCHITECT, require_nn_module=True
    )
    assert any(i.code == VerificationIssueCode.SYNTAX_ERROR for i in issues_syn)

    forbidden_code = (
        CodeBlock(
            language="python",
            code=(
                "import subprocess\n"
                "import torch.nn as nn\n"
                "class BadBlock(nn.Module):\n"
                "    def forward(self, x):\n"
                "        subprocess.run(['echo', 'x'])\n"
                "        return x\n"
            ),
        ),
    )
    issues_forb = check_python_syntax_and_policy(
        forbidden_code, specialist=SpecialistName.CODE_ARCHITECT, require_nn_module=True
    )
    assert any(i.code == VerificationIssueCode.FORBIDDEN_CONSTRUCT for i in issues_forb)

    no_module = (CodeBlock(language="python", code="def helper(x):\n    return x + 1\n"),)
    issues_mod = check_python_syntax_and_policy(
        no_module, specialist=SpecialistName.CODE_ARCHITECT, require_nn_module=True
    )
    assert any(i.code == VerificationIssueCode.FORBIDDEN_CONSTRUCT for i in issues_mod)

    valid_module = (
        CodeBlock(
            language="python",
            code=(
                "import torch\n"
                "import torch.nn as nn\n"
                "class SelectiveSSM(nn.Module):\n"
                "    def forward(self, x: torch.Tensor) -> torch.Tensor:\n"
                "        return x\n"
            ),
        ),
    )
    assert (
        check_python_syntax_and_policy(
            valid_module, specialist=SpecialistName.CODE_ARCHITECT, require_nn_module=True
        )
        == []
    )


def test_citation_and_equation_grounding_checks() -> None:
    bundle = _sample_bundle()
    assert extract_citation_refs("Uses DPLR [C1] and [C2].") == ("C1", "C2")

    unknown = AgentArtifact(
        specialist=SpecialistName.COMPARATOR,
        kind=ArtifactKind.COMPARISON,
        markdown="S4 uses HiPPO [C9].",
        citations_used=("C9",),
    )
    issues_unk = check_citations_and_equations(unknown, bundle)
    assert any(i.code == VerificationIssueCode.UNKNOWN_CITATION for i in issues_unk)

    missing = AgentArtifact(
        specialist=SpecialistName.TECH_DOC,
        kind=ArtifactKind.ANSWER,
        markdown="S4 uses diagonal plus low-rank parameterization without citing anything.",
        citations_used=(),
    )
    issues_miss = check_citations_and_equations(missing, bundle)
    assert any(i.code == VerificationIssueCode.MISSING_CITATION for i in issues_miss)

    ungrounded_eq = AgentArtifact(
        specialist=SpecialistName.COMPARATOR,
        kind=ArtifactKind.COMPARISON,
        markdown="S4 equation [C1]:\n$$\n\\zeta(\\omega) = \\Gamma(\\kappa) + \\Psi(\\theta)\n$$",
        citations_used=("C1",),
    )
    issues_eq = check_citations_and_equations(ungrounded_eq, bundle)
    assert any(i.code == VerificationIssueCode.UNGROUNDED_EQUATION for i in issues_eq)

    grounded = AgentArtifact(
        specialist=SpecialistName.COMPARATOR,
        kind=ArtifactKind.COMPARISON,
        markdown="S4 uses DPLR [C1]:\n$$\n\\dot{x}(t) = A x(t) + B u(t)\n$$",
        citations_used=("C1",),
    )
    assert check_citations_and_equations(grounded, bundle) == []

    # Empty retrieval allows explicit refusal without citations
    empty_bundle = ContextBundle(items=(), facts=(), raw_tokens=0, pruned_tokens=0)
    refusal = AgentArtifact(
        specialist=SpecialistName.TECH_DOC,
        kind=ArtifactKind.ANSWER,
        markdown="Insufficient evidence in the retrieved corpus to answer this question.",
        citations_used=(),
    )
    assert check_citations_and_equations(refusal, empty_bundle, retrieval_empty=True) == []


def test_mermaid_checks_validate_headers_brackets_and_html() -> None:
    good = '```mermaid\nflowchart TD\n    A["Input (x)"] --> B["SSM State"]\n```'
    assert check_mermaid_blocks(good, specialist=SpecialistName.TECH_DOC) == []

    bad_header = "```mermaid\ngantt\n    title Bad\n```"
    issues_h = check_mermaid_blocks(bad_header, specialist=SpecialistName.TECH_DOC)
    assert any(i.code == VerificationIssueCode.MERMAID_INVALID for i in issues_h)

    bad_html = "```mermaid\nflowchart LR\n    A[<b>Bold</b>] --> B[End]\n```"
    issues_html = check_mermaid_blocks(bad_html, specialist=SpecialistName.TECH_DOC)
    assert any(i.code == VerificationIssueCode.MERMAID_INVALID for i in issues_html)

    unbalanced = "```mermaid\nflowchart TD\n    A[Unclosed --> B[End]\n```"
    issues_bal = check_mermaid_blocks(unbalanced, specialist=SpecialistName.TECH_DOC)
    assert any(i.code == VerificationIssueCode.MERMAID_INVALID for i in issues_bal)


@pytest.mark.parametrize("require_torch", [True, False])
def test_sandbox_smoke_test_handles_missing_torch_and_runs_pure_python(require_torch: bool) -> None:
    if require_torch:
        outcome = run_code_smoke_test(
            "import torch\nprint(torch.__name__)\n",
            require_torch=True,
            timeout_s=5.0,
        )
        # In this environment torch is not installed, so it must skip cleanly with reason.
        assert outcome.status in {"skipped", "passed"}
        if outcome.status == "skipped":
            assert "torch" in outcome.detail.lower()
    else:
        ok = run_code_smoke_test(
            "x = sum(i * i for i in range(5))\nassert x == 30\n",
            require_torch=False,
            timeout_s=5.0,
        )
        assert ok.status == "passed"

        bad = run_code_smoke_test(
            "import subprocess\nsubprocess.run(['echo'])\n",
            require_torch=False,
            timeout_s=5.0,
        )
        assert bad.status == "failed"
        assert "forbidden" in bad.detail.lower()
