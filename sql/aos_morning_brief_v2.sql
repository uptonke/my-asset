begin;
alter table public.aos_morning_brief_v1 add column news_items jsonb;

create or replace function morning_private.deliver(op text, payload jsonb, request_id uuid)
returns text language plpgsql security definer set search_path='' as $$
declare
  today date := (statement_timestamp() at time zone 'Asia/Taipei')::date;
  fields text[] := array['version','date','at','count','headline','limited'];
  stories jsonb;
  stamp timestamptz;
  outcome text;
begin
  begin
    if payload->>'version' = 'AOS_MACRO_BRIEF_V2' then
      stories := payload->'items';
      if jsonb_typeof(stories) is distinct from 'array'
        or jsonb_array_length(stories)::text is distinct from payload->>'count'
        or stories->0->>'title' is distinct from payload->>'headline'
        or (select count(distinct btrim(x->>'title')) from jsonb_array_elements(stories) x) <> jsonb_array_length(stories)
        or exists (
          select from jsonb_array_elements(stories) x where jsonb_typeof(x) <> 'object'
            or x - array['title','summary','source','published_at'] <> '{}'::jsonb
            or jsonb_typeof(x->'title') is distinct from 'string' or length(btrim(x->>'title')) < 1 or length(x->>'title') > 180
            or jsonb_typeof(x->'summary') is distinct from 'string' or length(btrim(x->>'summary')) < 1 or length(x->>'summary') > 160
            or jsonb_typeof(x->'source') is distinct from 'string' or length(btrim(x->>'source')) < 1 or length(x->>'source') > 60
            or concat(x->>'title',x->>'summary',x->>'source') ~ '[[:cntrl:]<>]'
            or jsonb_typeof(x->'published_at') is distinct from 'number' or x->>'published_at' !~ '^[1-9][0-9]{12}$'
            or (x->>'published_at')::bigint > (payload->>'at')::bigint
        ) then
        raise data_exception;
      end if;
      payload := (payload - 'items') || '{"version":"AOS_MACRO_BRIEF_V1"}';
    end if;
    if op = 'check' and payload is null then
      outcome := case when exists(select from public.aos_morning_brief_v1 where brief_date=today)
        then 'PRESENT' else 'MISSING' end;
    elsif op in ('publish','repair') and jsonb_typeof(payload)='object'
      and payload ?& fields and payload - fields = '{}'::jsonb
      and payload->>'version'='AOS_MACRO_BRIEF_V1'
      and payload->>'date'=to_char(today,'YYYY-MM-DD')
      and jsonb_typeof(payload->'at')='number' and (payload->>'at') ~ '^[0-9]{13}$'
      and jsonb_typeof(payload->'count')='number' and (payload->>'count') ~ '^[0-9]{1,9}$'
      and jsonb_typeof(payload->'headline') in ('null','string')
      and jsonb_typeof(payload->'limited')='boolean' then
      stamp := to_timestamp((payload->>'at')::bigint / 1000.0);
      if stamp > statement_timestamp() or (stamp at time zone 'Asia/Taipei')::date <> today then
        outcome := 'INVALID';
      else
        insert into public.aos_morning_brief_v1 as prior
          (brief_date, completed_at, item_count, headline, limited, news_items)
        values (today, stamp, (payload->>'count')::integer, payload->>'headline', (payload->>'limited')::boolean, stories)
        on conflict (brief_date) do update set
          (completed_at,item_count,headline,limited,news_items) =
          (excluded.completed_at,excluded.item_count,excluded.headline,excluded.limited,excluded.news_items)
        where op='publish' and excluded.completed_at >= prior.completed_at;
        outcome := case when found then 'STORED' when op='repair' then 'PRESENT' else 'STALE' end;
      end if;
    else
      outcome := 'INVALID';
    end if;
  exception when check_violation or data_exception then outcome := 'INVALID';
    when others then outcome := 'FAILED';
  end;
  insert into morning_private.attempts(request_id,operation,outcome)
    values (request_id,case when op in ('publish','repair','check') then op else 'invalid' end,outcome);
  return outcome;
end $$;

create function public.aos_debate_morning_v2() returns jsonb
language plpgsql stable security definer set search_path='' as $$
declare
  summary jsonb := public.morning_status_v1();
begin
  return (select summary || jsonb_build_object('version','AOS_MACRO_BRIEF_V2','items',news_items)
    from public.aos_morning_brief_v1
    where brief_date = (statement_timestamp() at time zone 'Asia/Taipei')::date
      and summary->>'date' = brief_date::text and news_items is not null and item_count > 0);
end $$;
revoke all on function public.aos_debate_morning_v2() from public, anon, authenticated, service_role, muse_gateway;
grant execute on function public.aos_debate_morning_v2() to authenticated;
commit;
