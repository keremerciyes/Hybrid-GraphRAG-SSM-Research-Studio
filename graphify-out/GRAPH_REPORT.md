# Graph Report - proje1  (2026-12-02)

## Corpus Check
- 160 files · ~86,580 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 13 file(s) not represented in the graph (top: (none) 8, .toml 1, .example 1)

## Summary
- 1604 nodes · 4949 edges · 84 communities (46 shown, 38 thin omitted)
- Extraction: 83% EXTRACTED · 17% INFERRED · 0% AMBIGUOUS · INFERRED: 846 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `dee5f544`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- doctor.py
- ChunkType
- PostgresGraphStore
- EmbeddingFingerprint
- InMemoryGraphStore
- ollama
- renderer.py
- GraphStore
- Settings
- postgres.py
- test_doctor.py
- pipeline.py
- gateway.py
- ScriptedChatProvider
- DocumentRecord
- eval_ragas.py
- extractor.py
- test_nodes.py
- SpecialistName
- PdfParser
- pruner.py
- ModelGateway
- InMemoryGraphStore
- ConfigurationError
- builder.py
- PromptBuildInput
- StoredChunk
- test_agents_e2e.py
- ResearchStudioService
- contracts/__init__.py
- protocols.py
- hooks
- embeddings.py
- TelemetryEventRecord
- app.py
- test_pipeline.py
- HybridGraphRetriever
- store.py
- test_retrieval_eval.py
- _FitDoc
- pytest
- ContextBundle
- conftest.py
- IngestionDeps
- pipeline.py
- graph.py
- IngestionStage
- CalibratedTokenCounter
- test_sources_and_factory.py
- ssm-studio
- state.py
- get_logger
- test_parsers.py
- _DocProto
- test_architecture.py
- HashEmbedder
- build_router
- StudioWorkflowRunner
- FailingEmbedder
- _DocProto
- stream_studio_events
- main

## God Nodes (most connected - your core abstractions)
1. `StrictContract` - 75 edges
2. `Settings` - 59 edges
3. `AgentState` - 50 edges
4. `InMemoryGraphStore` - 48 edges
5. `ModelGateway` - 46 edges
6. `SpecialistName` - 45 edges
7. `GraphStore` - 44 edges
8. `ScriptedChatProvider` - 43 edges
9. `ResearchStudioService` - 42 edges
10. `IngestionPipeline` - 42 edges

## Surprising Connections (you probably didn't know these)
- `graph_neighborhood()` --calls--> `DatabaseError`  [INFERRED]
  tests/unit/test_retriever_pruner.py → src/ssm_studio/core/errors.py
- `test_env_example_loads_cleanly()` --uses--> `Settings`  [INFERRED]
  tests/unit/test_config.py → src/ssm_studio/core/config.py
- `load_gold_rows()` --calls--> `ConfigurationError`  [INFERRED]
  scripts/eval_ragas.py → src/ssm_studio/core/errors.py
- `run_live_ragas_eval()` --calls--> `StudioRequest`  [INFERRED]
  scripts/eval_ragas.py → src/ssm_studio/core/contracts/agents.py
- `run_live_ragas_eval()` --calls--> `ConfigurationError`  [INFERRED]
  scripts/eval_ragas.py → src/ssm_studio/core/errors.py

## Import Cycles
- None detected.

## Communities (84 total, 38 thin omitted)

### Community 0 - "doctor.py"
Cohesion: 0.11
Nodes (13): check_docker_daemon(), check_gpu(), check_ollama_models(), check_path_hygiene(), check_python(), check_tcp(), check_tool(), check_utf8_mode() (+5 more)

### Community 1 - "ChunkType"
Cohesion: 0.11
Nodes (18): ChunkType, ParsedBlock, _consume_contiguous(), _consume_dollar_math(), _consume_fence(), _consume_math_env(), extract_equation_labels(), _is_special_start() (+10 more)

### Community 2 - "PostgresGraphStore"
Cohesion: 0.09
Nodes (9): KGEntityType, KGRelationType, HybridSearchParams, _init_connection(), PostgresGraphStore, _seed_ssm_graph(), test_graph_neighborhood_bounds_explain_and_timeout(), test_hybrid_search_chunks_and_filters() (+1 more)

