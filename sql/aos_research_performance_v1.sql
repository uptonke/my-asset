begin;
alter table aos_close.us_tasks add column seen_at timestamptz;
create table aos_close.panel_votes(
  owner_uid uuid not null,
  case_hash text not null,
  votes jsonb not null,
  primary key(owner_uid,case_hash)
);
alter table aos_close.panel_votes enable row level security;
revoke all on aos_close.panel_votes from public,anon,authenticated,service_role,aos_close_writer;

create function public.aos_panel_forecasts_v2(p_owner uuid,p_case text,p_day date,p_dates jsonb,p_spx text,p_plans jsonb,p_votes jsonb)
returns integer language plpgsql security definer set search_path='' as $$
declare total integer;
begin
  if jsonb_typeof(p_votes) is distinct from 'array' or jsonb_array_length(p_votes)<>3
    or exists(select from jsonb_array_elements(p_votes) v where
      coalesce(v->>'model','') !~ '^[a-z0-9.-]{1,64}$' or coalesce(v->>'stance','') not in ('FOR','AGAINST','OPEN')
      or v<>jsonb_build_object('model',v->>'model','stance',v->>'stance'))
    or (select count(distinct v->>'model') from jsonb_array_elements(p_votes) v)<>3
    then raise invalid_parameter_value; end if;
  total:=public.aos_panel_forecasts_v1(p_owner,p_case,p_day,p_dates,p_spx,p_plans);
  insert into aos_close.panel_votes values(p_owner,p_case,p_votes) on conflict do nothing;
  if not found and not exists(select from aos_close.panel_votes where owner_uid=p_owner and case_hash=p_case and votes=p_votes)
    then raise invalid_parameter_value; end if;
  return total;
end $$;
revoke all on function public.aos_panel_forecasts_v2(uuid,text,date,jsonb,text,jsonb,jsonb) from public,anon,authenticated,aos_close_writer;
grant execute on function public.aos_panel_forecasts_v2(uuid,text,date,jsonb,text,jsonb,jsonb) to service_role;

create function public.aos_research_performance_v1(p_seen uuid[] default '{}')
returns jsonb language plpgsql security definer set search_path='' as $$
declare uid uuid:=aos_close.evidence_owner(); yesterday date:=(statement_timestamp() at time zone 'Asia/Taipei')::date-1;
begin
  if cardinality(p_seen)>50 then raise invalid_parameter_value; end if;
  if cardinality(p_seen)>0 then
    update aos_close.us_tasks set seen_at=statement_timestamp()
    where owner_uid=uid and benchmark is not null and id=any(p_seen) and status<>'PENDING' and seen_at is null;
  end if;
  return (
    with cohort as materialized (
      select t.id,t.target,t.metric,t.direction,t.horizon,t.status,t.case_hash,t.spread_pp,t.checked_at,t.seen_at,v.votes,
        case when excerpt ~ '關稅|貿易|出口管制' then '貿易政策'
          when excerpt ~ '原油|油價|能源|天然氣' then '能源'
          when excerpt ~ '匯率|美元指數|新台幣|新臺幣' then '匯率'
          when excerpt ~ '聯準會|升息|降息|利率|通膨|CPI' then '利率與物價'
          else '其他' end event
      from aos_close.us_tasks t left join aos_close.panel_votes v using(owner_uid,case_hash)
      where t.owner_uid=uid and t.benchmark is not null
    ), stats as (
      select g.axis,g.label,count(*) total,count(distinct case_hash) cases,
        count(*) filter(where status='HIT') hits,count(*) filter(where status='MISS') misses,
        count(*) filter(where status='FLAT') flat,count(*) filter(where status='PENDING') pending,
        count(*) filter(where status='MISSING') missing,
        round(avg(spread_pp) filter(where status in ('HIT','MISS','FLAT')),4) mean_pp
      from cohort c cross join lateral (
        values ('all','全部'),('sector',metric),('event',event),('horizon',horizon::text),('direction',direction)
        union all select 'yesterday','昨日' where target=yesterday
        union all select 'coverage','已存立場' where votes is not null
        union all select 'model',(v->>'model')||' '||(v->>'stance') from jsonb_array_elements(votes) v
      ) g(axis,label) group by g.axis,g.label
    ), unread as (
      select id,target,metric,direction,horizon,status,spread_pp,checked_at,left(case_hash,10) debate
      from cohort where status<>'PENDING' and seen_at is null
    )
    select jsonb_build_object('yesterday',yesterday,'unread',(select count(*) from unread),
      'stats',coalesce((select jsonb_agg(s order by axis,length(label),label) from stats s),'[]'),
      'items',coalesce((select jsonb_agg(a order by checked_at desc,id) from
        (select * from unread order by checked_at desc,id limit 50) a),'[]'))
  );
end $$;
revoke all on function public.aos_research_performance_v1(uuid[]) from public,anon,service_role,aos_close_writer;
grant execute on function public.aos_research_performance_v1(uuid[]) to authenticated;
commit;
