-- AGENT 1.6.4 optional migration; requires cro_decision_log_v160.sql.
-- Human-reported ledger associations only; not broker evidence, no trade actions.
begin;
create table if not exists public.cro_ledger_link_v164 (
 user_id uuid not null,
 review_client_generated_at timestamptz not null,
 decision_recorded_at timestamptz not null,
 linked_at timestamptz not null default clock_timestamp(),
 ledger_snapshot jsonb not null check (jsonb_typeof(ledger_snapshot)='object' and octet_length(ledger_snapshot::text)<=8192),
 primary key(user_id,review_client_generated_at,decision_recorded_at,linked_at),
 foreign key(user_id,review_client_generated_at,decision_recorded_at)
 references public.cro_decision_log_v160(user_id,review_client_generated_at,recorded_at) on delete cascade
);
create unique index if not exists cro_ledger_link_v164_unique_snapshot on public.cro_ledger_link_v164
(user_id,review_client_generated_at,decision_recorded_at,md5(ledger_snapshot::text));
alter table public.cro_ledger_link_v164 enable row level security;
revoke all on public.cro_ledger_link_v164 from public,anon,authenticated;
grant select on public.cro_ledger_link_v164 to authenticated;
grant insert(user_id,review_client_generated_at,decision_recorded_at,ledger_snapshot) on public.cro_ledger_link_v164 to authenticated;

create or replace function public.cro_ledger_candidate_v164(p jsonb, decision_stamp timestamptz)
returns boolean language plpgsql security invoker set search_path='' as $fn$
declare d date; local_day date; anchor date; days_to_sat integer; kind text; flow numeric;
begin
 if p is null or jsonb_typeof(p)<>'object' or decision_stamp is null or not isfinite(decision_stamp)
 or coalesce(p->>'date','') !~ '^\d{4}-\d{2}-\d{2}$'
 or jsonb_typeof(p->'shares') is distinct from 'number' or jsonb_typeof(p->'price') is distinct from 'number'
 or jsonb_typeof(p->'totalCashFlow') is distinct from 'number' or coalesce(btrim(p->>'ticker'),'')='' then return false; end if;
 d:=(p->>'date')::date;
 if to_char(d,'YYYY-MM-DD')<>p->>'date' then return false; end if;
 local_day:=(decision_stamp at time zone 'Asia/Taipei')::date;
 days_to_sat:=(6-extract(dow from local_day)::integer+7)%7;
 anchor:=local_day+case when days_to_sat=0 then 7 else days_to_sat end;
 kind:=lower(p->>'type'); flow:=(p->>'totalCashFlow')::numeric;
 return d>local_day and d<=anchor+91 and d<=(clock_timestamp() at time zone 'Asia/Taipei')::date
 and (p->>'shares')::numeric>0 and (p->>'price')::numeric>0
 and ((kind='buy' and flow<0) or (kind='sell' and flow>0));
 exception when invalid_datetime_format or datetime_field_overflow or numeric_value_out_of_range or invalid_text_representation then return false;
end;
$fn$;
revoke all on function public.cro_ledger_candidate_v164(jsonb,timestamptz) from public,anon,authenticated;
grant execute on function public.cro_ledger_candidate_v164(jsonb,timestamptz) to authenticated;
drop policy if exists cro_ledger_link_read_own on public.cro_ledger_link_v164;
create policy cro_ledger_link_read_own on public.cro_ledger_link_v164 for select to authenticated using(auth.uid()=user_id);
drop policy if exists cro_ledger_link_append_own on public.cro_ledger_link_v164;
create policy cro_ledger_link_append_own on public.cro_ledger_link_v164 for insert to authenticated with check (
 auth.uid()=user_id and exists (
  select 1 from public.cro_decision_log_v160 d
  where d.user_id=auth.uid() and d.review_client_generated_at=cro_ledger_link_v164.review_client_generated_at
   and d.recorded_at=cro_ledger_link_v164.decision_recorded_at and d.decision='EXECUTION_REPORTED'
   and d.recorded_at<=cro_ledger_link_v164.linked_at
 )
 and public.cro_ledger_candidate_v164(ledger_snapshot,decision_recorded_at)
 and 1=(select count(*) from public.portfolio_db p
 cross join lateral jsonb_array_elements(case when jsonb_typeof(to_jsonb(p.ledger_data))='array' then to_jsonb(p.ledger_data) else '[]'::jsonb end) as e(value)
 where p.id=1 and e.value=cro_ledger_link_v164.ledger_snapshot)
);
commit;
notify pgrst,'reload schema';
