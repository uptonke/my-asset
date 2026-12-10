-- Append-only owner research approvals, separate from mutable portfolio settings.
begin;
create table if not exists public.agent_rebalance_policy_v1869 (
 id bigint generated always as identity primary key,
 owner_id uuid not null default auth.uid(),
 created_at timestamptz not null default clock_timestamp(),
 action text not null check(action in ('APPROVE','REVOKE')),
 policy jsonb not null check(jsonb_typeof(policy)='object' and octet_length(policy::text)<=16384),
 check(action<>'REVOKE' or policy='{}'::jsonb)
);
alter table public.agent_rebalance_policy_v1869 enable row level security;
revoke all on public.agent_rebalance_policy_v1869 from public,anon,authenticated,service_role;
grant select on public.agent_rebalance_policy_v1869 to authenticated,service_role;
grant insert(action,policy) on public.agent_rebalance_policy_v1869 to authenticated;
drop policy if exists policy_read_own on public.agent_rebalance_policy_v1869;
create policy policy_read_own on public.agent_rebalance_policy_v1869 for select to authenticated using(owner_id=(select auth.uid()));
drop policy if exists policy_append_own on public.agent_rebalance_policy_v1869;
create policy policy_append_own on public.agent_rebalance_policy_v1869 for insert to authenticated with check(owner_id=(select auth.uid()));
create index if not exists agent_rebalance_policy_owner_recent on public.agent_rebalance_policy_v1869(owner_id,id desc);
commit;
notify pgrst,'reload schema';
