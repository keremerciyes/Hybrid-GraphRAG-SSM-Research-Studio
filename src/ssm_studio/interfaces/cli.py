"""Thin Typer + Rich CLI wrapper (`studio`) over ResearchStudioService."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Literal, cast

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from ssm_studio.core.container import build_service
from ssm_studio.core.contracts.agents import StudioRequest, StudioResponse
from ssm_studio.core.contracts.common import HealthStatus, ModelProfileName
from ssm_studio.core.contracts.documents import IngestReport, IngestRequest
from ssm_studio.core.contracts.events import ErrorEvent, FinalEvent, TokenDeltaEvent
from ssm_studio.core.contracts.retrieval import RetrievalQuery, RetrievalResult, SearchRequest
from ssm_studio.core.errors import StudioError
from ssm_studio.core.logs import configure_logging
from ssm_studio.core.service import ResearchStudioService
from ssm_studio.interfaces.ui.renderer import build_token_savings_card, event_to_step_spec

_MIN_COMPARE_PAPERS = 2


def _resolve_coder_profile(coder: str | None) -> ModelProfileName | None:
    if coder is None:
        return None
    normalized = coder.strip().lower()
    if normalized == "local":
        return ModelProfileName.LOCAL_CODER
    if normalized == "cloud":
        return ModelProfileName.CLOUD_STRONG
    raise typer.BadParameter("coder must be 'local' or 'cloud'")


def _run_with_service[T](
    service_factory: Callable[[], ResearchStudioService],
    err_console: Console,
    action: Callable[[ResearchStudioService], Awaitable[T]],
) -> T:
    try:
        service = service_factory()

        async def _runner() -> T:
            await service.startup()
            try:
                return await action(service)
            finally:
                await service.shutdown()

        return asyncio.run(_runner())
    except StudioError as exc:
        err_console.print(f"[red]Error ({exc.code}):[/red] {exc.message}")
        raise typer.Exit(code=1) from exc


def _render_ingest(out: Console, report: IngestReport) -> None:
    table = Table(title=f"Ingestion Report (pipeline={report.pipeline_version})")
    table.add_column("File")
    table.add_column("Status")
    table.add_column("Chunks", justify="right")
    table.add_column("Entities", justify="right")
    table.add_column("Edges", justify="right")
    for item in report.outcomes:
        table.add_row(
            item.file_name,
            item.status.value,
            str(item.chunks_written),
            str(item.entities_written),
            str(item.edges_written),
        )
    out.print(table)
    out.print(f"Completed: {report.completed}/{report.total_files}")


def _render_search(out: Console, result: RetrievalResult) -> None:
    if result.empty:
        out.print("No matching chunks or graph facts found.")
        return
    table = Table(title=f"Hybrid GraphRAG Search ({len(result.hits)} hits)")
    table.add_column("Doc")
    table.add_column("Page", justify="right")
    table.add_column("Section")
    table.add_column("Score", justify="right")
    table.add_column("Snippet")
    for hit in result.hits:
        snippet = hit.content.replace("\n", " ").strip()[:80]
        score = hit.scores.get("rrf", max(hit.scores.values(), default=0.0))
        table.add_row(
            hit.doc_title,
            str(hit.page_number),
            hit.section_title or "-",
            f"{score:.3f}",
            snippet,
        )
    out.print(table)
    if result.facts:
        out.print(f"Graph facts ({len(result.facts)}):")
        for fact in result.facts[:8]:
            rel = fact.via_relation.value if fact.via_relation else "match"
            out.print(f"- ({fact.hop}-hop {rel}) {fact.entity_name} [{fact.entity_type.value}]")
    if result.degraded:
        out.print(f"Degraded: {', '.join(result.degraded)}")


def _render_response(out: Console, response: StudioResponse) -> None:
    out.print(Markdown(response.markdown))
    if response.citations:
        out.print("\nSources:")
        for cite in response.citations:
            sec = f" · {cite.section}" if cite.section else ""
            out.print(f"- [{cite.ref}] {cite.doc_title} (p. {cite.page}{sec})")
    out.print(Markdown(build_token_savings_card(response)))


def _register_ingest(
    app: typer.Typer,
    factory: Callable[[], ResearchStudioService],
    out: Console,
    err: Console,
) -> None:
    @app.command("ingest")
    def ingest_cmd(
        paths: Annotated[
            list[Path] | None, typer.Argument(help="Optional PDF paths to ingest.")
        ] = None,
        reindex_stale: Annotated[
            bool, typer.Option("--reindex-stale", help="Reindex changed PDFs.")
        ] = False,
        dry_run: Annotated[
            bool, typer.Option("--dry-run", help="Parse and plan without writes.")
        ] = False,
        skip_kg: Annotated[
            bool, typer.Option("--skip-kg", help="Skip KG extraction stage.")
        ] = False,
    ) -> None:
        """Ingest SSM PDF papers into Postgres + pgvector + Knowledge Graph."""
        req = IngestRequest(
            paths=tuple(paths or ()),
            reindex_stale=reindex_stale,
            dry_run=dry_run,
            skip_kg=skip_kg,
        )
        report = _run_with_service(factory, err, lambda svc: svc.ingest(req))
        _render_ingest(out, report)


def _register_search(
    app: typer.Typer,
    factory: Callable[[], ResearchStudioService],
    out: Console,
    err: Console,
) -> None:
    @app.command("search")
    def search_cmd(
        query: Annotated[str, typer.Argument(help="Search query over SSM papers.")],
        top_k: Annotated[int, typer.Option("--top-k", min=1, max=200)] = 10,
        max_hops: Annotated[int, typer.Option("--max-hops", help="Bounded KG hops (1 or 2).")] = 2,
        entity: Annotated[
            list[str] | None, typer.Option("--entity", help="Seed entity names.")
        ] = None,
    ) -> None:
        """Search hybrid vector + full-text + bounded Knowledge Graph index."""
        if max_hops not in (1, 2):
            raise typer.BadParameter("max_hops must be 1 or 2")
        req = SearchRequest(
            query=RetrievalQuery(
                text=query,
                target_entities=tuple(entity or ()),
                max_hops=cast(Literal[1, 2], max_hops),
                top_k=top_k,
            )
        )
        result = _run_with_service(factory, err, lambda svc: svc.search_graphrag(req))
        _render_search(out, result)


def _register_ask(
    app: typer.Typer,
    factory: Callable[[], ResearchStudioService],
    out: Console,
    err: Console,
) -> None:
    @app.command("ask")
    def ask_cmd(
        query: str = typer.Argument(..., help="Research or coding question."),
        coder: str | None = typer.Option(None, "--coder", help="Override profile: local|cloud."),
        top_k: int = typer.Option(10, "--top-k", min=1, max=200),
    ) -> None:
        """Stream a verified multi-agent Studio run via Rich progress output."""
        req = StudioRequest(
            query=query,
            coder_profile=_resolve_coder_profile(coder),
            top_k=top_k,
        )

        async def _stream_run(service: ResearchStudioService) -> StudioResponse | None:
            final_resp: StudioResponse | None = None
            async for event in service.stream(req):
                if isinstance(event, TokenDeltaEvent):
                    continue
                if isinstance(event, FinalEvent):
                    final_resp = event.response
                    continue
                if isinstance(event, ErrorEvent):
                    err.print(f"[red]Error ({event.code}):[/red] {event.message}")
                    raise typer.Exit(code=1)
                spec = event_to_step_spec(event)
                if spec is not None:
                    out.print(f"[{spec.name}] {spec.output}")
            return final_resp

        response = _run_with_service(factory, err, _stream_run)
        if response is not None:
            _render_response(out, response)


def _register_compare(
    app: typer.Typer,
    factory: Callable[[], ResearchStudioService],
    out: Console,
    err: Console,
) -> None:
    @app.command("compare")
    def compare_cmd(
        papers: Annotated[list[str], typer.Argument(help="Two or more paper/architecture names.")],
        focus: Annotated[
            str | None, typer.Option("--focus", help="Optional comparison focus.")
        ] = None,
    ) -> None:
        """Compare multiple SSM architectures with page-cited evidence."""
        if len(papers) < _MIN_COMPARE_PAPERS:
            raise typer.BadParameter("compare requires at least two paper names")
        response = _run_with_service(factory, err, lambda svc: svc.compare_papers(papers, focus))
        _render_response(out, response)


def _register_codegen(
    app: typer.Typer,
    factory: Callable[[], ResearchStudioService],
    out: Console,
    err: Console,
) -> None:
    @app.command("codegen")
    def codegen_cmd(
        spec: str = typer.Argument(..., help="PyTorch SSM module specification."),
        coder: str = typer.Option("local", "--coder", help="Model tier: local|cloud."),
    ) -> None:
        """Generate AST- and policy-verified PyTorch SSM module code."""
        profile = _resolve_coder_profile(coder)
        response = _run_with_service(
            factory,
            err,
            lambda svc: svc.generate_ssm_code(spec, profile=profile),
        )
        _render_response(out, response)


def _register_doctor(
    app: typer.Typer,
    factory: Callable[[], ResearchStudioService],
    out: Console,
    err: Console,
) -> None:
    @app.command("doctor")
    def doctor_cmd() -> None:
        """Check config, embedding space, papers dir, and database readiness."""
        report = _run_with_service(factory, err, lambda svc: svc.health())
        table = Table(title=f"SSM Studio Health ({report.status.value})")
        table.add_column("Component")
        table.add_column("Status")
        table.add_column("Detail")
        for comp in report.components:
            table.add_row(comp.name, comp.status.value, comp.detail)
        out.print(table)
        if report.status is HealthStatus.DOWN:
            raise typer.Exit(code=1)


def create_cli_app(
    *,
    service_factory: Callable[[], ResearchStudioService] | None = None,
) -> typer.Typer:
    """Build a Typer CLI application wired strictly to ResearchStudioService."""
    factory = service_factory or build_service
    app = typer.Typer(
        name="studio",
        no_args_is_help=True,
        help="SSM Studio CLI — hybrid GraphRAG & verified multi-agent research assistant.",
    )
    out_console = Console()
    err_console = Console(stderr=True)
    _register_ingest(app, factory, out_console, err_console)
    _register_search(app, factory, out_console, err_console)
    _register_ask(app, factory, out_console, err_console)
    _register_compare(app, factory, out_console, err_console)
    _register_codegen(app, factory, out_console, err_console)
    _register_doctor(app, factory, out_console, err_console)
    return app


app = create_cli_app()


def main() -> None:
    """Console script entrypoint for `studio`."""
    configure_logging()
    app()


if __name__ == "__main__":
    main()
