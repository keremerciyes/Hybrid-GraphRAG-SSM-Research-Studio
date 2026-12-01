"""Resumable, hash-idempotent paper ingestion pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    DocumentIngestOutcome,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
    IngestionStage,
    IngestionStatus,
    IngestReport,
    IngestRequest,
    StoredChunk,
)
from ssm_studio.core.contracts.kg import (
    KGEdgeInsert,
    KGEntityDraft,
    KGEntityRecord,
    KGEntityType,
    KGEntityUpsert,
)
from ssm_studio.core.contracts.protocols import (
    Embedder,
    GraphStore,
    KGExtractor,
    PdfParser,
)
from ssm_studio.core.errors import IngestionError, StudioError
from ssm_studio.core.logs import get_logger
from ssm_studio.ingestion.chunking.chunker import MathAwareChunker
from ssm_studio.ingestion.hashing import compute_pipeline_version, sha256_file
from ssm_studio.ingestion.kg.extractor import KG_PROMPT_VERSION, is_informative_chunk
from ssm_studio.ingestion.kg.resolver import EntityResolver, normalize_entity_name
from ssm_studio.ingestion.sources.local import LocalPaperSource
from ssm_studio.ingestion.sources.supabase_storage import SupabaseStorageSource


@dataclass(frozen=True, slots=True)
class IngestionDeps:
    """Bundled dependencies for IngestionPipeline (keeps constructor concise)."""

    store: GraphStore
    embedder: Embedder
    parser: PdfParser
    chunker: MathAwareChunker | None = None
    kg_extractor: KGExtractor | None = None
    resolver: EntityResolver | None = None
    local_source: LocalPaperSource | None = None
    supabase_source: SupabaseStorageSource | None = None


class IngestionPipeline:
    """Coordinates idempotent parsing, chunking, embedding, and KG extraction."""

    def __init__(self, settings: Settings, deps: IngestionDeps) -> None:
        self._settings = settings
        self._store = deps.store
        self._embedder = deps.embedder
        self._parser = deps.parser
        self._chunker = deps.chunker or MathAwareChunker()
        self._kg_extractor = deps.kg_extractor
        self._resolver = deps.resolver or EntityResolver(
            merge_threshold=settings.kg.entity_merge_threshold
        )
        self._local_source = deps.local_source or LocalPaperSource(settings.ingestion.papers_dir)
        self._supabase_source = deps.supabase_source
        self._logger = get_logger(__name__)

    @property
    def pipeline_version(self) -> str:
        """Composite version identifier across parser, chunker, and KG prompt."""
        kg_ver = (
            self._kg_extractor.prompt_version
            if self._kg_extractor is not None
            else KG_PROMPT_VERSION
        )
        return compute_pipeline_version(
            parser_name=self._parser.name,
            parser_version=self._parser.version,
            chunker_version=self._chunker.version,
            kg_prompt_version=kg_ver,
        )

    async def _discover_paths(self, request: IngestRequest) -> list[tuple[Path, DocumentSource]]:
        items: list[tuple[Path, DocumentSource]] = []
        if request.from_supabase_storage:
            if self._supabase_source is None:
                self._supabase_source = SupabaseStorageSource(self._settings.supabase)
            for path in await self._supabase_source.sync_pdfs():
                items.append((path, DocumentSource.SUPABASE_STORAGE))
        if not request.from_supabase_storage or request.paths:
            for path in self._local_source.discover(request.paths):
                items.append((path, DocumentSource.LOCAL))
        return items

    async def _embed_drafts(self, drafts: list[ChunkDraft]) -> list[EmbeddedChunk]:
        if not drafts:
            return []
        texts = [d.content for d in drafts]
        vectors = await self._embedder.embed_documents(texts)
        model_name = self._embedder.fingerprint.model
        return [
            EmbeddedChunk(draft=draft, embedding=tuple(vec), embedding_model=model_name)
            for draft, vec in zip(drafts, vectors, strict=True)
        ]

    async def _extract_and_persist_kg(
        self,
        chunks: list[StoredChunk],
    ) -> tuple[int, int, int]:
        if self._kg_extractor is None:
            return 0, 0, 0

        existing_entities = await self._store.list_entities()
        entity_cache: dict[tuple[str, KGEntityType], KGEntityRecord] = {
            (ent.normalized_name, ent.entity_type): ent for ent in existing_entities
        }
        entities_written = 0
        edges_written = 0
        edges_dropped = 0

        for chunk in chunks:
            if not is_informative_chunk(chunk):
                continue
            extraction = await self._kg_extractor.extract(chunk)
            edges_dropped += len(extraction.dropped_edges)

            local_map: dict[tuple[str, KGEntityType], KGEntityRecord] = {}
            for draft in extraction.entities:
                rec, created = await self._resolve_and_upsert_entity(
                    draft, existing_entities, entity_cache
                )
                if created:
                    entities_written += 1
                    existing_entities.append(rec)
                local_map[(normalize_entity_name(draft.name), draft.entity_type)] = rec
                await self._store.record_entity_mention(entity_id=rec.id, chunk_id=chunk.id)

            for edge in extraction.accepted_edges:
                src_rec = await self._ensure_endpoint(
                    edge.source_name, edge.source_type, existing_entities, entity_cache, local_map
                )
                tgt_rec = await self._ensure_endpoint(
                    edge.target_name, edge.target_type, existing_entities, entity_cache, local_map
                )
                if src_rec.id == tgt_rec.id:
                    continue
                await self._store.upsert_edge(
                    KGEdgeInsert(
                        source_entity_id=src_rec.id,
                        target_entity_id=tgt_rec.id,
                        relation_type=edge.relation_type,
                        weight=edge.weight,
                        source_chunk_id=chunk.id,
                        evidence_quote=edge.evidence_quote,
                        extractor_model=extraction.extractor_model,
                    )
                )
                edges_written += 1

        return entities_written, edges_written, edges_dropped

    async def _resolve_and_upsert_entity(
        self,
        draft: KGEntityDraft,
        existing_entities: list[KGEntityRecord],
        entity_cache: dict[tuple[str, KGEntityType], KGEntityRecord],
    ) -> tuple[KGEntityRecord, bool]:
        norm = normalize_entity_name(draft.name)
        key = (norm, draft.entity_type)
        if key in entity_cache:
            updated = await self._store.upsert_entity(
                KGEntityUpsert(draft=draft, normalized_name=norm)
            )
            entity_cache[key] = updated
            return updated, False

        vec = await self._embedder.embed_documents([f"{draft.name}: {draft.description}"])
        emb = tuple(vec[0]) if vec else None
        match = self._resolver.resolve(draft, existing_entities, candidate_embedding=emb)

        if match.resolution == "alias" and match.matched_entity is not None:
            merged_draft = KGEntityDraft(
                name=match.matched_entity.name,
                entity_type=match.matched_entity.entity_type,
                description=draft.description or match.matched_entity.description,
                aliases=tuple(
                    dict.fromkeys([*match.matched_entity.aliases, draft.name, *draft.aliases])
                ),
                attributes=draft.attributes,
            )
            rec = await self._store.upsert_entity(
                KGEntityUpsert(
                    draft=merged_draft,
                    normalized_name=match.matched_entity.normalized_name,
                    embedding=emb,
                    embedding_model=self._embedder.fingerprint.model,
                )
            )
            entity_cache[(rec.normalized_name, rec.entity_type)] = rec
            return rec, False

        attrs = dict(draft.attributes)
        if match.resolution == "embedding_review" and match.matched_entity is not None:
            attrs["review_candidate_id"] = match.matched_entity.id
            attrs["review_similarity"] = round(match.similarity, 4)

        rec = await self._store.upsert_entity(
            KGEntityUpsert(
                draft=draft.model_copy(update={"attributes": attrs}),
                normalized_name=norm,
                embedding=emb,
                embedding_model=self._embedder.fingerprint.model,
            )
        )
        entity_cache[key] = rec
        return rec, True

    async def _ensure_endpoint(
        self,
        name: str,
        entity_type: KGEntityType,
        existing_entities: list[KGEntityRecord],
        entity_cache: dict[tuple[str, KGEntityType], KGEntityRecord],
        local_map: dict[tuple[str, KGEntityType], KGEntityRecord],
    ) -> KGEntityRecord:
        norm = normalize_entity_name(name)
        key = (norm, entity_type)
        if key in local_map:
            return local_map[key]
        rec, _ = await self._resolve_and_upsert_entity(
            KGEntityDraft(name=name, entity_type=entity_type),
            existing_entities,
            entity_cache,
        )
        local_map[key] = rec
        return rec

    async def _process_one(
        self,
        path: Path,
        source: DocumentSource,
        request: IngestRequest,
        version: str,
    ) -> DocumentIngestOutcome:
        file_hash = sha256_file(path)
        existing = await self._store.get_document_by_hash(file_hash)
        latest_stage = (
            await self._store.get_latest_ingestion_stage(existing.id)
            if existing is not None
            else None
        )

        if (
            existing is not None
            and latest_stage == (IngestionStage.DONE, IngestionStatus.COMPLETED)
            and (existing.pipeline_version == version or not request.reindex_stale)
        ):
            return DocumentIngestOutcome(
                file_name=path.name,
                file_hash=file_hash,
                doc_id=existing.id,
                status=IngestionStatus.SKIPPED,
                stage_reached=IngestionStage.DONE,
            )

        if request.dry_run:
            return DocumentIngestOutcome(
                file_name=path.name,
                file_hash=file_hash,
                doc_id=existing.id if existing is not None else None,
                status=IngestionStatus.COMPLETED,
                stage_reached=IngestionStage.PARSED,
            )

        doc_id: str | None = existing.id if existing is not None else None
        try:
            resuming_from_embedded = (
                existing is not None
                and latest_stage == (IngestionStage.EMBEDDED, IngestionStatus.COMPLETED)
                and not request.reindex_stale
            )
            if resuming_from_embedded and existing is not None:
                stored_chunks = await self._store.get_chunks_for_document(existing.id)
                chunks_written = 0
            else:
                parsed = await self._parser.parse(path, file_hash=file_hash)
                doc_rec, _ = await self._store.upsert_document(
                    DocumentUpsert(
                        title=parsed.title,
                        file_hash=file_hash,
                        source=source,
                        storage_path=str(path),
                        pipeline_version=version,
                        metadata={
                            "parser": self._parser.name,
                            "page_count": parsed.page_count,
                        },
                    )
                )
                doc_id = doc_rec.id
                await self._store.record_ingestion_stage(
                    doc_id, IngestionStage.PARSED, IngestionStatus.COMPLETED
                )
                drafts = self._chunker.chunk(parsed)
                await self._store.record_ingestion_stage(
                    doc_id, IngestionStage.CHUNKED, IngestionStatus.COMPLETED
                )
                embedded = await self._embed_drafts(drafts)
                stored_chunks = await self._store.upsert_chunks(doc_id, embedded)
                chunks_written = len(stored_chunks)
                await self._store.record_ingestion_stage(
                    doc_id, IngestionStage.EMBEDDED, IngestionStatus.COMPLETED
                )

            if doc_id is None:
                raise IngestionError("Missing document ID after upsert")
            entities_written = 0
            edges_written = 0
            edges_dropped = 0
            if not request.skip_kg and self._kg_extractor is not None:
                entities_written, edges_written, edges_dropped = await self._extract_and_persist_kg(
                    stored_chunks
                )
                await self._store.record_ingestion_stage(
                    doc_id, IngestionStage.KG_EXTRACTED, IngestionStatus.COMPLETED
                )
            else:
                await self._store.record_ingestion_stage(
                    doc_id, IngestionStage.KG_EXTRACTED, IngestionStatus.SKIPPED
                )

            if existing is not None and existing.pipeline_version != version:
                await self._store.update_document_pipeline_version(doc_id, version)

            await self._store.record_ingestion_stage(
                doc_id, IngestionStage.DONE, IngestionStatus.COMPLETED
            )
            return DocumentIngestOutcome(
                file_name=path.name,
                file_hash=file_hash,
                doc_id=doc_id,
                status=IngestionStatus.COMPLETED,
                stage_reached=IngestionStage.DONE,
                chunks_written=chunks_written,
                entities_written=entities_written,
                edges_written=edges_written,
                edges_dropped_ungrounded=edges_dropped,
            )
        except StudioError as exc:
            if doc_id is not None:
                await self._store.record_ingestion_stage(
                    doc_id, IngestionStage.FAILED, IngestionStatus.FAILED, error=exc.message
                )
            self._logger.warning("ingestion.failed", file=path.name, error=exc.message)
            return DocumentIngestOutcome(
                file_name=path.name,
                file_hash=file_hash,
                doc_id=doc_id,
                status=IngestionStatus.FAILED,
                stage_reached=IngestionStage.FAILED,
                error=exc.message,
            )

    async def run(self, request: IngestRequest | None = None) -> IngestReport:
        """Execute ingestion across all discovered PDFs and return a summary report."""
        req = request or IngestRequest()
        version = self.pipeline_version
        if not req.dry_run:
            await self._store.ensure_embedding_space(self._embedder.fingerprint)

        targets = await self._discover_paths(req)
        outcomes: list[DocumentIngestOutcome] = []
        for path, source in targets:
            outcomes.append(await self._process_one(path, source, req, version))

        return IngestReport(
            outcomes=tuple(outcomes),
            pipeline_version=version,
            total_files=len(outcomes),
            completed=sum(1 for o in outcomes if o.status == IngestionStatus.COMPLETED),
            skipped=sum(1 for o in outcomes if o.status == IngestionStatus.SKIPPED),
            failed=sum(1 for o in outcomes if o.status == IngestionStatus.FAILED),
        )
