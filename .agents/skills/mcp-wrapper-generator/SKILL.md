---
name: mcp-wrapper-generator
description: >-
  Recipe for exposing ResearchStudioService capabilities through thin interface wrappers —
  FastMCP tools/resources (src/ssm_studio/interfaces/mcp_server.py) and Typer CLI commands
  (src/ssm_studio/interfaces/cli.py) — with zero changes to core, agents, graphrag, llm or
  ingestion. Use this skill when adding an MCP tool, a CLI command, or any new external
  interface over the studio.
---

# MCP / CLI Wrapper Generator

## Invariant

A wrapper is a **renderer + argument adapter** over `ResearchStudioService`. If the wrapper
needs something the facade does not offer, stop: request a facade method from the
coordinator (core change, separate task) instead of reaching into lower layers.

## Steps

1. **Pick the facade method** (`search_graphrag`, `compare_papers`, `generate_ssm_code`,
   `run`, `stream`, `ingest`, `health`) and its request/response contracts from
   `core/contracts/`.
2. **Write failing tests first**:
   - MCP: `tests/unit/interfaces/test_mcp_<tool>.py` using the in-memory client
     (`async with fastmcp.Client(mcp) as client: await client.call_tool(...)`) against a
     service built with fakes (`build_test_service()` fixture).
   - CLI: `tests/unit/interfaces/test_cli_<command>.py` using `typer.testing.CliRunner`.
   - Assert: argument validation errors are user-friendly; output contains citations; no
     stdout writes besides the protocol/rendered output.
3. **Implement the MCP tool** — thin, typed, documented:
   ```python
   @mcp.tool
   async def search_graphrag(query: str, top_k: int = 10, max_hops: int = 2) -> SearchToolResult:
       """Hybrid vector+full-text search over SSM papers with 1-2 hop knowledge-graph expansion.
       Returns cited chunks (doc, page, section) and graph facts."""
       result = await get_service().search_graphrag(SearchRequest(text=query, top_k=top_k, max_hops=max_hops))
       return SearchToolResult.from_retrieval(result)
   ```
   - Tool docstrings are the tool descriptions external agents see: state *what* and *when*.
   - Return Pydantic models (JSON-serializable); map `StudioError` to MCP tool errors with
     actionable messages.
4. **Implement the CLI command**: parse args → build request contract → call facade →
   render `StudioEvent`s with Rich (to stdout) while logs go to stderr.
5. **Logging hygiene (critical for stdio MCP):** call
   `configure_logging(...)` from `ssm_studio.core.logs` at entrypoint start; it writes to
   **stderr only**. Any `print` to stdout corrupts the MCP stdio stream.
6. **Wire entrypoints** in `pyproject.toml` (`[project.scripts] studio = ...`,
   `studio-mcp = ...`) — coordinator-owned file, request the change.
7. **Zero-refactor proof:** `git diff --stat <phase-4-green>.. -- src/ssm_studio/core
   src/ssm_studio/agents src/ssm_studio/graphrag src/ssm_studio/llm src/ssm_studio/ingestion`
   must be empty for pure wrapper work.
8. **Gate:** `uv run poe check`.

## Validation checklist

- [ ] Wrapper imports only `ssm_studio.core.service`, `ssm_studio.core.contracts`, `ssm_studio.core.logs/config`.
- [ ] In-memory MCP client / CliRunner tests green.
- [ ] No stdout logging; errors mapped to friendly messages.
- [ ] Core packages unchanged.
