"""Dependency injection container wiring settings into ResearchStudioService."""

from __future__ import annotations

from ssm_studio.agents.deps import NodeDeps
from ssm_studio.agents.graph import StudioWorkflowRunner
from ssm_studio.core.config import Settings, get_settings
from ssm_studio.core.contracts.protocols import GraphStore
from ssm_studio.core.logs import configure_logging
from ssm_studio.core.service import ResearchStudioService, ServiceDeps
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.graphrag.store.postgres import PostgresGraphStore
from ssm_studio.ingestion.kg.extractor import BudgetTracker, StructuredKGExtractor
from ssm_studio.ingestion.parsers.factory import build_parser
from ssm_studio.ingestion.pipeline import IngestionDeps, IngestionPipeline
from ssm_studio.llm.embeddings import build_embedder
from ssm_studio.llm.gateway import GatewayJsonCompleter, ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter


def build_service(
    settings: Settings | None = None,
    *,
    store: GraphStore | None = None,
) -> ResearchStudioService:
    """Construct a fully configured ResearchStudioService instance."""
    resolved = settings or get_settings()
    configure_logging(resolved.log_level)

    active_store: GraphStore = store or PostgresGraphStore(
        resolved.database.url.get_secret_value(),
        use_pooler=resolved.database.use_pooler,
        statement_timeout_ms=resolved.database.statement_timeout_ms,
    )
    embedder = build_embedder(resolved.embedding, store=active_store)
    gateway = ModelGateway.from_settings(resolved)
    prompts = PromptBuilder()
    token_counter = CalibratedTokenCounter()

    retriever = HybridGraphRetriever(store=active_store, embedder=embedder)
    pruner = ContextPruner(
        token_counter=token_counter,
        gateway=gateway,
        prompt_builder=prompts,
    )
    workflow = StudioWorkflowRunner(
        NodeDeps(
            settings=resolved,
            gateway=gateway,
            retriever=retriever,
            pruner=pruner,
            prompts=prompts,
        )
    )

    kg_profile = resolved.kg.extraction_profile
    completer = GatewayJsonCompleter(
        gateway,
        profile=kg_profile,
        model_name=resolved.llm.profile(kg_profile).model,
    )
    kg_extractor = StructuredKGExtractor(
        completer,
        budget=BudgetTracker(
            max_usd=resolved.kg.max_usd_per_paper,
            max_tokens=resolved.kg.max_tokens_per_run,
        ),
    )
    pipeline = IngestionPipeline(
        resolved,
        IngestionDeps(
            store=active_store,
            embedder=embedder,
            parser=build_parser(resolved.ingestion),
            kg_extractor=kg_extractor,
        ),
    )
    return ResearchStudioService.from_deps(
        resolved,
        ServiceDeps(
            pipeline=pipeline,
            retriever=retriever,
            workflow=workflow,
            store=active_store,
        ),
    )