### Community 4 - "InMemoryGraphStore"
Cohesion: 0.13
Nodes (13): NodeDeps, ChunkDraft, DocumentUpsert, EmbeddedChunk, KGEdgeInsert, _build_service(), _build_api_app(), _build_eval_corpus() (+5 more)

### Community 5 - "ollama"
Cohesion: 0.06
Nodes (30): OLLAMA_FLASH_ATTENTION, OLLAMA_KEEP_ALIVE, OLLAMA_KV_CACHE_TYPE, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, interval, retries (+22 more)

### Community 6 - "renderer.py"
Cohesion: 0.09
Nodes (16): _emit_step_for_event(), _get_or_init_service(), on_chat_end(), on_chat_start(), on_message(), build_source_elements(), build_token_savings_card(), event_to_step_spec() (+8 more)

### Community 7 - "GraphStore"
Cohesion: 0.05
Nodes (4): Embedder, GraphStore, FingerprintGuardedEmbedder, test_fingerprint_guarded_embedder_refuses_mismatch()

### Community 8 - "Settings"
Cohesion: 0.11
Nodes (10): get_settings(), IngestionSettings, Settings, build_service(), ServiceDeps, GatewayJsonCompleter, test_e2e_verifier_syntax_retry_and_unknown_citation_repair(), test_api_error_mapping_for_unconfigured_service() (+2 more)

### Community 9 - "postgres.py"
Cohesion: 0.16
Nodes (5): apply_migrations(), default_migrations_dir(), _reset_db(), test_migrations_idempotent_enums_rls_and_fingerprint(), _reset_db()

### Community 10 - "test_doctor.py"
Cohesion: 0.18
Nodes (9): _load_doctor(), test_check_gpu_paths(), test_check_ollama_models_with_fake_fetcher(), test_check_path_hygiene_and_venv(), test_check_python_ok_and_fail(), test_check_tcp_unused_port_warns(), test_check_tool_found_fallback_and_missing(), test_check_utf8_mode() (+1 more)

### Community 11 - "pipeline.py"
Cohesion: 0.12
Nodes (11): DocumentIngestOutcome, EntityMatchCandidate, KGEntityDraft, KGEntityRecord, KGEntityUpsert, cosine_similarity(), EntityResolver, normalize_entity_name() (+3 more)

### Community 12 - "gateway.py"
Cohesion: 0.05
Nodes (18): AgentsSettings, DatabaseSettings, _default_cloud_strong(), _default_local_coder(), _default_local_fast(), EmbeddingSettings, KGSettings, ModelProfileConfig (+10 more)

### Community 14 - "DocumentRecord"
Cohesion: 0.16
Nodes (6): DocumentRecord, _decode_json_dict(), _to_doc_record(), _to_entity_record(), _to_stored_chunk(), _vector_to_tuple()

### Community 15 - "eval_ragas.py"
Cohesion: 0.14
Nodes (6): main(), GoldEvalRow, load_gold_rows(), _parse_args(), run_dry_run_eval(), run_live_ragas_eval()

### Community 16 - "extractor.py"
Cohesion: 0.09
Nodes (11): KGEdgeDraft, BudgetExceededError, LLMError, StructuredOutputError, StudioError, VerificationError, BudgetTracker, ground_edge() (+3 more)

### Community 17 - "test_nodes.py"
Cohesion: 0.13
Nodes (14): _build_dynamic_query(), _format_feedback(), _select_profile(), tech_doc_node(), ArtifactKind, Intent, StudioRequest, TriageResult (+6 more)

### Community 18 - "SpecialistName"
Cohesion: 0.08
Nodes (27): _CriticVerdict, _run_optional_critic(), verifier_node(), first_failing_specialist_index(), check_citations_and_equations(), extract_citation_refs(), _extract_display_equations(), _math_tokens() (+19 more)

### Community 20 - "pruner.py"
Cohesion: 0.09
Nodes (18): TokenCounter, ContextItem, assemble_bundle(), assign_citations(), _hit_primary_score(), sort_graph_facts(), sort_hits_deterministic(), _bow_vector() (+10 more)

### Community 22 - "ModelGateway"
Cohesion: 0.08
Nodes (9): LLMSettings, ModelProfileName, ChatRequest, ChatProvider, ContextOverflowError, ModelGateway, _strip_json_fences(), test_live_cloud_strong_smoke() (+1 more)

