begin;
create table aos_close.tw_history(
  source text not null,
  day date not null,
  value numeric not null,
  digest text not null,
  stored_at timestamptz not null default statement_timestamp(),
  primary key(source,day)
);
alter table aos_close.tw_history enable row level security;
revoke all on aos_close.tw_history from public,anon,authenticated,service_role,aos_close_writer;

create function aos_close.tw_history_store(batch date,metric text,series jsonb,pin text) returns integer
language plpgsql security definer set search_path='' as $$
declare n integer;
begin
  if batch is distinct from (statement_timestamp() at time zone 'Asia/Taipei')::date
    or metric is null or metric not in ('TWSE','CBC','DGS2','DGS10','DCOILWTICO')
    or pin is null or pin !~ '^[0-9a-f]{64}$' or jsonb_typeof(series) is distinct from 'object'
    or series='{}' or octet_length(series::text)>4096 then raise invalid_parameter_value; end if;
  if exists(select from jsonb_each(series) e(k,v) where jsonb_typeof(v)<>'string'
    or k !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' or k::date not between batch-90 and batch-1
    or (v#>>'{}') !~ case metric when 'TWSE' then '^[0-9]{1,9}([.][0-9]{1,6})?$'
      when 'CBC' then '^[1-9][0-9]{0,2}[.][0-9]{3}$' else '^-?[0-9]{1,6}([.][0-9]{1,6})?$' end
    or (metric in ('TWSE','CBC','DCOILWTICO') and (v#>>'{}')::numeric<=0)) then raise invalid_parameter_value; end if;
  insert into aos_close.tw_history(source,day,value,digest)
    select metric,k::date,v::numeric,pin from jsonb_each_text(series) e(k,v) on conflict do nothing;
  get diagnostics n=row_count;
  return n;
end $$;
revoke all on function aos_close.tw_history_store(date,text,jsonb,text) from public,anon,authenticated,service_role;
grant execute on function aos_close.tw_history_store(date,text,jsonb,text) to aos_close_writer;

create function public.aos_debate_close_v4() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare snapshot jsonb:=public.aos_debate_close_v3(); today date:=(snapshot->>'as_of')::date; stats jsonb;
begin
  if snapshot is null then return null; end if;
  with dates as (
    select today-i d from generate_series(1,90) i
    where extract(isodow from today-i)<=5 and today-i<=(snapshot->>'day')::date
  ), levels as (
    select k,d,t.value price,f.value val from dates
    cross join (values ('DGS2'),('DGS10'),('CBC'),('DCOILWTICO')) factors(k)
    left join aos_close.tw_history t on t.source='TWSE' and t.day=d and t.stored_at<=statement_timestamp()
    left join aos_close.tw_history f on f.source=k and f.day=d and f.stored_at<=statement_timestamp()
  ), windows as (
    select *,lag(val) over w prior,lag(price) over w previous_price,lead(price) over w following,lead(d) over w target
    from levels window w as (partition by k order by d)
  ), pairs as (
    select k,target,case when k in ('DGS2','DGS10') then 10*(val-prior) else 100*(val-prior)/prior end x,
      100*(following-price)/price y from windows
    where previous_price>0 and price>0 and following>0 and val is not null and prior is not null
  ), estimates as (
    select k,count(*) n,max(target) last_day,case when count(*)>=30 and max(target)>=today-14
      then round((count(*)*sum(x*y)-sum(x)*sum(y))/nullif(count(*)*sum(x*x)-sum(x)*sum(x),0),4) end beta
    from pairs group by k
  )
  select jsonb_object_agg(k,jsonb_build_object('n',coalesce(n,0),'last',last_day,'beta',beta))
    into stats from (select distinct k from levels) f left join estimates using(k);
  return snapshot || jsonb_build_object('recovered',stats);
end $$;
revoke all on function public.aos_debate_close_v4() from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_debate_close_v4() to authenticated;
commit;
