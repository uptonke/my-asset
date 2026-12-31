begin;
create function public.aos_latest_morning_v1() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
begin
  if not exists(select from public.price_reader_owner_v105 where id=1 and owner_uid=auth.uid()) then
    raise insufficient_privilege;
  end if;
  return (select jsonb_build_object('version','AOS_MACRO_BRIEF_V2','date',brief_date,
    'at',floor(extract(epoch from completed_at)*1000)::bigint,'count',item_count,
    'headline',headline,'limited',limited,'items',news_items)
    from public.aos_morning_brief_v1
    where brief_date between today-14 and today and completed_at<=statement_timestamp()
    order by brief_date desc limit 1);
end $$;
revoke all on function public.aos_latest_morning_v1() from public,anon,authenticated,service_role,muse_gateway;
grant execute on function public.aos_latest_morning_v1() to authenticated;
commit;
