begin;
create function public.aos_tw_close_v1(target date) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
begin
  if not exists (select 1 from public.price_reader_owner_v105 where id = 1 and owner_uid = auth.uid()) then
    raise insufficient_privilege;
  end if;
  return (
    select jsonb_build_object('day', market_day, 'pin', manifest_sha256,
                              'digest', archive_sha256, 'archive', encode(replay_zip, 'hex'))
    from aos_close.reports
    where market_day = target and target between today - 14 and today
      and stored_at <= statement_timestamp() and status = 'PUBLISHED'
  );
end $$;
revoke all on function public.aos_tw_close_v1(date) from public, anon, authenticated, service_role, aos_close_writer;
grant execute on function public.aos_tw_close_v1(date) to authenticated;
commit;
