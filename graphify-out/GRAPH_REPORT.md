# Graph Report - proje1  (2026-12-02)

## Corpus Check
- 123 files · ~63,868 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 12 file(s) not represented in the graph (top: (none) 8, .example 1, .jsonl 1)

## Summary
- 1435 nodes · 4436 edges · 75 communities (47 shown, 28 thin omitted)
- Extraction: 81% EXTRACTED · 19% INFERRED · 0% AMBIGUOUS · INFERRED: 839 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `66de2295`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- doctor.py
- ChunkType
- PostgresGraphStore
- common.py
- InMemoryGraphStore
- ollama
- GraphStore
- embeddings.py
- logs.py
- test_retriever_integration.py
- test_doctor.py
- pipeline.py
- config.py
- ScriptedChatProvider
- postgres.py
- errors.py
- extractor.py
- SpecialistName
- verifier.py
- ParsedDocument
- pruner.py
- StrictContract
- ModelGateway
- AgentState
- DoclingParser
- builder.py
- TelemetryRecorder
- PdfParser
- test_agents_e2e.py
- service.py
- contracts/__init__.py
- EntityHit
- hooks
- Settings
- ChunkHit
- PyMuPDF4LLMParser
- pipeline.py
- HybridGraphRetriever
- store.py
- test_retriever_pruner.py
- _FitDoc
- test_openai_compat_contract.py
- Intent
- RetrievalResult
- SupabaseStorageSource
- pathlib
- graph.py
- IngestionStage
- code_checks.py
- OpenAICompatProvider
- ssm-studio
- ProviderCapabilities
- get_logger
- _DocProto
- _DocProto
- LLMCallTelemetry

## God Nodes (most connected - your core abstractions)
1. `StrictContract` - 68 edges
2. `InMemoryGraphStore` - 59 edges
3. `AgentState` - 52 edges
4. `PostgresGraphStore` - 51 edges
5. `Settings` - 50 edges
6. `SpecialistName` - 45 edges
7. `ModelGateway` - 44 edges
8. `ScriptedChatProvider` - 41 edges
9. `IngestionPipeline` - 39 edges
10. `ChatRequest` - 37 edges

## Surprising Connections (you probably didn't know these)
- `graph_neighborhood()` --calls--> `DatabaseError`  [INFERRED]
  tests/unit/test_retriever_pruner.py → src/ssm_studio/core/errors.py
- `_build_service()` --uses--> `NodeDeps`  [INFERRED]
  tests/e2e/test_agents_e2e.py → src/ssm_studio/agents/deps.py
- `test_live_agents_qa_and_codegen_smoke()` --uses--> `NodeDeps`  [INFERRED]
  tests/integration/test_live_agents_smoke.py → src/ssm_studio/agents/deps.py
- `_cfg()` --uses--> `NodeDeps`  [INFERRED]
  tests/unit/agents/test_nodes.py → src/ssm_studio/agents/deps.py
- `_make_deps()` --uses--> `NodeDeps`  [INFERRED]
  tests/unit/agents/test_nodes.py → src/ssm_studio/agents/deps.py

## Import Cycles
- None detected.

## Communities (75 total, 28 thin omitted)

### Community 0 - "doctor.py"
Cohesion: 0.06
Nodes (19): check_docker_daemon(), check_gpu(), check_ollama_models(), check_path_hygiene(), check_python(), check_tcp(), check_tool(), check_utf8_mode() (+11 more)

### Community 1 - "ChunkType"
Cohesion: 0.14
Nodes (16): ChunkType, ParsedBlock, _consume_contiguous(), _consume_dollar_math(), _consume_fence(), _consume_math_env(), extract_equation_labels(), _is_special_start() (+8 more)

### Community 2 - "PostgresGraphStore"
Cohesion: 0.07
Nodes (12): KGRelationType, DatabaseError, EmbeddingFingerprintMismatchError, _init_connection(), PostgresGraphStore, HashEmbedder, _seed_ssm_graph(), test_graph_neighborhood_bounds_explain_and_timeout() (+4 more)

### Community 3 - "common.py"
Cohesion: 0.12
Nodes (4): EmbeddingFingerprint, HealthStatus, ProviderKind, TokenUsage

