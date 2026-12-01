# Graph Report - proje1  (2026-12-01)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 822 nodes · 2033 edges · 66 communities (33 shown, 33 thin omitted)
- Extraction: 84% EXTRACTED · 16% INFERRED · 0% AMBIGUOUS · INFERRED: 331 edges (avg confidence: 0.93)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 10
- Community 11
- Community 13
- Community 14
- Community 15
- Community 16
- Community 17
- Community 18
- Community 19
- Community 20
- Community 21
- Community 22
- Community 23
- Community 24
- Community 25
- Community 26
- Community 27
- Community 28
- Community 29
- Community 30
- Community 31
- Community 32
- Community 33
- Community 34
- Community 35
- Community 36
- Community 37
- Community 38
- Community 39
- Community 40
- Community 41
- Community 42
- Community 43
- Community 44
- Community 65

## God Nodes (most connected - your core abstractions)
1. `PostgresGraphStore` - 50 edges
2. `InMemoryGraphStore` - 47 edges
3. `IngestionPipeline` - 40 edges
4. `GraphStore` - 39 edges
5. `StrictContract` - 34 edges
6. `ChunkType` - 34 edges
7. `StoredChunk` - 27 edges
8. `_seed_ssm_graph()` - 27 edges
9. `ParsedBlock` - 26 edges
10. `Settings` - 25 edges

## Surprising Connections (you probably didn't know these)
- `test_env_example_loads_cleanly()` --uses--> `Settings`  [INFERRED]
  tests/unit/test_config.py → src/ssm_studio/core/config.py
- `test_output_tokens_must_be_smaller_than_context_window()` --uses--> `ModelProfileConfig`  [INFERRED]
  tests/unit/test_config.py → src/ssm_studio/core/config.py
- `test_embedding_dimensions_capped_at_2000()` --uses--> `EmbeddingSettings`  [INFERRED]
  tests/unit/test_config.py → src/ssm_studio/core/config.py
- `test_phase1_ingestion_eval_thresholds()` --uses--> `IngestionSettings`  [INFERRED]
  tests/eval/test_ingestion_eval.py → src/ssm_studio/core/config.py
- `test_ingestion_pipeline_postgres_e2e_and_resume()` --uses--> `IngestionSettings`  [INFERRED]
  tests/integration/test_pipeline_integration.py → src/ssm_studio/core/config.py

## Import Cycles
- None detected.

## Communities (66 total, 33 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.05
Nodes (21): default_migrations_dir(), main(), check_docker_daemon(), check_gpu(), check_ollama_models(), check_path_hygiene(), check_python(), check_tcp() (+13 more)

### Community 1 - "Community 1"
Cohesion: 0.07
Nodes (26): ChunkDraft, ChunkType, ParsedBlock, _consume_contiguous(), _consume_dollar_math(), _consume_fence(), _consume_math_env(), extract_equation_labels() (+18 more)

### Community 2 - "Community 2"
Cohesion: 0.07
Nodes (4): IngestionStage, IngestionStatus, DatabaseError, PostgresGraphStore

### Community 3 - "Community 3"
Cohesion: 0.13
Nodes (10): HealthReport, StrictContract, DocumentIngestOutcome, DocumentUpsert, EmbeddedChunk, GroundedKGExtraction, KGEntityUpsert, KGExtractionOutput (+2 more)

### Community 4 - "Community 4"
Cohesion: 0.08
Nodes (6): DocumentRecord, ChunkHit, EmbeddingFingerprintMismatchError, _cosine(), InMemoryGraphStore, test_in_memory_graph_store_clear()

### Community 5 - "Community 5"
Cohesion: 0.06
Nodes (30): OLLAMA_FLASH_ATTENTION, OLLAMA_KEEP_ALIVE, OLLAMA_KV_CACHE_TYPE, POSTGRES_DB, POSTGRES_PASSWORD, POSTGRES_USER, interval, retries (+22 more)

### Community 6 - "Community 6"
Cohesion: 0.09
Nodes (3): EmbeddingFingerprint, KGEntityRecord, GraphStore

### Community 7 - "Community 7"
Cohesion: 0.11
Nodes (5): Embedder, KGExtractor, PdfParser, IngestionDeps, LocalPaperSource

### Community 8 - "Community 8"
Cohesion: 0.13
Nodes (4): configure_logging(), get_logger(), _StderrLoggerFactory, test_logs_write_to_stderr_and_never_stdout()

### Community 9 - "Community 9"
Cohesion: 0.19
Nodes (7): apply_migrations(), KGEdgeInsert, _reset_db(), _seed_ssm_graph(), test_graph_neighborhood_bounds_explain_and_timeout(), test_hybrid_search_chunks_and_filters(), test_migrations_idempotent_enums_rls_and_fingerprint()

### Community 10 - "Community 10"
Cohesion: 0.14
Nodes (9): _load_doctor(), test_check_gpu_paths(), test_check_ollama_models_with_fake_fetcher(), test_check_path_hygiene_and_venv(), test_check_python_ok_and_fail(), test_check_tcp_unused_port_warns(), test_check_tool_found_fallback_and_missing(), test_check_utf8_mode() (+1 more)

### Community 11 - "Community 11"
Cohesion: 0.18
Nodes (6): EntityMatchCandidate, KGEntityDraft, cosine_similarity(), EntityResolver, normalize_entity_name(), test_entity_resolver_handles_aliases_and_embedding_review()

