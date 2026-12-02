"""PostgreSQL + pgvector implementation of GraphStore using asyncpg."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import cast
from uuid import UUID

import asyncpg
from pgvector.asyncpg import register_vector

from ssm_studio.core.contracts.common import EmbeddingFingerprint, ProviderKind
from ssm_studio.core.contracts.documents import (
    ChunkMetadataValue,
    ChunkType,
    DocumentRecord,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
    IngestionStage,
    IngestionStatus,
    MetadataScalar,
    StoredChunk,
)
from ssm_studio.core.contracts.kg import (
    KGEdgeInsert,
    KGEntityRecord,
    KGEntityType,
    KGEntityUpsert,
    KGRelationType,
)
from ssm_studio.core.contracts.retrieval import (
    ChunkHit,
    ChunkOrigin,
    EntityHit,
    EntitySearchParams,
    GraphFact,
    GraphNeighborhoodParams,
    HybridSearchParams,
)
from ssm_studio.core.contracts.telemetry import (
    NodeTelemetryStats,
    TelemetryEventRecord,
    TelemetrySummary,
)
from ssm_studio.core.errors import DatabaseError, EmbeddingFingerprintMismatchError

_CLOUD_INPUT_USD_PER_1M = 0.10
_CLOUD_OUTPUT_USD_PER_1M = 0.40


async def _init_connection(conn: asyncpg.Connection) -> None:
    try:
        await register_vector(conn, schema="extensions")
    except ValueError:
        await register_vector(conn, schema="public")


def _decode_json_dict(raw: object) -> dict[str, object]:
    if isinstance(raw, str):
        loaded = json.loads(raw)
        return dict(loaded) if isinstance(loaded, dict) else {}
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items()}
    return {}


def _to_doc_record(row: asyncpg.Record) -> DocumentRecord:
    raw_meta = _decode_json_dict(row["metadata"])
    metadata: dict[str, MetadataScalar] = {
        k: v for k, v in raw_meta.items() if isinstance(v, (str, int, float, bool))
    }
    return DocumentRecord(
        id=str(row["id"]),
        title=str(row["title"]),
        file_hash=str(row["file_hash"]),
        storage_path=str(row["storage_path"]) if row["storage_path"] is not None else None,
        source=DocumentSource(str(row["source"])),
        pipeline_version=str(row["pipeline_version"]),
        metadata=metadata,
        created_at=row["created_at"],
    )


def _to_stored_chunk(row: asyncpg.Record) -> StoredChunk:
    raw_meta = _decode_json_dict(row["metadata"])
    metadata: dict[str, ChunkMetadataValue] = {}
    for key, val in raw_meta.items():
        if isinstance(val, (str, int, float, bool)):
            metadata[key] = val
        elif isinstance(val, list):
            metadata[key] = [str(item) for item in val]
    return StoredChunk(
        id=str(row["id"]),
        doc_id=str(row["doc_id"]),
        chunk_index=int(row["chunk_index"]),
        content=str(row["content"]),
        content_hash=str(row["content_hash"]),
        page_number=int(row["page_number"]),
        page_end=int(row["page_end"]) if row["page_end"] is not None else None,
        section_title=str(row["section_title"]) if row["section_title"] is not None else None,
        chunk_type=ChunkType(str(row["chunk_type"])),
        token_count=int(row["token_count"]),
        embedding_model=(
            str(row["embedding_model"]) if row["embedding_model"] is not None else None
        ),
        metadata=metadata,
    )


def _vector_to_tuple(raw_emb: object) -> tuple[float, ...] | None:
    if raw_emb is None:
        return None
    to_list = getattr(raw_emb, "to_list", None)
    if callable(to_list):
        return tuple(float(x) for x in to_list())
    if isinstance(raw_emb, (list, tuple)):
        return tuple(float(x) for x in raw_emb)
    return None


def _to_entity_record(row: asyncpg.Record) -> KGEntityRecord:
    raw_meta = _decode_json_dict(row["attributes"])
    attrs: dict[str, MetadataScalar] = {
        k: v for k, v in raw_meta.items() if isinstance(v, (str, int, float, bool))
    }
    emb_tuple = _vector_to_tuple(row["embedding"])
    raw_aliases = row["aliases"] or ()
    return KGEntityRecord(
        id=str(row["id"]),
        name=str(row["name"]),
        normalized_name=str(row["normalized_name"]),
        entity_type=KGEntityType(str(row["entity_type"])),
        description=str(row["description"] or ""),
        aliases=tuple(str(a) for a in raw_aliases),
        attributes=attrs,
        embedding=emb_tuple,
        embedding_model=(
            str(row["embedding_model"]) if row["embedding_model"] is not None else None
        ),
    )


class PostgresGraphStore:
    """Asyncpg-backed GraphStore implementing Supabase/pgvector RPC calls."""

    def __init__(
        self,
        dsn: str,
        *,
        use_pooler: bool = False,
        statement_timeout_ms: int = 15_000,
    ) -> None:
        self._dsn = dsn
        self._use_pooler = use_pooler
        self._statement_timeout_ms = statement_timeout_ms
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        """Open the asyncpg connection pool if not already open."""
        if self._pool is not None:
            return
        try:
            server_settings = (
                None if self._use_pooler else {"statement_timeout": str(self._statement_timeout_ms)}
            )
            self._pool = await asyncpg.create_pool(
                dsn=self._dsn,
                min_size=1,
                max_size=10,
                statement_cache_size=0 if self._use_pooler else 1024,
                init=_init_connection,
                server_settings=server_settings,
            )
        except (asyncpg.PostgresError, OSError) as exc:
            raise DatabaseError(f"Failed to connect to Postgres: {exc}") from exc

    async def close(self) -> None:
        """Close the underlying connection pool."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    @asynccontextmanager
    async def _acquire(self) -> AsyncIterator[asyncpg.Connection]:
        if self._pool is None:
            await self.connect()
        if self._pool is None:
            raise DatabaseError("Connection pool failed to initialize")
        try:
            async with self._pool.acquire() as conn:
                yield conn
        except asyncpg.PostgresError as exc:
            raise DatabaseError(f"Postgres operation failed: {exc}") from exc

    async def ensure_embedding_space(self, fingerprint: EmbeddingFingerprint) -> None:
        """Register canonical embedding space or raise on fingerprint mismatch."""
        async with self._acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                """
                select provider, model, dimensions, normalized
                from public.embedding_spaces
                where is_active = true
                limit 1
                """
            )
            if row is None:
                await conn.execute(
                    """
                    insert into public.embedding_spaces (
                        provider, model, dimensions, normalized, is_active
                    )
                    values ($1, $2, $3, $4, true)
                    """,
                    fingerprint.provider,
                    fingerprint.model,
                    fingerprint.dimensions,
                    fingerprint.normalized,
                )
                return

            active = EmbeddingFingerprint(
                provider=str(row["provider"]),
                model=str(row["model"]),
                dimensions=int(row["dimensions"]),
                normalized=bool(row["normalized"]),
            )
            if active != fingerprint:
                raise EmbeddingFingerprintMismatchError(
                    "Configured embedder does not match active corpus fingerprint: "
                    f"active={active.provider}/{active.model}@{active.dimensions}, "
                    f"configured={fingerprint.provider}/{fingerprint.model}@{fingerprint.dimensions}"
                )

    async def get_document_by_hash(self, file_hash: str) -> DocumentRecord | None:
        """Fetch an existing document by its SHA-256 file hash."""
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                select id, title, file_hash, storage_path, source,
                       metadata, pipeline_version, created_at
                from public.documents
                where file_hash = $1
                """,
                file_hash,
            )
            return _to_doc_record(row) if row is not None else None

    async def upsert_document(self, payload: DocumentUpsert) -> tuple[DocumentRecord, bool]:
        """Idempotently insert a document under an advisory transaction lock."""
        async with self._acquire() as conn, conn.transaction():
            await conn.execute("select pg_advisory_xact_lock(hashtext($1))", payload.file_hash)
            inserted = await conn.fetchrow(
                """
                insert into public.documents (
                    title, file_hash, storage_path, source, metadata, pipeline_version
                )
                values ($1, $2, $3, $4, $5::jsonb, $6)
                on conflict (file_hash) do nothing
                returning id, title, file_hash, storage_path, source,
                          metadata, pipeline_version, created_at
                """,
                payload.title,
                payload.file_hash,
                payload.storage_path,
                payload.source.value,
                json.dumps(payload.metadata, sort_keys=True),
                payload.pipeline_version,
            )
            if inserted is not None:
                return _to_doc_record(inserted), True
            existing = await conn.fetchrow(
                """
                select id, title, file_hash, storage_path, source,
                       metadata, pipeline_version, created_at
                from public.documents
                where file_hash = $1
                """,
                payload.file_hash,
            )
            if existing is None:
                raise DatabaseError(f"Document vanished during upsert for hash {payload.file_hash}")
            return _to_doc_record(existing), False

    async def update_document_pipeline_version(self, doc_id: str, pipeline_version: str) -> None:
        """Update pipeline_version and updated_at on an existing document."""
        async with self._acquire() as conn:
            await conn.execute(
                """
                update public.documents
                set pipeline_version = $2, updated_at = now()
                where id = $1
                """,
                UUID(doc_id),
                pipeline_version,
            )

    async def record_ingestion_stage(
        self,
        doc_id: str,
        stage: IngestionStage,
        status: IngestionStatus,
        error: str | None = None,
    ) -> None:
        """Insert a stage checkpoint row into ingestion_runs."""
        async with self._acquire() as conn:
            await conn.execute(
                """
                insert into public.ingestion_runs (doc_id, stage, status, error, finished_at)
                values (
                    $1,
                    $2,
                    $3,
                    $4,
                    case when $3 in ('completed', 'skipped', 'failed') then now() else null end
                )
                """,
                UUID(doc_id),
                stage.value,
                status.value,
                error,
            )

    async def get_latest_ingestion_stage(
        self,
        doc_id: str,
    ) -> tuple[IngestionStage, IngestionStatus] | None:
        """Return the latest completed/failed/running stage for doc_id."""
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                select stage, status
                from public.ingestion_runs
                where doc_id = $1
                order by started_at desc, id desc
                limit 1
                """,
                UUID(doc_id),
            )
            if row is None:
                return None
            return IngestionStage(str(row["stage"])), IngestionStatus(str(row["status"]))

    async def upsert_chunks(
        self,
        doc_id: str,
        chunks: Sequence[EmbeddedChunk],
    ) -> list[StoredChunk]:
        """Idempotently upsert embedded chunks for doc_id and return StoredChunk records."""
        if not chunks:
            return []
        doc_uuid = UUID(doc_id)
        stored: list[StoredChunk] = []
        async with self._acquire() as conn, conn.transaction():
            for item in chunks:
                draft = item.draft
                row = await conn.fetchrow(
                    """
                    insert into public.chunks (
                        doc_id, chunk_index, content, content_hash, page_number, page_end,
                        section_title, chunk_type, token_count, embedding, embedding_model, metadata
                    )
                    values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb)
                    on conflict (doc_id, chunk_index) do update set
                        content = excluded.content,
                        content_hash = excluded.content_hash,
                        page_number = excluded.page_number,
                        page_end = excluded.page_end,
                        section_title = excluded.section_title,
                        chunk_type = excluded.chunk_type,
                        token_count = excluded.token_count,
                        embedding = excluded.embedding,
                        embedding_model = excluded.embedding_model,
                        metadata = excluded.metadata
                    returning id, doc_id, chunk_index, content, content_hash, page_number, page_end,
                              section_title, chunk_type, token_count, embedding_model, metadata
                    """,
                    doc_uuid,
                    draft.chunk_index,
                    draft.content,
                    draft.content_hash,
                    draft.page_number,
                    draft.page_end,
                    draft.section_title,
                    draft.chunk_type.value,
                    draft.token_count,
                    list(item.embedding),
                    item.embedding_model,
                    json.dumps(draft.metadata, sort_keys=True),
                )
                if row is None:
                    raise DatabaseError("upsert_chunks returned no row")
                stored.append(_to_stored_chunk(row))
        return stored

    async def get_chunks_for_document(self, doc_id: str) -> list[StoredChunk]:
        """Return all stored chunks for doc_id ordered by chunk_index."""
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select id, doc_id, chunk_index, content, content_hash, page_number, page_end,
                       section_title, chunk_type, token_count, embedding_model, metadata
                from public.chunks
                where doc_id = $1
                order by chunk_index asc
                """,
                UUID(doc_id),
            )
            return [_to_stored_chunk(row) for row in rows]

    async def list_entities(self) -> list[KGEntityRecord]:
        """Return all KG entities currently persisted."""
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select id, name, normalized_name, entity_type, description, aliases,
                       attributes, embedding, embedding_model
                from public.kg_entities
                order by normalized_name asc
                """
            )
            return [_to_entity_record(row) for row in rows]

    async def upsert_entity(self, payload: KGEntityUpsert) -> KGEntityRecord:
        """Insert or merge a KG entity keyed by (normalized_name, entity_type)."""
        draft = payload.draft
        async with self._acquire() as conn:
            row = await conn.fetchrow(
                """
                insert into public.kg_entities (
                    name, normalized_name, entity_type, description, aliases,
                    attributes, embedding, embedding_model
                )
                values ($1, $2, $3::public.kg_entity_type, $4, $5, $6::jsonb, $7, $8)
                on conflict (normalized_name, entity_type) do update set
                    aliases = (
                        select coalesce(array_agg(distinct a), '{}')
                        from unnest(public.kg_entities.aliases || excluded.aliases) as a
                    ),
                    description = case
                        when length(excluded.description) > length(public.kg_entities.description)
                        then excluded.description
                        else public.kg_entities.description
                    end,
                    embedding = coalesce(public.kg_entities.embedding, excluded.embedding),
                    embedding_model = coalesce(
                        public.kg_entities.embedding_model,
                        excluded.embedding_model
                    )
                returning id, name, normalized_name, entity_type, description, aliases,
                          attributes, embedding, embedding_model
                """,
                draft.name,
                payload.normalized_name,
                draft.entity_type.value,
                draft.description,
                list(draft.aliases),
                json.dumps(draft.attributes, sort_keys=True),
                list(payload.embedding) if payload.embedding is not None else None,
                payload.embedding_model,
            )
            if row is None:
                raise DatabaseError("upsert_entity returned no row")
            return _to_entity_record(row)

    async def upsert_edge(self, edge: KGEdgeInsert) -> None:
        """Persist a grounded directed KG edge idempotently (ignoring self-loops)."""
        if edge.source_entity_id == edge.target_entity_id:
            return
        async with self._acquire() as conn:
            await conn.execute(
                """
                insert into public.kg_edges (
                    source_entity_id, target_entity_id, relation_type, weight,
                    source_chunk_id, evidence_quote, extractor_model
                )
                values ($1, $2, $3::public.kg_relation_type, $4, $5, $6, $7)
                on conflict (source_entity_id, target_entity_id, relation_type, source_chunk_id)
                do update set
                    weight = greatest(public.kg_edges.weight, excluded.weight),
                    evidence_quote = excluded.evidence_quote,
                    extractor_model = excluded.extractor_model
                """,
                UUID(edge.source_entity_id),
                UUID(edge.target_entity_id),
                edge.relation_type.value,
                edge.weight,
                UUID(edge.source_chunk_id) if edge.source_chunk_id is not None else None,
                edge.evidence_quote,
                edge.extractor_model,
            )

    async def record_entity_mention(
        self,
        *,
        entity_id: str,
        chunk_id: str,
        confidence: float = 1.0,
    ) -> None:
        """Link an entity mention to a source chunk."""
        async with self._acquire() as conn:
            await conn.execute(
                """
                insert into public.kg_entity_mentions (entity_id, chunk_id, confidence)
                values ($1, $2, $3)
                on conflict (entity_id, chunk_id) do update set
                    confidence = greatest(public.kg_entity_mentions.confidence, excluded.confidence)
                """,
                UUID(entity_id),
                UUID(chunk_id),
                confidence,
            )

    async def hybrid_search_chunks(self, params: HybridSearchParams) -> list[ChunkHit]:
        """Call public.hybrid_search_chunks RPC and map rows into ChunkHit contracts."""
        doc_filter = (
            [UUID(d) for d in params.filter_doc_ids] if params.filter_doc_ids is not None else None
        )
        vec = list(params.query_embedding) if params.query_embedding is not None else None
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select chunk_id, doc_id, doc_title, content, page_number, section_title,
                       chunk_type, similarity, fts_rank, rrf_score
                from public.hybrid_search_chunks($1, $2, $3, $4, $5, $6, $7)
                """,
                vec,
                params.query_text,
                params.match_count,
                params.semantic_weight,
                params.full_text_weight,
                params.rrf_k,
                doc_filter,
            )
        hits: list[ChunkHit] = []
        for row in rows:
            sim = float(row["similarity"] or 0.0)
            fts = float(row["fts_rank"] or 0.0)
            rrf = float(row["rrf_score"] or 0.0)
            if sim > 0.0 and fts > 0.0:
                origin = ChunkOrigin.HYBRID
            elif sim > 0.0:
                origin = ChunkOrigin.VECTOR
            else:
                origin = ChunkOrigin.FTS
            hits.append(
                ChunkHit(
                    chunk_id=str(row["chunk_id"]),
                    doc_id=str(row["doc_id"]),
                    doc_title=str(row["doc_title"]),
                    content=str(row["content"]),
                    page_number=int(row["page_number"]),
                    section_title=(
                        str(row["section_title"]) if row["section_title"] is not None else None
                    ),
                    chunk_type=ChunkType(str(row["chunk_type"])),
                    scores={"similarity": sim, "fts_rank": fts, "rrf": rrf},
                    origin=origin,
                )
            )
        return hits

    async def match_entities(self, params: EntitySearchParams) -> list[EntityHit]:
        """Call public.match_entities RPC."""
        vec = list(params.query_embedding) if params.query_embedding is not None else None
        types = [et.value for et in params.entity_types] if params.entity_types else None
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select entity_id, name, entity_type, description, score
                from public.match_entities($1, $2, $3, $4::public.kg_entity_type[])
                """,
                vec,
                params.query_text,
                params.match_count,
                types,
            )
        return [
            EntityHit(
                entity_id=str(row["entity_id"]),
                name=str(row["name"]),
                entity_type=KGEntityType(str(row["entity_type"])),
                description=str(row["description"] or ""),
                score=float(row["score"] or 0.0),
            )
            for row in rows
        ]

    async def entities_for_chunks(self, chunk_ids: Sequence[str]) -> list[EntityHit]:
        """Call public.entities_for_chunks RPC."""
        if not chunk_ids:
            return []
        uuids = [UUID(cid) for cid in chunk_ids]
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select entity_id, name, entity_type, description, score
                from public.entities_for_chunks($1)
                """,
                uuids,
            )
        return [
            EntityHit(
                entity_id=str(row["entity_id"]),
                name=str(row["name"]),
                entity_type=KGEntityType(str(row["entity_type"])),
                description=str(row["description"] or ""),
                score=float(row["score"] or 0.0),
            )
            for row in rows
        ]

    async def graph_neighborhood(self, params: GraphNeighborhoodParams) -> list[GraphFact]:
        """Call bounded public.graph_neighborhood recursive CTE RPC."""
        if not params.seed_entity_ids:
            return []
        seeds = [UUID(eid) for eid in params.seed_entity_ids]
        rel_types = [rt.value for rt in params.relation_types] if params.relation_types else None
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select entity_id, entity_name, entity_type, hop, path, via_relation,
                       direction, edge_weight, source_chunk_id, source_name
                from public.graph_neighborhood($1, $2, $3::public.kg_relation_type[], $4, $5, $6)
                """,
                seeds,
                params.max_hops,
                rel_types,
                params.max_fanout,
                params.min_weight,
                params.max_rows,
            )
        facts: list[GraphFact] = []
        for row in rows:
            direction_raw = row["direction"]
            direction = cast("str", direction_raw) if direction_raw in ("out", "in") else None
            facts.append(
                GraphFact(
                    entity_id=str(row["entity_id"]),
                    entity_name=str(row["entity_name"]),
                    entity_type=KGEntityType(str(row["entity_type"])),
                    hop=int(row["hop"]),
                    path=tuple(str(pid) for pid in (row["path"] or ())),
                    via_relation=(
                        KGRelationType(str(row["via_relation"]))
                        if row["via_relation"] is not None
                        else None
                    ),
                    direction="out"
                    if direction == "out"
                    else ("in" if direction == "in" else None),
                    edge_weight=float(row["edge_weight"]),
                    source_chunk_id=(
                        str(row["source_chunk_id"]) if row["source_chunk_id"] is not None else None
                    ),
                    source_name=str(row["source_name"]) if row["source_name"] is not None else None,
                )
            )
        return facts

    async def evidence_chunks_for_entities(
        self,
        entity_ids: Sequence[str],
        *,
        per_entity: int = 2,
    ) -> list[ChunkHit]:
        """Call public.evidence_chunks_for_entities RPC."""
        if not entity_ids:
            return []
        uuids = [UUID(eid) for eid in entity_ids]
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select chunk_id, doc_id, doc_title, content, page_number, section_title,
                       chunk_type, score
                from public.evidence_chunks_for_entities($1, $2)
                """,
                uuids,
                per_entity,
            )
        return [
            ChunkHit(
                chunk_id=str(row["chunk_id"]),
                doc_id=str(row["doc_id"]),
                doc_title=str(row["doc_title"]),
                content=str(row["content"]),
                page_number=int(row["page_number"]),
                section_title=(
                    str(row["section_title"]) if row["section_title"] is not None else None
                ),
                chunk_type=ChunkType(str(row["chunk_type"])),
                scores={"graph_evidence": float(row["score"] or 0.0)},
                origin=ChunkOrigin.GRAPH,
            )
            for row in rows
        ]

    @property
    def is_connected(self) -> bool:
        """Return True when the asyncpg pool has been initialized via connect()."""
        return self._pool is not None

    async def ping(self) -> bool:
        """Verify database reachability with a lightweight SELECT 1."""
        try:
            async with self._acquire() as conn:
                val = await conn.fetchval("select 1")
                return int(val or 0) == 1
        except asyncpg.PostgresError as exc:
            raise DatabaseError(f"Postgres ping failed: {exc}") from exc

    async def list_documents(self, *, limit: int = 100) -> list[DocumentRecord]:
        """List persisted documents ordered newest first (capped at 200 rows)."""
        bounded = max(1, min(limit, 200))
        async with self._acquire() as conn:
            rows = await conn.fetch(
                """
                select id, title, file_hash, storage_path, source, pipeline_version,
                       metadata, created_at
                from public.documents
                order by created_at desc
                limit $1
                """,
                bounded,
            )
        return [_to_doc_record(row) for row in rows]

    async def record_telemetry_events(self, events: Sequence[TelemetryEventRecord]) -> int:
        """Persist node telemetry rows into public.telemetry_events."""
        if not events:
            return 0
        payload = [
            (
                UUID(ev.run_id),
                ev.node,
                ev.profile.value if ev.profile is not None else None,
                ev.model,
                ev.provider_kind.value if ev.provider_kind is not None else None,
                ev.latency_ms,
                ev.prompt_tokens,
                ev.completion_tokens,
                ev.cached_prompt_tokens,
                ev.raw_tokens,
                ev.pruned_tokens,
            )
            for ev in events
        ]
        async with self._acquire() as conn:
            await conn.executemany(
                """
                insert into public.telemetry_events (
                    run_id, node, profile, model, provider_kind, latency_ms,
                    prompt_tokens, completion_tokens, cached_prompt_tokens,
                    raw_tokens, pruned_tokens
                ) values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                """,
                payload,
            )
        return len(payload)

    async def get_telemetry_summary(self) -> TelemetrySummary:
        """Aggregate persistent telemetry analytics over public.telemetry_events."""
        async with self._acquire() as conn:
            agg = await conn.fetchrow(
                """
                select
                    count(distinct run_id) as total_runs,
                    count(*) as total_events,
                    count(*) filter (where provider_kind = $1) as local_calls,
                    count(*) filter (where provider_kind = $2) as cloud_calls,
                    coalesce(sum(prompt_tokens), 0) as total_prompt_tokens,
                    coalesce(sum(completion_tokens), 0) as total_completion_tokens,
                    coalesce(sum(cached_prompt_tokens), 0) as total_cached_prompt_tokens,
                    coalesce(sum(raw_tokens), 0) as total_raw_tokens,
                    coalesce(sum(pruned_tokens), 0) as total_pruned_tokens,
                    coalesce(sum(prompt_tokens) filter (where provider_kind = $1), 0)
                        as local_prompt_tokens,
                    coalesce(sum(completion_tokens) filter (where provider_kind = $1), 0)
                        as local_completion_tokens
                from public.telemetry_events
                """,
                ProviderKind.LOCAL.value,
                ProviderKind.CLOUD.value,
            )
            node_rows = await conn.fetch(
                """
                select
                    node,
                    count(*) as call_count,
                    coalesce(avg(latency_ms), 0.0) as avg_latency_ms,
                    coalesce(
                        percentile_cont(0.95) within group (order by coalesce(latency_ms, 0.0)),
                        0.0
                    ) as p95_latency_ms
                from public.telemetry_events
                group by node
                order by node
                """
            )

        local_calls = int(agg["local_calls"]) if agg else 0
        cloud_calls = int(agg["cloud_calls"]) if agg else 0
        llm_calls = local_calls + cloud_calls
        total_raw = int(agg["total_raw_tokens"]) if agg else 0
        total_pruned = int(agg["total_pruned_tokens"]) if agg else 0
        saved = max(0, total_raw - total_pruned)
        local_in = int(agg["local_prompt_tokens"]) if agg else 0
        local_out = int(agg["local_completion_tokens"]) if agg else 0
        usd_avoided = round(
            ((local_in + saved) * _CLOUD_INPUT_USD_PER_1M + local_out * _CLOUD_OUTPUT_USD_PER_1M)
            / 1_000_000.0,
            6,
        )
        nodes = tuple(
            NodeTelemetryStats(
                node=str(row["node"]),
                call_count=int(row["call_count"]),
                avg_latency_ms=float(row["avg_latency_ms"]),
                p95_latency_ms=float(row["p95_latency_ms"]),
            )
            for row in node_rows
        )
        return TelemetrySummary(
            total_runs=int(agg["total_runs"]) if agg else 0,
            total_events=int(agg["total_events"]) if agg else 0,
            local_calls=local_calls,
            cloud_calls=cloud_calls,
            local_ratio=(local_calls / llm_calls) if llm_calls > 0 else 0.0,
            total_prompt_tokens=int(agg["total_prompt_tokens"]) if agg else 0,
            total_completion_tokens=int(agg["total_completion_tokens"]) if agg else 0,
            total_cached_prompt_tokens=int(agg["total_cached_prompt_tokens"]) if agg else 0,
            total_raw_tokens=total_raw,
            total_pruned_tokens=total_pruned,
            tokens_saved_by_pruner=saved,
            estimated_cloud_usd_avoided=usd_avoided,
            nodes=nodes,
        )
