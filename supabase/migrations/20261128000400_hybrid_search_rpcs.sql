-- 000400: Hybrid vector + full-text chunk search and entity matching RPCs

create or replace function public.hybrid_search_chunks(
    query_embedding extensions.vector(768) default null,
    query_text text default '',
    match_count integer default 20,
    semantic_weight double precision default 1.0,
    full_text_weight double precision default 1.0,
    rrf_k integer default 60,
    filter_doc_ids uuid[] default null
)
returns table (
    chunk_id uuid,
    doc_id uuid,
    doc_title text,
    content text,
    page_number integer,
    section_title text,
    chunk_type text,
    similarity double precision,
    fts_rank double precision,
    rrf_score double precision
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
with params as (
    select
        least(greatest(match_count, 1), 200) as capped_count,
        greatest(rrf_k, 1) as k,
        nullif(btrim(query_text), '') as clean_query
),
vec as (
    select
        c.id as chunk_id,
        (1.0 - (c.embedding <=> query_embedding))::double precision as similarity,
        row_number() over (order by c.embedding <=> query_embedding asc) as rank_ix
    from public.chunks c, params p
    where query_embedding is not null
      and c.embedding is not null
      and (filter_doc_ids is null or c.doc_id = any(filter_doc_ids))
    order by c.embedding <=> query_embedding asc
    limit (select capped_count * 3 from params)
),
fts_hits as (
    select
        c.id as chunk_id,
        ts_rank_cd(c.fts, websearch_to_tsquery('english', p.clean_query))::double precision as fts_rank,
        row_number() over (
            order by ts_rank_cd(c.fts, websearch_to_tsquery('english', p.clean_query)) desc
        ) as rank_ix
    from public.chunks c, params p
    where p.clean_query is not null
      and c.fts @@ websearch_to_tsquery('english', p.clean_query)
      and (filter_doc_ids is null or c.doc_id = any(filter_doc_ids))
    order by fts_rank desc
    limit (select capped_count * 3 from params)
),
fused as (
    select
        coalesce(v.chunk_id, f.chunk_id) as chunk_id,
        coalesce(v.similarity, 0.0)::double precision as similarity,
        coalesce(f.fts_rank, 0.0)::double precision as fts_rank,
        (
            coalesce(semantic_weight / (p.k + v.rank_ix), 0.0) +
            coalesce(full_text_weight / (p.k + f.rank_ix), 0.0)
        )::double precision as rrf_score
    from vec v
    full outer join fts_hits f on v.chunk_id = f.chunk_id
    cross join params p
)
select
    c.id as chunk_id,
    c.doc_id,
    d.title as doc_title,
    c.content,
    c.page_number,
    c.section_title,
    c.chunk_type,
    fu.similarity,
    fu.fts_rank,
    fu.rrf_score
from fused fu
join public.chunks c on c.id = fu.chunk_id
join public.documents d on d.id = c.doc_id
order by fu.rrf_score desc, c.doc_id, c.chunk_index
limit (select capped_count from params);
$$;

create or replace function public.match_entities(
    query_embedding extensions.vector(768) default null,
    query_text text default '',
    match_count integer default 10,
    entity_types public.kg_entity_type[] default null
)
returns table (
    entity_id uuid,
    name text,
    entity_type public.kg_entity_type,
    description text,
    score double precision
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
with params as (
    select
        least(greatest(match_count, 1), 200) as capped_count,
        nullif(lower(btrim(query_text)), '') as clean_query
),
vec as (
    select
        e.id as entity_id,
        row_number() over (order by e.embedding <=> query_embedding asc) as rank_ix
    from public.kg_entities e, params p
    where query_embedding is not null
      and e.embedding is not null
      and (entity_types is null or e.entity_type = any(entity_types))
    order by e.embedding <=> query_embedding asc
    limit (select capped_count * 3 from params)
),
lex as (
    select
        e.id as entity_id,
        greatest(
            extensions.similarity(e.normalized_name, p.clean_query),
            case
                when e.normalized_name = p.clean_query then 1.0::real
                when exists (
                    select 1 from unnest(e.aliases) as a
                    where lower(a) = p.clean_query
                ) then 0.95::real
                when e.normalized_name ilike '%' || p.clean_query || '%' then 0.75::real
                else 0.0::real
            end
        )::double precision as lex_score
    from public.kg_entities e, params p
    where p.clean_query is not null
      and (entity_types is null or e.entity_type = any(entity_types))
      and (
          e.normalized_name % p.clean_query
          or e.normalized_name ilike '%' || p.clean_query || '%'
          or exists (
              select 1 from unnest(e.aliases) as a
              where lower(a) = p.clean_query or lower(a) ilike '%' || p.clean_query || '%'
          )
      )
),
lex_ranked as (
    select
        l.entity_id,
        l.lex_score,
        row_number() over (order by l.lex_score desc) as rank_ix
    from lex l
    where l.lex_score > 0.0
    limit (select capped_count * 3 from params)
),
fused as (
    select
        coalesce(v.entity_id, lr.entity_id) as entity_id,
        (
            coalesce(1.0 / (60.0 + v.rank_ix), 0.0) +
            coalesce(1.0 / (60.0 + lr.rank_ix), 0.0)
        )::double precision as rrf_score
    from vec v
    full outer join lex_ranked lr on v.entity_id = lr.entity_id
)
select
    e.id as entity_id,
    e.name,
    e.entity_type,
    e.description,
    fu.rrf_score as score
from fused fu
join public.kg_entities e on e.id = fu.entity_id
order by fu.rrf_score desc, e.name
limit (select capped_count from params);
$$;

create or replace function public.entities_for_chunks(
    chunk_ids uuid[]
)
returns table (
    entity_id uuid,
    name text,
    entity_type public.kg_entity_type,
    description text,
    score double precision
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
select
    e.id as entity_id,
    e.name,
    e.entity_type,
    e.description,
    max(m.confidence)::double precision as score
from public.kg_entity_mentions m
join public.kg_entities e on e.id = m.entity_id
where m.chunk_id = any(chunk_ids)
group by e.id, e.name, e.entity_type, e.description
order by score desc, e.name
limit 200;
$$;
