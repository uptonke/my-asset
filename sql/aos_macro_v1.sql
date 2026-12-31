begin;
alter table aos_close.context_data drop constraint context_data_source_check,
  add constraint context_data_source_check check (source in ('BFI82U','CBC','OMO','CNA_FX','DGS2','DGS10','DTWEXBGS','DCOILWTICO','CHIP','EXPORT','CPI','IP','UNEMP'));

create or replace function aos_close.context_store(target date, kind text, vals text[], raw bytea)
returns text language plpgsql security definer set search_path='' as $$
begin
  if target is distinct from (statement_timestamp() at time zone 'Asia/Taipei')::date
    or kind is null or kind not in ('BFI82U','CBC','OMO','CNA_FX','DGS2','DGS10','DTWEXBGS','DCOILWTICO','CHIP','EXPORT','CPI','IP','UNEMP') then raise exception 'INVALID_CONTEXT'; end if;
  if exists(select from aos_close.context_data where day=target and source=kind) then return 'PRESENT'; end if;
  if vals is null then
    return case when exists(select from aos_close.reports where market_day=target and status='NO_PUBLICATION')
      or extract(isodow from target)>5 then 'CLOSED' else 'MISSING' end;
  end if;
  if array_ndims(vals) is distinct from 1 or array_lower(vals,1) <> 1 or array_position(vals,null) is not null or
    (case when kind='CBC' then cardinality(vals) <> 1 or vals[1] !~ '^[1-9][0-9]{0,2}[.][0-9]{3}$'
    when kind='CNA_FX' then cardinality(vals) <> 1 or vals[1] !~ '^[1-9][0-9]{0,2}([.][0-9]{1,2})?$'
    when kind='OMO' then cardinality(vals) <> 7 or exists(
      select from unnest(vals) with ordinality as t(v,i)
      where v !~ '^-?[0-9]{1,12}[.][0-9]{2}$' or (i not in (3,6) and left(v,1)='-'))
      or vals[1]::numeric-vals[2]::numeric <> vals[3]::numeric
      or vals[4]::numeric-vals[5]::numeric <> vals[6]::numeric
      or vals[4]::numeric < vals[1]::numeric or vals[5]::numeric < vals[2]::numeric
    when kind in ('DGS2','DGS10','DTWEXBGS','DCOILWTICO','CHIP') then
      cardinality(vals) <> 2 or vals[1] !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
      or (case when kind='CHIP' then vals[1]::date <> target
          else vals[1]::date not between target-14 and target-1 end)
      or vals[2] !~ '^-?[0-9]{1,6}([.][0-9]{1,6})?$'
      or (kind in ('DTWEXBGS','CHIP') and vals[2]::numeric <= 0)
    when kind in ('EXPORT','CPI','IP','UNEMP') then
      cardinality(vals) <> (case when kind='UNEMP' then 3 else 4 end)
      or vals[1] !~ '^[0-9]{4}-[0-9]{2}-01$' or vals[2] !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
      or vals[1]::date < target-92 or vals[1]::date + interval '1 month' > vals[2]::date
      or vals[2]::date > target or vals[3] !~ '^[0-9]{1,9}([.][0-9]{1,6})?$' or vals[3]::numeric <= 0
      or (case when kind='UNEMP' then vals[3]::numeric > 100
          else vals[4] !~ '^-?[0-9]{1,4}([.][0-9]{1,4})?$' or vals[4]::numeric < -100 end)
    else cardinality(vals) <> 4 or exists(select from unnest(vals) v where v !~ '^-?[0-9]{1,18}$')
      or vals[1]::numeric+vals[2]::numeric+vals[3]::numeric <> vals[4]::numeric end)
    then raise exception 'INVALID_VALUES'; end if;
  insert into aos_close.context_data(day,source,figures,response) values(target,kind,vals,raw)
    on conflict do nothing;
  return case when found then 'STORED' else 'PRESENT' end;
end $$;
revoke all on function aos_close.context_store(date,text,text[],bytea) from public,anon,authenticated,service_role;
grant execute on function aos_close.context_store(date,text,text[],bytea) to aos_close_writer;

commit;
