-- Disposable CI owner binding; never run in production.
create schema auth;
create function auth.uid() returns uuid language sql stable as $$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
grant usage on schema auth to authenticated;
create table public.price_reader_owner_v105(id integer primary key,owner_uid uuid not null);
insert into public.price_reader_owner_v105 values(1,'00000000-0000-4000-8000-000000000010');
alter table public.price_reader_owner_v105 enable row level security;
grant select on public.price_reader_owner_v105 to authenticated;
create policy owner_only on public.price_reader_owner_v105 for select to authenticated using(owner_uid=(select auth.uid()));
create table public.portfolio_db(id bigint primary key,performance_attribution jsonb);
