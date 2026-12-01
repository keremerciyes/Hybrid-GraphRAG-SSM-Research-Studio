-- 000200: Core document, chunk, ingestion run, and telemetry tables

create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    file_hash char(64) not null unique,
    storage_path text,
    source text not null check (source in ('local', 'supabase_storage')),
    metadata jsonb not null default '{}'::jsonb,
    pipeline_version text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.ingestion_runs (
    id uuid primary key default gen_random_uuid(),
    doc_id uuid not null references public.documents(id) on delete cascade,
    stage text not null check (stage in ('parsed', 'chunked', 'embedded', 'kg_extracted', 'done', 'failed')),
    status text not null check (status in ('running', 'completed', 'skipped', 'failed')),
    error text,
    started_at timestamptz not null default now(),
    finished_at timestamptz
);

create index if not exists ingestion_runs_doc_started_idx
    on public.ingestion_runs (doc_id, started_at desc);

create table if not exists public.chunks (
    id uuid primary key default gen_random_uuid(),
    doc_id uuid not null references public.documents(id) on delete cascade,
    chunk_index integer not null check (chunk_index >= 0),
    content text not null,
    content_hash char(64) not null,
    page_number integer not null check (page_number >= 1),
    page_end integer,
    section_title text,
    chunk_type text not null default 'text'
        check (chunk_type in ('text', 'equation', 'table', 'code', 'pseudocode')),
    token_count integer not null check (token_count >= 1),
    embedding extensions.vector(768),
    embedding_model text,
    metadata jsonb not null default '{}'::jsonb,
    fts tsvector generated always as (
        setweight(to_tsvector('english', coalesce(section_title, '')), 'A') ||
        setweight(to_tsvector('english', content), 'B')
    ) stored,
    unique (doc_id, chunk_index)
);

create index if not exists chunks_embedding_hnsw
    on public.chunks
    using hnsw (embedding extensions.vector_cosine_ops)
    with (m = 16, ef_construction = 64);

create index if not exists chunks_fts_gin
    on public.chunks
    using gin (fts);

create index if not exists chunks_doc_idx
    on public.chunks (doc_id);

create table if not exists public.telemetry_events (
    id uuid primary key default gen_random_uuid(),
    run_id uuid not null,
    node text not null,
    profile text,
    model text,
    provider_kind text,
    latency_ms double precision,
    prompt_tokens integer,
    completion_tokens integer,
    cached_prompt_tokens integer,
    raw_tokens integer,
    pruned_tokens integer,
    created_at timestamptz not null default now()
);

create index if not exists telemetry_events_run_idx
    on public.telemetry_events (run_id, created_at);