### Community 4 - "InMemoryGraphStore"
Cohesion: 0.13
Nodes (14): ChunkDraft, DocumentUpsert, EmbeddedChunk, KGEdgeInsert, KGEntityUpsert, sha256_text(), _build_service(), _build_eval_corpus() (+6 more)

### Community 5 - "ollama"
Cohesion: 0.06
Nodes (30): OLLAMA_FLASH_ATTENTION, OLLAMA_KEEP_ALIVE, OLLAMA_KV_CACHE_TYPE, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, interval, retries (+22 more)

### Community 7 - "embeddings.py"
Cohesion: 0.06
Nodes (6): EmbeddingSettings, Embedder, build_embedder(), FingerprintGuardedEmbedder, _l2_normalize(), OpenAICompatEmbedder

### Community 8 - "logs.py"
Cohesion: 0.12
Nodes (6): get_settings(), build_service(), configure_logging(), _StderrLoggerFactory, test_service_health_degraded_when_papers_dir_missing(), test_service_health_ok()

### Community 9 - "test_retriever_integration.py"
Cohesion: 0.07
Nodes (9): apply_migrations(), default_migrations_dir(), main(), FailingEmbedder, _reset_db(), _DocProto, _PageProto, _PyMuPdfProto (+1 more)

### Community 10 - "test_doctor.py"
Cohesion: 0.09
Nodes (11): _load_doctor(), test_check_gpu_paths(), test_check_ollama_models_with_fake_fetcher(), test_check_path_hygiene_and_venv(), test_check_python_ok_and_fail(), test_check_tcp_unused_port_warns(), test_check_tool_found_fallback_and_missing(), test_check_utf8_mode() (+3 more)

### Community 11 - "pipeline.py"
Cohesion: 0.11
Nodes (9): EntityMatchCandidate, KGEntityDraft, KGEntityRecord, KGEntityType, cosine_similarity(), EntityResolver, normalize_entity_name(), _ent() (+1 more)

### Community 12 - "config.py"
Cohesion: 0.12
Nodes (7): AgentsSettings, DatabaseSettings, _default_cloud_strong(), _default_local_coder(), _default_local_fast(), KGSettings, ModelProfileConfig

### Community 13 - "ScriptedChatProvider"
Cohesion: 0.10
Nodes (6): CalibratedTokenCounter, ScriptedChatProvider, test_scripted_chat_provider_records_and_exhausts(), test_calibrated_token_counter_never_fails_offline(), test_pruner_dedup_extractive_llm_and_verbatim_guard(), test_pruner_falls_back_to_deterministic_when_llm_fails()

### Community 14 - "postgres.py"
Cohesion: 0.09
Nodes (9): DocumentRecord, StoredChunk, _decode_json_dict(), _to_doc_record(), _to_entity_record(), _to_stored_chunk(), _vector_to_tuple(), is_informative_chunk() (+1 more)

### Community 15 - "errors.py"
Cohesion: 0.12
Nodes (5): cache_dir(), ConfigurationError, ParseError, StudioError, VerificationError

### Community 16 - "extractor.py"
Cohesion: 0.07
Nodes (14): KGEdgeDraft, BudgetExceededError, ContextOverflowError, LLMError, StructuredOutputError, BudgetTracker, StructuredKGExtractor, ground_edge() (+6 more)

### Community 17 - "SpecialistName"
Cohesion: 0.09
Nodes (22): code_architect_node(), _format_feedback(), _collect_citations(), _build_dynamic_query(), _format_feedback(), _select_profile(), tech_doc_node(), merge_artifacts() (+14 more)

### Community 18 - "verifier.py"
Cohesion: 0.13
Nodes (12): _CriticVerdict, route_back_node(), _run_optional_critic(), verifier_node(), first_failing_specialist_index(), check_mermaid_blocks(), _has_balanced_brackets(), VerificationIssue (+4 more)

### Community 19 - "ParsedDocument"
Cohesion: 0.16
Nodes (6): ParsedDocument, estimate_tokens(), MathAwareChunker, flush(), _split_oversized_prose(), parse()

### Community 20 - "pruner.py"
Cohesion: 0.10
Nodes (14): TokenCounter, ContextItem, assemble_bundle(), assign_citations(), _hit_primary_score(), sort_graph_facts(), sort_hits_deterministic(), ContextPruner (+6 more)

### Community 21 - "StrictContract"
Cohesion: 0.12
Nodes (7): ComponentHealth, HealthReport, StrictContract, DocumentIngestOutcome, IngestReport, KGExtractionOutput, SearchRequest

