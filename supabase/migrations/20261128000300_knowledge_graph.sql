-- 000300: Knowledge Graph entities, edges, mentions, and bidirectional edge view

create table if not exists public.kg_entities (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    normalized_name text not null,
    entity_type public.kg_entity_type not null,
    description text not null default '',
    aliases text[] not null default '{}',
    attributes jsonb not null default '{}'::jsonb,
    embedding extensions.vector(768),
    embedding_model text,
    unique (normalized_name, entity_type)
);

create index if not exists kg_entities_embedding_hnsw
    on public.kg_entities
    using hnsw (embedding extensions.vector_cosine_ops)
    with (m = 16, ef_construction = 64);

create index if not exists kg_entities_name_trgm_gin
    on public.kg_entities
    using gin (normalized_name extensions.gin_trgm_ops);

create index if not exists kg_entities_aliases_gin
    on public.kg_entities
    using gin (aliases);

create table if not exists public.kg_edges (
    id uuid primary key default gen_random_uuid(),
    source_entity_id uuid not null references public.kg_entities(id) on delete cascade,
    target_entity_id uuid not null references public.kg_entities(id) on delete cascade,
    relation_type public.kg_relation_type not null,
    weight real not null default 1.0 check (weight between 0 and 1),
    source_chunk_id uuid references public.chunks(id) on delete set null,
    evidence_quote text not null default '',
    extractor_model text not null default '',
    check (source_entity_id <> target_entity_id),
    unique nulls not distinct (source_entity_id, target_entity_id, relation_type, source_chunk_id)
);

create index if not exists kg_edges_src
    on public.kg_edges (source_entity_id, weight desc);

create index if not exists kg_edges_tgt
    on public.kg_edges (target_entity_id, weight desc);

create index if not exists kg_edges_source_chunk_idx
    on public.kg_edges (source_chunk_id);

create table if not exists public.kg_entity_mentions (
    entity_id uuid not null references public.kg_entities(id) on delete cascade,
    chunk_id uuid not null references public.chunks(id) on delete cascade,
    confidence real not null default 1.0 check (confidence between 0 and 1),
    primary key (entity_id, chunk_id)
);

create index if not exists kg_entity_mentions_chunk_idx
    on public.kg_entity_mentions (chunk_id);

create or replace view public.kg_edges_bidir as
select
    source_entity_id as from_id,
    target_entity_id as next_id,
    relation_type,
    'out'::text as direction,
    weight,
    source_chunk_id
from public.kg_edges
union all
select
    target_entity_id as from_id,
    source_entity_id as next_id,
    relation_type,
    'in'::text as direction,
    weight,
    source_chunk_id
from public.kg_edges;
