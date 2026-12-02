"""In-memory GraphStore fake implementing the full GraphStore Protocol."""

from __future__ import annotations

import math
import re
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from ssm_studio.core.contracts.common import EmbeddingFingerprint, ProviderKind
from ssm_studio.core.contracts.documents import (
    DocumentRecord,
    DocumentUpsert,
    EmbeddedChunk,
    IngestionStage,
    IngestionStatus,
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
    MAX_HOPS,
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
from ssm_studio.core.errors import EmbeddingFingerprintMismatchError


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_]+", text.lower()))


@dataclass
class _StoredEdge:
    source_entity_id: str
    target_entity_id: str
    relation_type: KGRelationType
    weight: float
    source_chunk_id: str | None
    evidence_quote: str
    extractor_model: str


@dataclass
class InMemoryGraphStore:
    """Hermetic in-memory GraphStore for unit and E2E tests."""

    active_fingerprint: EmbeddingFingerprint | None = None
    documents: dict[str, DocumentRecord] = field(default_factory=dict)
    _hash_to_doc_id: dict[str, str] = field(default_factory=dict)
    _stages: dict[str, list[tuple[IngestionStage, IngestionStatus, str | None]]] = field(
        default_factory=dict
    )
    chunks: dict[str, StoredChunk] = field(default_factory=dict)
    _chunk_embeddings: dict[str, tuple[float, ...]] = field(default_factory=dict)
    _doc_chunk_index: dict[tuple[str, int], str] = field(default_factory=dict)
    entities: dict[str, KGEntityRecord] = field(default_factory=dict)
    _entity_key: dict[tuple[str, KGEntityType], str] = field(default_factory=dict)
    edges: list[_StoredEdge] = field(default_factory=list)
    mentions: dict[tuple[str, str], float] = field(default_factory=dict)
    telemetry_events: list[TelemetryEventRecord] = field(default_factory=list)

    def clear(self) -> None:
        """Reset all stored state."""
        self.active_fingerprint = None
        self.documents.clear()
        self._hash_to_doc_id.clear()
        self._stages.clear()
        self.chunks.clear()
        self._chunk_embeddings.clear()
        self._doc_chunk_index.clear()
        self.entities.clear()
        self._entity_key.clear()
        self.edges.clear()
        self.mentions.clear()
        self.telemetry_events.clear()

    async def ensure_embedding_space(self, fingerprint: EmbeddingFingerprint) -> None:
        """Store or verify canonical embedding space fingerprint."""
        if self.active_fingerprint is None:
            self.active_fingerprint = fingerprint
            return
        if self.active_fingerprint != fingerprint:
            raise EmbeddingFingerprintMismatchError(
                f"Fingerprint mismatch: active={self.active_fingerprint} != {fingerprint}"
            )

    async def get_document_by_hash(self, file_hash: str) -> DocumentRecord | None:
        """Return existing document record by SHA-256 hash."""
        doc_id = self._hash_to_doc_id.get(file_hash)
        return self.documents.get(doc_id) if doc_id is not None else None

    async def upsert_document(self, payload: DocumentUpsert) -> tuple[DocumentRecord, bool]:
        """Insert document idempotently by file_hash."""
        existing = await self.get_document_by_hash(payload.file_hash)
        if existing is not None:
            return existing, False
        doc_id = str(uuid4())
        record = DocumentRecord(
            id=doc_id,
            title=payload.title,
            file_hash=payload.file_hash,
            storage_path=payload.storage_path,
            source=payload.source,
            pipeline_version=payload.pipeline_version,
            metadata=dict(payload.metadata),
            created_at=datetime.now(tz=UTC),
        )
        self.documents[doc_id] = record
        self._hash_to_doc_id[payload.file_hash] = doc_id
        return record, True

    async def update_document_pipeline_version(self, doc_id: str, pipeline_version: str) -> None:
        """Update pipeline_version for an existing document."""
        doc = self.documents[doc_id]
        self.documents[doc_id] = doc.model_copy(update={"pipeline_version": pipeline_version})

    async def record_ingestion_stage(
        self,
        doc_id: str,
        stage: IngestionStage,
        status: IngestionStatus,
        error: str | None = None,
    ) -> None:
        """Append stage checkpoint."""
        self._stages.setdefault(doc_id, []).append((stage, status, error))

    async def get_latest_ingestion_stage(
        self,
        doc_id: str,
    ) -> tuple[IngestionStage, IngestionStatus] | None:
        """Return most recent stage and status for doc_id."""
        entries = self._stages.get(doc_id)
        if not entries:
            return None
        stage, status, _ = entries[-1]
        return stage, status

    async def upsert_chunks(
        self,
        doc_id: str,
        chunks: Sequence[EmbeddedChunk],
    ) -> list[StoredChunk]:
        """Idempotently store chunks keyed by (doc_id, chunk_index)."""
        result: list[StoredChunk] = []
        for item in chunks:
            draft = item.draft
            key = (doc_id, draft.chunk_index)
            chunk_id = self._doc_chunk_index.get(key) or str(uuid4())
            stored = StoredChunk(
                id=chunk_id,
                doc_id=doc_id,
                chunk_index=draft.chunk_index,
                content=draft.content,
                content_hash=draft.content_hash,
                page_number=draft.page_number,
                page_end=draft.page_end,
                section_title=draft.section_title,
                chunk_type=draft.chunk_type,
                token_count=draft.token_count,
                embedding_model=item.embedding_model,
                metadata=dict(draft.metadata),
            )
            self._doc_chunk_index[key] = chunk_id
            self.chunks[chunk_id] = stored
            self._chunk_embeddings[chunk_id] = tuple(item.embedding)
            result.append(stored)
        return result

    async def get_chunks_for_document(self, doc_id: str) -> list[StoredChunk]:
        """Return stored chunks for doc_id sorted by chunk_index."""
        docs = [c for c in self.chunks.values() if c.doc_id == doc_id]
        return sorted(docs, key=lambda c: c.chunk_index)

    async def list_entities(self) -> list[KGEntityRecord]:
        """Return all stored entities."""
        return sorted(self.entities.values(), key=lambda e: e.normalized_name)

    async def upsert_entity(self, payload: KGEntityUpsert) -> KGEntityRecord:
        """Insert or merge entity by (normalized_name, entity_type)."""
        key = (payload.normalized_name, payload.draft.entity_type)
        existing_id = self._entity_key.get(key)
        if existing_id is not None:
            existing = self.entities[existing_id]
            merged_aliases = tuple(dict.fromkeys([*existing.aliases, *payload.draft.aliases]))
            desc = (
                payload.draft.description
                if len(payload.draft.description) > len(existing.description)
                else existing.description
            )
            updated = existing.model_copy(
                update={
                    "aliases": merged_aliases,
                    "description": desc,
                    "embedding": existing.embedding or payload.embedding,
                    "embedding_model": existing.embedding_model or payload.embedding_model,
                }
            )
            self.entities[existing_id] = updated
            return updated

        eid = str(uuid4())
        record = KGEntityRecord(
            id=eid,
            name=payload.draft.name,
            normalized_name=payload.normalized_name,
            entity_type=payload.draft.entity_type,
            description=payload.draft.description,
            aliases=payload.draft.aliases,
            attributes=dict(payload.draft.attributes),
            embedding=payload.embedding,
            embedding_model=payload.embedding_model,
        )
        self.entities[eid] = record
        self._entity_key[key] = eid
        return record

    async def upsert_edge(self, edge: KGEdgeInsert) -> None:
        """Store unique edge (ignoring self-loops)."""
        if edge.source_entity_id == edge.target_entity_id:
            return
        for existing in self.edges:
            if (
                existing.source_entity_id == edge.source_entity_id
                and existing.target_entity_id == edge.target_entity_id
                and existing.relation_type == edge.relation_type
                and existing.source_chunk_id == edge.source_chunk_id
            ):
                existing.weight = max(existing.weight, edge.weight)
                existing.evidence_quote = edge.evidence_quote
                existing.extractor_model = edge.extractor_model
                return
        self.edges.append(
            _StoredEdge(
                source_entity_id=edge.source_entity_id,
                target_entity_id=edge.target_entity_id,
                relation_type=edge.relation_type,
                weight=edge.weight,
                source_chunk_id=edge.source_chunk_id,
                evidence_quote=edge.evidence_quote,
                extractor_model=edge.extractor_model,
            )
        )

    async def record_entity_mention(
        self,
        *,
        entity_id: str,
        chunk_id: str,
        confidence: float = 1.0,
    ) -> None:
        """Link entity to chunk mention."""
        key = (entity_id, chunk_id)
        self.mentions[key] = max(self.mentions.get(key, 0.0), confidence)

    async def hybrid_search_chunks(self, params: HybridSearchParams) -> list[ChunkHit]:
        """Simulate RRF hybrid search in memory."""
        allowed_docs = set(params.filter_doc_ids) if params.filter_doc_ids else None
        candidates = [
            c for c in self.chunks.values() if allowed_docs is None or c.doc_id in allowed_docs
        ]
        vec_scores: dict[str, float] = {}
        if params.query_embedding is not None:
            for chunk in candidates:
                emb = self._chunk_embeddings.get(chunk.id)
                if emb is not None:
                    vec_scores[chunk.id] = _cosine(params.query_embedding, emb)
        vec_ranked = {
            cid: idx + 1
            for idx, (cid, _) in enumerate(
                sorted(vec_scores.items(), key=lambda kv: kv[1], reverse=True)
            )
        }

        q_tokens = _tokenize(params.query_text)
        fts_scores: dict[str, float] = {}
        if q_tokens:
            for chunk in candidates:
                c_tokens = _tokenize(f"{chunk.section_title or ''} {chunk.content}")
                overlap = len(q_tokens & c_tokens)
                if overlap > 0:
                    fts_scores[chunk.id] = overlap / len(q_tokens)
        fts_ranked = {
            cid: idx + 1
            for idx, (cid, _) in enumerate(
                sorted(fts_scores.items(), key=lambda kv: kv[1], reverse=True)
            )
        }

        scored: list[tuple[str, float, float, float]] = []
        for cid in set(vec_ranked) | set(fts_ranked):
            rrf = 0.0
            if cid in vec_ranked:
                rrf += params.semantic_weight / (params.rrf_k + vec_ranked[cid])
            if cid in fts_ranked:
                rrf += params.full_text_weight / (params.rrf_k + fts_ranked[cid])
            scored.append((cid, vec_scores.get(cid, 0.0), fts_scores.get(cid, 0.0), rrf))
        scored.sort(key=lambda item: item[3], reverse=True)

        hits: list[ChunkHit] = []
        for cid, sim, fts, rrf in scored[: params.match_count]:
            chunk = self.chunks[cid]
            doc = self.documents.get(chunk.doc_id)
            origin = (
                ChunkOrigin.HYBRID
                if sim > 0.0 and fts > 0.0
                else (ChunkOrigin.VECTOR if sim > 0.0 else ChunkOrigin.FTS)
            )
            hits.append(
                ChunkHit(
                    chunk_id=chunk.id,
                    doc_id=chunk.doc_id,
                    doc_title=doc.title if doc else "unknown",
                    content=chunk.content,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    chunk_type=chunk.chunk_type,
                    scores={"similarity": sim, "fts_rank": fts, "rrf": rrf},
                    origin=origin,
                )
            )
        return hits

    async def match_entities(self, params: EntitySearchParams) -> list[EntityHit]:
        """Match KG entities via vector cosine + lexical alias containment."""
        q_lower = params.query_text.strip().lower()
        allowed_types = set(params.entity_types) if params.entity_types else None
        results: list[EntityHit] = []
        for ent in self.entities.values():
            if allowed_types and ent.entity_type not in allowed_types:
                continue
            score = 0.0
            if params.query_embedding is not None and ent.embedding is not None:
                score += max(0.0, _cosine(params.query_embedding, ent.embedding))
            if q_lower and (
                q_lower in ent.normalized_name
                or any(q_lower in alias.lower() for alias in ent.aliases)
            ):
                score += 1.0
            if score > 0.0:
                results.append(
                    EntityHit(
                        entity_id=ent.id,
                        name=ent.name,
                        entity_type=ent.entity_type,
                        description=ent.description,
                        score=score,
                    )
                )
        results.sort(key=lambda item: item.score, reverse=True)
        return results[: params.match_count]

    async def entities_for_chunks(self, chunk_ids: Sequence[str]) -> list[EntityHit]:
        """Return mentioned entities for the given chunk IDs."""
        cset = set(chunk_ids)
        best: dict[str, float] = {}
        for (eid, cid), conf in self.mentions.items():
            if cid in cset:
                best[eid] = max(best.get(eid, 0.0), conf)
        out: list[EntityHit] = []
        for eid, conf in sorted(best.items(), key=lambda kv: kv[1], reverse=True):
            ent = self.entities[eid]
            out.append(
                EntityHit(
                    entity_id=ent.id,
                    name=ent.name,
                    entity_type=ent.entity_type,
                    description=ent.description,
                    score=conf,
                )
            )
        return out

    async def graph_neighborhood(self, params: GraphNeighborhoodParams) -> list[GraphFact]:
        """Bounded BFS matching SQL graph_neighborhood semantics."""
        clamped_hops = min(max(params.max_hops, 1), MAX_HOPS)
        allowed_rels = set(params.relation_types) if params.relation_types else None
        best_by_entity: dict[str, GraphFact] = {}
        queue: deque[tuple[str, int, tuple[str, ...]]] = deque()
        for sid in params.seed_entity_ids:
            if sid not in self.entities:
                continue
            ent = self.entities[sid]
            fact = GraphFact(
                entity_id=sid,
                entity_name=ent.name,
                entity_type=ent.entity_type,
                hop=0,
                path=(sid,),
                edge_weight=1.0,
            )
            best_by_entity[sid] = fact
            queue.append((sid, 0, (sid,)))

        while queue:
            cur_id, hop, path = queue.popleft()
            if hop >= clamped_hops:
                continue
            neighbors: list[
                tuple[str, KGRelationType, Literal["out", "in"], float, str | None]
            ] = []
            for edge in self.edges:
                if edge.weight < params.min_weight:
                    continue
                if allowed_rels and edge.relation_type not in allowed_rels:
                    continue
                if edge.source_entity_id == cur_id and edge.target_entity_id not in path:
                    neighbors.append(
                        (
                            edge.target_entity_id,
                            edge.relation_type,
                            "out",
                            edge.weight,
                            edge.source_chunk_id,
                        )
                    )
                elif edge.target_entity_id == cur_id and edge.source_entity_id not in path:
                    neighbors.append(
                        (
                            edge.source_entity_id,
                            edge.relation_type,
                            "in",
                            edge.weight,
                            edge.source_chunk_id,
                        )
                    )
            neighbors.sort(key=lambda item: item[3], reverse=True)
            for next_id, rel, direction, weight, src_chunk_id in neighbors[: params.max_fanout]:
                next_ent = self.entities[next_id]
                src_ent = self.entities[cur_id]
                new_path = (*path, next_id)
                candidate = GraphFact(
                    entity_id=next_id,
                    entity_name=next_ent.name,
                    entity_type=next_ent.entity_type,
                    hop=hop + 1,
                    path=new_path,
                    via_relation=rel,
                    direction=direction,
                    edge_weight=weight,
                    source_chunk_id=src_chunk_id,
                    source_name=src_ent.name,
                )
                prev = best_by_entity.get(next_id)
                if prev is None or (
                    candidate.hop < prev.hop
                    or (candidate.hop == prev.hop and candidate.edge_weight > prev.edge_weight)
                ):
                    best_by_entity[next_id] = candidate
                queue.append((next_id, hop + 1, new_path))

        ordered = sorted(
            best_by_entity.values(),
            key=lambda f: (f.hop, -f.edge_weight, f.entity_name),
        )
        return ordered[: params.max_rows]

    async def evidence_chunks_for_entities(
        self,
        entity_ids: Sequence[str],
        *,
        per_entity: int = 2,
    ) -> list[ChunkHit]:
        """Collect supporting chunks from edge source_chunk_id and mentions."""
        chunk_scores: dict[str, float] = {}
        for eid in entity_ids:
            per_ent_candidates: list[tuple[str, float]] = []
            for edge in self.edges:
                if edge.source_chunk_id and eid in (edge.source_entity_id, edge.target_entity_id):
                    per_ent_candidates.append((edge.source_chunk_id, edge.weight))
            for (m_eid, m_cid), conf in self.mentions.items():
                if m_eid == eid:
                    per_ent_candidates.append((m_cid, conf))
            per_ent_candidates.sort(key=lambda kv: kv[1], reverse=True)
            for cid, score in per_ent_candidates[:per_entity]:
                chunk_scores[cid] = max(chunk_scores.get(cid, 0.0), score)

        hits: list[ChunkHit] = []
        for cid, score in sorted(chunk_scores.items(), key=lambda kv: kv[1], reverse=True):
            chunk = self.chunks.get(cid)
            if chunk is None:
                continue
            doc = self.documents.get(chunk.doc_id)
            hits.append(
                ChunkHit(
                    chunk_id=chunk.id,
                    doc_id=chunk.doc_id,
                    doc_title=doc.title if doc else "unknown",
                    content=chunk.content,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    chunk_type=chunk.chunk_type,
                    scores={"graph_evidence": score},
                    origin=ChunkOrigin.GRAPH,
                )
            )
        return hits

    async def ping(self) -> bool:
        """Always healthy for in-memory fake."""
        return True

    async def list_documents(self, *, limit: int = 100) -> list[DocumentRecord]:
        """Return stored documents newest first."""
        bounded = max(1, min(limit, 200))
        ordered = sorted(
            self.documents.values(),
            key=lambda d: d.created_at or datetime.min.replace(tzinfo=UTC),
            reverse=True,
        )
        return ordered[:bounded]

    async def record_telemetry_events(self, events: Sequence[TelemetryEventRecord]) -> int:
        """Append telemetry records in memory."""
        self.telemetry_events.extend(events)
        return len(events)

    async def get_telemetry_summary(self) -> TelemetrySummary:
        """Compute summary analytics matching Postgres percentile_cont(0.95) semantics."""
        if not self.telemetry_events:
            return TelemetrySummary(
                total_runs=0,
                total_events=0,
                local_calls=0,
                cloud_calls=0,
                local_ratio=0.0,
                total_prompt_tokens=0,
                total_completion_tokens=0,
                total_cached_prompt_tokens=0,
                total_raw_tokens=0,
                total_pruned_tokens=0,
                tokens_saved_by_pruner=0,
                estimated_cloud_usd_avoided=0.0,
                nodes=(),
            )

        runs = {ev.run_id for ev in self.telemetry_events}
        local_evs = [ev for ev in self.telemetry_events if ev.provider_kind == ProviderKind.LOCAL]
        cloud_evs = [ev for ev in self.telemetry_events if ev.provider_kind == ProviderKind.CLOUD]
        llm_calls = len(local_evs) + len(cloud_evs)
        total_raw = sum(ev.raw_tokens or 0 for ev in self.telemetry_events)
        total_pruned = sum(ev.pruned_tokens or 0 for ev in self.telemetry_events)
        saved = max(0, total_raw - total_pruned)
        local_in = sum(ev.prompt_tokens for ev in local_evs)
        local_out = sum(ev.completion_tokens for ev in local_evs)
        usd_avoided = round(((local_in + saved) * 0.10 + local_out * 0.40) / 1_000_000.0, 6)

        by_node: dict[str, list[float]] = {}
        for ev in self.telemetry_events:
            by_node.setdefault(ev.node, []).append(ev.latency_ms)

        node_stats: list[NodeTelemetryStats] = []
        for node_name in sorted(by_node):
            vals = sorted(by_node[node_name])
            pos = 0.95 * (len(vals) - 1)
            lo = math.floor(pos)
            hi = math.ceil(pos)
            p95 = vals[lo] if lo == hi else vals[lo] + (pos - lo) * (vals[hi] - vals[lo])
            node_stats.append(
                NodeTelemetryStats(
                    node=node_name,
                    call_count=len(vals),
                    avg_latency_ms=sum(vals) / len(vals),
                    p95_latency_ms=p95,
                )
            )
        return TelemetrySummary(
            total_runs=len(runs),
            total_events=len(self.telemetry_events),
            local_calls=len(local_evs),
            cloud_calls=len(cloud_evs),
            local_ratio=(len(local_evs) / llm_calls) if llm_calls > 0 else 0.0,
            total_prompt_tokens=sum(ev.prompt_tokens for ev in self.telemetry_events),
            total_completion_tokens=sum(ev.completion_tokens for ev in self.telemetry_events),
            total_cached_prompt_tokens=sum(
                ev.cached_prompt_tokens or 0 for ev in self.telemetry_events
            ),
            total_raw_tokens=total_raw,
            total_pruned_tokens=total_pruned,
            tokens_saved_by_pruner=saved,
            estimated_cloud_usd_avoided=usd_avoided,
            nodes=tuple(node_stats),
        )
