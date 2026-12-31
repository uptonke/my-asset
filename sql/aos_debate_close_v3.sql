begin;
create function public.aos_debate_close_v3() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  snapshot jsonb := public.aos_debate_close_v2();
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  stats jsonb;
begin
  if snapshot is null then return null; end if;
  with calendar as (
    select today-i as d from generate_series(1,90) i
  ), sessions as (
    select d, case when r.status='PUBLISHED' and cardinality(idx)=1
      and idx[1] ~ '^加權指數收盤 [0-9]{1,9}([.][0-9]{1,6})? 點$'
      and r.manifest::jsonb->>'report_sha256'=encode(sha256(convert_to(r.brief,'UTF8')),'hex')
      then split_part(idx[1],' ',2)::numeric end as price
    from calendar left join aos_close.reports r on r.market_day=d
      and r.stored_at >= (d::timestamp at time zone 'Asia/Taipei')
      and r.stored_at < ((d+1)::timestamp at time zone 'Asia/Taipei')
    cross join lateral (select array_agg(line) idx from unnest(string_to_array(r.brief,E'\n')) t(line)
      where line like '加權指數收盤 %') a
    where r.status='PUBLISHED' or (r.status is null and extract(isodow from d)<=5)
  ), observations as (
    select d,price,k,case when k='CBC' then d else figures[1]::date end as obs,
      case when k='CBC' then figures[1]::numeric else figures[2]::numeric end as val
    from sessions cross join (values ('DGS2'),('DGS10'),('CBC'),('DCOILWTICO')) f(k)
    left join aos_close.context_data c on c.day=d and c.source=k
      and c.stored_at >= (d::timestamp at time zone 'Asia/Taipei')
      and c.stored_at < ((d+1)::timestamp at time zone 'Asia/Taipei')
  ), aligned as (
    select *, lag(obs) over w as prev_obs, lag(val) over w as prev_val, lag(d) over w as prev_day,
      lag(price) over w as prev_price, lead(price) over w as next_price, lead(d) over w as target
    from observations window w as (partition by k order by d)
  ), pairs as (
    select k,target,
      case when k in ('DGS2','DGS10') then (val-prev_val)*10
        when val>0 and prev_val>0 then (val-prev_val)*100/prev_val end as x,
      (next_price-price)*100/nullif(price,0) as y
    from aligned where price>0 and prev_price>0 and next_price>0 and obs>prev_obs
      and (k='CBC' or (obs between d-14 and d-1 and prev_obs between prev_day-14 and prev_day-1))
  ), estimates as (
    select k,count(*) n,max(target) last_day,
      case when count(*)>=30 then round((count(*)*sum(x*y)-sum(x)*sum(y))/
        nullif(count(*)*sum(x*x)-sum(x)*sum(x),0),4) end beta
    from pairs where x is not null group by k
  )
  select jsonb_object_agg(k,jsonb_build_object('n',coalesce(n,0),'last',last_day,'beta',beta))
    into stats from (select distinct k from observations) f left join estimates using(k);
  return snapshot || jsonb_build_object('sensitivity',stats,'as_of',today);
end $$;
revoke all on function public.aos_debate_close_v3() from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_debate_close_v3() to authenticated;
commit;
