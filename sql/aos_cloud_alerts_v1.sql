begin;
create function public.aos_task_alerts_v1(kind text, revision uuid default null, limits jsonb default null)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  uid uuid := auth.uid();
  policy aos_tasks.policy;
  next_rules jsonb;
begin
  select p.* into policy from aos_tasks.policy p join public.price_reader_owner_v105 o
    on o.id=1 and o.owner_uid=p.owner_uid
    where p.owner_uid=uid and p.kind=$1 and p.kind in ('HOLDINGS','DAILY')
    for update of p for share of o;
  if not found then raise insufficient_privilege; end if;
  if $2 is not null or $3 is not null then
    if $2 is distinct from policy.generation then raise serialization_failure; end if;
    if jsonb_typeof($3) is distinct from 'object' then raise invalid_parameter_value; end if;
    if exists(select from jsonb_each($3) where case
      when jsonb_typeof(value)<>'number' then true
      when key in ('max_single_pct','max_top_three_pct') then value::numeric not between 0 and 100
      when key='max_hhi' then value::numeric not between 0 and 1
      when key='max_loss_twd_1pct' then value::numeric not between 0 and 9007199254740991
      else true end) then raise invalid_parameter_value; end if;
    if exists(select from aos_tasks.history h where h.owner_uid=uid and h.kind=$1 and h.status in ('QUEUED','RUNNING'))
      then raise object_in_use; end if;
    next_rules := nullif((coalesce(policy.rules,'{}'::jsonb) - array['max_single_pct','max_top_three_pct','max_hhi','max_loss_twd_1pct']) || $3,'{}'::jsonb);
    update aos_tasks.policy p set rules=next_rules where p.owner_uid=uid and p.kind=$1 returning p.* into policy;
  end if;
  return jsonb_build_object('revision',policy.generation,'limits',coalesce(policy.rules-'bands_pct','{}'::jsonb),
    'bands',coalesce(policy.rules ? 'bands_pct',false));
end $$;
revoke all on function public.aos_task_alerts_v1(text,uuid,jsonb) from public,anon,authenticated,service_role;
grant execute on function public.aos_task_alerts_v1(text,uuid,jsonb) to authenticated;
commit;
