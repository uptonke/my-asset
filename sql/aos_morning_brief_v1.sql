begin;
create table public.aos_morning_brief_v1 (
  brief_date date primary key,
  completed_at timestamptz not null,
  item_count integer not null check (item_count >= 0),
  headline text,
  limited boolean not null,
  body text not null check (length(btrim(body)) between 1 and 100000),
  check (brief_date = (completed_at at time zone 'Asia/Taipei')::date),
  check ((item_count = 0 and headline is null) or
         (item_count > 0 and headline is not null and length(btrim(headline)) between 1 and 180
          and headline !~ '[[:cntrl:]<>]'))
);
alter table public.aos_morning_brief_v1 enable row level security;
revoke all on public.aos_morning_brief_v1 from public, anon, authenticated, service_role;
grant select (brief_date, completed_at, item_count, headline, limited)
  on public.aos_morning_brief_v1 to authenticated;
create policy morning_today_owner on public.aos_morning_brief_v1 for select to authenticated
using (
  brief_date = (statement_timestamp() at time zone 'Asia/Taipei')::date
  and completed_at <= statement_timestamp()
  and exists (select 1 from public.price_reader_owner_v105 o where o.id = 1 and o.owner_uid = (select auth.uid()))
);
commit;
