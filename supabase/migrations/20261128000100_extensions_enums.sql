-- 000100: Extensions, KG enums, and canonical embedding space registry

create schema if not exists extensions;

create extension if not exists vector with schema extensions;
create extension if not exists pg_trgm with schema extensions;
create extension if not exists pgcrypto with schema extensions;

do $$
begin
    create type public.kg_entity_type as enum (
        'Paper',
        'Architecture',
        'Equation',
        'Algorithm',
        'CodeModule',
        'Hyperparameter'
    );
exception
    when duplicate_object then null;
end
$$;

do $$
begin
    create type public.kg_relation_type as enum (
        'EXTENDS',
        'REPLACES',
        'IMPLEMENTS',
        'USES_EQUATION',
        'COMPARED_TO'
    );
exception
    when duplicate_object then null;
end
$$;

create table if not exists public.embedding_spaces (
    id integer generated always as identity primary key,
    provider text not null,
    model text not null,
    dimensions integer not null check (dimensions > 0 and dimensions <= 2000),
    normalized boolean not null default true,
    is_active boolean not null default true,
    created_at timestamptz not null default now()
);

create unique index if not exists embedding_spaces_one_active_idx
    on public.embedding_spaces (is_active)
    where is_active = true;
