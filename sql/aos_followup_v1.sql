begin;
create table aos_tasks.followups (
  review_id uuid primary key references aos_tasks.reviews(review_id),
  child_id uuid not null unique references aos_tasks.jobs(request_id)
);
alter table aos_tasks.followups enable row level security;
revoke all on aos_tasks.followups from public,anon,authenticated,service_role;

create function public.aos_task_followup_v1(parent_id uuid,decision_id uuid default null,
  valid_until timestamptz default null) returns jsonb
language plpgsql security definer set search_path='' as $$
declare
  uid uuid := auth.uid();
  plan text;
  receipt jsonb;
  child uuid;
  child_state text;
  child_date date;
begin
  if $1 is null or ($2 is null) <> ($3 is null) then raise invalid_parameter_value; end if;
  select p.kind into plan from aos_tasks.jobs j join aos_tasks.policy p using(owner_uid,kind,generation)
    join public.price_reader_owner_v105 o on o.id=1 and o.owner_uid=p.owner_uid
    where j.request_id=$1 and j.owner_uid=uid for update of p for share of o;
  if not found then raise insufficient_privilege; end if;

  receipt := public.aos_task_review_v1($1);
  if receipt->>'state' not in ('APPROVED','RETURNED') or receipt->>'review_id' is null then
    raise insufficient_privilege;
  end if;
  select f.child_id into child from aos_tasks.followups f where f.review_id=(receipt->>'review_id')::uuid;
  if $2 is not null then
    if $2<>(receipt->>'review_id')::uuid or not isfinite($3) or $3<=clock_timestamp()
       or $3>statement_timestamp()+interval '60 seconds' then raise invalid_parameter_value; end if;
    if child is null then
      child := gen_random_uuid();
      perform public.aos_task_submit_v1(child,plan,$3);
      insert into aos_tasks.followups(review_id,child_id) values($2,child);
    end if;
  end if;
  if child is not null then
    select h.status,h.day into child_state,child_date from aos_tasks.history h
      where h.request_id=child and h.owner_uid=uid and h.kind=plan;
    if not found then raise insufficient_privilege; end if;
  end if;
  return jsonb_build_object('parent_id',$1,'decision_id',receipt->>'review_id','state',receipt->>'state',
    'kind',plan,'child_id',child,'child_status',child_state,'child_day',child_date);
end $$;
revoke all on function public.aos_task_followup_v1(uuid,uuid,timestamptz) from public,anon,authenticated,service_role;
grant execute on function public.aos_task_followup_v1(uuid,uuid,timestamptz) to authenticated;
commit;