### Community 22 - "ModelGateway"
Cohesion: 0.09
Nodes (12): LLMSettings, ModelProfileName, ChatRequest, ChatResult, PromptParts, TokenDelta, ChatProvider, GatewayJsonCompleter (+4 more)

### Community 23 - "AgentState"
Cohesion: 0.12
Nodes (13): build_studio_graph(), _dispatch_node(), comparator_node(), _format_feedback(), _has_empty_evidence(), prune_node(), retrieve_node(), route_after_verifier() (+5 more)

### Community 24 - "DoclingParser"
Cohesion: 0.13
Nodes (6): DoclingConverter, _DoclingExportable, DoclingParser, _DoclingResult, build_parser(), test_parser_factory_selects_configured_adapter()

### Community 25 - "builder.py"
Cohesion: 0.10
Nodes (15): ChatMessage, ChatRole, _format_context_block(), _format_graph_facts_block(), _hash_prefix(), _normalize_text(), PromptBuilder, PromptBuildInput (+7 more)

### Community 26 - "TelemetryRecorder"
Cohesion: 0.10
Nodes (5): GatewayOptions, RetryPolicy, TelemetryRecorder, test_gateway_stream_records_telemetry(), test_gateway_structured_output_repair_preserves_prefix_hash()

### Community 27 - "PdfParser"
Cohesion: 0.19
Nodes (4): GroundedKGExtraction, JsonCompleter, KGExtractor, PdfParser

### Community 28 - "test_agents_e2e.py"
Cohesion: 0.13
Nodes (9): test_e2e_persistent_forbidden_construct_caps_at_two_retries(), _ollama_models(), _check_imported_root(), check_module_ast(), _is_allowed_prefix(), test_all_source_modules_respect_architecture_invariants(), test_ast_checker_catches_confined_package_violation(), test_ast_checker_catches_contract_impurity() (+1 more)

### Community 29 - "service.py"
Cohesion: 0.14
Nodes (4): StudioWorkflowRunner, StudioRequest, StudioResponse, ResearchStudioService

### Community 30 - "contracts/__init__.py"
Cohesion: 0.17
Nodes (9): _BaseStudioEvent, ErrorEvent, FinalEvent, NodeFinishedEvent, NodeStartedEvent, RetrievalSummaryEvent, TokenDeltaEvent, VerificationResultEvent (+1 more)

### Community 31 - "EntityHit"
Cohesion: 0.14
Nodes (6): ChunkOrigin, EntityHit, EntitySearchParams, _merge_hits(), _merge_seed_entities(), _norm_content_hash()

### Community 32 - "hooks"
Cohesion: 0.22
Nodes (8): entry, id, language, name, pass_filenames, repos, hooks, repo

### Community 33 - "Settings"
Cohesion: 0.11
Nodes (15): Settings, test_e2e_verifier_syntax_retry_and_unknown_citation_repair(), _ollama_models(), test_live_ollama_fast_and_embedder(), test_embedding_dimensions_capped_at_2000(), test_env_example_loads_cleanly(), test_hermetic_defaults(), test_output_tokens_must_be_smaller_than_context_window() (+7 more)

### Community 34 - "ChunkHit"
Cohesion: 0.14
Nodes (7): ChunkHit, HybridSearchParams, _bow_vector(), _cosine_bow(), _deduplicate_hits(), _mmr_select(), _tokenize()

### Community 35 - "PyMuPDF4LLMParser"
Cohesion: 0.18
Nodes (7): sha256_file(), PyMuPDF4LLMParser, test_docling_parser_with_fake_converter_and_cache(), test_pymupdf4llm_parser_extracts_pages_and_caches(), test_pymupdf4llm_raises_no_text_layer_on_blank_pdf(), _write_empty_pdf(), _write_sample_pdf()

### Community 36 - "pipeline.py"
Cohesion: 0.09
Nodes (13): IngestionSettings, IngestRequest, IngestionError, compute_pipeline_version(), IngestionDeps, IngestionPipeline, LocalPaperSource, test_phase1_ingestion_eval_thresholds() (+5 more)

