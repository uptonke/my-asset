\set ON_ERROR_STOP on
\ir ../sql/aos_cloud_review_v1.sql
begin;
set local test.uid='00000000-0000-4000-8000-000000000001';
do $$
declare
  r text;
begin
  if current_database()<>'close_disposable' then raise exception 'disposable only'; end if;
  foreach r in array array['anon','authenticated','service_role'] loop
    if has_function_privilege(r,'public.aos_task_review_v1(uuid,uuid,text,text,text,timestamptz)','execute')<>(r='authenticated')
      or has_table_privilege(r,'aos_tasks.reviews','select,insert,update,delete') then raise exception 'review ACL'; end if;
  end loop;
end $$;

insert into aos_tasks.jobs(request_id,owner_uid,generation,kind,queued_at,started_at,finished_at,status,report)
select k::uuid,p.owner_uid,p.generation,p.kind,now(),now(),now(),s,body
from aos_tasks.policy p join (values
  ('10000000-1111-4111-8111-000000000001','HOLDINGS','DELIVERED',E'合成報告\n'),
  ('10000000-1111-4111-8111-000000000002','DAILY','PARTIAL','partial'),
  ('10000000-1111-4111-8111-000000000003','TW_CLOSE','BLOCKED',null),
  ('10000000-1111-4111-8111-000000000004','TW_CLOSE','DELIVERED','close')
) as f(k,kind,s,body) using(kind) where p.owner_uid=auth.uid();

set local role authenticated;
do $$
declare
  a uuid := '10000000-1111-4111-8111-000000000001';
  b uuid := '10000000-1111-4111-8111-000000000002';
  c uuid := '10000000-1111-4111-8111-000000000003';
  rid uuid := gen_random_uuid();
  v text := encode(sha256(convert_to(E'合成報告\n','UTF8')),'hex');
  vb text := encode(sha256(convert_to('partial','UTF8')),'hex');
  ttl timestamptz := now()+interval '45 seconds';
  result jsonb;
  bad record;
begin
  if public.aos_task_review_v1(a)->>'state' is distinct from 'AWAITING_REVIEW'
     or public.aos_task_review_v1(a)->>'report_sha256' is distinct from v
     or public.aos_task_review_v1(c)->>'state' is distinct from 'UNAVAILABLE' then raise exception 'eligibility'; end if;
  begin
    perform set_config('test.uid','00000000-0000-4000-8000-000000000002',true);
    perform public.aos_task_review_v1(a);
    raise exception 'cross-owner read';
  exception when insufficient_privilege then null; end;
  begin
    perform set_config('test.uid','00000000-0000-4000-8000-000000000002',true);
    perform public.aos_task_review_v1(a,rid,v,'APPROVE',null,ttl);
    raise exception 'cross-owner write';
  exception when insufficient_privilege then null; end;
  for bad in select * from (values
    ('APPROVE','CHECK_METHOD'),('RETURN',null),('RETURN','private'),('TRADE',null),(null,null)
  ) f(decision,reason) loop
    begin
      perform public.aos_task_review_v1(a,rid,v,bad.decision,bad.reason,ttl);
      raise exception 'invalid input';
    exception when invalid_parameter_value then null; end;
  end loop;
  begin
    perform public.aos_task_review_v1(a,rid,v,'APPROVE',null,now()+interval '90 seconds');
    raise exception 'long ttl';
  exception when invalid_parameter_value then null; end;
  if public.aos_task_review_v1(a,rid,v,'APPROVE',null,now())->>'state' is distinct from 'EXPIRED'
    or public.aos_task_review_v1(a,rid,vb,'APPROVE',null,ttl)->>'state' is distinct from 'STALE'
    or public.aos_task_review_v1(c,rid,v,'APPROVE',null,ttl)->>'state' is distinct from 'UNAVAILABLE'
    then raise exception 'rejection'; end if;
  result := public.aos_task_review_v1(a,rid,v,'APPROVE',null,ttl);
  if result->>'state' is distinct from 'APPROVED' or result->>'review_id' is distinct from rid::text
    or result->>'scope' is distinct from 'RESEARCH_ONLY' or result->>'reviewed_at' is null
    or result - array['schema_version','task_id','scope','state','report_sha256','review_id','reason','reviewed_at','expires_at'] <> '{}'::jsonb
    or public.aos_task_review_v1(a) is distinct from result
    or public.aos_task_review_v1(a,rid,v,'APPROVE',null,ttl) is distinct from result then raise exception 'receipt'; end if;
  if public.aos_task_review_v1(a,rid,v,'RETURN','CHECK_SOURCE',ttl)->>'state' is distinct from 'CONFLICT'
    or public.aos_task_review_v1(a,gen_random_uuid(),v,'APPROVE',null,ttl)->>'state' is distinct from 'CONFLICT'
    or public.aos_task_review_v1(b,rid,vb,'APPROVE',null,ttl)->>'state' is distinct from 'CONFLICT'
    then raise exception 'conflict'; end if;
  result := public.aos_task_review_v1(b,gen_random_uuid(),vb,'RETURN','CHECK_METHOD',ttl);
  if result->>'state' is distinct from 'RETURNED' or result->>'reason' is distinct from 'CHECK_METHOD'
    or public.aos_task_read_v1(b)->>'report' is distinct from 'partial'
    or public.aos_task_read_v1(b)->>'status' is distinct from 'PARTIAL' then raise exception 'return'; end if;
end $$;
reset role;
update aos_tasks.policy set rules=rules where kind='TW_CLOSE';
set local role authenticated;
do $$
declare
  k uuid := '10000000-1111-4111-8111-000000000004';
begin
  if public.aos_task_review_v1(k,gen_random_uuid(),encode(sha256(convert_to('close','UTF8')),'hex'),
    'RETURN','CHECK_SOURCE',now()+interval '30 seconds')->>'state' is distinct from 'UNAVAILABLE'
    then raise exception 'revoked'; end if;
end $$;
reset role;
do $$
begin
  if (select count(*) from aos_tasks.reviews)<>2 then raise exception 'unexpected writes'; end if;
end $$;
rollback;