### Community 24 - "ConfigurationError"
Cohesion: 0.08
Nodes (12): cache_dir(), ParsedDocument, ConfigurationError, ParseError, DoclingConverter, _DoclingExportable, DoclingParser, _DoclingResult (+4 more)

### Community 25 - "builder.py"
Cohesion: 0.09
Nodes (18): ChatMessage, ChatRole, PromptParts, _format_context_block(), _format_graph_facts_block(), _hash_prefix(), _normalize_text(), PromptBuilder (+10 more)

### Community 26 - "PromptBuildInput"
Cohesion: 0.07
Nodes (13): ProviderUnavailableError, GatewayOptions, PromptBuildInput, build_retrying(), is_retryable_error(), RetryPolicy, TelemetryRecorder, _RouterDecision (+5 more)

### Community 27 - "StoredChunk"
Cohesion: 0.11
Nodes (9): StoredChunk, GroundedKGExtraction, JsonCompleter, KGExtractor, is_informative_chunk(), StructuredKGExtractor, _stored_chunk(), test_is_informative_chunk_skips_references_and_keeps_equations() (+1 more)

### Community 28 - "test_agents_e2e.py"
Cohesion: 0.15
Nodes (3): test_e2e_persistent_forbidden_construct_caps_at_two_retries(), _MiniPdfParser, _ollama_models()

### Community 30 - "contracts/__init__.py"
Cohesion: 0.07
Nodes (26): StudioResponse, VerificationReport, ComponentHealth, HealthReport, HealthStatus, ProviderKind, StrictContract, IngestReport (+18 more)

### Community 31 - "protocols.py"
Cohesion: 0.08
Nodes (10): ChunkHit, ChunkOrigin, EntityHit, EntitySearchParams, GraphFact, GraphNeighborhoodParams, _merge_hits(), _merge_seed_entities() (+2 more)

### Community 32 - "hooks"
Cohesion: 0.22
Nodes (8): entry, id, language, name, pass_filenames, repos, hooks, repo

### Community 33 - "embeddings.py"
Cohesion: 0.15
Nodes (5): build_embedder(), _l2_normalize(), OpenAICompatEmbedder, _ollama_models(), test_live_ollama_fast_and_embedder()

### Community 34 - "TelemetryEventRecord"
Cohesion: 0.12
Nodes (4): NodeTelemetryStats, TelemetryEventRecord, DatabaseError, test_postgres_telemetry_ping_list_docs_and_summary()

### Community 35 - "app.py"
Cohesion: 0.19
Nodes (4): create_app(), _studio_error_handler(), get_app(), _status_for_error()

### Community 36 - "test_pipeline.py"
Cohesion: 0.16
Nodes (6): DocumentSource, IngestRequest, _create_pdf(), _FakeParser, test_pipeline_dry_run_and_reindex_stale(), test_pipeline_ingest_idempotent_and_resume_after_crash()

### Community 37 - "HybridGraphRetriever"
Cohesion: 0.22
Nodes (10): RetrievalQuery, HybridGraphRetriever, test_retriever_and_pruner_over_real_postgres(), test_bundle_helpers_and_service_search_graphrag(), test_pruner_dedup_extractive_llm_and_verbatim_guard(), test_pruner_falls_back_to_deterministic_when_llm_fails(), test_retriever_combines_hybrid_and_two_hop_graph_evidence(), test_retriever_degrades_gracefully_when_embedder_unavailable() (+2 more)

### Community 39 - "test_retrieval_eval.py"
Cohesion: 0.46
Nodes (5): _evaluate_mode(), _GoldQuestion, _load_gold_questions(), _ModeSpec, test_phase2_retrieval_and_pruner_eval_thresholds()

### Community 41 - "pytest"
Cohesion: 0.11
Nodes (19): main(), embeddings_response(), gemini_compat_chat_response(), llamacpp_chat_response(), ollama_chat_response(), openai_chat_response(), sse_stream_payload(), vllm_chat_response() (+11 more)

### Community 42 - "ContextBundle"
Cohesion: 0.18
Nodes (6): _collect_citations(), finalize_node(), _select_final_markdown(), Citation, ContextBundle, _sample_bundle()

### Community 43 - "conftest.py"
Cohesion: 0.16
Nodes (4): clean_env(), pytest_collection_modifyitems(), require_postgres(), test_settings()

