---
name: langgraph-node-builder
description: >-
  Step-by-step recipe for adding or modifying a node in the SSM Studio LangGraph workflow
  (src/ssm_studio/agents/). Use this skill when creating a new agent/specialist node,
  changing routing or the AgentState schema, adding a verifier check, or wiring a node to a
  model profile, so that the node stays typed, testable with fakes, KV-cache friendly, and
  visible in the trace.
---

# LangGraph Node Builder

## Preconditions

- Read `GEMINI.md` §2 (layering), §5 (prompt layout) and `.agents/rules/02-llm-provider-abstraction.md`.
- Node code lives in `src/ssm_studio/agents/nodes/<node_name>.py`; LangGraph imports are
  allowed only inside `ssm_studio.agents`.

## Steps

1. **Contract first.** Define/extend the node's input/output Pydantic models in
   `core/contracts/agents.py` (coordinator-owned). If `AgentState` gains a field, decide its
   reducer explicitly:
   - append-only history → `Annotated[list[T], operator.add]` (only `trace` uses this);
   - per-specialist outputs → `Annotated[dict[SpecialistName, T], merge_artifacts]`
     (replace-by-key so retries overwrite stale drafts);
   - everything else → last-write-wins (no reducer).
2. **Prompt template.** Add `src/ssm_studio/llm/prompts/templates/<node>.v1.md` with the
   static prefix only (role, invariants, JSON schema placeholder, few-shots). Dynamic data
   (context bundle, feedback, query) is injected by `PromptBuilder` into the suffix.
3. **Write the failing tests** in `tests/unit/agents/test_<node>.py`:
   - happy path with `ScriptedChatProvider` returning valid JSON;
   - invalid JSON → repair retry → deterministic fallback recorded in `trace`;
   - prefix snapshot: `prefix_sha256` identical for two different queries;
   - the node returns a **partial state update** (dict) and never mutates input state.
4. **Implement the node** as a pure async function:
   ```python
   async def my_node(state: AgentState, config: RunnableConfig) -> dict[str, object]:
       deps = get_deps(config)                     # NodeDeps from config["configurable"]["deps"]
       parts = deps.prompts.build("my_node", context=state.context, query=...)
       result = await deps.gateway.chat(ChatRequest(profile=deps.settings.agents..., prompt=parts,
                                                    response_schema=MyOutput))
       return {"my_field": result.parsed, "trace": [trace_event("my_node", result)]}
   ```
   - Choose the profile from `Settings.agents.*` — never hardcode a model.
   - Emit exactly one `TraceEvent` per LLM call (profile, model, provider_kind, usage, latency).
5. **Wire routing** in `agents/graph.py` / `agents/routing.py`. Conditional edges return
   enum values, and every branch has a test in `tests/unit/agents/test_routing.py`. Loops
   must be bounded (`retry_count` vs `Settings.agents.max_verify_retries`) and the graph is
   invoked with an explicit `recursion_limit`.
6. **E2E mocked test**: extend `tests/e2e/test_graph_<intent>.py` to assert node order in
   the trace and the final `StudioResponse`.
7. **Gate**: `uv run poe check`. Confirm `uv run poe imports` reports no new violations.

## Validation checklist

- [ ] No `openai`/`langgraph` import outside allowed packages.
- [ ] Node works with `ScriptedChatProvider` + `InMemoryGraphStore` only.
- [ ] Fallback path tested and visible in `trace`.
- [ ] Prefix hash snapshot test present and green.
- [ ] Routing branches and retry bound covered.
