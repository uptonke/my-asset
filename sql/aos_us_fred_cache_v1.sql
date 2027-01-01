begin;
create function aos_close.us_fred_cache(metric text) returns table(csv text,digest text)
language sql stable security definer set search_path='' as $$
  with latest as (
    select convert_from(response,'UTF8') body,response_sha256,
      (statement_timestamp() at time zone 'America/New_York')::date today
    from aos_close.context_data
    where source=metric and source in ('DGS2','DGS10','DTWEXBGS')
      and stored_at between statement_timestamp()-interval '14 days' and statement_timestamp()
    order by stored_at desc,day desc limit 1
  )
  select 'observation_date,'||metric||chr(10)||string_agg(line,chr(10) order by n),response_sha256
    from latest cross join lateral unnest(string_to_array(replace(body,chr(13),''),chr(10))) with ordinality t(line,n)
    where rtrim(split_part(body,chr(10),1),chr(13))='observation_date,'||metric
      and line ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2},(-?[0-9]{1,6}([.][0-9]{1,6})?)?$'
      and left(line,10) between (today-20)::text and today::text
    group by response_sha256
$$;
revoke all on function aos_close.us_fred_cache(text) from public,anon,authenticated,service_role;
grant execute on function aos_close.us_fred_cache(text) to aos_close_writer;
commit;
