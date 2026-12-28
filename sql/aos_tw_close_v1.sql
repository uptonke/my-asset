begin;
create role aos_close_writer nologin noinherit;
create schema aos_close;
revoke all on schema aos_close from public, anon, authenticated, service_role;
create table aos_close.reports (
  market_day date primary key,
  status text not null check (status in ('PUBLISHED', 'NO_PUBLICATION')),
  manifest text not null check (octet_length(manifest) between 1 and 8192),
  manifest_sha256 text not null check (manifest_sha256 = encode(sha256(convert_to(manifest, 'UTF8')), 'hex')),
  brief text not null check (octet_length(brief) between 1 and 65536),
  replay_zip bytea not null check (octet_length(replay_zip) between 1 and 12582912),
  archive_sha256 text generated always as (encode(sha256(replay_zip), 'hex')) stored,
  stored_at timestamptz not null default clock_timestamp()
);
alter table aos_close.reports enable row level security;
revoke all on aos_close.reports from public, anon, authenticated, service_role, aos_close_writer;

create function aos_close.today(target date, pin text default null, archive_pin text default null) returns text
language sql stable security definer set search_path = '' as $$
  select case when target = (statement_timestamp() at time zone 'Asia/Taipei')::date
    then coalesce((select case
      when pin is null and archive_pin is null then status
      when manifest_sha256 = pin and archive_sha256 = archive_pin then status
      else 'DIGEST_MISMATCH' end
      from aos_close.reports where market_day = target), 'MISSING')
    else 'WRONG_DAY' end
$$;

create function aos_close.store(target date, manifest_text text, pin text, report text, archive bytea)
returns text language plpgsql security definer set search_path = '' as $$
declare
  doc jsonb := manifest_text::jsonb;
  outcome text := doc->>'status';
begin
  if target is distinct from (statement_timestamp() at time zone 'Asia/Taipei')::date
    or doc->>'day' is distinct from to_char(target, 'YYYY-MM-DD')
    or doc->>'task' is distinct from 'tw-market-close'
    or jsonb_array_length(doc->'runs') is distinct from (case when outcome = 'PUBLISHED' then 5 else 1 end)
    or pin is distinct from encode(sha256(convert_to(manifest_text, 'UTF8')), 'hex')
    or doc->>'report_sha256' is distinct from encode(sha256(convert_to(report, 'UTF8')), 'hex')
    then raise exception 'INVALID_BATCH'; end if;
  insert into aos_close.reports(market_day, status, manifest, manifest_sha256, brief, replay_zip)
    values (target, outcome, manifest_text, pin, report, archive)
    on conflict (market_day) do nothing;
  if found then return 'STORED'; end if;
  return 'PRESENT';
end $$;
revoke all on all functions in schema aos_close from public, anon, authenticated, service_role;
grant usage on schema aos_close to aos_close_writer;
grant execute on function aos_close.today(date,text,text), aos_close.store(date,text,text,text,bytea) to aos_close_writer;
commit;
