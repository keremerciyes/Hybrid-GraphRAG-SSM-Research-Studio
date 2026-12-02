"""Deterministic citation resolution and LaTeX equation grounding checks."""

from __future__ import annotations

import re

from ssm_studio.core.contracts.agents import (
    AgentArtifact,
    SpecialistName,
    VerificationIssue,
    VerificationIssueCode,
)
from ssm_studio.core.contracts.retrieval import ContextBundle

_CITATION_RE = re.compile(r"\[(C[1-9]\d*)\]")
_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_DISPLAY_LATEX_RE = re.compile(
    r"\$\$(.*?)\$\$|\\begin\{(?:align\*?|equation\*?|gather\*?)\}(.*?)\\end\{(?:align\*?|equation\*?|gather\*?)\}",
    re.DOTALL,
)
_MATH_TOKEN_RE = re.compile(r"\\[A-Za-z]+|[A-Za-z]+|\d+")
_MATH_STOPWORDS = frozenset({"tag", "text", "left", "right", "begin", "end", "align", "equation"})


def extract_citation_refs(markdown: str) -> tuple[str, ...]:
    """Return unique ordered citation refs (e.g. ('C1', 'C3')) found in markdown."""
    return tuple(dict.fromkeys(_CITATION_RE.findall(markdown)))


def _math_tokens(latex: str) -> set[str]:
    return {
        tok.casefold()
        for tok in _MATH_TOKEN_RE.findall(latex)
        if tok.lstrip("\\").casefold() not in _MATH_STOPWORDS
    }


def _extract_display_equations(markdown: str) -> list[str]:
    cleaned = _FENCE_RE.sub("", markdown)
    eqs: list[str] = []
    for match in _DISPLAY_LATEX_RE.finditer(cleaned):
        body = (match.group(1) or match.group(2) or "").strip()
        if body:
            eqs.append(body)
    return eqs


def check_citations_and_equations(
    artifact: AgentArtifact,
    bundle: ContextBundle | None,
    *,
    retrieval_empty: bool = False,
) -> list[VerificationIssue]:
    """Verify non-empty output, valid [C#] refs, citation presence, and LaTeX overlap."""
    issues: list[VerificationIssue] = []
    text = artifact.markdown.strip()
    if not text:
        issues.append(
            VerificationIssue(
                code=VerificationIssueCode.EMPTY_OUTPUT,
                specialist=artifact.specialist,
                message="Specialist produced empty markdown output",
                location="markdown",
            )
        )
        return issues

    if retrieval_empty and "insufficient evidence" in text.casefold():
        return issues

    cit_map = bundle.citation_map if bundle is not None else {}
    refs = extract_citation_refs(text)

    for ref in refs:
        if ref not in cit_map:
            issues.append(
                VerificationIssue(
                    code=VerificationIssueCode.UNKNOWN_CITATION,
                    specialist=artifact.specialist,
                    message=f"Citation [{ref}] does not exist in retrieved ContextBundle",
                    location=f"[{ref}]",
                )
            )

    if bundle is not None and bundle.items and not refs:
        issues.append(
            VerificationIssue(
                code=VerificationIssueCode.MISSING_CITATION,
                specialist=artifact.specialist,
                message="Output contains claims without any [C#] citation from ContextBundle",
                location="markdown",
            )
        )

    if artifact.specialist in {SpecialistName.COMPARATOR, SpecialistName.TECH_DOC} and bundle:
        cited_texts = [item.text for item in bundle.items if item.citation.ref in refs or not refs]
        corpus_tokens = _math_tokens("\n".join(cited_texts))
        for idx, eq in enumerate(_extract_display_equations(text), start=1):
            eq_tokens = _math_tokens(eq)
            if eq_tokens and corpus_tokens and not (eq_tokens & corpus_tokens):
                issues.append(
                    VerificationIssue(
                        code=VerificationIssueCode.UNGROUNDED_EQUATION,
                        specialist=artifact.specialist,
                        message=(
                            f"Display equation #{idx} shares no math symbols with cited context"
                        ),
                        location=f"equation_{idx}",
                    )
                )

    return issues