### Community 37 - "HybridGraphRetriever"
Cohesion: 0.16
Nodes (10): GraphFact, GraphNeighborhoodParams, RetrievalQuery, HybridGraphRetriever, test_retriever_and_pruner_over_real_postgres(), test_bundle_helpers_and_service_search_graphrag(), test_retriever_combines_hybrid_and_two_hop_graph_evidence(), test_retriever_degrades_gracefully_when_embedder_unavailable() (+2 more)

### Community 39 - "test_retriever_pruner.py"
Cohesion: 0.11
Nodes (9): _evaluate_mode(), _GoldQuestion, _load_gold_questions(), _ModeSpec, test_phase2_retrieval_and_pruner_eval_thresholds(), test_logs_write_to_stderr_and_never_stdout(), _make_context_items(), _SampleOutput (+1 more)

### Community 41 - "test_openai_compat_contract.py"
Cohesion: 0.14
Nodes (13): build_retrying(), is_retryable_error(), embeddings_response(), gemini_compat_chat_response(), llamacpp_chat_response(), ollama_chat_response(), openai_chat_response(), sse_stream_payload() (+5 more)

### Community 42 - "Intent"
Cohesion: 0.22
Nodes (6): finalize_node(), _select_final_markdown(), plan_for_intent(), Intent, VerificationReport, test_plan_for_all_four_intents()

### Community 43 - "RetrievalResult"
Cohesion: 0.19
Nodes (7): fallback_triage(), triage_node(), TriageResult, RetrievalResult, _cfg(), test_triage_node_happy_path_and_regex_fallback_in_trace(), test_verifier_optional_smoke_skip_and_llm_critic()

### Community 48 - "graph.py"
Cohesion: 0.12
Nodes (5): get_deps(), NodeDeps, trace_from_result(), _extract_last_trace(), TraceEvent

### Community 50 - "IngestionStage"
Cohesion: 0.15
Nodes (3): DocumentSource, IngestionStage, IngestionStatus

### Community 58 - "code_checks.py"
Cohesion: 0.14
Nodes (10): _check_ast_node_policy(), check_python_syntax_and_policy(), _defines_nn_module(), _dotted_name(), extract_code_blocks(), run_code_smoke_test(), SmokeTestOutcome, CodeBlock (+2 more)

### Community 59 - "OpenAICompatProvider"
Cohesion: 0.21
Nodes (5): ProviderUnavailableError, _extract_cached_tokens(), _extract_load_duration_ms(), OpenAICompatProvider, _translate_openai_error()

### Community 68 - "_DocProto"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 69 - "_DocProto"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

## Knowledge Gaps
- **1 isolated node(s):** `ssm-studio`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 623 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **28 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `ScriptedChatProvider` connect `ScriptedChatProvider` to `Settings`, `ProviderCapabilities`, `common.py`, `InMemoryGraphStore`, `pipeline.py`, `store.py`, `test_retriever_pruner.py`, `PostgresGraphStore`, `test_retriever_integration.py`, `graph.py`, `extractor.py`, `ModelGateway`, `TelemetryRecorder`, `test_agents_e2e.py`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `InMemoryGraphStore` (e.g. with `EmbeddingFingerprint` and `DocumentRecord`) actually correct?**
  _`InMemoryGraphStore` has 20 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ssm-studio` to the rest of the system?**
  _1 weakly-connected nodes found - possible missing edges._
- **Should `doctor.py` be split into smaller, more focused modules?**
  _Cohesion score 0.06386066763425254 - nodes in this community are weakly interconnected._
- **Why does `StrictContract` connect `StrictContract` to `ChunkType`, `common.py`, `InMemoryGraphStore`, `pipeline.py`, `postgres.py`, `extractor.py`, `SpecialistName`, `verifier.py`, `ParsedDocument`, `pruner.py`, `ModelGateway`, `builder.py`, `PdfParser`, `service.py`, `contracts/__init__.py`, `EntityHit`, `ChunkHit`, `pipeline.py`, `HybridGraphRetriever`, `Intent`, `RetrievalResult`, `graph.py`, `code_checks.py`, `ProviderCapabilities`, `LLMCallTelemetry`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 36 inferred relationships involving `AgentState` (e.g. with `build_studio_graph()` and `_dispatch_node()`) actually correct?**
  _`AgentState` has 36 INFERRED edges - model-reasoned connections that need verification._
- **Should `ChunkType` be split into smaller, more focused modules?**
  _Cohesion score 0.13636363636363635 - nodes in this community are weakly interconnected._