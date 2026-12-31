begin;
create function public.aos_debate_close_v1() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  report text;
  idx text[];
  flow text[];
begin
  if not exists (select 1 from public.price_reader_owner_v105 where id = 1 and owner_uid = auth.uid()) then
    raise insufficient_privilege;
  end if;
  select brief into report from aos_close.reports
    where market_day = today and stored_at <= statement_timestamp() and status = 'PUBLISHED'
      and manifest::jsonb->>'report_sha256' = encode(sha256(convert_to(brief,'UTF8')), 'hex');
  if not found then return null; end if;
  select array_agg(line) filter (where line like '加權指數收盤 %'),
         array_agg(line) filter (where line like '上櫃三大法人買賣超 %')
    into idx, flow from unnest(string_to_array(report, E'\n')) as t(line);
  if cardinality(idx) is distinct from 1 or cardinality(flow) is distinct from 1
    or idx[1] !~ '^加權指數收盤 [0-9]{1,9}([.][0-9]{1,6})? 點$'
    or flow[1] !~ '^上櫃三大法人買賣超 [+-][0-9]{1,3}(,[0-9]{3}){0,5} 元$'
    then return null; end if;
  return jsonb_build_object('day',today,'twse',idx[1],'tpex',flow[1]);
end $$;
revoke all on function public.aos_debate_close_v1() from public, anon, authenticated, service_role, aos_close_writer;
grant execute on function public.aos_debate_close_v1() to authenticated;
commit;
