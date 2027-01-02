begin;
create function aos_close.panel_fred() returns jsonb language sql stable set search_path='' as $$
  with bounds as (
    select (statement_timestamp() at time zone 'Asia/Taipei')::date today
  ), observations as (
    select source metric,figures[1]::date observed,figures[2] val
    from aos_close.context_data,bounds
    where source in ('DGS2','DGS10','DTWEXBGS','DCOILWTICO')
      and day between today-14 and today and stored_at<=statement_timestamp()
    union all
    select k,(v->>0)::date,v->>1
    from aos_close.us_days u cross join bounds
    cross join lateral jsonb_each((case when u.recovered_at<=statement_timestamp() then u.recovered else '{}'::jsonb end)||u.observations) e(k,v)
    where k in ('DGS2','DGS10','DTWEXBGS') and u.day between today-14 and today and u.stored_at<=statement_timestamp()
  ), ranked as (
    select *,max(observed) over(partition by metric) latest from observations,bounds
    where observed between today-14 and today-1
  ), verified as (
    select metric,observed,case when min(val::numeric)=max(val::numeric) then min(val) end reading
    from ranked where observed=latest group by metric,observed
  )
  select coalesce(jsonb_object_agg(metric,jsonb_build_array(observed,reading)),'{}'::jsonb) from verified
$$;

create function public.aos_panel_fred_v1() returns jsonb language plpgsql stable security definer set search_path='' as $$
begin
  perform aos_close.evidence_owner();
  return aos_close.panel_fred();
end $$;

create function public.aos_debate_inputs_v2(p_owner uuid,p_ticket uuid) returns jsonb
language plpgsql security definer set search_path='' as $$
declare inputs jsonb:=public.aos_debate_inputs_v1(p_owner,p_ticket);
begin
  if inputs is null then return null; end if;
  return inputs||jsonb_build_object('fred',aos_close.panel_fred());
end $$;

revoke all on function aos_close.panel_fred(),public.aos_panel_fred_v1(),public.aos_debate_inputs_v2(uuid,uuid)
  from public,anon,authenticated,service_role,aos_close_writer;
grant execute on function public.aos_panel_fred_v1() to authenticated;
grant execute on function public.aos_debate_inputs_v2(uuid,uuid) to service_role;
commit;
