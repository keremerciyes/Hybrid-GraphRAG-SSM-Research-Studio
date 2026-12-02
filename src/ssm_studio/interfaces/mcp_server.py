"""Thin FastMCP server wrapper (`studio-mcp`) over ResearchStudioService."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Awaitable, Callable
from typing import Literal, cast

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from ssm_studio.core.container import build_service
from ssm_studio.core.contracts.agents import StudioResponse
from ssm_studio.core.contracts.common import ModelProfileName, StrictContract
from ssm_studio.core.contracts.retrieval import RetrievalQuery, RetrievalResult, SearchRequest
from ssm_studio.core.errors import StudioError
from ssm_studio.core.logs import configure_logging
from ssm_studio.core.service import ResearchStudioService

_MIN_COMPARE_PAPERS = 2
_MAX_TOP_K = 200


class SearchHitSummary(StrictContract):
    """Compact MCP-serializable retrieval chunk hit."""

    chunk_id: str
    doc_title: str
    page_number: int
    section_title: str | None = None
    score: float
    content: str


class GraphFactSummary(StrictContract):
    """Compact MCP-serializable Knowledge Graph traversal fact."""

    entity_name: str
    entity_type: str
    hop: int
    via_relation: str | None = None
    path: tuple[str, ...] = ()


class SearchToolResult(StrictContract):
    """Structured result returned by the `search_graphrag` MCP tool."""

    empty: bool
    hits: tuple[SearchHitSummary, ...] = ()
    facts: tuple[GraphFactSummary, ...] = ()
    degraded: tuple[str, ...] = ()

    @classmethod
    def from_retrieval(cls, result: RetrievalResult) -> SearchToolResult:
        """Convert RetrievalResult into a typed MCP tool response."""
        return cls(
            empty=result.empty,
            hits=tuple(
                SearchHitSummary(
                    chunk_id=h.chunk_id,
                    doc_title=h.doc_title,
                    page_number=h.page_number,
                    section_title=h.section_title,
                    score=h.scores.get("rrf", max(h.scores.values(), default=0.0)),
                    content=h.content,
                )
                for h in result.hits
            ),
            facts=tuple(
                GraphFactSummary(
                    entity_name=f.entity_name,
                    entity_type=f.entity_type.value,
                    hop=f.hop,
                    via_relation=f.via_relation.value if f.via_relation else None,
                    path=f.path,
                )
                for f in result.facts
            ),
            degraded=result.degraded,
        )


class CitationSummary(StrictContract):
    """MCP-serializable deterministic citation metadata."""

    ref: str
    doc_title: str
    page: int
    section: str | None = None


class StudioToolResult(StrictContract):
    """Structured result returned by `compare_papers` and `generate_ssm_code` tools."""

    intent: str
    markdown: str
    citations: tuple[CitationSummary, ...] = ()
    verification_passed: bool
    retry_count: int
    raw_tokens: int
    pruned_tokens: int
    degraded: tuple[str, ...] = ()

    @classmethod
    def from_response(cls, response: StudioResponse) -> StudioToolResult:
        """Convert StudioResponse into a typed MCP tool response."""
        return cls(
            intent=response.intent.value,
            markdown=response.markdown,
            citations=tuple(
                CitationSummary(
                    ref=c.ref,
                    doc_title=c.doc_title,
                    page=c.page,
                    section=c.section,
                )
                for c in response.citations
            ),
            verification_passed=response.verification.passed,
            retry_count=response.retry_count,
            raw_tokens=response.raw_tokens,
            pruned_tokens=response.pruned_tokens,
            degraded=response.degraded,
        )


class DocumentSummary(StrictContract):
    """Read-only document metadata entry exposed by `papers://list`."""

    id: str
    title: str
    source: str
    pipeline_version: str


async def _call_service[T](
    service_factory: Callable[[], ResearchStudioService],
    action: Callable[[ResearchStudioService], Awaitable[T]],
) -> T:
    service = service_factory()
    await service.startup()
    try:
        return await action(service)
    except StudioError as exc:
        raise ToolError(f"{exc.code}: {exc.message}") from exc
    finally:
        await service.shutdown()


def create_mcp_server(
    *,
    service_factory: Callable[[], ResearchStudioService] | None = None,
) -> FastMCP:
    """Create the FastMCP server exposing ResearchStudioService tools and resources."""
    configure_logging()
    factory = service_factory or build_service
    mcp = FastMCP("SSM Studio")

    @mcp.tool
    async def search_graphrag(
        query: str,
        top_k: int = 10,
        max_hops: int = 2,
        target_entities: list[str] | None = None,
    ) -> SearchToolResult:
        """Run hybrid vector + full-text + 1-2 hop KG search over SSM papers.

        Returns page-cited chunks and bounded Knowledge Graph neighborhood facts.
        """
        if max_hops not in (1, 2):
            raise ToolError("max_hops must be 1 or 2")
        if top_k < 1 or top_k > _MAX_TOP_K:
            raise ToolError(f"top_k must be between 1 and {_MAX_TOP_K}")
        req = SearchRequest(
            query=RetrievalQuery(
                text=query,
                target_entities=tuple(target_entities or ()),
                max_hops=cast(Literal[1, 2], max_hops),
                top_k=top_k,
            )
        )
        result = await _call_service(factory, lambda svc: svc.search_graphrag(req))
        return SearchToolResult.from_retrieval(result)

    @mcp.tool
    async def compare_papers(
        papers: list[str],
        focus: str | None = None,
    ) -> StudioToolResult:
        """Compare two or more SSM papers/architectures (HiPPO, S4, S5, H3, Mamba, Mamba-2).

        Uses grounded retrieval + comparator synthesis + verifier checks and returns citations.
        """
        if len(papers) < _MIN_COMPARE_PAPERS:
            raise ToolError("compare_papers requires at least two paper names")
        response = await _call_service(factory, lambda svc: svc.compare_papers(papers, focus))
        return StudioToolResult.from_response(response)

    @mcp.tool
    async def generate_ssm_code(
        spec: str,
        coder: Literal["local", "cloud"] = "local",
    ) -> StudioToolResult:
        """Generate verified PyTorch SSM module code from a natural-language specification.

        Runs AST syntax, security policy, optional nn.Module smoke test, and citation checks.
        """
        profile = (
            ModelProfileName.LOCAL_CODER if coder == "local" else ModelProfileName.CLOUD_STRONG
        )
        response = await _call_service(
            factory,
            lambda svc: svc.generate_ssm_code(spec, profile=profile),
        )
        return StudioToolResult.from_response(response)

    @mcp.resource("papers://list")
    async def list_papers() -> str:
        """List ingested SSM PDF documents available in the knowledge store as JSON."""
        docs = await _call_service(factory, lambda svc: svc.list_documents())
        payload = [
            DocumentSummary(
                id=doc.id,
                title=doc.title,
                source=doc.source.value,
                pipeline_version=doc.pipeline_version,
            ).model_dump(mode="json")
            for doc in docs
        ]
        return json.dumps(payload, indent=2)

    return mcp


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the SSM Studio FastMCP server.")
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """Entrypoint for `studio-mcp` keeping stdout reserved strictly for MCP protocol."""
    args = _parse_args(argv)
    configure_logging()
    server = create_mcp_server()
    if args.transport == "streamable-http":
        server.run(
            transport="streamable-http",
            show_banner=False,
            host=args.host,
            port=args.port,
        )
        return
    server.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main(sys.argv[1:])