### Community 44 - "IngestionDeps"
Cohesion: 0.14
Nodes (5): SupabaseSettings, IngestionError, IngestionDeps, LocalPaperSource, SupabaseStorageSource

### Community 45 - "pipeline.py"
Cohesion: 0.11
Nodes (8): compute_pipeline_version(), sha256_bytes(), sha256_file(), sha256_text(), test_phase1_ingestion_eval_thresholds(), parse(), test_pipeline_version_changes_when_component_changes(), test_sha256_helpers_are_deterministic()

### Community 48 - "graph.py"
Cohesion: 0.08
Nodes (22): get_deps(), trace_from_result(), build_studio_graph(), _dispatch_node(), _extract_last_trace(), code_architect_node(), _format_feedback(), comparator_node() (+14 more)

### Community 66 - "state.py"
Cohesion: 0.19
Nodes (4): plan_for_intent(), merge_artifacts(), test_merge_artifacts_overwrites_by_specialist_key(), test_plan_for_all_four_intents()

### Community 67 - "get_logger"
Cohesion: 0.19
Nodes (3): configure_logging(), get_logger(), _StderrLoggerFactory

### Community 68 - "test_parsers.py"
Cohesion: 0.17
Nodes (8): _DocProto, _PageProto, _PyMuPdfProto, test_docling_parser_with_fake_converter_and_cache(), test_pymupdf4llm_parser_extracts_pages_and_caches(), test_pymupdf4llm_raises_no_text_layer_on_blank_pdf(), _write_empty_pdf(), _write_sample_pdf()

### Community 69 - "_DocProto"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 70 - "test_architecture.py"
Cohesion: 0.33
Nodes (7): _check_imported_root(), check_module_ast(), _is_allowed_prefix(), test_all_source_modules_respect_architecture_invariants(), test_ast_checker_catches_confined_package_violation(), test_ast_checker_catches_contract_impurity(), test_ast_checker_catches_relative_import_and_print()

### Community 78 - "_DocProto"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 79 - "stream_studio_events"
Cohesion: 0.32
Nodes (3): stream_workflow(), encode_studio_event(), stream_studio_events()

## Knowledge Gaps
- **1 isolated node(s):** `ssm-studio`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 703 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **38 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `StrictContract` connect `contracts/__init__.py` to `ChunkType`, `PostgresGraphStore`, `EmbeddingFingerprint`, `InMemoryGraphStore`, `renderer.py`, `pipeline.py`, `gateway.py`, `DocumentRecord`, `extractor.py`, `test_nodes.py`, `SpecialistName`, `pruner.py`, `ModelGateway`, `ConfigurationError`, `builder.py`, `PromptBuildInput`, `StoredChunk`, `protocols.py`, `TelemetryEventRecord`, `test_pipeline.py`, `HybridGraphRetriever`, `ContextBundle`, `graph.py`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._
- **Are the 27 inferred relationships involving `Settings` (e.g. with `IngestionPipeline` and `ModelGateway`) actually correct?**
  _`Settings` has 27 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ssm-studio` to the rest of the system?**
  _1 weakly-connected nodes found - possible missing edges._
- **Should `doctor.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11174242424242424 - nodes in this community are weakly interconnected._
- **Why does `Settings` connect `Settings` to `PostgresGraphStore`, `InMemoryGraphStore`, `pipeline.py`, `gateway.py`, `eval_ragas.py`, `test_nodes.py`, `ModelGateway`, `PromptBuildInput`, `test_agents_e2e.py`, `contracts/__init__.py`, `embeddings.py`, `test_pipeline.py`, `HybridGraphRetriever`, `test_retrieval_eval.py`, `pytest`, `conftest.py`, `IngestionDeps`, `pipeline.py`, `graph.py`, `StudioWorkflowRunner`, `.settings`?**
  _High betweenness centrality (0.040) - this node is a cross-community bridge._
- **Are the 33 inferred relationships involving `AgentState` (e.g. with `code_architect_node()` and `_format_feedback()`) actually correct?**
  _`AgentState` has 33 INFERRED edges - model-reasoned connections that need verification._
- **Should `ChunkType` be split into smaller, more focused modules?**
  _Cohesion score 0.11097560975609756 - nodes in this community are weakly interconnected._