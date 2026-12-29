begin;
create function public.aos_tw_close_status_v1()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  item aos_close.reports;
begin
  if not exists (select 1 from public.price_reader_owner_v105 where id = 1 and owner_uid = auth.uid()) then
    raise insufficient_privilege;
  end if;
  select * into item from aos_close.reports
    where market_day <= today and stored_at <= statement_timestamp()
    order by market_day desc limit 1;
  if not found then return null; end if;
  if item.market_day < today then
    return jsonb_build_object('expired', item.market_day);
  end if;
  return jsonb_build_object(
    'version', 'AOS_TW_CLOSE_STATUS_V1',
    'day', item.market_day,
    'status', item.status,
    'at', floor(extract(epoch from item.stored_at) * 1000)::bigint,
    'pin', item.manifest_sha256
  );
end $$;
revoke all on function public.aos_tw_close_status_v1()
  from public, anon, authenticated, service_role, aos_close_writer;
grant execute on function public.aos_tw_close_status_v1() to authenticated;
commit;
