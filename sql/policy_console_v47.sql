-- Run in Supabase SQL Editor as postgres after v2.7 and the corrected v4.4 RPCs.
-- No accounts are authorized and no policy is approved by installation.
begin;
do $check$
begin
  if current_user <> 'postgres' then
    raise exception 'Install this migration as postgres in SQL Editor';
  end if;
  if to_regprocedure('public.append_benchmark_policy_v42(bigint,jsonb,jsonb,date,boolean)') is null
     or to_regprocedure('public.append_allocation_policy_v44(bigint,jsonb,jsonb,jsonb,jsonb,date,boolean)') is null
     or to_regprocedure('public.invalidate_performance_attribution()') is null then
    raise exception 'Install the v2.7 and corrected v4.4 migrations first';
  end if;
  if not exists (select 1 from pg_catalog.pg_trigger
    where tgrelid='public.portfolio_db'::regclass
      and tgname='invalidate_performance_attribution' and tgenabled in ('O','A')) then
    raise exception 'Existing report invalidation trigger is required';
  end if;
end;
$check$;

create schema if not exists policy_admin_private;
revoke all on schema policy_admin_private from public,anon,authenticated;
create table if not exists policy_admin_private.approvers (
  user_id uuid primary key references auth.users(id) on delete cascade,
  granted_at timestamptz not null default clock_timestamp()
);
alter table policy_admin_private.approvers enable row level security;
revoke all on table policy_admin_private.approvers from public,anon,authenticated;

-- Protect the policy from direct PostgREST table mutation, including upsert/delete.
-- Ordinary ledger and history updates remain subject to the existing RLS.
create or replace function policy_admin_private.guard_policy_write()
returns trigger language plpgsql security invoker set search_path=''
as $guard$
begin
  if current_user in ('anon','authenticated') then
    if tg_op='DELETE' then
      if old.id=1 or old.attribution_benchmark_policy is not null then
        raise exception 'Protected policy row cannot be deleted by the client' using errcode='42501';
      end if;
    elsif tg_op='INSERT' then
      if new.attribution_benchmark_policy is not null then
        raise exception 'Use the authorized policy approval RPC' using errcode='42501';
      end if;
    elsif new.attribution_benchmark_policy is distinct from old.attribution_benchmark_policy
      or (new.id is distinct from old.id and (old.id=1 or new.id=1)) then
      raise exception 'Use the authorized policy approval RPC' using errcode='42501';
    end if;
  end if;
  if tg_op='DELETE' then return old; end if;
  return new;
end;
$guard$;
revoke all on function policy_admin_private.guard_policy_write() from public,anon,authenticated;
drop trigger if exists guard_policy_write_v47 on public.portfolio_db;
create trigger guard_policy_write_v47 before insert or update or delete on public.portfolio_db
for each row execute function policy_admin_private.guard_policy_write();
revoke truncate on public.portfolio_db from public,anon,authenticated;

-- Explicit allowlist, not a general authenticated-role grant to approve.
create or replace function public.get_policy_console_v47()
returns jsonb language plpgsql security definer set search_path=''
as $read$
declare v_policy jsonb; v_report jsonb;
begin
  if auth.uid() is null or not exists (
    select 1 from policy_admin_private.approvers where user_id=auth.uid()
  ) then
    raise exception 'Policy approver authorization required' using errcode='42501';
  end if;
  select attribution_benchmark_policy, performance_attribution
    into strict v_policy,v_report from public.portfolio_db where id=1;
  return jsonb_build_object(
    'policy',v_policy,
    'server_today',(clock_timestamp() at time zone 'Asia/Taipei')::date,
    'report_engine',v_report->>'engine_version',
    'report_as_of',v_report->>'nav_as_of',
    'report_generated_at',v_report->>'generated_at');
end;
$read$;
alter function public.get_policy_console_v47() owner to postgres;
revoke all on function public.get_policy_console_v47() from public,anon,authenticated;
grant execute on function public.get_policy_console_v47() to authenticated;

create or replace function public.approve_policy_v47(
  p_kind text, p_expected_policy jsonb, p_weights jsonb, p_bands jsonb,
  p_limits jsonb, p_effective_date date, p_confirm boolean
) returns boolean language plpgsql security definer set search_path=''
as $approve$
begin
  if auth.uid() is null or not exists (
    select 1 from policy_admin_private.approvers where user_id=auth.uid()
  ) then
    raise exception 'Policy approver authorization required' using errcode='42501';
  end if;
  if p_confirm is distinct from true then
    raise exception 'Explicit confirmation required';
  end if;
  if p_kind='benchmark' then
    if p_bands is distinct from '{}'::jsonb or p_limits is distinct from '{}'::jsonb then
      raise exception 'Benchmark approval does not accept allocation limits';
    end if;
    return public.append_benchmark_policy_v42(1,p_expected_policy,p_weights,p_effective_date,true);
  elsif p_kind='allocation' then
    return public.append_allocation_policy_v44(1,p_expected_policy,p_weights,p_bands,p_limits,p_effective_date,true);
  else
    raise exception 'Unknown policy kind';
  end if;
end;
$approve$;
alter function public.approve_policy_v47(text,jsonb,jsonb,jsonb,jsonb,date,boolean) owner to postgres;
revoke all on function public.approve_policy_v47(text,jsonb,jsonb,jsonb,jsonb,date,boolean) from public,anon,authenticated;
grant execute on function public.approve_policy_v47(text,jsonb,jsonb,jsonb,jsonb,date,boolean) to authenticated;

-- Keep the underlying append functions service-only; the wrapper owns authorization.
revoke all on function public.append_benchmark_policy_v42(bigint,jsonb,jsonb,date,boolean) from public,anon,authenticated;
revoke all on function public.append_allocation_policy_v44(bigint,jsonb,jsonb,jsonb,jsonb,date,boolean) from public,anon,authenticated;
commit;
notify pgrst,'reload schema';
