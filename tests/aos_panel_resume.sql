\ir ../sql/aos_panel_resume_v1.sql
begin;
do $$
declare u uuid:=gen_random_uuid(); q text:=repeat('a',64); k uuid; s jsonb:='{"turns":[1]}';
begin
  if has_function_privilege('authenticated','public.aos_panel_resume_v1(uuid,text,jsonb,uuid)','execute')
    or has_function_privilege('anon','public.aos_panel_resume_v1(uuid,text,jsonb,uuid)','execute')
    or not has_function_privilege('service_role','public.aos_panel_resume_v1(uuid,text,jsonb,uuid)','execute')
    or has_table_privilege('service_role','aos_close.panel_resume','select') then raise exception 'resume acl'; end if;
  k:=(public.aos_panel_resume_v1(u,q,s,null)->>'id')::uuid;
  if public.aos_panel_resume_v1(gen_random_uuid(),q,null,k) is not null
    or public.aos_panel_resume_v1(u,repeat('b',64),null,k) is not null then raise exception 'binding'; end if;
  if public.aos_panel_resume_v1(u,q,null,k) is distinct from s then raise exception 'take'; end if;
  if public.aos_panel_resume_v1(u,q,null,k) is not null then raise exception 'replay'; end if;
  k:=(public.aos_panel_resume_v1(u,q,s,null)->>'id')::uuid;
  update aos_close.panel_resume set expires_at=now()-interval '1 minute';
  if public.aos_panel_resume_v1(u,q,null,k) is not null then raise exception 'expired'; end if;
end $$;
rollback;
