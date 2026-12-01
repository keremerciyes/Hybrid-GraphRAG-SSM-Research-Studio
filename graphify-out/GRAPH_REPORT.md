# Graph Report - proje1  (2026-12-01)

## Corpus Check
- 96 files · ~53,540 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 12 file(s) not represented in the graph (top: (none) 8, .example 1, .jsonl 1)

## Summary
- 1199 nodes · 3349 edges · 74 communities (42 shown, 32 thin omitted)
- Extraction: 81% EXTRACTED · 19% INFERRED · 0% AMBIGUOUS · INFERRED: 620 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `7afe016e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- run_all
- ChunkType
- PostgresGraphStore
- protocols.py
- InMemoryGraphStore
- ollama
- GraphStore
- Embedder
- logs.py
- test_pipeline_integration.py
- test_doctor.py
- pipeline.py
- config.py
- ScriptedChatProvider
- postgres.py
- errors.py
- extractor.py
- BudgetTracker
- ModelProfileConfig
- ParsedDocument
- pruner.py
- contracts/__init__.py
- ModelGateway
- StructuredKGExtractor
- DoclingParser
- builder.py
- TelemetryRecorder
- PdfParser
- test_architecture.py
- ComponentHealth
- gateway.py
- EntityHit
- hooks
- Settings
- _DocProto
- test_parsers.py
- test_pipeline.py
- HybridGraphRetriever
- store.py
- test_retriever_pruner.py
- _FitDoc
- test_openai_compat_contract.py
- conftest.py
- test_sources_and_factory.py
- llm/__init__.py
- pathlib
- IngestionStage
- doctor.py
- openai_compat.py
- ssm-studio
- ProviderCapabilities
- retriever.py
- CalibratedTokenCounter
- FailingEmbedder
- GatewayJsonCompleter
- check_docker_daemon
- ChunkOrigin

## God Nodes (most connected - your core abstractions)
1. `StrictContract` - 55 edges
2. `InMemoryGraphStore` - 53 edges
3. `PostgresGraphStore` - 51 edges
4. `ModelGateway` - 45 edges
5. `Settings` - 40 edges
6. `IngestionPipeline` - 39 edges
7. `ScriptedChatProvider` - 37 edges
8. `GraphStore` - 36 edges
9. `ChunkType` - 33 edges
10. `ChatRequest` - 31 edges

## Surprising Connections (you probably didn't know these)
- `graph_neighborhood()` --calls--> `DatabaseError`  [INFERRED]
  tests/unit/test_retriever_pruner.py → src/ssm_studio/core/errors.py
- `test_single_provider_class_handles_all_five_openai_compat_backends()` --uses--> `ModelProfileConfig`  [INFERRED]
  tests/contract/test_openai_compat_contract.py → src/ssm_studio/core/config.py
- `test_streaming_and_retry_contract_via_respx()` --uses--> `ModelProfileConfig`  [INFERRED]
  tests/contract/test_openai_compat_contract.py → src/ssm_studio/core/config.py
- `test_output_tokens_must_be_smaller_than_context_window()` --uses--> `ModelProfileConfig`  [INFERRED]
  tests/unit/test_config.py → src/ssm_studio/core/config.py
- `test_secret_str_redacted()` --uses--> `ModelProfileConfig`  [INFERRED]
  tests/unit/test_config.py → src/ssm_studio/core/config.py

## Import Cycles
- None detected.

## Communities (74 total, 32 thin omitted)

### Community 0 - "run_all"
Cohesion: 0.14
Nodes (11): check_ollama_models(), check_path_hygiene(), check_python(), check_tcp(), check_tool(), check_utf8_mode(), check_venv_location(), CheckResult (+3 more)

### Community 1 - "ChunkType"
Cohesion: 0.12
Nodes (19): ChunkType, ParsedBlock, _consume_contiguous(), _consume_dollar_math(), _consume_fence(), _consume_math_env(), extract_equation_labels(), _is_special_start() (+11 more)

### Community 2 - "PostgresGraphStore"
Cohesion: 0.09
Nodes (9): KGRelationType, HybridSearchParams, DatabaseError, _init_connection(), PostgresGraphStore, _seed_ssm_graph(), test_graph_neighborhood_bounds_explain_and_timeout(), test_hybrid_search_chunks_and_filters() (+1 more)

### Community 4 - "InMemoryGraphStore"
Cohesion: 0.07
Nodes (14): ChunkDraft, DocumentUpsert, EmbeddedChunk, KGEdgeInsert, KGEntityUpsert, EmbeddingFingerprintMismatchError, sha256_text(), _build_eval_corpus() (+6 more)

### Community 5 - "ollama"
Cohesion: 0.06
Nodes (30): OLLAMA_FLASH_ATTENTION, OLLAMA_KEEP_ALIVE, OLLAMA_KV_CACHE_TYPE, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, interval, retries (+22 more)

### Community 7 - "Embedder"
Cohesion: 0.13
Nodes (3): Embedder, FingerprintGuardedEmbedder, test_fingerprint_guarded_embedder_refuses_mismatch()

### Community 8 - "logs.py"
Cohesion: 0.10
Nodes (7): get_settings(), build_service(), configure_logging(), _StderrLoggerFactory, test_logs_write_to_stderr_and_never_stdout(), test_service_health_degraded_when_papers_dir_missing(), test_service_health_ok()

### Community 9 - "test_pipeline_integration.py"
Cohesion: 0.15
Nodes (6): apply_migrations(), default_migrations_dir(), main(), _reset_db(), test_ingestion_pipeline_postgres_e2e_and_resume(), _reset_db()

### Community 10 - "test_doctor.py"
Cohesion: 0.18
Nodes (9): _load_doctor(), test_check_gpu_paths(), test_check_ollama_models_with_fake_fetcher(), test_check_path_hygiene_and_venv(), test_check_python_ok_and_fail(), test_check_tcp_unused_port_warns(), test_check_tool_found_fallback_and_missing(), test_check_utf8_mode() (+1 more)

### Community 11 - "pipeline.py"
Cohesion: 0.09
Nodes (14): StoredChunk, EntityMatchCandidate, KGEntityDraft, KGEntityRecord, KGEntityType, IngestionError, is_informative_chunk(), cosine_similarity() (+6 more)

### Community 12 - "config.py"
Cohesion: 0.13
Nodes (6): AgentsSettings, DatabaseSettings, IngestionSettings, KGSettings, build_parser(), test_parser_factory_selects_configured_adapter()

### Community 13 - "ScriptedChatProvider"
Cohesion: 0.14
Nodes (4): TokenUsage, StructuredOutputError, ScriptedChatProvider, test_scripted_chat_provider_records_and_exhausts()

### Community 14 - "postgres.py"
Cohesion: 0.12
Nodes (8): DocumentRecord, DocumentSource, _decode_json_dict(), _to_doc_record(), _to_entity_record(), _to_stored_chunk(), _vector_to_tuple(), test_in_memory_graph_store_clear()

### Community 15 - "errors.py"
Cohesion: 0.10
Nodes (7): cache_dir(), SupabaseSettings, ConfigurationError, ParseError, StudioError, VerificationError, SupabaseStorageSource

### Community 16 - "extractor.py"
Cohesion: 0.18
Nodes (7): KGEdgeDraft, ground_edge(), _normalize_text(), _stored_chunk(), test_grounding_accepts_verbatim_and_whitespace_drift_drops_hallucination(), test_is_informative_chunk_skips_references_and_keeps_equations(), test_structured_kg_extractor_filters_ungrounded_and_caches()

### Community 17 - "BudgetTracker"
Cohesion: 0.29
Nodes (3): BudgetExceededError, BudgetTracker, test_budget_tracker_raises_before_exceeding_limits()

### Community 18 - "ModelProfileConfig"
Cohesion: 0.20
Nodes (4): _default_cloud_strong(), _default_local_coder(), _default_local_fast(), ModelProfileConfig

### Community 19 - "ParsedDocument"
Cohesion: 0.16
Nodes (5): ParsedDocument, PyMuPDF4LLMParser, test_phase1_ingestion_eval_thresholds(), parse(), _FakeParser

### Community 20 - "pruner.py"
Cohesion: 0.07
Nodes (17): TokenCounter, ChunkHit, ContextBundle, GraphFact, assemble_bundle(), assign_citations(), _hit_primary_score(), sort_graph_facts() (+9 more)

### Community 21 - "contracts/__init__.py"
Cohesion: 0.11
Nodes (11): EmbeddingFingerprint, StrictContract, DocumentIngestOutcome, IngestReport, IngestRequest, KGExtractionOutput, ChatMessage, PromptParts (+3 more)

### Community 22 - "ModelGateway"
Cohesion: 0.13
Nodes (6): LLMSettings, ModelProfileName, ChatResult, ChatProvider, ModelGateway, test_gateway_preflight_context_overflow_raises_before_provider_call()

### Community 23 - "StructuredKGExtractor"
Cohesion: 0.20
Nodes (3): GroundedKGExtraction, JsonCompleter, StructuredKGExtractor

### Community 24 - "DoclingParser"
Cohesion: 0.18
Nodes (4): DoclingConverter, _DoclingExportable, DoclingParser, _DoclingResult

### Community 25 - "builder.py"
Cohesion: 0.10
Nodes (17): ChatRole, ContextItem, _format_context_block(), _format_graph_facts_block(), _hash_prefix(), _normalize_text(), PromptBuilder, PromptBuildInput (+9 more)

### Community 26 - "TelemetryRecorder"
Cohesion: 0.10
Nodes (7): LLMCallTelemetry, GatewayOptions, _to_telemetry(), TelemetryRecorder, test_gateway_stream_records_telemetry(), test_gateway_structured_output_deterministic_fallback_and_strict_error(), test_gateway_structured_output_repair_preserves_prefix_hash()

### Community 28 - "test_architecture.py"
Cohesion: 0.33
Nodes (7): _check_imported_root(), check_module_ast(), _is_allowed_prefix(), test_all_source_modules_respect_architecture_invariants(), test_ast_checker_catches_confined_package_violation(), test_ast_checker_catches_contract_impurity(), test_ast_checker_catches_relative_import_and_print()

### Community 30 - "gateway.py"
Cohesion: 0.12
Nodes (7): ContextOverflowError, LLMError, ProviderUnavailableError, build_retrying(), is_retryable_error(), RetryPolicy, test_gateway_retries_transient_provider_error_but_not_permanent_error()

### Community 31 - "EntityHit"
Cohesion: 0.17
Nodes (3): EntityHit, EntitySearchParams, _merge_seed_entities()

### Community 32 - "hooks"
Cohesion: 0.22
Nodes (8): entry, id, language, name, pass_filenames, repos, hooks, repo

### Community 33 - "Settings"
Cohesion: 0.15
Nodes (10): Settings, _ollama_models(), test_live_cloud_strong_smoke(), test_live_ollama_fast_and_embedder(), test_embedding_dimensions_capped_at_2000(), test_env_example_loads_cleanly(), test_hermetic_defaults(), test_output_tokens_must_be_smaller_than_context_window() (+2 more)

### Community 34 - "_DocProto"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 35 - "test_parsers.py"
Cohesion: 0.14
Nodes (9): sha256_file(), _DocProto, _PageProto, _PyMuPdfProto, test_docling_parser_with_fake_converter_and_cache(), test_pymupdf4llm_parser_extracts_pages_and_caches(), test_pymupdf4llm_raises_no_text_layer_on_blank_pdf(), _write_empty_pdf() (+1 more)

### Community 36 - "test_pipeline.py"
Cohesion: 0.09
Nodes (8): HashEmbedder, _create_pdf(), _DocProto, _PageProto, _PyMuPdfProto, test_pipeline_dry_run_and_reindex_stale(), test_pipeline_ingest_idempotent_and_resume_after_crash(), test_service_ingest_without_pipeline_raises()

### Community 37 - "HybridGraphRetriever"
Cohesion: 0.12
Nodes (13): RetrievalQuery, RetrievalResult, ResearchStudioService, ContextPruner, HybridGraphRetriever, test_retriever_and_pruner_over_real_postgres(), test_bundle_helpers_and_service_search_graphrag(), test_pruner_dedup_extractive_llm_and_verbatim_guard() (+5 more)

### Community 38 - "store.py"
Cohesion: 0.17
Nodes (4): _find_verbatim_match(), _cosine(), _tokenize(), test_hash_embedder_deterministic_and_normalized()

### Community 39 - "test_retriever_pruner.py"
Cohesion: 0.13
Nodes (6): _evaluate_mode(), _GoldQuestion, _load_gold_questions(), _ModeSpec, test_phase2_retrieval_and_pruner_eval_thresholds(), _RouterDecision

### Community 41 - "test_openai_compat_contract.py"
Cohesion: 0.25
Nodes (11): embeddings_response(), gemini_compat_chat_response(), llamacpp_chat_response(), ollama_chat_response(), openai_chat_response(), sse_stream_payload(), vllm_chat_response(), _BackendCase (+3 more)

### Community 42 - "conftest.py"
Cohesion: 0.16
Nodes (4): clean_env(), pytest_collection_modifyitems(), require_postgres(), test_settings()

### Community 44 - "llm/__init__.py"
Cohesion: 0.13
Nodes (4): EmbeddingSettings, build_embedder(), _l2_normalize(), OpenAICompatEmbedder

### Community 45 - "pathlib"
Cohesion: 0.19
Nodes (4): compute_pipeline_version(), sha256_bytes(), test_pipeline_version_changes_when_component_changes(), test_sha256_helpers_are_deterministic()

### Community 59 - "openai_compat.py"
Cohesion: 0.14
Nodes (6): ChatRequest, TokenDelta, _extract_cached_tokens(), _extract_load_duration_ms(), OpenAICompatProvider, _translate_openai_error()

### Community 67 - "retriever.py"
Cohesion: 0.20
Nodes (4): get_logger(), PrunerConfig, _merge_hits(), _norm_content_hash()

## Knowledge Gaps
- **1 isolated node(s):** `ssm-studio`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 525 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **32 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `ScriptedChatProvider` connect `ScriptedChatProvider` to `ProviderCapabilities`, `test_pipeline.py`, `HybridGraphRetriever`, `store.py`, `test_retriever_pruner.py`, `test_pipeline_integration.py`, `pathlib`, `extractor.py`, `ParsedDocument`, `ModelGateway`, `TelemetryRecorder`, `openai_compat.py`, `gateway.py`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `InMemoryGraphStore` (e.g. with `EmbeddingFingerprint` and `DocumentRecord`) actually correct?**
  _`InMemoryGraphStore` has 20 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ssm-studio` to the rest of the system?**
  _1 weakly-connected nodes found - possible missing edges._
- **Should `run_all` be split into smaller, more focused modules?**
  _Cohesion score 0.14285714285714285 - nodes in this community are weakly interconnected._
- **Why does `StrictContract` connect `contracts/__init__.py` to `ChunkType`, `PostgresGraphStore`, `protocols.py`, `InMemoryGraphStore`, `pipeline.py`, `ScriptedChatProvider`, `postgres.py`, `extractor.py`, `ParsedDocument`, `pruner.py`, `ModelGateway`, `StructuredKGExtractor`, `builder.py`, `TelemetryRecorder`, `ComponentHealth`, `EntityHit`, `HybridGraphRetriever`, `openai_compat.py`, `ProviderCapabilities`, `retriever.py`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._
- **Are the 27 inferred relationships involving `PostgresGraphStore` (e.g. with `EmbeddingFingerprint` and `ChunkType`) actually correct?**
  _`PostgresGraphStore` has 27 INFERRED edges - model-reasoned connections that need verification._
- **Should `ChunkType` be split into smaller, more focused modules?**
  _Cohesion score 0.11605937921727395 - nodes in this community are weakly interconnected._