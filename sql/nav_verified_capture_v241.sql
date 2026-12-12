-- Additive rollout after automated_nav_capture.sql. Current Taipei day only.
-- Original same-day legacy record is archived verbatim within the immutable v2 row.
begin;
create or replace function public.publish_verified_nav_v241(
  p_row_id bigint,p_ledger jsonb,p_history jsonb,p_record jsonb
) returns boolean language plpgsql security invoker set search_path = ''
as $$
declare
  today text := (timezone('Asia/Taipei',now())::date)::text;
  n integer; old_record jsonb; next_history jsonb; changed integer;
begin
  if p_row_id is distinct from 1 or jsonb_typeof(p_record) is distinct from 'object'
    or p_record->>'date' is distinct from today
    or p_record->'valuation'->>'version' is distinct from 'v2'
    or p_record->'valuation'->>'capture_mode' is distinct from 'automated_completed_daily_marks'
    or p_record->'valuation'->>'date' is distinct from today
    or p_record->'valuation'->'quote_dates_verified' is distinct from 'true'::jsonb
    or jsonb_typeof(p_ledger) is distinct from 'array'
    or jsonb_typeof(p_history) is distinct from 'array' then return false;end if;
  select count(*) into n from jsonb_array_elements(p_history) h where h->>'date'=today;
  if n>1 then return false;end if;
  if n=1 then
    select h into old_record from jsonb_array_elements(p_history) h where h->>'date'=today;
    if coalesce(old_record->'valuation'->>'version','') not in ('','v1')
      or old_record->'valuation'->>'capture_mode'='automated_completed_daily_marks'
      or old_record ? 'superseded_legacy_snapshot'
      or p_record->'superseded_legacy_snapshot' is distinct from old_record then return false;end if;
    select jsonb_agg(case when h->>'date'=today then p_record else h end order by ord)
      into next_history from jsonb_array_elements(p_history) with ordinality as t(h,ord);
  else
    if p_record ? 'superseded_legacy_snapshot' then return false;end if;
    next_history=p_history||jsonb_build_array(p_record);
  end if;
  update public.portfolio_db set history_data=next_history
    where id=p_row_id and ledger_data::jsonb is not distinct from p_ledger
      and history_data::jsonb is not distinct from p_history;
  get diagnostics changed=row_count;
  return changed=1;
end;
$$;
revoke all on function public.publish_verified_nav_v241(bigint,jsonb,jsonb,jsonb) from public,anon,authenticated;
grant execute on function public.publish_verified_nav_v241(bigint,jsonb,jsonb,jsonb) to service_role;
-- Existing protect_automated_nav remains in effect. No newly written v1, including backdated v1. Existing historical rows remain readable.
create or replace function public.guard_current_nav_v241()
returns trigger language plpgsql security invoker set search_path=''
as $$
begin
 if current_user not in ('service_role','postgres','supabase_admin') and exists(
  select 1 from jsonb_array_elements(coalesce(new.history_data::jsonb,'[]'::jsonb)) n
  where (n->>'date'>=(timezone('Asia/Taipei',now())::date)::text or n->'valuation'->>'version'='v1')
    and not exists(select 1 from jsonb_array_elements(coalesce(old.history_data::jsonb,'[]'::jsonb)) o where o=n)
 ) then raise exception 'Current NAV requires server verified capture';end if;
 return new;
end;
$$;
drop trigger if exists guard_current_nav_v241 on public.portfolio_db;
create trigger guard_current_nav_v241 before update on public.portfolio_db for each row execute function public.guard_current_nav_v241();
commit;
notify pgrst,'reload schema';
