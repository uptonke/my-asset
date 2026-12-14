-- Read-only deployment metadata check. Run immediately after install, before
-- inserting an approval. Returns only booleans/aggregate row count.
-- Missing objects intentionally fail. No private payloads or secrets returned.
select jsonb_build_object(
  'server_major', current_setting('server_version_num')::int / 10000,
  'empty_slot', (select count(*)=0 from public.aos_gemini_probe_v110b),
  'rls_enabled', (select relrowsecurity from pg_class where oid='public.aos_gemini_probe_v110b'::regclass),
  'unprivileged_table_denied', not exists(
    select 1 from (values ('anon'),('authenticated')) as r(role_name)
    where has_table_privilege(r.role_name,'public.aos_gemini_probe_v110b','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
       or has_any_column_privilege(r.role_name,'public.aos_gemini_probe_v110b','SELECT,INSERT,UPDATE,REFERENCES')
  ),
  'service_table_limited',
    has_table_privilege('service_role','public.aos_gemini_probe_v110b','SELECT')
    and not has_table_privilege('service_role','public.aos_gemini_probe_v110b','INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
    and not has_any_column_privilege('service_role','public.aos_gemini_probe_v110b','INSERT,REFERENCES')
    and (select array_agg(attname::text order by attname::text)
         from pg_attribute
         where attrelid='public.aos_gemini_probe_v110b'::regclass
           and attnum>0 and not attisdropped
           and has_column_privilege('service_role',attrelid,attnum,'UPDATE'))
       = array['claimed_at','receipt','recorded_at','state']::text[],
  'rpc_access_limited', not exists(
    select 1 from (values
      ('public.aos_gemini_claim_v110b(uuid,uuid,text,text)'),
      ('public.aos_gemini_finish_v110b(uuid,uuid,jsonb)')
    ) as f(signature)
    where has_function_privilege('anon',f.signature,'EXECUTE')
       or has_function_privilege('authenticated',f.signature,'EXECUTE')
       or not has_function_privilege('service_role',f.signature,'EXECUTE')
  ),
  'invoker_and_search_path', (select count(*)=3 and bool_and(not prosecdef and coalesce(proconfig @> array['search_path=""'],false))
    from pg_proc where oid in (
      'public.aos_gemini_claim_v110b(uuid,uuid,text,text)'::regprocedure,
      'public.aos_gemini_finish_v110b(uuid,uuid,jsonb)'::regprocedure,
      'public.aos_gemini_transition_guard_v110b1()'::regprocedure
    )),
  'guard_enabled', exists(select 1 from pg_trigger
    where tgrelid='public.aos_gemini_probe_v110b'::regclass
      and tgname='aos_gemini_transition_guard_v110b1'
      and tgfoid='public.aos_gemini_transition_guard_v110b1()'::regprocedure
      and not tgisinternal and tgenabled='O'),
  'guard_not_callable', not exists(
    select 1 from (values ('anon'),('authenticated'),('service_role')) as r(role_name)
    where has_function_privilege(r.role_name,'public.aos_gemini_transition_guard_v110b1()','EXECUTE')
  )
) as deployment_metadata;
