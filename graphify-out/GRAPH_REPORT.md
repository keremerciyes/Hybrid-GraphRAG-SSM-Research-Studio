# Graph Report - proje1  (2026-12-02)

## Corpus Check
- 165 files · ~90,349 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 13 file(s) not represented in the graph (top: (none) 8, .toml 1, .example 1)

## Summary
- 1690 nodes · 5314 edges · 96 communities (59 shown, 37 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 895 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8ccf14e3`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- doctor.py
- ChunkType
- _seed_ssm_graph
- test_migrations_idempotent_enums_rls_and_fingerprint
- InMemoryGraphStore
- ollama
- renderer.py
- Embedder
- test_service_smoke.py
- postgres.py
- test_doctor.py
- pipeline.py
- config.py
- Settings
- postgres.py
- json
- LLMError
- test_nodes.py
- SpecialistName
- IngestionSettings
- pruner.py
- PostgresGraphStore
- ModelGateway
- InMemoryGraphStore
- docling_parser.py
- builder.py
- PromptBuildInput
- StoredChunk
- test_cli.py
- ResearchStudioService
- contracts/__init__.py
- EntityHit
- hooks
- openai_compat.py
- cli.py
- app.py
- test_pipeline.py
- HybridGraphRetriever
- store.py
- test_retrieval_eval.py
- _FitDoc
- test_openai_compat_contract.py
- SpecialistName
- conftest.py
- errors.py
- pipeline.py
- graph.py
- IngestionStage
- CalibratedTokenCounter
- test_sources_and_factory.py
- ssm-studio
- build_studio_graph
- get_logger
- test_parsers.py
- mcp_server.py
- test_architecture.py
- HashEmbedder
- routes.py
- events.py
- pipeline.py
- _DocProto
- bundle.py
- main
- Intent
- PromptBuilder
- retriever.py
- DocumentRecord
- GatewayJsonCompleter
- .from_retrieval
- ParsedDocument
- LocalPaperSource
- test_cli_compare_codegen_and_error_handling
- grounding.py
- verifier_node
- KGEntityUpsert
- subprocess
- .stream

## God Nodes (most connected - your core abstractions)
1. `StrictContract` - 82 edges
2. `Settings` - 65 edges
3. `ResearchStudioService` - 56 edges
4. `InMemoryGraphStore` - 52 edges
5. `AgentState` - 50 edges
6. `ModelGateway` - 48 edges
7. `ScriptedChatProvider` - 47 edges
8. `SpecialistName` - 45 edges
9. `GraphStore` - 44 edges
10. `IngestionPipeline` - 43 edges

## Surprising Connections (you probably didn't know these)
- `graph_neighborhood()` --calls--> `DatabaseError`  [INFERRED]
  tests/unit/test_retriever_pruner.py → src/ssm_studio/core/errors.py
- `test_env_example_loads_cleanly()` --uses--> `Settings`  [INFERRED]
  tests/unit/test_config.py → src/ssm_studio/core/config.py
- `_seed_service()` --calls--> `IngestionSettings`  [INFERRED]
  tests/unit/interfaces/test_cli.py → src/ssm_studio/core/config.py
- `_seed_service()` --calls--> `ContextPruner`  [INFERRED]
  tests/unit/interfaces/test_cli.py → src/ssm_studio/graphrag/pruner.py
- `_seed_service()` --calls--> `IngestionPipeline`  [INFERRED]
  tests/unit/interfaces/test_cli.py → src/ssm_studio/ingestion/pipeline.py

## Import Cycles
- None detected.

## Communities (96 total, 37 thin omitted)

### Community 0 - "doctor.py"
Cohesion: 0.12
Nodes (13): check_docker_daemon(), check_gpu(), check_ollama_models(), check_path_hygiene(), check_python(), check_tcp(), check_tool(), check_utf8_mode() (+5 more)

### Community 1 - "ChunkType"
Cohesion: 0.11
Nodes (20): ChunkType, ParsedBlock, _consume_contiguous(), _consume_dollar_math(), _consume_fence(), _consume_math_env(), extract_equation_labels(), _is_special_start() (+12 more)

### Community 4 - "InMemoryGraphStore"
Cohesion: 0.13
Nodes (9): EmbeddedChunk, KGEdgeInsert, _build_service(), test_e2e_persistent_forbidden_construct_caps_at_two_retries(), _build_eval_corpus(), ConceptSemanticEmbedder, _StoredEdge, _seed_multi_paper_corpus() (+1 more)

### Community 5 - "ollama"
Cohesion: 0.06
Nodes (30): OLLAMA_FLASH_ATTENTION, OLLAMA_KEEP_ALIVE, OLLAMA_KV_CACHE_TYPE, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, interval, retries (+22 more)

### Community 6 - "renderer.py"
Cohesion: 0.08
Nodes (19): StudioResponse, Citation, _emit_step_for_event(), _get_or_init_service(), on_chat_end(), on_chat_start(), on_message(), build_source_elements() (+11 more)

### Community 7 - "Embedder"
Cohesion: 0.10
Nodes (4): Embedder, KGExtractor, build_embedder(), FingerprintGuardedEmbedder

### Community 9 - "postgres.py"
Cohesion: 0.16
Nodes (7): apply_migrations(), default_migrations_dir(), main(), _reset_db(), test_graph_neighborhood_bounds_explain_and_timeout(), _reset_db(), test_postgres_telemetry_ping_list_docs_and_summary()

### Community 10 - "test_doctor.py"
Cohesion: 0.18
Nodes (9): _load_doctor(), test_check_gpu_paths(), test_check_ollama_models_with_fake_fetcher(), test_check_path_hygiene_and_venv(), test_check_python_ok_and_fail(), test_check_tcp_unused_port_warns(), test_check_tool_found_fallback_and_missing(), test_check_utf8_mode() (+1 more)

### Community 11 - "pipeline.py"
Cohesion: 0.15
Nodes (7): KGEntityDraft, KGEntityRecord, cosine_similarity(), EntityResolver, normalize_entity_name(), _ent(), test_entity_resolver_handles_aliases_and_embedding_review()

### Community 12 - "config.py"
Cohesion: 0.07
Nodes (15): AgentsSettings, DatabaseSettings, _default_cloud_strong(), _default_local_coder(), _default_local_fast(), KGSettings, ModelProfileConfig, ProviderKind (+7 more)

### Community 13 - "Settings"
Cohesion: 0.08
Nodes (12): Settings, StructuredOutputError, ContextPruner, _build_api_app(), test_api_endpoints_sse_stream_and_telemetry_persistence(), test_phase2_retrieval_and_pruner_eval_thresholds(), ScriptedChatProvider, _make_deps() (+4 more)

### Community 14 - "postgres.py"
Cohesion: 0.15
Nodes (9): KGEntityType, KGRelationType, _decode_json_dict(), _init_connection(), _to_doc_record(), _to_entity_record(), _to_stored_chunk(), _vector_to_tuple() (+1 more)

### Community 15 - "json"
Cohesion: 0.11
Nodes (9): GoldEvalRow, load_gold_rows(), main(), run_dry_run_eval(), run_live_ragas_eval(), test_mcp_tools_resources_and_clean_stdout(), test_eval_ragas_dry_run_writes_deterministic_json(), test_eval_ragas_missing_dataset_raises_configuration_error() (+1 more)

### Community 16 - "LLMError"
Cohesion: 0.09
Nodes (5): BudgetExceededError, LLMError, ProviderUnavailableError, BudgetTracker, test_budget_tracker_raises_before_exceeding_limits()

### Community 17 - "test_nodes.py"
Cohesion: 0.17
Nodes (11): route_dispatch(), AgentState, StudioRequest, TriageResult, _cfg(), _sample_context(), test_retrieve_and_prune_nodes_emit_trace_events(), test_specialists_handle_empty_retrieval_refusal_and_verifier_loop() (+3 more)

### Community 18 - "SpecialistName"
Cohesion: 0.10
Nodes (18): _check_ast_node_policy(), check_python_syntax_and_policy(), _defines_nn_module(), _dotted_name(), extract_code_blocks(), check_mermaid_blocks(), _has_balanced_brackets(), run_code_smoke_test() (+10 more)

### Community 19 - "IngestionSettings"
Cohesion: 0.19
Nodes (4): IngestionSettings, PdfParser, build_parser(), test_parser_factory_selects_configured_adapter()

### Community 20 - "pruner.py"
Cohesion: 0.15
Nodes (9): _bow_vector(), _cosine_bow(), _deduplicate_hits(), ExtractivePruneSelection, _find_verbatim_match(), _mmr_select(), _score_unit(), SelectedSpan (+1 more)

### Community 21 - "PostgresGraphStore"
Cohesion: 0.13
Nodes (4): HybridSearchParams, PostgresGraphStore, test_hybrid_search_chunks_and_filters(), test_ingestion_pipeline_postgres_e2e_and_resume()

### Community 22 - "ModelGateway"
Cohesion: 0.11
Nodes (8): LLMSettings, ChatRequest, ChatProvider, ModelGateway, test_live_cloud_strong_smoke(), test_live_ollama_fast_and_embedder(), test_gateway_preflight_context_overflow_raises_before_provider_call(), test_gateway_retries_transient_provider_error_but_not_permanent_error()

### Community 23 - "InMemoryGraphStore"
Cohesion: 0.10
Nodes (6): InMemoryGraphStore, test_mcp_maps_validation_and_studio_errors_cleanly(), test_in_memory_graph_store_clear(), _RouterDecision, test_fingerprint_guarded_embedder_refuses_mismatch(), test_volatile_placeholders_forbidden_in_templates()

### Community 24 - "docling_parser.py"
Cohesion: 0.16
Nodes (5): ParseError, DoclingConverter, _DoclingExportable, DoclingParser, _DoclingResult

### Community 25 - "builder.py"
Cohesion: 0.17
Nodes (12): ContextItem, GraphFact, _format_context_block(), _format_graph_facts_block(), _hash_prefix(), _normalize_text(), _sort_context_items(), _sort_graph_facts() (+4 more)

### Community 26 - "PromptBuildInput"
Cohesion: 0.09
Nodes (7): LLMCallTelemetry, GatewayOptions, RetryPolicy, TelemetryRecorder, test_gateway_stream_records_telemetry(), test_gateway_structured_output_deterministic_fallback_and_strict_error(), test_gateway_structured_output_repair_preserves_prefix_hash()

### Community 29 - "ResearchStudioService"
Cohesion: 0.07
Nodes (12): NodeDeps, StudioWorkflowRunner, get_settings(), build_service(), GraphStore, ResearchStudioService, ServiceDeps, HybridGraphRetriever (+4 more)

### Community 30 - "contracts/__init__.py"
Cohesion: 0.07
Nodes (17): ComponentHealth, EmbeddingFingerprint, HealthReport, HealthStatus, ModelProfileName, StrictContract, EntityMatchCandidate, GroundedKGExtraction (+9 more)

### Community 31 - "EntityHit"
Cohesion: 0.13
Nodes (4): EntityHit, EntitySearchParams, GraphNeighborhoodParams, _merge_seed_entities()

### Community 32 - "hooks"
Cohesion: 0.22
Nodes (8): entry, id, language, name, pass_filenames, repos, hooks, repo

### Community 33 - "openai_compat.py"
Cohesion: 0.11
Nodes (7): ChatResult, TokenUsage, _to_telemetry(), _extract_cached_tokens(), _extract_load_duration_ms(), OpenAICompatProvider, _translate_openai_error()

### Community 34 - "cli.py"
Cohesion: 0.17
Nodes (17): create_cli_app(), _register_ask(), ask_cmd(), _register_codegen(), codegen_cmd(), _register_compare(), compare_cmd(), _register_doctor() (+9 more)

### Community 35 - "app.py"
Cohesion: 0.16
Nodes (6): ContextOverflowError, create_app(), _studio_error_handler(), get_app(), _status_for_error(), test_api_error_mapping_for_unconfigured_service()

### Community 36 - "test_pipeline.py"
Cohesion: 0.13
Nodes (8): IngestRequest, _create_pdf(), _DocProto, _PageProto, _PyMuPdfProto, test_pipeline_dry_run_and_reindex_stale(), test_pipeline_ingest_idempotent_and_resume_after_crash(), test_service_ingest_without_pipeline_raises()

### Community 37 - "HybridGraphRetriever"
Cohesion: 0.12
Nodes (11): RetrievalQuery, RetrievalResult, SearchRequest, search_cmd(), FailingEmbedder, test_retriever_and_pruner_over_real_postgres(), test_bundle_helpers_and_service_search_graphrag(), test_retriever_combines_hybrid_and_two_hop_graph_evidence() (+3 more)

### Community 39 - "test_retrieval_eval.py"
Cohesion: 0.53
Nodes (4): _evaluate_mode(), _GoldQuestion, _load_gold_questions(), _ModeSpec

### Community 41 - "test_openai_compat_contract.py"
Cohesion: 0.07
Nodes (18): EmbeddingSettings, _l2_normalize(), OpenAICompatEmbedder, build_retrying(), is_retryable_error(), embeddings_response(), gemini_compat_chat_response(), llamacpp_chat_response() (+10 more)

### Community 42 - "SpecialistName"
Cohesion: 0.09
Nodes (22): trace_from_result(), code_architect_node(), _format_feedback(), comparator_node(), _format_feedback(), _has_empty_evidence(), _collect_citations(), _build_dynamic_query() (+14 more)

### Community 43 - "conftest.py"
Cohesion: 0.16
Nodes (4): clean_env(), pytest_collection_modifyitems(), require_postgres(), test_settings()

### Community 44 - "errors.py"
Cohesion: 0.09
Nodes (8): cache_dir(), SupabaseSettings, ConfigurationError, IngestionError, StudioError, VerificationError, PyMuPDF4LLMParser, SupabaseStorageSource

### Community 45 - "pipeline.py"
Cohesion: 0.11
Nodes (9): compute_pipeline_version(), sha256_bytes(), sha256_file(), sha256_text(), test_pipeline_version_changes_when_component_changes(), test_sha256_helpers_are_deterministic(), _stored_chunk(), test_is_informative_chunk_skips_references_and_keeps_equations() (+1 more)

### Community 48 - "graph.py"
Cohesion: 0.14
Nodes (5): get_deps(), _extract_last_trace(), prune_node(), retrieve_node(), TraceEvent

### Community 50 - "IngestionStage"
Cohesion: 0.17
Nodes (3): DocumentSource, IngestionStage, IngestionStatus

### Community 66 - "build_studio_graph"
Cohesion: 0.11
Nodes (10): build_studio_graph(), _dispatch_node(), route_back_node(), first_failing_specialist_index(), plan_for_intent(), route_after_verifier(), RouteTarget, merge_artifacts() (+2 more)

### Community 67 - "get_logger"
Cohesion: 0.21
Nodes (3): configure_logging(), _StderrLoggerFactory, main()

### Community 68 - "test_parsers.py"
Cohesion: 0.16
Nodes (8): _DocProto, _PageProto, _PyMuPdfProto, test_docling_parser_with_fake_converter_and_cache(), test_pymupdf4llm_parser_extracts_pages_and_caches(), test_pymupdf4llm_raises_no_text_layer_on_blank_pdf(), _write_empty_pdf(), _write_sample_pdf()

### Community 69 - "mcp_server.py"
Cohesion: 0.12
Nodes (12): _parse_args(), _call_service(), CitationSummary, create_mcp_server(), compare_papers(), generate_ssm_code(), list_papers(), search_graphrag() (+4 more)

### Community 70 - "test_architecture.py"
Cohesion: 0.36
Nodes (7): _check_imported_root(), check_module_ast(), _is_allowed_prefix(), test_all_source_modules_respect_architecture_invariants(), test_ast_checker_catches_confined_package_violation(), test_ast_checker_catches_contract_impurity(), test_ast_checker_catches_relative_import_and_print()

### Community 75 - "routes.py"
Cohesion: 0.13
Nodes (4): build_router(), stream_workflow(), encode_studio_event(), stream_studio_events()

### Community 76 - "events.py"
Cohesion: 0.18
Nodes (10): _BaseStudioEvent, ErrorEvent, FinalEvent, NodeFinishedEvent, NodeStartedEvent, RetrievalSummaryEvent, TokenDeltaEvent, VerificationResultEvent (+2 more)

### Community 77 - "pipeline.py"
Cohesion: 0.14
Nodes (6): ChunkDraft, DocumentIngestOutcome, DocumentUpsert, IngestReport, IngestionPipeline, _seed()

### Community 78 - "_DocProto"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 79 - "bundle.py"
Cohesion: 0.16
Nodes (6): TokenCounter, assemble_bundle(), assign_citations(), _hit_primary_score(), sort_graph_facts(), sort_hits_deterministic()

### Community 81 - "Intent"
Cohesion: 0.17
Nodes (6): finalize_node(), _select_final_markdown(), fallback_triage(), triage_node(), Intent, VerificationReport

### Community 82 - "PromptBuilder"
Cohesion: 0.14
Nodes (4): get_logger(), PrunerConfig, PromptBuilder, test_all_shipped_templates_pass_volatile_token_lint()

### Community 84 - "retriever.py"
Cohesion: 0.15
Nodes (4): ChunkHit, ChunkOrigin, _merge_hits(), _norm_content_hash()

### Community 86 - "GatewayJsonCompleter"
Cohesion: 0.18
Nodes (3): ChatRole, GatewayJsonCompleter, _strip_json_fences()

### Community 87 - ".from_retrieval"
Cohesion: 0.25
Nodes (3): GraphFactSummary, SearchHitSummary, SearchToolResult

### Community 88 - "ParsedDocument"
Cohesion: 0.33
Nodes (4): ParsedDocument, _MiniPdfParser, test_phase1_ingestion_eval_thresholds(), parse()

### Community 90 - "test_cli_compare_codegen_and_error_handling"
Cohesion: 0.33
Nodes (5): _FakePdfParser, test_cli_compare_codegen_and_error_handling(), _factory(), test_cli_ingest_search_doctor_and_ask(), _factory()

### Community 92 - "verifier_node"
Cohesion: 0.40
Nodes (3): _CriticVerdict, _run_optional_critic(), verifier_node()

## Knowledge Gaps
- **1 isolated node(s):** `ssm-studio`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 722 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **37 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `StrictContract` connect `contracts/__init__.py` to `ChunkType`, `InMemoryGraphStore`, `renderer.py`, `pipeline.py`, `config.py`, `test_nodes.py`, `SpecialistName`, `pruner.py`, `PostgresGraphStore`, `ModelGateway`, `builder.py`, `PromptBuildInput`, `StoredChunk`, `EntityHit`, `openai_compat.py`, `test_pipeline.py`, `HybridGraphRetriever`, `SpecialistName`, `pipeline.py`, `graph.py`, `mcp_server.py`, `events.py`, `pipeline.py`, `Intent`, `PromptBuilder`, `retriever.py`, `DocumentRecord`, `.from_retrieval`, `ParsedDocument`, `KGEntityUpsert`?**
  _High betweenness centrality (0.064) - this node is a cross-community bridge._
- **Are the 27 inferred relationships involving `Settings` (e.g. with `IngestionPipeline` and `ModelGateway`) actually correct?**
  _`Settings` has 27 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ssm-studio` to the rest of the system?**
  _1 weakly-connected nodes found - possible missing edges._
- **Should `doctor.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11693548387096774 - nodes in this community are weakly interconnected._
- **Why does `GraphStore` connect `ResearchStudioService` to `InMemoryGraphStore`, `Embedder`, `pipeline.py`, `pipeline.py`, `IngestionStage`, `retriever.py`, `DocumentRecord`, `StoredChunk`, `KGEntityUpsert`, `contracts/__init__.py`, `EntityHit`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._
- **Are the 18 inferred relationships involving `ResearchStudioService` (e.g. with `build_service()` and `StudioWorkflowRunner`) actually correct?**
  _`ResearchStudioService` has 18 INFERRED edges - model-reasoned connections that need verification._
- **Should `ChunkType` be split into smaller, more focused modules?**
  _Cohesion score 0.10975609756097561 - nodes in this community are weakly interconnected._