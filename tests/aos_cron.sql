\set ON_ERROR_STOP on
create schema cron;
create schema vault;
create schema price_sync_private;
create table cron.jobs(name text, schedule text, command text);
create function cron.schedule(text,text,text) returns bigint language sql as $$
  insert into cron.jobs values($1,$2,$3);
  select count(*) from cron.jobs
$$;
set cron.timezone='GMT';
create table vault.secrets(name text);
insert into vault.secrets values('AOS_GITHUB_DISPATCH_TOKEN');
create view vault.decrypted_secrets as select name,'fixture'::text as decrypted_secret from vault.secrets;
create type price_sync_private.http_request as (method text,url text,headers text[],mime text,body text);
create function price_sync_private.http_header(text,text) returns text language sql as $$select $1||$2$$;
create table cron.calls(url text,body jsonb);
create function price_sync_private.http(req price_sync_private.http_request)
returns table(status int) language plpgsql as $$
begin
  insert into cron.calls values(req.url,req.body::jsonb);
  return query select current_setting('test.http')::int;
end $$;
\ir ../sql/aos_cron_v1.sql
set test.http='204';
do $$
declare
  cmd text;
begin
  for cmd in select command from cron.jobs where name<>'aos-morning-check-v1' loop
    execute cmd;
  end loop;
  if (select count(*) from cron.jobs)<>5 or (select count(*) from cron.calls)<>4
    or (select count(*) from cron.calls where body='{"ref":"main"}' and url like '%/aos-cloud-daily.yml/dispatches')<>2
    or (select count(distinct body#>>'{inputs,slot}') from cron.calls where body->>'ref'='main'
        and url like '%/aos-tw-close-daily.yml/dispatches')<>2
    or has_function_privilege('anon','aos_close.dispatch_v1(text,text)','execute') then raise exception 'dispatch contract'; end if;
  perform set_config('test.http','403',true);
  begin
    perform aos_close.dispatch_v1('close','primary');
    raise exception 'failure ignored';
  exception when raise_exception then
    if sqlerrm<>'DISPATCH_HTTP_403' then raise; end if;
  end;
end $$;
\ir ../sql/aos_us_schedule_v1.sql
do $$ begin
  perform aos_close.us_dispatch();
  perform aos_close.us_settle();
  if (select count(*) from cron.jobs)<>7
    or not exists(select from cron.jobs where name='aos-us-close-v1' and schedule='20 22,23 * * 1-5' and command='select aos_close.us_dispatch()')
    or not exists(select from cron.jobs where name='aos-us-settle-v1' and schedule='10,40 0-5,21-23 * * *' and command='select aos_close.us_settle()')
    or not exists(select from cron.calls where body='{"ref":"main"}' and url like '%/aos-us-close.yml/dispatches')
    or has_function_privilege('authenticated','aos_close.us_dispatch()','execute') then raise exception 'US cron'; end if;
end $$;

create table cron.disabled(jobid bigint);
create function cron.alter_job(job_id bigint,active boolean) returns void language sql as $$
  insert into cron.disabled select job_id where not active
$$;
\ir ../sql/aos_debate_schedule_v1.sql
do $$ begin
  if not exists(select from cron.disabled where jobid=8)
    or not exists(select from cron.jobs where name='aos-debate-daily-v1' and schedule='5,20,35,50 0-3 * * 1-5'
      and command='select aos_close.debate_dispatch_job()')
    or has_function_privilege('authenticated','aos_close.debate_dispatch_job()','execute')
    or has_function_privilege('anon','aos_close.debate_dispatch_job()','execute')
    then raise exception 'automatic debate must be dormant'; end if;
end $$;
