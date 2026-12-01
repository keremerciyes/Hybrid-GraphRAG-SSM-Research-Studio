-- 000600: Row-level security policies, role grants, and role statement timeouts

alter table public.embedding_spaces enable row level security;
alter table public.documents enable row level security;
alter table public.ingestion_runs enable row level security;
alter table public.chunks enable row level security;
alter table public.telemetry_events enable row level security;
alter table public.kg_entities enable row level security;
alter table public.kg_edges enable row level security;
alter table public.kg_entity_mentions enable row level security;

do $$
declare
    tbl text;
    all_tables text[] := array[
        'embedding_spaces',
        'documents',
        'ingestion_runs',
        'chunks',
        'telemetry_events',
        'kg_entities',
        'kg_edges',
        'kg_entity_mentions'
    ];
    read_tables text[] := array[
        'embedding_spaces',
        'documents',
        'chunks',
        'kg_entities',
        'kg_edges',
        'kg_entity_mentions'
    ];
begin
    if exists (select 1 from pg_roles where rolname = 'service_role') then
        grant usage on schema public, extensions to service_role;
        grant all privileges on all tables in schema public to service_role;
        grant all privileges on all sequences in schema public to service_role;
        grant execute on all functions in schema public to service_role;

        foreach tbl in array all_tables loop
            execute format('drop policy if exists service_role_all_%I on public.%I', tbl, tbl);
            execute format(
                'create policy service_role_all_%I on public.%I for all to service_role using (true) with check (true)',
                tbl,
                tbl
            );
        end loop;
    end if;

    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        grant usage on schema public, extensions to authenticated;
        grant select on all tables in schema public to authenticated;
        grant execute on all functions in schema public to authenticated;

        foreach tbl in array read_tables loop
            execute format('drop policy if exists authenticated_read_%I on public.%I', tbl, tbl);
            execute format(
                'create policy authenticated_read_%I on public.%I for select to authenticated using (true)',
                tbl,
                tbl
            );
        end loop;

        execute 'alter role authenticated set statement_timeout = ''15s''';
    end if;

    if exists (select 1 from pg_roles where rolname = 'anon') then
        execute 'alter role anon set statement_timeout = ''5s''';
    end if;
end
$$;
