-- DB 1.4.2: private reviewed-release preflight and atomic reference recheck.
-- No deletion at install. Only the explicitly invoked wrapper can release one report.
begin;
create or replace function attribution_detail_private.db_report_refs_v142(p_report_id uuid,p_detail_sha text)
returns jsonb language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
declare t record; hits bigint; scanned integer:=0; matched integer:=0; total bigint:=0;
begin
 if p_report_id is null or (p_detail_sha ~ '^[a-f0-9]{64}$') is not true then
   raise exception 'Invalid reference scan target';
 end if;
 for t in select n.nspname as sch,c.relname as tab from pg_class c
 join pg_namespace n on n.oid=c.relnamespace
 where c.relkind in ('r','p') and (
 (n.nspname='public' and (c.relname='portfolio_db' or c.relname ~ '^(agent_|cro_|mc_|econometrics_|nav_)'))
 or (n.nspname='attribution_detail_private' and c.relname='econometrics_latest'))
 order by n.nspname,c.relname
 loop
   -- Direct UUID/hash mentions only; not proof against indirect dependencies.
   execute format('select count(*) from %I.%I t where strpos(lower(to_jsonb(t)::text),$1)>0 or strpos(lower(to_jsonb(t)::text),$2)>0',t.sch,t.tab)
   into hits using p_report_id::text,lower(p_detail_sha);
   scanned:=scanned+1;
   if hits>0 then matched:=matched+1; total:=total+hits; end if;
 end loop;
 return jsonb_build_object('tables_scanned',scanned,'matched_tables',matched,'matched_rows',total);
end; $$;

create or replace function public.db_reviewed_release_target_v142(p_row_id bigint)
returns jsonb language plpgsql stable security invoker set search_path='' set statement_timeout='60s' as $$
declare c record; n integer;
begin
 select count(*) into n from attribution_detail_private.archive_receipts_v140 r
 join attribution_detail_private.econometrics_seals_v135 s using(row_id,report_id)
 join public.portfolio_db p on p.id=r.row_id
 where r.row_id=p_row_id and r.deleted_at is null
 and p.performance_attribution->'financial_econometrics'->>'report_id' is not null
 and r.report_id::text is distinct from p.performance_attribution->'financial_econometrics'->>'report_id'
 and s.sealed_at<now()-interval '24 hours'
 and not exists(select 1 from attribution_detail_private.econometrics_chunks ch
 where ch.row_id=r.row_id and ch.report_id=r.report_id and ch.created_at>=now()-interval '24 hours');
 if n<>1 then return jsonb_build_object('status','REQUIRES_EXACTLY_ONE_CANDIDATE','count',n); end if;
 select r.report_id,r.detail_sha256,r.part_count,r.detail_bytes into c
 from attribution_detail_private.archive_receipts_v140 r
 join attribution_detail_private.econometrics_seals_v135 s using(row_id,report_id)
 join public.portfolio_db p on p.id=r.row_id
 where r.row_id=p_row_id and r.deleted_at is null
 and p.performance_attribution->'financial_econometrics'->>'report_id' is not null
 and r.report_id::text is distinct from p.performance_attribution->'financial_econometrics'->>'report_id'
 and s.sealed_at<now()-interval '24 hours'
 and not exists(select 1 from attribution_detail_private.econometrics_chunks ch
 where ch.row_id=r.row_id and ch.report_id=r.report_id and ch.created_at>=now()-interval '24 hours');
 return jsonb_build_object('status','ONE_CANDIDATE','report_id',c.report_id,
 'detail_sha256',c.detail_sha256,'part_count',c.part_count,'detail_bytes',c.detail_bytes);
end; $$;

create or replace function public.db_reviewed_release_scan_v142(p_row_id bigint,p_report_id uuid,p_detail_sha text)
returns jsonb language plpgsql security invoker set search_path='' set statement_timeout='60s' as $$
begin
 if not exists(select 1 from attribution_detail_private.archive_receipts_v140 r
 where r.row_id=p_row_id and r.report_id=p_report_id and r.detail_sha256=p_detail_sha and r.deleted_at is null) then
  raise exception 'No matching receipt'; end if;
 return attribution_detail_private.db_report_refs_v142(p_report_id,p_detail_sha);
end; $$;

create or replace function public.db_release_one_reviewed_v142(p_row_id bigint,p_report_id uuid,p_manifest_sha text,p_detail_sha text,p_reviewed boolean default false)
returns integer language plpgsql security invoker set search_path='' set statement_timeout='60s' set lock_timeout='2s' as $$
declare t record; target jsonb; refs jsonb;
begin
 if p_reviewed is distinct from true then return 0; end if;
 -- Same parent lock as stage/finalize; short SHARE locks block changes to
 -- scanned dependency tables until release commits. Lock contention fails closed.
 perform 1 from public.portfolio_db where id=p_row_id for update;
 if not found then return 0; end if;
 for t in select n.nspname as sch,c.relname as tab from pg_class c
 join pg_namespace n on n.oid=c.relnamespace
 where c.relkind in ('r','p') and (
 (n.nspname='public' and (c.relname='portfolio_db' or c.relname ~ '^(agent_|cro_|mc_|econometrics_|nav_)'))
 or (n.nspname='attribution_detail_private' and c.relname='econometrics_latest'))
 order by n.nspname,c.relname
 loop
   execute format('lock table %I.%I in share mode',t.sch,t.tab);
 end loop;
 target:=public.db_reviewed_release_target_v142(p_row_id);
 if target->>'status' is distinct from 'ONE_CANDIDATE'
 or target->>'report_id' is distinct from p_report_id::text
 or target->>'detail_sha256' is distinct from p_detail_sha then return 0; end if;
 refs:=attribution_detail_private.db_report_refs_v142(p_report_id,p_detail_sha);
 if (refs->>'matched_rows')::bigint is distinct from 0::bigint then return 0; end if;
 return public.db_release_archive_v140(p_row_id,p_report_id,p_manifest_sha,true);
end; $$;

revoke all on function attribution_detail_private.db_report_refs_v142(uuid,text) from public,anon,authenticated;
revoke all on function public.db_reviewed_release_target_v142(bigint) from public,anon,authenticated;
revoke all on function public.db_reviewed_release_scan_v142(bigint,uuid,text) from public,anon,authenticated;
revoke all on function public.db_release_one_reviewed_v142(bigint,uuid,text,text,boolean) from public,anon,authenticated;
grant execute on function attribution_detail_private.db_report_refs_v142(uuid,text) to service_role;
grant execute on function public.db_reviewed_release_target_v142(bigint) to service_role;
grant execute on function public.db_reviewed_release_scan_v142(bigint,uuid,text) to service_role;
grant execute on function public.db_release_one_reviewed_v142(bigint,uuid,text,text,boolean) to service_role;
commit;
notify pgrst,'reload schema';