### Community 13 - "Community 13"
Cohesion: 0.14
Nodes (3): StructuredOutputError, ScriptedChatProvider, test_scripted_chat_provider_records_and_exhausts()

### Community 14 - "Community 14"
Cohesion: 0.15
Nodes (8): DocumentSource, ChunkOrigin, _decode_json_dict(), _init_connection(), _to_doc_record(), _to_entity_record(), _to_stored_chunk(), _vector_to_tuple()

### Community 15 - "Community 15"
Cohesion: 0.16
Nodes (5): cache_dir(), SupabaseSettings, ConfigurationError, IngestionError, SupabaseStorageSource

### Community 16 - "Community 16"
Cohesion: 0.16
Nodes (8): KGEdgeDraft, is_informative_chunk(), ground_edge(), _normalize_text(), _stored_chunk(), test_grounding_accepts_verbatim_and_whitespace_drift_drops_hallucination(), test_is_informative_chunk_skips_references_and_keeps_equations(), test_structured_kg_extractor_filters_ungrounded_and_caches()

### Community 17 - "Community 17"
Cohesion: 0.16
Nodes (6): BudgetExceededError, ContextOverflowError, LLMError, ProviderUnavailableError, BudgetTracker, test_budget_tracker_raises_before_exceeding_limits()

### Community 18 - "Community 18"
Cohesion: 0.21
Nodes (6): _default_cloud_strong(), _default_local_coder(), _default_local_fast(), ModelProfileConfig, ProviderKind, test_secret_str_redacted()

### Community 19 - "Community 19"
Cohesion: 0.20
Nodes (5): ParsedDocument, build_parser(), PyMuPDF4LLMParser, parse(), test_pymupdf4llm_parser_extracts_pages_and_caches()

### Community 20 - "Community 20"
Cohesion: 0.19
Nodes (4): KGEntityType, KGRelationType, GraphFact, GraphNeighborhoodParams

### Community 21 - "Community 21"
Cohesion: 0.25
Nodes (3): IngestRequest, IngestionPipeline, test_ingestion_pipeline_postgres_e2e_and_resume()

### Community 22 - "Community 22"
Cohesion: 0.19
Nodes (5): AgentsSettings, DatabaseSettings, KGSettings, LLMSettings, ModelProfileName

### Community 24 - "Community 24"
Cohesion: 0.24
Nodes (3): ParseError, DoclingConverter, DoclingParser

### Community 25 - "Community 25"
Cohesion: 0.27
Nodes (5): IngestionSettings, _create_pdf(), _FakeParser, test_pipeline_dry_run_and_reindex_stale(), test_pipeline_ingest_idempotent_and_resume_after_crash()

### Community 26 - "Community 26"
Cohesion: 0.21
Nodes (4): build_service(), HealthStatus, test_service_health_degraded_when_papers_dir_missing(), test_service_health_ok()

### Community 28 - "Community 28"
Cohesion: 0.33
Nodes (7): _check_imported_root(), check_module_ast(), _is_allowed_prefix(), test_all_source_modules_respect_architecture_invariants(), test_ast_checker_catches_confined_package_violation(), test_ast_checker_catches_contract_impurity(), test_ast_checker_catches_relative_import_and_print()

### Community 29 - "Community 29"
Cohesion: 0.24
Nodes (4): ComponentHealth, IngestReport, ResearchStudioService, test_service_ingest_without_pipeline_raises()

### Community 32 - "Community 32"
Cohesion: 0.22
Nodes (8): entry, id, language, name, pass_filenames, repos, hooks, repo

### Community 33 - "Community 33"
Cohesion: 0.28
Nodes (5): test_embedding_dimensions_capped_at_2000(), test_env_example_loads_cleanly(), test_hermetic_defaults(), test_output_tokens_must_be_smaller_than_context_window(), test_vllm_env_swap_requires_zero_code_changes()

### Community 34 - "Community 34"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 35 - "Community 35"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 36 - "Community 36"
Cohesion: 0.28
Nodes (3): _DocProto, _PageProto, _PyMuPdfProto

### Community 41 - "Community 41"
Cohesion: 0.38
Nodes (4): test_docling_parser_with_fake_converter_and_cache(), test_pymupdf4llm_raises_no_text_layer_on_blank_pdf(), _write_empty_pdf(), _write_sample_pdf()

## Knowledge Gaps
- **1 isolated node(s):** `ssm-studio`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 380 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **33 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `InMemoryGraphStore` connect `Community 4` to `Community 2`, `Community 3`, `Community 6`, `Community 38`, `Community 39`, `Community 9`, `Community 13`, `Community 14`, `Community 20`, `Community 25`, `Community 27`, `Community 31`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._
- **Are the 27 inferred relationships involving `PostgresGraphStore` (e.g. with `EmbeddingFingerprint` and `ChunkType`) actually correct?**
  _`PostgresGraphStore` has 27 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ssm-studio` to the rest of the system?**
  _1 weakly-connected nodes found - possible missing edges._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.053551912568306013 - nodes in this community are weakly interconnected._
- **Why does `GraphStore` connect `Community 6` to `Community 2`, `Community 3`, `Community 4`, `Community 7`, `Community 9`, `Community 20`, `Community 27`, `Community 31`?**
  _High betweenness centrality (0.040) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `InMemoryGraphStore` (e.g. with `EmbeddingFingerprint` and `DocumentRecord`) actually correct?**
  _`InMemoryGraphStore` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Should `Community 1` be split into smaller, more focused modules?**
  _Cohesion score 0.07259528130671507 - nodes in this community are weakly interconnected._