-- 000500: Bounded 1-2 hop recursive graph traversal and evidence chunk lookup RPCs

create or replace function public.graph_neighborhood(
    seed_entity_ids uuid[],
    max_hops integer default 2,
    relation_types public.kg_relation_type[] default null,
    max_fanout integer default 15,
    min_weight real default 0.0,
    max_rows integer default 200
)
returns table (
    entity_id uuid,
    entity_name text,
    entity_type public.kg_entity_type,
    hop integer,
    path uuid[],
    via_relation public.kg_relation_type,
    direction text,
    edge_weight real,
    source_chunk_id uuid,
    source_name text
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
with recursive walk as (
    select
        s.id as entity_id,
        0 as hop,
        array[s.id] as path,
        null::public.kg_relation_type as via_relation,
        null::text as direction,
        1.0::real as edge_weight,
        null::uuid as source_chunk_id,
        null::uuid as from_entity_id
    from unnest(seed_entity_ids) as s(id)
    join public.kg_entities existing on existing.id = s.id

    union all

    select
        nb.next_id as entity_id,
        w.hop + 1 as hop,
        w.path || nb.next_id as path,
        nb.relation_type as via_relation,
        nb.direction,
        nb.weight as edge_weight,
        nb.source_chunk_id,
        w.entity_id as from_entity_id
    from walk w
    cross join lateral (
        select
            e.next_id,
            e.relation_type,
            e.direction,
            e.weight,
            e.source_chunk_id
        from public.kg_edges_bidir e
        where e.from_id = w.entity_id
          and e.weight >= min_weight
          and (relation_types is null or e.relation_type = any(relation_types))
          and not (e.next_id = any(w.path))
        order by e.weight desc
        limit least(greatest(max_fanout, 1), 50)
    ) nb
    where w.hop < least(greatest(max_hops, 1), 2)
),
deduped as (
    select distinct on (w.entity_id)
        w.entity_id,
        e.name as entity_name,
        e.entity_type,
        w.hop,
        w.path,
        w.via_relation,
        w.direction,
        w.edge_weight,
        w.source_chunk_id,
        src.name as source_name
    from walk w
    join public.kg_entities e on e.id = w.entity_id
    left join public.kg_entities src on src.id = w.from_entity_id
    order by w.entity_id, w.hop asc, w.edge_weight desc
)
select
    d.entity_id,
    d.entity_name,
    d.entity_type,
    d.hop,
    d.path,
    d.via_relation,
    d.direction,
    d.edge_weight,
    d.source_chunk_id,
    d.source_name
from deduped d
order by d.hop asc, d.edge_weight desc, d.entity_name
limit least(greatest(max_rows, 1), 200);
$$;

create or replace function public.evidence_chunks_for_entities(
    entity_ids uuid[],
    per_entity integer default 2
)
returns table (
    chunk_id uuid,
    doc_id uuid,
    doc_title text,
    content text,
    page_number integer,
    section_title text,
    chunk_type text,
    score double precision
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
with candidates as (
    select
        e.source_entity_id as entity_id,
        e.source_chunk_id as chunk_id,
        e.weight::double precision as score
    from public.kg_edges e
    where e.source_chunk_id is not null
      and e.source_entity_id = any(entity_ids)

    union all

    select
        e.target_entity_id as entity_id,
        e.source_chunk_id as chunk_id,
        e.weight::double precision as score
    from public.kg_edges e
    where e.source_chunk_id is not null
      and e.target_entity_id = any(entity_ids)

    union all

    select
        m.entity_id,
        m.chunk_id,
        m.confidence::double precision as score
    from public.kg_entity_mentions m
    where m.entity_id = any(entity_ids)
),
ranked as (
    select
        ca.entity_id,
        ca.chunk_id,
        ca.score,
        row_number() over (
            partition by ca.entity_id
            order by ca.score desc, ca.chunk_id
        ) as rn
    from candidates ca
),
picked as (
    select
        r.chunk_id,
        max(r.score) as score
    from ranked r
    where r.rn <= least(greatest(per_entity, 1), 10)
    group by r.chunk_id
)
select
    c.id as chunk_id,
    c.doc_id,
    d.title as doc_title,
    c.content,
    c.page_number,
    c.section_title,
    c.chunk_type,
    p.score
from picked p
join public.chunks c on c.id = p.chunk_id
join public.documents d on d.id = c.doc_id
order by p.score desc, c.doc_id, c.chunk_index
limit 200;
$$;
