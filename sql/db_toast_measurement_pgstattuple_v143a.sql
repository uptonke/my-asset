-- DB 1.4.3a: operator-only pgstattuple installation.
-- This extension is already installed on the production project at the time of
-- authoring. No automatic migration on merge. Review before use elsewhere.
begin;
create extension if not exists pgstattuple with schema attribution_detail_private;
do $$
declare f record;
begin
 if not exists(select 1 from pg_extension e join pg_namespace n on n.oid=e.extnamespace
               where e.extname='pgstattuple' and n.nspname='attribution_detail_private') then
   raise exception 'Unexpected pgstattuple schema: review manually';
 end if;
 for f in select p.oid::regprocedure as signature from pg_proc p
 join pg_depend d on d.classid='pg_proc'::regclass and d.objid=p.oid and d.deptype='e'
 join pg_extension e on d.refclassid='pg_extension'::regclass and d.refobjid=e.oid
 where e.extname='pgstattuple'
 loop
   execute format('revoke execute on function %s from public,anon,authenticated,service_role',f.signature);
 end loop;
end $$;
commit;
