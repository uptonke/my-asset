begin;
create function public.aos_weekly_status_v1()
returns jsonb language plpgsql stable security definer set search_path = '' as $$
declare
  parent jsonb;
  brief jsonb;
  ops jsonb;
  nav date;
  published timestamptz;
  base timestamptz;
  delivery text;
  alert text;
begin
  if not exists (select from public.price_reader_owner_v105 where id=1 and owner_uid=auth.uid()) then
    raise insufficient_privilege;
  end if;
  select performance_attribution into parent from public.portfolio_db where id=1;
  brief := parent->'aos_weekly_brief';
  ops := parent->'ops_metadata';
  if (parent->>'version'='v1.0'
      and parent->>'report_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
      and parent->>'report_id'=parent#>>'{financial_econometrics,report_id}'
      and parent->'financial_econometrics' @> '{"research_only":true,"execution_permission":false}'
      and brief @> '{"version":"AOS_WEEKLY_BRIEF_V1","research_only":true,"execution_permission":false}'
      and ops @> '{"research_only":true,"execution_permission":false}'
      and jsonb_typeof(brief->'body')='string' and brief->>'body' ~ '[^[:space:]]'
      and brief->>'status' in ('DELIVERED','PARTIAL','BLOCKED')
      and brief->>'nav_as_of'=parent->>'nav_as_of'
      and parent->>'nav_as_of' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
      and pg_input_is_valid(parent->>'nav_as_of','date')
      and ops->>'published_at'=parent->>'generated_at'
      and ops->>'published_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})$'
      and ops->>'base_generated_at' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})$'
      and pg_input_is_valid(ops->>'published_at','timestamptz')
      and pg_input_is_valid(ops->>'base_generated_at','timestamptz')) is not true then
    return null;
  end if;
  nav := (parent->>'nav_as_of')::date;
  published := (ops->>'published_at')::timestamptz;
  base := (ops->>'base_generated_at')::timestamptz;
  if extract(isodow from nav)<>6 or nav>(published at time zone 'Asia/Taipei')::date
     or published>statement_timestamp() or base>published then
    return null;
  end if;
  delivery := brief->>'status';
  if statement_timestamp()-base > interval '168 hours'
     or (statement_timestamp() at time zone 'Asia/Taipei')::date >= nav+8 then
    delivery := 'STALE';
  elsif delivery='BLOCKED' then
    alert := 'UNVERIFIED';
  elsif brief ? 'alerts' then
    alert := brief#>>'{alerts,status}';
    if (alert in ('NORMAL','ALERT','ALERT_UNVERIFIED','UNVERIFIED')
        and (delivery='DELIVERED' or alert in ('ALERT_UNVERIFIED','UNVERIFIED'))
        and jsonb_typeof(brief#>'{alerts,evidence}')='string'
        and brief#>>'{alerts,evidence}' ~ '[^[:space:]]') is not true then
      return null;
    end if;
  end if;
  return jsonb_build_object('version','AOS_WEEKLY_STATUS_V1','weeklyBrief',delivery,'weeklyAlert',alert);
end $$;
revoke all on function public.aos_weekly_status_v1() from public, anon, authenticated, service_role;
grant execute on function public.aos_weekly_status_v1() to authenticated;
commit;
