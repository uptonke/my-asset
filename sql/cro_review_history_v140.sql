-- AGENT 1.4.0 optional migration. Execute as postgres in Supabase SQL Editor.
-- Existing portfolio_db permissions/RLS continue to apply. No trade authorization.
begin;
create table if not exists public.cro_review_history_v140 (
  user_id uuid not null references auth.users(id) on delete cascade,
  client_generated_at timestamptz not null,
  recorded_at timestamptz not null default clock_timestamp(),
  snapshot jsonb not null check (jsonb_typeof(snapshot)='object' and snapshot->>'version'='1.4.0' and snapshot->>'verdict'='REVIEW' and snapshot->'not_an_execution_order'='true'::jsonb and octet_length(snapshot::text)<=65536),
  lines jsonb not null check (jsonb_typeof(lines)='array' and octet_length(lines::text)<=131072),
  primary key (user_id,client_generated_at)
);
alter table public.cro_review_history_v140 enable row level security;
revoke all on public.cro_review_history_v140 from public,anon,authenticated;
grant select on public.cro_review_history_v140 to authenticated;
grant insert(user_id,client_generated_at,snapshot,lines) on public.cro_review_history_v140 to authenticated;
drop policy if exists cro_history_read_own on public.cro_review_history_v140;
create policy cro_history_read_own on public.cro_review_history_v140 for select to authenticated using (auth.uid()=user_id);
drop policy if exists cro_history_append_own on public.cro_review_history_v140;
create policy cro_history_append_own on public.cro_review_history_v140 for insert to authenticated with check (auth.uid()=user_id);
create or replace function public.save_cro_review_v140(p_lines jsonb,p_stamp timestamptz,p_snapshot jsonb)
returns jsonb language plpgsql security invoker set search_path=''
as $fn$
declare v_uid uuid:=auth.uid(); v_row public.portfolio_db%rowtype; v_input public.portfolio_db%rowtype;
begin
  if v_uid is null then raise exception 'Authentication required' using errcode='42501'; end if;
  if p_stamp is null or not isfinite(p_stamp) or jsonb_typeof(p_lines) is distinct from 'array' or coalesce(p_lines->>0,'') not in ('[AGENT 1.4.0｜證據式解讀｜僅供審查]','[AGENT 1.4.4｜證據式解讀｜僅供審查]','[AGENT 1.4.7｜證據式解讀｜僅供審查]','[AGENT 1.5.3｜證據式解讀｜僅供審查]','[AGENT 1.5.6｜證據式解讀｜僅供審查]') or jsonb_typeof(p_snapshot) is distinct from 'object'
     or p_snapshot->>'version' is distinct from '1.4.0' or p_snapshot->>'verdict' is distinct from 'REVIEW' or p_snapshot->'not_an_execution_order' is distinct from 'true'::jsonb
     or jsonb_typeof(p_snapshot->'facts') is distinct from 'object' or jsonb_typeof(p_snapshot->'focus_ids') is distinct from 'array' then
    raise exception 'Invalid client review snapshot';
  end if;
  -- Populate according to the deployed table column types (jsonb or compatible arrays).
  v_input:=jsonb_populate_record(null::public.portfolio_db,jsonb_build_object('cro_insight',p_lines,'cro_last_update',p_stamp));
  update public.portfolio_db set cro_insight=v_input.cro_insight,cro_last_update=v_input.cro_last_update
    where id=1 returning * into strict v_row;
  insert into public.cro_review_history_v140(user_id,client_generated_at,snapshot,lines)
    values(v_uid,p_stamp,p_snapshot,p_lines);
  -- One transaction: duplicate timestamp or failed append rolls back latest-row update.
  return jsonb_build_object('cro_insight',to_jsonb(v_row.cro_insight),'cro_last_update',v_row.cro_last_update);
end;
$fn$;
revoke all on function public.save_cro_review_v140(jsonb,timestamptz,jsonb) from public,anon,authenticated;
grant execute on function public.save_cro_review_v140(jsonb,timestamptz,jsonb) to authenticated;
commit;
notify pgrst,'reload schema';
