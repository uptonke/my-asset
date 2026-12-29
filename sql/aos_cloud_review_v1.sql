begin;
create table aos_tasks.reviews (
  task_id uuid primary key references aos_tasks.jobs(request_id),
  review_id uuid not null unique,
  owner_uid uuid not null,
  report_sha256 text not null check (report_sha256 ~ '^[0-9a-f]{64}$'),
  decision text not null,
  reason text,
  reviewed_at timestamptz not null,
  expires_at timestamptz not null check (isfinite(expires_at) and reviewed_at<expires_at),
  check ((decision='APPROVE' and reason is null) or
    (decision='RETURN' and reason is not null and reason in ('CHECK_SOURCE','CHECK_METHOD')))
);
alter table aos_tasks.reviews enable row level security;
revoke all on aos_tasks.reviews from public,anon,authenticated,service_role;

create function public.aos_task_review_v1(task_id uuid,review_id uuid default null,
  report_sha256 text default null,decision text default null,reason text default null,
  expires_at timestamptz default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  uid uuid := auth.uid();
  reading boolean := $2 is null and $3 is null and $4 is null and $5 is null and $6 is null;
  envelope jsonb := jsonb_build_object('schema_version','AOS_RESEARCH_REVIEW_V1',
    'task_id',$1,'scope','RESEARCH_ONLY');
  job aos_tasks.jobs;
  receipt aos_tasks.reviews;
  version_hash text;
  stamp timestamptz;
  permitted boolean;
begin
  perform 1 from public.price_reader_owner_v105 o where o.id=1 and o.owner_uid=uid for share;
  if not found then raise insufficient_privilege; end if;
  if $1 is null or (not reading and (
    $2 is null or $2=$1 or $2::text !~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab]'
    or $3 is null or $3 !~ '^[0-9a-f]{64}$'
    or $4 is null or $4 not in ('APPROVE','RETURN')
    or ($4='APPROVE' and $5 is not null)
    or ($4='RETURN' and ($5 is null or $5 not in ('CHECK_SOURCE','CHECK_METHOD')))
    or $6 is null or not isfinite($6) or $6>statement_timestamp()+interval '60 seconds'
  )) then raise invalid_parameter_value; end if;

  permitted := aos_tasks.lock_policy($1);
  select j.* into job from aos_tasks.jobs j where j.request_id=$1 and j.owner_uid=uid for update;
  if not found or job.status not in ('DELIVERED','PARTIAL') or job.report is null then
    return envelope || '{"state":"UNAVAILABLE"}'::jsonb;
  end if;
  version_hash := encode(sha256(convert_to(job.report,'UTF8')),'hex');
  select r.* into receipt from aos_tasks.reviews r where r.task_id=$1 and r.owner_uid=uid;
  if found then
    if receipt.report_sha256<>version_hash then return envelope || '{"state":"STALE"}'::jsonb; end if;
    if not reading and (receipt.review_id,receipt.report_sha256,receipt.decision,receipt.reason,receipt.expires_at)
        is distinct from ($2,$3,$4,$5,$6) then
      return envelope || '{"state":"CONFLICT"}'::jsonb;
    end if;
  else
    if not permitted then return envelope || '{"state":"UNAVAILABLE"}'::jsonb; end if;
    if reading then
      return envelope || jsonb_build_object('state','AWAITING_REVIEW','report_sha256',version_hash);
    end if;
    stamp := clock_timestamp();
    if $6<=stamp then return envelope || jsonb_build_object('state','EXPIRED','review_id',$2); end if;
    if $3<>version_hash then return envelope || '{"state":"STALE"}'::jsonb; end if;
    insert into aos_tasks.reviews(task_id,review_id,owner_uid,report_sha256,decision,reason,reviewed_at,expires_at)
      values($1,$2,uid,$3,$4,$5,stamp,$6) on conflict do nothing returning * into receipt;
    if not found then return envelope || '{"state":"CONFLICT"}'::jsonb; end if;
  end if;
  return envelope || jsonb_build_object(
    'state',case receipt.decision when 'APPROVE' then 'APPROVED' else 'RETURNED' end,
    'report_sha256',receipt.report_sha256,'review_id',receipt.review_id,'reason',receipt.reason,
    'reviewed_at',receipt.reviewed_at,'expires_at',receipt.expires_at);
end $$;
revoke all on function public.aos_task_review_v1(uuid,uuid,text,text,text,timestamptz)
  from public,anon,authenticated,service_role;
grant execute on function public.aos_task_review_v1(uuid,uuid,text,text,text,timestamptz) to authenticated;
commit;
